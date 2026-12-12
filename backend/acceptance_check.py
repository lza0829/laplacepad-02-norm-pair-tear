# -*- coding: utf-8 -*-
"""端到端验收：同轮对读、四套工况、两线、巡检、习阵、切格/冷启、计数、摘录。

用法（本地已备工具链 /tmp/be-path 与 /tmp/sysroot）：
  PATH=/tmp/be-path:$PATH CMAKE_GENERATOR=Ninja \
  LD_LIBRARY_PATH=/tmp/sysroot/usr/lib/x86_64-linux-gnu:/tmp/sysroot/lib/x86_64-linux-gnu \
  /tmp/venv/bin/python backend/acceptance_check.py
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = os.environ.get("稳网接口", "http://127.0.0.1:13060")
LOG: list[str] = []


def log(msg: str) -> None:
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    print(line)
    LOG.append(line)


def call(path: str, body: dict | None = None) -> tuple[int, dict]:
    req = urllib.request.Request(
        BASE + path,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Content-Type": "application/json"},
        method="POST" if body is not None else "GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def post(path: str) -> dict:
    req = urllib.request.Request(BASE + path, data=b"{}",
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read())


def q(cid: str) -> str:
    return "?" + urllib.parse.urlencode({"编号": cid})


FAILS: list[str] = []


def expect(cond: bool, msg: str) -> None:
    if cond:
        log(f"OK   {msg}")
    else:
        log(f"FAIL {msg}")
        FAILS.append(msg)


def norm_doc(cid: str) -> dict:
    st, r = call("/api/last" + q(cid))
    return r


def solve(cid: str) -> dict:
    st, r = call("/api/solve", {"编号": cid})
    assert st == 200, r
    return r


def asan(cid: str) -> tuple[int, dict]:
    return call("/api/asan", {"编号": cid})


def export(cid: str) -> str:
    st, r = call("/api/export" + q(cid))
    assert st == 200, r
    return r["文本"]


def counters() -> dict:
    st, r = call("/api/status")
    return r


def run_case_group() -> None:
    log("=== 四套工况：正弦拧花 / 二次拧花 / 正弦齐 / 二次齐 ===")
    for cid, want_pair in [
        ("sine_torn", False),
        ("quad_torn", False),
        ("sine_mode", True),
        ("poisson_quad", True),
    ]:
        solve(cid)
        d = norm_doc(cid)
        g = d["门闩"]
        max_ok = g["最大对照"]["通过"]
        l2_ok = g["二范对照"]["通过"]
        if want_pair:
            expect(max_ok and l2_ok, f"{cid} 两行同绿")
            expect(g["范数两行"]["判定"] == "两行在同一轮里一起是绿的", f"{cid} 判定同轮齐")
        else:
            expect(max_ok != l2_ok, f"{cid} 恰一行红（两行拧在一起）")
            expect(g["范数两行"]["判定"] == "两行拧在一起", f"{cid} 判定拧在一起")
        expect(d["整包"] is False or want_pair, f"{cid} 整包判定与两行一致")
        s = d["最近求解"]
        expect(s["场抽样宽"] * s["场抽样高"] == len(s["场抽样"]), f"{cid} 场抽样宽×高==len")
        log(f"     摘录（穿插）：轮号={d['轮号']} 整包={d['整包']}")
        text = export(cid)
        expect(f"整包={'是' if d['整包'] else '否'}" in text, f"{cid} 摘录整包与门闩一致")


def lines_same_round() -> None:
    log("=== 两条线：同轮对读 ===")
    # 线一 松弛→格床→对读→摘录→习阵
    call("/api/round/open", {"编号": "sine_mode"})
    a = solve("sine_mode")
    da = norm_doc("sine_mode")
    export("sine_mode")
    st, dr = call("/api/drill", {"编号": "drill_compare"})
    # 线二 对读→松弛→格床→净安→摘录
    call("/api/round/open", {"编号": "sine_mode"})
    da2 = norm_doc("sine_mode")  # 对读先读（此时还是旧账/空）
    b = solve("sine_mode")
    db = norm_doc("sine_mode")
    st2, asr = asan("sine_mode")
    export("sine_mode")
    expect(da["轮号"] == a["轮号"] and db["轮号"] == b["轮号"], "每条线内求解与对读同轮号")
    expect(st2 == 200 and asr["轮号"] == b["轮号"], "线二净安与求解同轮")
    expect(da["门闩"]["范数两行"]["判定"] == db["门闩"]["范数两行"]["判定"], "两线两行判定一致")
    log("=== 倒转验收次序复核 ===")
    c = solve("sine_mode")
    dc = norm_doc("sine_mode")
    expect(dc["门闩"]["范数两行"]["判定"] == "两行在同一轮里一起是绿的", "倒序后两行仍齐")


def inspections() -> None:
    log("=== 松弛席 / 净安闸 巡检 ===")
    call("/api/round/open", {"编号": "sine_mode"})
    r = solve("sine_mode")
    d = norm_doc("sine_mode")
    expect(d["门闩"]["余量"]["通过"], "松弛席：余量绿")
    expect(d["门闩"]["范数两行"]["同轮合取"], "松弛席：两行绿")
    st, ar = asan("sine_mode")
    d2 = norm_doc("sine_mode")
    expect(d2["门闩"]["内存净安"]["通过"], "净安闸：同轮净安绿")
    expect(d2["整包"], "同轮全绿时整包过")


def drills() -> None:
    log("=== 习阵：对照合取 / 细格对照 / 余量收口 / 净安净跑 ===")
    before = norm_doc("sine_torn")
    before_dump = json.dumps(before["最近求解"], sort_keys=True)
    for did in ["drill_compare", "drill_fine", "drill_residual", "drill_asan_clean"]:
        st, r = call("/api/drill", {"编号": did})
        expect(st == 200 and r.get("习阵通过") is True, f"{did} 通过")
        expect(any(c["项"] == "两行均绿" for c in r["核对"]), f"{did} 核对含两行均绿")
    after = norm_doc("sine_torn")
    expect(json.dumps(after["最近求解"], sort_keys=True) == before_dump, "习阵未冲掉本轮对照结论")


def switch_and_cold() -> None:
    log("=== 切格 / 冷启 红态不消失 ===")
    solve("sine_torn")
    red_a = norm_doc("sine_torn")
    expect(red_a["门闩"]["范数两行"]["判定"] == "两行拧在一起", "先有红态")
    solve("coarse_mesh")
    solve("sine_torn")
    red_b = norm_doc("sine_torn")
    expect(red_b["门闩"]["范数两行"]["判定"] == "两行拧在一起", "切格往返后红态仍在")


def counts() -> None:
    log("=== 计数规则 / 收工 ===")
    c0 = counters()
    before_repeat = (c0["求解次数"], c0["净安次数"], c0["习阵次数"])
    call("/api/status")
    c1 = counters()
    expect((c1["求解次数"], c1["净安次数"], c1["习阵次数"]) == before_repeat, "仅重读网况计数不涨")
    call("/api/round/open", {"编号": "poisson_quad"})
    solve("poisson_quad")
    asan("poisson_quad")
    call("/api/drill", {"编号": "drill_compare"})
    close = post("/api/round/close")
    expect(close["收工"] is True, "开轮后三项计数均涨→跑过")
    expect(all(v > 0 for v in close["增量"].values()), f"增量均正 {close['增量']}")


def main() -> int:
    run_case_group()
    lines_same_round()
    inspections()
    drills()
    switch_and_cold()
    counts()
    if FAILS:
        log(f"回车：{len(FAILS)} 项 Failed")
        return 1
    log("回车：全绿")
    return 0


if __name__ == "__main__":
    sys.exit(main())
