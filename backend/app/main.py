# -*- coding: utf-8 -*-
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from .catalog import CASES, DRILLS
from .workspace import PadWorkspace

ROOT = Path(
    os.environ.get("稳网目录")
    or os.environ.get("LAPLACEPAD_ROOT")
    or str(Path(__file__).resolve().parents[2])
)
SOLVE_MS_LIMIT = float(os.environ.get("求解耗时上限毫秒") or 20000)
ASAN_MS_LIMIT = float(os.environ.get("净安耗时上限毫秒") or 45000)

app = FastAPI(title="稳网")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

ws = PadWorkspace(ROOT)


class CaseBody(BaseModel):
    编号: str = Field(min_length=1)


class DrillBody(BaseModel):
    编号: str = Field(min_length=1)


def _pair(solve: dict[str, Any] | None) -> dict[str, Any]:
    """范数对读两行：同一轮内取合取。"""
    s = solve or {}
    max_ok = bool(s.get("最大对照通过"))
    l2_ok = bool(s.get("二范对照通过"))
    if s and max_ok and l2_ok:
        verdict = "两行在同一轮里一起是绿的"
    elif s and (max_ok or l2_ok):
        verdict = "两行拧在一起"
    elif s:
        verdict = "两行俱红"
    else:
        verdict = "未读"
    return {
        "最大对照": {"通过": max_ok, "实际": s.get("最大对照误差")},
        "二范对照": {"通过": l2_ok, "实际": s.get("二范对照误差")},
        "同轮合取": bool(s.get("两行同轮")) and max_ok and l2_ok,
        "判定": verdict,
        "原文": s.get("对读判定") or "",
    }


def _gates(
    solve: dict[str, Any] | None,
    asan: dict[str, Any] | None = None,
    case_id: str | None = None,
) -> dict[str, Any]:
    """同轮门闩：净安只在本轮同工况同轮号时计入；余量/两行/耗时/净安少一项即整包不过。"""
    entry_case = case_id or (solve or {}).get("工况编号")
    entry = ws.ledger_for(entry_case) if entry_case else None
    s = solve or (entry or {}).get("求解") or {}
    a = asan if asan is not None else (entry or {}).get("净安")
    s_round = s.get("轮号")
    a_round = (a or {}).get("轮号")
    same_round = bool(a) and a_round is not None and a_round == s_round
    faults = ws.stats.process_faults
    solve_ms = float(s.get("耗时毫秒") or 0)
    asan_ms = float((a or {}).get("耗时毫秒") or 0) if same_round else 0.0
    asan_clean = (a or {}).get("安检净") if same_round else None

    pair = _pair(s)
    residual_ok = bool(s.get("余量通过"))
    time_ok = bool(s.get("耗时通过")) and solve_ms <= SOLVE_MS_LIMIT
    asan_ok = bool(asan_clean) if same_round else False
    package = residual_ok and pair["同轮合取"] and time_ok and asan_ok and faults == 0

    return {
        "进程异常": {
            "通过": faults == 0,
            "实际": faults,
            "上限": 0,
            "说明": "松弛/净安不得异常退出",
        },
        "余量": {
            "通过": residual_ok,
            "实际": s.get("余量"),
            "说明": "余量须落在门内",
        },
        "最大对照": {
            "通过": pair["最大对照"]["通过"],
            "实际": s.get("最大对照误差"),
            "说明": "与参考场最大误差须落在门内",
        },
        "二范对照": {
            "通过": pair["二范对照"]["通过"],
            "实际": s.get("二范对照误差"),
            "说明": "与参考场二范误差须落在门内",
        },
        "求解耗时": {
            "通过": time_ok if s else False,
            "实际毫秒": round(solve_ms, 2),
            "上限毫秒": SOLVE_MS_LIMIT,
            "说明": "单次松弛耗时",
        },
        "内存净安": {
            "通过": asan_ok,
            "实际": (
                "净" if asan_clean else ("未跑（不同轮）" if not same_round else "红")
            ),
            "说明": "须与本轮求解同工况同轮；净化编译下不得非法访问",
        },
        "净安耗时": {
            "通过": (asan_ms <= ASAN_MS_LIMIT) if same_round else False,
            "实际毫秒": round(asan_ms, 2) if same_round else None,
            "上限毫秒": ASAN_MS_LIMIT,
            "说明": "单次净安耗时",
        },
        "范数两行": pair,
        "整包": {
            "通过": package,
            "轮号": s_round,
            "说明": "余量、两行、耗时、净安同轮皆绿，且无进程异常，才算整包过",
        },
    }


def _round_payload(case_id: str | None = None) -> dict[str, Any]:
    entry = ws.ledger_for(case_id)
    cid = case_id or (entry or {}).get("工况") or ws.round.case_id
    return {
        "轮号": (entry or {}).get("轮号") or ws.round.seq,
        "工况": cid,
        "最近求解": (entry or {}).get("求解"),
        "最近净安": (entry or {}).get("净安"),
        "门闩": _gates((entry or {}).get("求解"), (entry or {}).get("净安"), cid),
        "整包": bool(entry) and ws.package_ok(entry),
        "摘录": ws.export_text(cid),
    }


def _counts() -> dict[str, int]:
    return {
        "求解次数": ws.stats.solve_count,
        "净安次数": ws.stats.asan_count,
        "习阵次数": ws.stats.drill_count,
    }


