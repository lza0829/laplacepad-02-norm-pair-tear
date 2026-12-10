# -*- coding: utf-8 -*-
from __future__ import annotations

import os
import re
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class Stats:
    solve_count: int = 0
    asan_count: int = 0
    drill_count: int = 0
    process_faults: int = 0
    last_solve_ms: float = 0.0
    last_asan_ms: float = 0.0


@dataclass
class PadWorkspace:
    root: Path
    stats: Stats = field(default_factory=Stats)
    _last_solve: dict[str, Any] | None = None
    _last_asan: dict[str, Any] | None = None
    _bin_normal: Path | None = None
    _bin_asan: Path | None = None

    def __post_init__(self) -> None:
        self.root = Path(self.root)
        self.data = self.root / "data-run"
        self.data.mkdir(parents=True, exist_ok=True)
        self.cpp = self.root / "cpp"
        self.build_n = self.cpp / "build-normal"
        self.build_a = self.cpp / "build-asan"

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
        # 源未变且二进制在：跳过 cmake，避免每次点按钮卡十几秒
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
            return {
                "总通过": False,
                "摘要": "求解超时",
                "耗时毫秒": (time.perf_counter() - t0) * 1000,
                "余量通过": False,
                "最大对照通过": False,
                "二范对照通过": False,
                "耗时通过": False,
                "安检净": False,
                "进程异常": True,
                "场抽样": [],
                "场抽样宽": 0,
                "场抽样高": 0,
            }
        except OSError:
            self.stats.process_faults += 1
            return {
                "总通过": False,
                "摘要": "进程未能启动",
                "耗时毫秒": (time.perf_counter() - t0) * 1000,
                "余量通过": False,
                "最大对照通过": False,
                "二范对照通过": False,
                "耗时通过": False,
                "安检净": False,
                "进程异常": True,
                "场抽样": [],
                "场抽样宽": 0,
                "场抽样高": 0,
            }

        ms = (time.perf_counter() - t0) * 1000
        text = (proc.stdout or "") + "\n" + (proc.stderr or "")
        asan_hit = bool(re.search(r"ERROR: AddressSanitizer|AddressSanitizer:", text))
        # ASan abort often yields returncode 1 / 134 / negative; treat as hit when asan build
        if asan and asan_hit:
            pass
        elif asan and proc.returncode not in (0, 1) and "越界写=是" in (proc.stdout or ""):
            asan_hit = True

        parsed = self._parse_kv(proc.stdout or "")
        parsed["耗时毫秒"] = round(ms, 3)
        parsed["原始退出码"] = proc.returncode
        # 预期内的净安击中不算进程异常
        unexpected = proc.returncode < 0 and not asan_hit
        parsed["进程异常"] = unexpected
        if unexpected:
            self.stats.process_faults += 1

        if asan:
            clean = (not asan_hit) and ("AddressSanitizer" not in text)
            if "越界写=是" in (proc.stdout or "") and (asan_hit or proc.returncode != 0):
                clean = False
            # 无 stdout 时仍给出说明
            if not parsed.get("摘要"):
                parsed["摘要"] = "净安进程已返回"
            parsed["安检净"] = bool(clean)
            parsed["安检说明"] = "内存净检未报非法访问" if clean else "内存净检发现异常或进程非正常结束"
            if asan_hit or not clean:
                parsed["总通过"] = False
                if "净安红" not in (parsed.get("摘要") or ""):
                    parsed["摘要"] = (parsed.get("摘要") or "") + "；净安红"
        else:
            parsed["安检净"] = None
            parsed["安检说明"] = "本次为普通编译，未跑净化净安"

        return parsed

    def solve(self, case_id: str, time_limit_ms: float) -> dict[str, Any]:
        r = self._run_bin(False, case_id, time_limit_ms)
        self.stats.solve_count += 1
        self.stats.last_solve_ms = float(r.get("耗时毫秒") or 0)
        self._last_solve = r
        return r

    def asan_run(self, case_id: str, time_limit_ms: float) -> dict[str, Any]:
        r = self._run_bin(True, case_id, time_limit_ms)
        self.stats.asan_count += 1
        self.stats.last_asan_ms = float(r.get("耗时毫秒") or 0)
        self._last_asan = r
        return r

    def export_text(self) -> str:
        s = self._last_solve or {}
        a = self._last_asan
        lines = [
            "稳网·网况摘录",
            f"求解次数={self.stats.solve_count}",
            f"净安次数={self.stats.asan_count}",
            f"习阵次数={self.stats.drill_count}",
            f"进程异常={self.stats.process_faults}",
        ]
        if s:
            lines.extend(
                [
                    f"最近工况={s.get('工况标题') or s.get('工况编号')}",
                    f"松弛方式={s.get('松弛方式')}",
                    f"迭代轮次={s.get('迭代轮次')}",
                    f"余量={s.get('余量')}",
                    f"余量通过={'是' if s.get('余量通过') else '否'}",
                    f"最大对照={s.get('最大对照误差')}",
                    f"二范对照={s.get('二范对照误差')}",
                    f"总通过={'是' if s.get('总通过') else '否'}",
                    f"摘要={s.get('摘要')}",
                ]
            )
        if a is not None:
            lines.append(f"最近净安={'净' if a.get('安检净') else '红'}")
            lines.append(f"净安说明={a.get('安检说明')}")
        return "\n".join(lines) + "\n"
