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


def _gates(solve: dict[str, Any] | None, asan: dict[str, Any] | None) -> dict[str, Any]:
    s = solve or ws._last_solve or {}
    a = asan if asan is not None else ws._last_asan
    faults = ws.stats.process_faults
    solve_ms = float(s.get("耗时毫秒") or 0)
    asan_ms = float((a or {}).get("耗时毫秒") or 0) if a else 0.0
    asan_clean = (a or {}).get("安检净")
    return {
        "进程异常": {
            "通过": faults == 0,
            "实际": faults,
            "上限": 0,
            "说明": "松弛/净安不得异常退出",
        },
        "余量": {
            "通过": bool(s.get("余量通过")),
            "实际": s.get("余量"),
            "说明": "余量须落在门内",
        },
        "最大对照": {
            "通过": bool(s.get("最大对照通过")),
            "实际": s.get("最大对照误差"),
            "说明": "与参考场最大误差须落在门内",
        },
        "二范对照": {
            "通过": bool(s.get("二范对照通过")),
            "实际": s.get("二范对照误差"),
            "说明": "与参考场二范误差须落在门内",
        },
        "求解耗时": {
            "通过": solve_ms <= SOLVE_MS_LIMIT if s else False,
            "实际毫秒": round(solve_ms, 2),
            "上限毫秒": SOLVE_MS_LIMIT,
            "说明": "单次松弛耗时",
        },
        "内存净安": {
            "通过": bool(asan_clean) if asan_clean is not None else False,
            "实际": "净" if asan_clean else ("未跑" if asan_clean is None else "红"),
            "说明": "净化编译下不得非法访问",
        },
        "净安耗时": {
            "通过": (asan_ms <= ASAN_MS_LIMIT) if a else False,
            "实际毫秒": round(asan_ms, 2) if a else None,
            "上限毫秒": ASAN_MS_LIMIT,
            "说明": "单次净安耗时",
        },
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
        "编译器就绪": tools["编译器"],
        "构建器就绪": tools["构建器"],
        "普通二进制就绪": tools["普通二进制"],
        "净化二进制就绪": tools["净化二进制"],
        "说明": "稳网实验台运行中。顶栏切面，左卷宗选工况，右格床看场，底条看裁决与摘录。",
    }


@app.get("/api/catalog")
def catalog():
    return {"工况": CASES, "习阵": DRILLS}


@app.post("/api/solve")
def solve(body: CaseBody):
    ids = {c["编号"] for c in CASES}
    if body.编号 not in ids:
        raise HTTPException(400, "未知工况")
    r = ws.solve(body.编号, SOLVE_MS_LIMIT)
    return {
        "结果": r,
        "门闩": _gates(r, None),
        "班次": {
            "求解次数": ws.stats.solve_count,
            "净安次数": ws.stats.asan_count,
            "习阵次数": ws.stats.drill_count,
        },
    }


@app.post("/api/asan")
def asan(body: CaseBody):
    ids = {c["编号"] for c in CASES}
    if body.编号 not in ids:
        raise HTTPException(400, "未知工况")
    r = ws.asan_run(body.编号, ASAN_MS_LIMIT)
    return {
        "结果": r,
        "门闩": _gates(ws._last_solve, r),
        "班次": {
            "求解次数": ws.stats.solve_count,
            "净安次数": ws.stats.asan_count,
            "习阵次数": ws.stats.drill_count,
        },
    }


@app.post("/api/drill")
def drill(body: DrillBody):
    drill = next((d for d in DRILLS if d["编号"] == body.编号), None)
    if not drill:
        raise HTTPException(400, "未知习阵")
    case_id = drill["工况"]
    solve_r = ws.solve(case_id, SOLVE_MS_LIMIT)
    asan_r = None
    if drill.get("要净安"):
        asan_r = ws.asan_run(case_id, ASAN_MS_LIMIT)
    ws.stats.drill_count += 1

    checks = []
    overall = True

    def add(name: str, ok: bool) -> None:
        nonlocal overall
        checks.append({"项": name, "通过": ok})
        if not ok:
            overall = False

    expect_pass = bool(drill.get("期望总通过"))
    add("总通过取向", bool(solve_r.get("总通过")) == expect_pass if not drill.get("要净安") else True)

    if drill.get("期望余量红"):
        add("余量应红", not bool(solve_r.get("余量通过")))
    if drill.get("期望净安净") is True:
        add("净安应净", bool((asan_r or {}).get("安检净")))
    if drill.get("期望净安净") is False:
        add("净安应红", not bool((asan_r or {}).get("安检净")))

    if drill.get("要净安"):
        got_clean = bool((asan_r or {}).get("安检净"))
        if drill.get("期望净安净") is False:
            add("习阵总取向", (not got_clean) and (not bool(solve_r.get("总通过")) or True))
        else:
            add("习阵总取向", bool(solve_r.get("总通过")) and got_clean)
    else:
        if "期望余量红" in drill or drill.get("期望总通过") is False:
            add("习阵总取向", bool(solve_r.get("总通过")) == expect_pass)
        else:
            add("余量", bool(solve_r.get("余量通过")))
            add("最大对照", bool(solve_r.get("最大对照通过")))
            add("二范对照", bool(solve_r.get("二范对照通过")))

    return {
        "习阵": drill,
        "习阵通过": overall and all(c["通过"] for c in checks),
        "核对": checks,
        "结果": solve_r,
        "净安": asan_r,
        "门闩": _gates(solve_r, asan_r),
    }


@app.get("/api/last")
def last():
    return {
        "最近求解": ws._last_solve,
        "最近净安": ws._last_asan,
        "门闩": _gates(ws._last_solve, ws._last_asan),
    }


@app.get("/api/export")
def export():
    return {"文本": ws.export_text()}