@app.on_event("startup")
def _startup() -> None:
    ws.ensure_builds()


@app.get("/api/health")
def health():
    return {"状态": "正常", "服务": "稳网"}


@app.get("/api/status")
def status():
    tools = ws.tool_status()
    return {
        "求解次数": ws.stats.solve_count,
        "净安次数": ws.stats.asan_count,
        "习阵次数": ws.stats.drill_count,
        "进程异常": ws.stats.process_faults,
        "工况数": len(CASES),
        "当前轮号": ws.round.seq,
        "当前轮工况": ws.round.case_id,
        "编译器就绪": tools["编译器"],
        "构建器就绪": tools["构建器"],
        "普通二进制就绪": tools["普通二进制"],
        "净化二进制就绪": tools["净化二进制"],
        "说明": "稳网实验台运行中。顶栏切面，左卷宗选工况，右格床看场，底条看裁决与摘录。",
    }


@app.get("/api/catalog")
def catalog():
    return {"工况": CASES, "习阵": DRILLS}


@app.post("/api/round/open")
def round_open(body: CaseBody):
    ids = {c["编号"] for c in CASES}
    if body.编号 not in ids:
        raise HTTPException(400, "未知工况")
    rnd = ws.open_round(body.编号)
    return {"轮号": rnd.seq, "工况": rnd.case_id, "基线": rnd.baseline}


@app.post("/api/round/close")
def round_close():
    return ws.close_round()


@app.post("/api/solve")
def solve(body: CaseBody):
    ids = {c["编号"] for c in CASES}
    if body.编号 not in ids:
        raise HTTPException(400, "未知工况")
    r = ws.solve(body.编号, SOLVE_MS_LIMIT)
    entry = ws.ledger_for(body.编号)
    return {
        "轮号": r.get("轮号"),
        "结果": r,
        "门闩": _gates(r, None, body.编号),
        "对读判定": _pair(r),
        "整包": bool(entry) and ws.package_ok(entry),
        "班次": _counts(),
    }


@app.post("/api/asan")
def asan(body: CaseBody):
    ids = {c["编号"] for c in CASES}
    if body.编号 not in ids:
        raise HTTPException(400, "未知工况")
    try:
        r = ws.asan_run(body.编号, ASAN_MS_LIMIT)
    except RuntimeError as e:
        raise HTTPException(409, str(e))
    entry = ws.ledger_for(body.编号)
    return {
        "轮号": r.get("轮号"),
        "结果": r,
        "门闩": _gates((entry or {}).get("求解"), r, body.编号),
        "对读判定": _pair((entry or {}).get("求解")),
        "整包": bool(entry) and ws.package_ok(entry),
        "班次": _counts(),
    }


@app.post("/api/drill")
def drill(body: DrillBody):
    drill = next((d for d in DRILLS if d["编号"] == body.编号), None)
    if not drill:
        raise HTTPException(400, "未知习阵")
    case_id = drill["工况"]
    solve_r, asan_r = ws.drill_exec(
        case_id, bool(drill.get("要净安")), SOLVE_MS_LIMIT, ASAN_MS_LIMIT
    )

    checks: list[dict[str, Any]] = []
    overall = True

    def add(name: str, ok: bool) -> None:
        nonlocal overall
        checks.append({"项": name, "通过": ok})
        if not ok:
            overall = False

    pair_ok = bool(solve_r.get("两行同轮"))
    expect_pass = bool(drill.get("期望总通过"))
    if drill.get("要两行同过"):
        add("两行均绿", pair_ok)
    else:
        add("两行同轮合取", pair_ok if expect_pass else not pair_ok)

    if drill.get("期望余量红"):
        add("余量应红", not bool(solve_r.get("余量通过")))
    if drill.get("期望净安净") is True:
        add("净安应净", bool((asan_r or {}).get("安检净")))
    if drill.get("期望净安净") is False:
        add("净安应红", not bool((asan_r or {}).get("安检净")))

    if drill.get("要净安"):
        got_clean = bool((asan_r or {}).get("安检净"))
        if drill.get("期望净安净") is False:
            add("习阵总取向", not got_clean)
        else:
            add("习阵总取向", bool(solve_r.get("总通过")) and got_clean)
    else:
        if "期望余量红" in drill or drill.get("期望总通过") is False:
            add("习阵总取向", bool(solve_r.get("总通过")) == expect_pass)
        else:
            add("余量", bool(solve_r.get("余量通过")))
            add("最大对照", bool(solve_r.get("最大对照通过")))
            add("二范对照", bool(solve_r.get("二范对照通过")))

    passed = overall and all(c["通过"] for c in checks)
    ws.record_drill(drill, checks, passed, solve_r, asan_r)
    return {
        "习阵": drill,
        "习阵通过": passed,
        "核对": checks,
        "结果": solve_r,
        "净安": asan_r,
        "对读判定": _pair(solve_r),
        "轮号": ws.round.seq,
        "班次": _counts(),
    }


@app.get("/api/last")
def last(编号: str | None = None):
    return _round_payload(编号)


@app.get("/api/export")
def export(编号: str | None = None):
    return {"文本": ws.export_text(编号), "轮号": (ws.ledger_for(编号) or {}).get("轮号")}
