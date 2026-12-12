# -*- coding: utf-8 -*-
from __future__ import annotations

import json
import os
import re
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# 摘录与轮账落盘的原子写：先写 .tmp 再 os.replace

STATE_FILE = "round-state.json"


@dataclass
class Stats:
    solve_count: int = 0
    asan_count: int = 0
    drill_count: int = 0
    process_faults: int = 0
    last_solve_ms: float = 0.0
    last_asan_ms: float = 0.0

    def as_dict(self) -> dict[str, Any]:
        return {
            "solve_count": self.solve_count,
            "asan_count": self.asan_count,
            "drill_count": self.drill_count,
            "process_faults": self.process_faults,
            "last_solve_ms": self.last_solve_ms,
            "last_asan_ms": self.last_asan_ms,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Stats":
        return cls(
            solve_count=int(d.get("solve_count") or 0),
            asan_count=int(d.get("asan_count") or 0),
            drill_count=int(d.get("drill_count") or 0),
            process_faults=int(d.get("process_faults") or 0),
            last_solve_ms=float(d.get("last_solve_ms") or 0.0),
            last_asan_ms=float(d.get("last_asan_ms") or 0.0),
        )


@dataclass
class Round:
    """一「轮」：同工况、同一批计数口径下的一次对读。"""

    seq: int = 0
    case_id: str = ""
    opened_at: float = 0.0
    closed_at: float | None = None
    solve: dict[str, Any] | None = None
    asan: dict[str, Any] | None = None
    baseline: dict[str, int] = field(default_factory=dict)
    faults_baseline: int = 0
    drill_ids: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "seq": self.seq,
            "case_id": self.case_id,
            "opened_at": self.opened_at,
            "closed_at": self.closed_at,
            "solve": self.solve,
            "asan": self.asan,
            "baseline": self.baseline,
            "faults_baseline": self.faults_baseline,
            "drill_ids": self.drill_ids,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Round":
        return cls(
            seq=int(d.get("seq") or 0),
            case_id=str(d.get("case_id") or ""),
            opened_at=float(d.get("opened_at") or 0.0),
            closed_at=d.get("closed_at"),
            solve=d.get("solve"),
            asan=d.get("asan"),
            baseline=dict(d.get("baseline") or {}),
            faults_baseline=int(d.get("faults_baseline") or 0),
            drill_ids=list(d.get("drill_ids") or []),
        )


@dataclass
class PadWorkspace:
    root: Path
    stats: Stats = field(default_factory=Stats)
    _last_solve: dict[str, Any] | None = None
    _last_asan: dict[str, Any] | None = None
    _bin_normal: Path | None = None
    _bin_asan: Path | None = None
    round: Round = field(default_factory=Round)
    case_ledger: dict[str, dict[str, Any]] = field(default_factory=dict)
    drill_ledger: dict[str, dict[str, Any]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.root = Path(self.root)
        self.data = self.root / "data-run"
        self.data.mkdir(parents=True, exist_ok=True)
        self.state_path = self.data / STATE_FILE
        self.cpp = self.root / "cpp"
        self.build_n = self.cpp / "build-normal"
        self.build_a = self.cpp / "build-asan"
        self._load_state()

    # ---------- 持久化 ----------

    def _load_state(self) -> None:
        if not self.state_path.exists():
            return
        try:
            raw = json.loads(self.state_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        self.stats = Stats.from_dict(raw.get("stats") or {})
        self.round = Round.from_dict(raw.get("round") or {})
        self.case_ledger = dict(raw.get("case_ledger") or {})
        self.drill_ledger = dict(raw.get("drill_ledger") or {})
        if self.round.solve:
            self._last_solve = self.round.solve
        if self.round.asan:
            self._last_asan = self.round.asan

    def _save_state(self) -> None:
        payload = {
            "stats": self.stats.as_dict(),
            "round": self.round.as_dict(),
            "case_ledger": self.case_ledger,
            "drill_ledger": self.drill_ledger,
        }
        tmp = self.state_path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, self.state_path)

    # ---------- 轮账 ----------

    def open_round(self, case_id: str) -> Round:
        """显式开轮：记下三计数与进程异常的基线。"""
        self.round = Round(
            seq=int(self.round.seq) + 1,
            case_id=case_id,
            opened_at=time.time(),
            baseline={
                "求解次数": self.stats.solve_count,
                "净安次数": self.stats.asan_count,
                "习阵次数": self.stats.drill_count,
            },
            faults_baseline=self.stats.process_faults,
        )
        self._save_state()
        return self.round

    def _ensure_round(self, case_id: str) -> Round:
        """求解前若没有开轮或换了工况，则自动开轮，保证读数都落在同一轮。"""
        if self.round.seq == 0 or (self.round.case_id and self.round.case_id != case_id):
            return self.open_round(case_id)
        if not self.round.case_id:
            self.round.case_id = case_id
        if not self.round.baseline:
            self.round.baseline = {
                "求解次数": self.stats.solve_count,
                "净安次数": self.stats.asan_count,
                "习阵次数": self.stats.drill_count,
            }
            self.round.faults_baseline = self.stats.process_faults
        return self.round

    def ledger_for(self, case_id: str | None = None) -> dict[str, Any] | None:
        cid = case_id or (self.round.case_id if self.round.seq else "")
        if not cid:
            return None
        entry = self.case_ledger.get(cid)
        if entry:
            return entry
        # 最近一轮正落在此工况且已有求解时，也可取
        if self.round.seq and self.round.case_id == cid and self.round.solve:
            return {
                "轮号": self.round.seq,
                "工况": cid,
                "求解": self.round.solve,
                "净安": self.round.asan,
            }
        return None

    # ---------- 构建 ----------

    def _src_mtime(self) -> float:
        latest = 0.0
        roots = [
            self.cpp / "CMakeLists.txt",
            self.cpp / "apps",
            self.cpp / "include",
            self.cpp / "src",
        ]
        for root in roots:
            if root.is_file():
                try:
                    latest = max(latest, root.stat().st_mtime)
                except OSError:
                    pass
                continue
            if not root.is_dir():
                continue
            for p in root.rglob("*"):
                if not p.is_file():
                    continue
                if p.suffix.lower() not in {".cpp", ".hpp", ".h", ".txt", ".cmake"}:
                    continue
                try:
                    latest = max(latest, p.stat().st_mtime)
                except OSError:
                    pass
        return latest

    def ensure_builds(self, need_asan: bool | None = None) -> dict[str, bool]:
        """need_asan=None 两者都确保；False 只要普通；True 只要净化。"""
        ok_n = True
        ok_a = True
        if need_asan is not True:
            ok_n = self._cmake_build(self.build_n, asan=False)
            self._bin_normal = self.build_n / "laplacepad_run"
        if need_asan is not False:
            ok_a = self._cmake_build(self.build_a, asan=True)
            self._bin_asan = self.build_a / "laplacepad_run"
        return {"普通编译": ok_n, "净化编译": ok_a}

    def _cmake_build(self, build_dir: Path, asan: bool) -> bool:
        build_dir.mkdir(parents=True, exist_ok=True)
        bin_path = build_dir / "laplacepad_run"
        if bin_path.exists():
            try:
                if bin_path.stat().st_mtime >= self._src_mtime():
                    return True
            except OSError:
                pass
        cmake = [
            "cmake",
            "-S",
            str(self.cpp),
            "-B",
            str(build_dir),
            f"-DLAPLACEPAD_ASAN={'ON' if asan else 'OFF'}",
        ]
        r1 = subprocess.run(cmake, capture_output=True, text=True)
        if r1.returncode != 0:
            return False
        r2 = subprocess.run(
            ["cmake", "--build", str(build_dir), "-j"],
            capture_output=True,
            text=True,
        )
        return r2.returncode == 0 and bin_path.exists()

    def tool_status(self) -> dict[str, bool]:
        gpp = subprocess.run(["g++", "--version"], capture_output=True, text=True)
        cmake = subprocess.run(["cmake", "--version"], capture_output=True, text=True)
        self._bin_normal = self.build_n / "laplacepad_run"
        self._bin_asan = self.build_a / "laplacepad_run"
        if not (self._bin_normal.exists() and self._bin_asan.exists()):
            self.ensure_builds()
        return {
            "编译器": gpp.returncode == 0,
            "构建器": cmake.returncode == 0,
            "普通二进制": bool(self._bin_normal and self._bin_normal.exists()),
            "净化二进制": bool(self._bin_asan and self._bin_asan.exists()),
        }

    # ---------- 解析 ----------

    def _parse_kv(self, text: str) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for line in text.splitlines():
            if "=" not in line:
                continue
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip()
        yes = lambda s: s == "是"
        samples: list[float] = []
        raw = out.get("场抽样", "")
        if raw:
            samples = [float(x) for x in raw.split(",") if x != ""]
        return {
            "工况编号": out.get("工况编号", ""),
            "工况标题": out.get("工况标题", ""),
            "总通过": yes(out.get("总通过", "否")),
            "松弛方式": out.get("松弛方式", ""),
            "横格": int(float(out.get("横格") or 0)),
            "纵格": int(float(out.get("纵格") or 0)),
            "横步": float(out.get("横步") or 0),
            "纵步": float(out.get("纵步") or 0),
            "迭代轮次": int(float(out.get("迭代轮次") or 0)),
            "余量": float(out.get("余量") or 0),
            "余量通过": yes(out.get("余量通过", "否")),
            "最大对照误差": float(out.get("最大对照误差") or 0),
            "最大对照通过": yes(out.get("最大对照通过", "否")),
            "二范对照误差": float(out.get("二范对照误差") or 0),
            "二范对照通过": yes(out.get("二范对照通过", "否")),
            "两行同轮": yes(out.get("两行同轮", "否")),
            "对读判定": out.get("对读判定", ""),
            "耗时毫秒": float(out.get("耗时毫秒") or 0),
            "耗时通过": yes(out.get("耗时通过", "否")),
            "净化编译": yes(out.get("净化编译", "否")),
            "越界写": yes(out.get("越界写", "否")),
            "格点数": int(float(out.get("格点数") or 0)),
            "摘要": out.get("摘要", ""),
            "场抽样": samples,
            "场抽样宽": int(float(out.get("场抽样宽") or 0)),
            "场抽样高": int(float(out.get("场抽样高") or 0)),
            "原始退出码": None,
        }

    def _failure(self, t0: float, note: str) -> dict[str, Any]:
        return {
            "总通过": False,
            "摘要": note,
            "耗时毫秒": (time.perf_counter() - t0) * 1000,
            "余量通过": False,
            "最大对照通过": False,
            "二范对照通过": False,
            "两行同轮": False,
            "对读判定": "未得到两行",
            "耗时通过": False,
            "安检净": False,
            "进程异常": True,
            "场抽样": [],
            "场抽样宽": 0,
            "场抽样高": 0,
        }

    def _run_bin(self, asan: bool, case_id: str, time_limit_ms: float) -> dict[str, Any]:
        self.ensure_builds(need_asan=asan)
        bin_path = self._bin_asan if asan else self._bin_normal
        assert bin_path is not None
        env = os.environ.copy()
        if asan:
            env["ASAN_OPTIONS"] = "halt_on_error=1:abort_on_error=1:detect_leaks=0"
        t0 = time.perf_counter()
        try:
            proc = subprocess.run(
                [
                    str(bin_path),
                    "--case",
                    case_id,
                    "--format",
                    "kv",
                    "--time-limit-ms",
                    str(time_limit_ms),
                ],
                capture_output=True,
                text=True,
                env=env,
                timeout=max(5.0, time_limit_ms / 1000.0 + 8.0),
            )
        except subprocess.TimeoutExpired:
            self.stats.process_faults += 1
            return self._failure(t0, "求解超时")
        except OSError:
            self.stats.process_faults += 1
            return self._failure(t0, "进程未能启动")

        ms = (time.perf_counter() - t0) * 1000
        text = (proc.stdout or "") + "\n" + (proc.stderr or "")
        asan_hit = bool(re.search(r"ERROR: AddressSanitizer|AddressSanitizer:", text))
        if asan and asan_hit:
            pass
        elif asan and proc.returncode not in (0, 1) and "越界写=是" in (proc.stdout or ""):
            asan_hit = True

        parsed = self._parse_kv(proc.stdout or "")
        parsed["耗时毫秒"] = round(ms, 3)
        parsed["原始退出码"] = proc.returncode
        unexpected = proc.returncode < 0 and not asan_hit
        parsed["进程异常"] = unexpected
        if unexpected:
            self.stats.process_faults += 1

        if asan:
            clean = (not asan_hit) and ("AddressSanitizer" not in text)
            if "越界写=是" in (proc.stdout or "") and (asan_hit or proc.returncode != 0):
                clean = False
            if not parsed.get("摘要"):
                parsed["摘要"] = "净安进程已返回"
            parsed["安检净"] = bool(clean)
            parsed["安检说明"] = (
                "内存净检未报非法访问" if clean else "内存净检发现异常或进程非正常结束"
            )
            if asan_hit or not clean:
                parsed["总通过"] = False
                if "净安红" not in (parsed.get("摘要") or ""):
                    parsed["摘要"] = (parsed.get("摘要") or "") + "；净安红"
        else:
            parsed["安检净"] = None
            parsed["安检说明"] = "本次为普通编译，未跑净化净安"

        return parsed

    # ---------- 求解 / 净安 / 习阵 ----------

    def solve(self, case_id: str, time_limit_ms: float) -> dict[str, Any]:
        rnd = self._ensure_round(case_id)
        r = self._run_bin(False, case_id, time_limit_ms)
        r["轮号"] = rnd.seq
        self.stats.solve_count += 1
        self.stats.last_solve_ms = float(r.get("耗时毫秒") or 0)
        self._last_solve = r
        rnd.solve = r
        rnd.asan = None  # 新求解打开一次新的同轮配对；旧净安不再算本轮
        self.case_ledger[case_id] = {
            "轮号": rnd.seq,
            "工况": case_id,
            "求解": r,
            "净安": None,
        }
        self._save_state()
        return r

    def asan_run(self, case_id: str, time_limit_ms: float) -> dict[str, Any]:
        if self.round.seq == 0 or self.round.case_id != case_id:
            raise RuntimeError("净安须与本轮同工况同轮：请先在本轮对同一工况跑松弛")
        r = self._run_bin(True, case_id, time_limit_ms)
        r["轮号"] = self.round.seq
        self.stats.asan_count += 1
        self.stats.last_asan_ms = float(r.get("耗时毫秒") or 0)
        self._last_asan = r
        self.round.asan = r
        entry = self.case_ledger.get(case_id)
        if entry and entry.get("轮号") == self.round.seq:
            entry["净安"] = r
            self.case_ledger[case_id] = entry
        self._save_state()
        return r

    def drill_exec(self, case_id: str, need_asan: bool, time_limit_ms: float, asan_limit_ms: float) -> tuple[dict[str, Any], dict[str, Any] | None]:
        """习阵内部跑：计数与轮账分离，绝不覆盖 case_ledger / 当前轮。"""
        solve_r = self._run_bin(False, case_id, time_limit_ms)
        self.stats.solve_count += 1
        self.stats.last_solve_ms = float(solve_r.get("耗时毫秒") or 0)
        asan_r = None
        if need_asan:
            asan_r = self._run_bin(True, case_id, asan_limit_ms)
            self.stats.asan_count += 1
            self.stats.last_asan_ms = float(asan_r.get("耗时毫秒") or 0)
        return solve_r, asan_r

    def record_drill(self, drill: dict[str, Any], checks: list[dict[str, Any]], passed: bool, solve_r: dict[str, Any], asan_r: dict[str, Any] | None) -> None:
        self.stats.drill_count += 1
        self.round.drill_ids.append(drill["编号"])
        self.drill_ledger[drill["编号"]] = {
            "编号": drill["编号"],
            "标题": drill.get("标题"),
            "轮号": self.round.seq,
            "通过": bool(passed),
            "核对": checks,
            "求解": solve_r,
            "净安": asan_r,
        }
        self._save_state()

    # ---------- 收工 ----------

    def close_round(self) -> dict[str, Any]:
        if self.round.seq == 0:
            return {"收工": False, "说明": "尚未开轮，先跑松弛", "轮号": 0}
        base = self.round.baseline or {}
        now = {
            "求解次数": self.stats.solve_count,
            "净安次数": self.stats.asan_count,
            "习阵次数": self.stats.drill_count,
        }
        grew = {
            k: int(now[k]) - int(base.get(k, 0)) for k in ("求解次数", "净安次数", "习阵次数")
        }
        all_grew = all(v > 0 for v in grew.values())
        self.round.closed_at = time.time()
        self._save_state()
        return {
            "收工": all_grew,
            "轮号": self.round.seq,
            "工况": self.round.case_id,
            "增量": grew,
            "说明": "三样计数均较开轮上涨，这一轮算跑过" if all_grew else "求解/净安/习阵尚有未涨项，本轮不算跑过",
        }

    # ---------- 摘录 ----------

    def export_text(self, case_id: str | None = None) -> str:
        entry = self.ledger_for(case_id)
        lines = [
            "稳网·网况摘录",
            f"求解次数={self.stats.solve_count}",
            f"净安次数={self.stats.asan_count}",
            f"习阵次数={self.stats.drill_count}",
            f"进程异常={self.stats.process_faults}",
        ]
        if not entry:
            lines.append("本轮无账：尚未对任何工况求解")
            return "\n".join(lines) + "\n"
        s = entry.get("求解") or {}
        a = entry.get("净安")
        a_round = entry.get("轮号")
        lines.extend(
            [
                f"轮号={entry.get('轮号')}",
                f"最近工况={s.get('工况标题') or s.get('工况编号')}",
                f"松弛方式={s.get('松弛方式')}",
                f"迭代轮次={s.get('迭代轮次')}",
                f"余量={s.get('余量')}",
                f"余量通过={'是' if s.get('余量通过') else '否'}",
                f"最大对照={s.get('最大对照误差')}",
                f"最大对照通过={'是' if s.get('最大对照通过') else '否'}",
                f"二范对照={s.get('二范对照误差')}",
                f"二范对照通过={'是' if s.get('二范对照通过') else '否'}",
                f"两行同轮={'是' if s.get('两行同轮') else '否'}",
                f"对读判定={s.get('对读判定') or '—'}",
                f"总通过={'是' if s.get('总通过') else '否'}",
                f"摘要={s.get('摘要')}",
            ]
        )
        if a is not None and a.get("轮号") == a_round:
            lines.append(f"最近净安={'净' if a.get('安检净') else '红'}")
            lines.append(f"净安说明={a.get('安检说明')}")
        else:
            lines.append("最近净安=未跑（非同轮）")
        # 整包：两行两组合同轮，且余量/耗时/净安皆绿
        lines.append(f"整包={'是' if self.package_ok(entry) else '否'}")
        return "\n".join(lines) + "\n"

    def package_ok(self, entry: dict[str, Any]) -> bool:
        s = entry.get("求解") or {}
        a = entry.get("净安")
        a_round = entry.get("轮号")
        same_round = bool(a) and a.get("轮号") == a_round and a.get("安检净") is not None
        return bool(
            s.get("总通过")
            and s.get("两行同轮")
            and s.get("余量通过")
            and s.get("耗时通过")
            and same_round
            and a.get("安检净")
        )
