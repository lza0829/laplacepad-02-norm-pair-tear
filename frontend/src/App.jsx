import React, { useCallback, useEffect, useMemo, useState } from "react";
import { packageVerdict } from "./verdict.js";

/** 底区四页：不用顶栏多签，也不做左轨目录 */
const DETAIL = [
  { id: "边载", title: "边载台" },
  { id: "松弛", title: "松弛席" },
  { id: "习阵", title: "习阵册" },
  { id: "班次", title: "班次栏" },
];

async function api(path, opts) {
  const r = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...opts,
  });
  if (!r.ok) {
    const t = await r.text();
    throw new Error(t || r.statusText);
  }
  return r.json();
}

function Stamp({ ok, children }) {
  const cls = ok == null ? "stamp" : ok ? "stamp ok" : "stamp bad";
  const mark = ok == null ? "未" : ok ? "过" : "红";
  return (
    <span className={cls}>
      <b>{mark}</b>
      {children}
    </span>
  );
}

function HeatField({ samples, w, h, title }) {
  if (!samples?.length || !w || !h) {
    return (
      <div className="field void">
        <p>格场廊空着</p>
        <span>先在上方点一条工况，再按「跑松弛」。</span>
      </div>
    );
  }
  let min = samples[0];
  let max = samples[0];
  for (const v of samples) {
    if (v < min) min = v;
    if (v > max) max = v;
  }
  const span = Math.max(1e-12, max - min);
  const cells = [];
  for (let j = 0; j < h; j++) {
    for (let i = 0; i < w; i++) {
      const v = samples[j * w + i] ?? 0;
      const t = (v - min) / span;
      cells.push(
        <i
          key={`${i}-${j}`}
          style={{
            background: `color-mix(in srgb, #1c1916 ${Math.round(t * 78)}%, #f3ebe1)`,
          }}
          title={Number(v).toFixed(5)}
        />,
      );
    }
  }
  return (
    <div className="field">
      <div className="field-frame" style={{ gridTemplateColumns: `repeat(${w}, 1fr)` }}>
        {cells}
      </div>
      <div className="field-tag">
        <em>格场廊</em>
        <strong>{title}</strong>
        <span>
          {w}×{h} 抽样
        </span>
      </div>
    </div>
  );
}

export default function App() {
  const [detail, setDetail] = useState("边载");
  const [status, setStatus] = useState(null);
  const [catalog, setCatalog] = useState({ 工况: [], 习阵: [] });
  const [caseId, setCaseId] = useState("harmonic_xy");
  const [drillId, setDrillId] = useState("drill_residual");
  const [last, setLast] = useState(null);
  const [gates, setGates] = useState(null);
  const [exportText, setExportText] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [drillResult, setDrillResult] = useState(null);
  const [closeResult, setCloseResult] = useState(null);

  const solve = last?.最近求解;
  const samples = solve?.场抽样 || [];
  const sw = solve?.场抽样宽 || 0;
  const sh = solve?.场抽样高 || 0;

  const currentCase = useMemo(
    () => (catalog.工况 || []).find((c) => c.编号 === caseId),
    [catalog, caseId],
  );

  const refresh = useCallback(async () => {
    setErr("");
    const [st, cat] = await Promise.all([api("/api/status"), api("/api/catalog")]);
    setStatus(st);
    setCatalog(cat);
  }, []);

  // 选中工况即取该工况账目：连同「同一轮」的门闩与摘录一起回来，避免本地拼。
  const loadCase = useCallback(async (cid) => {
    const lt = await api(`/api/last?编号=${encodeURIComponent(cid)}`);
    setLast(lt);
    setGates(lt.门闩);
    setExportText(lt.摘录 || "");
  }, []);

  useEffect(() => {
    refresh().catch((e) => setErr(String(e.message || e)));
  }, [refresh]);

  useEffect(() => {
    loadCase(caseId).catch((e) => setErr(String(e.message || e)));
  }, [caseId, loadCase]);

  const refreshCase = useCallback(async () => {
    await refresh();
    await loadCase(caseId);
  }, [refresh, loadCase, caseId]);

  const runSolve = async () => {
    setBusy(true);
    setErr("");
    try {
      await api("/api/solve", {
        method: "POST",
        body: JSON.stringify({ 编号: caseId }),
      });
      await refreshCase();
    } catch (e) {
      setErr(String(e.message || e));
    } finally {
      setBusy(false);
    }
  };

  const runAsan = async () => {
    setBusy(true);
    setErr("");
    try {
      await api("/api/asan", {
        method: "POST",
        body: JSON.stringify({ 编号: caseId }),
      });
      await refreshCase();
    } catch (e) {
      setErr(String(e.message || e));
    } finally {
      setBusy(false);
    }
  };

  const runDrill = async () => {
    setBusy(true);
    setErr("");
    try {
      const r = await api("/api/drill", {
        method: "POST",
        body: JSON.stringify({ 编号: drillId }),
      });
      setDrillResult(r);
      setDetail("习阵");
      await refreshCase();
    } catch (e) {
      setErr(String(e.message || e));
    } finally {
      setBusy(false);
    }
  };

  const g = gates || {};
  const verdict = packageVerdict(last || {});

  const detailBody = () => {
    if (detail === "边载") {
      return (
        <div className="sheet-grid">
          <div>
            <h4>边载台</h4>
            <p>{currentCase?.说明 || "尚未选定工况。"}</p>
            <ul className="plain">
              <li>边载形态：{currentCase?.边载 || "—"}</li>
              <li>默认松弛：{currentCase?.松弛 || "—"}</li>
              <li>
                最近横×纵：
                {solve ? `${solve.横格} × ${solve.纵格}` : "未装载"}
              </li>
              <li>
                步长：
                {solve
                  ? `${Number(solve.横步).toFixed(5)} / ${Number(solve.纵步).toFixed(5)}`
                  : "—"}
              </li>
            </ul>
          </div>
          <div>
            <h4>余量屏 · 范数对读</h4>
            <ul className="plain">
              <li>
                余量：
                {solve?.余量 != null ? Number(solve.余量).toExponential(3) : "—"}
                （{solve ? (solve.余量通过 ? "门内" : "超门") : "未跑"}）
              </li>
              <li>
                最大对照：
                {solve?.最大对照误差 != null
                  ? Number(solve.最大对照误差).toExponential(3)
                  : "—"}
              </li>
              <li>
                二范对照：
                {solve?.二范对照误差 != null
                  ? Number(solve.二范对照误差).toExponential(3)
                  : "—"}
              </li>
            </ul>
            <p className="hint">余量屏与范数对读合在裁决带上读；此处只补数字。</p>
          </div>
        </div>
      );
    }
    if (detail === "松弛") {
      return (
        <div className="sheet-grid">
          <div>
            <h4>松弛席</h4>
            <ul className="plain">
              <li>方式：{solve?.松弛方式 || currentCase?.松弛 || "—"}</li>
              <li>轮次：{solve?.迭代轮次 ?? "—"}</li>
              <li>总通过：{solve ? (solve.总通过 ? "齐" : "未齐") : "未跑"}</li>
            </ul>
            <p className="hint">{solve?.摘要 || "跑松弛后这里落纪要。"}</p>
          </div>
          <div>
            <h4>净安闸</h4>
            <ul className="plain">
              <li>净安：{verdict.asanLabel}</li>
              <li>
                净安耗时：
                {verdict.asan?.耗时毫秒 != null
                  ? `${Number(verdict.asan.耗时毫秒).toFixed(1)} ms`
                  : "—"}
              </li>
              <li>
                松弛耗时：
                {solve?.耗时毫秒 != null ? `${Number(solve.耗时毫秒).toFixed(1)} ms` : "—"}
              </li>
            </ul>
            <p className="hint">{verdict.asan?.安检说明 || "需在本轮同工况跑净安才计入；非同轮则不计。"}</p>
          </div>
        </div>
      );
    }
    if (detail === "习阵") {
      return (
        <div className="sheet-grid">
          <div>
            <h4>习阵册</h4>
            <div className="inline-row">
              <select value={drillId} onChange={(e) => setDrillId(e.target.value)}>
                {(catalog.习阵 || []).map((d) => (
                  <option key={d.编号} value={d.编号}>
                    {d.标题}
                  </option>
                ))}
              </select>
              <button type="button" className="act" disabled={busy} onClick={runDrill}>
                跑习阵
              </button>
            </div>
            <p className="hint">
              {(catalog.习阵 || []).find((d) => d.编号 === drillId)?.说明 || ""}
            </p>
          </div>
          <div>
            <h4>核对</h4>
            {drillResult ? (
              <>
                <p>
                  「{drillResult.习阵?.标题}」
                  {drillResult.习阵通过 ? "通过" : "未过"}
                </p>
                <ul className="checks">
                  {(drillResult.核对 || []).map((k) => (
                    <li key={k.项} className={k.通过 ? "ok" : "bad"}>
                      {k.项} · {k.通过 ? "过" : "红"}
                    </li>
                  ))}
                </ul>
              </>
            ) : (
              <p className="hint">尚未跑习阵。</p>
            )}
          </div>
        </div>
      );
    }
    return (
      <div className="sheet-grid">
        <div>
          <h4>班次栏</h4>
          <ul className="plain">
            <li>当前轮：{status?.当前轮号 ? `第 ${status.当前轮号} 轮 · ${status.当前轮工况}` : "未开轮"}</li>
            <li>求解 {status?.求解次数 ?? 0}</li>
            <li>净安 {status?.净安次数 ?? 0}</li>
            <li>习阵 {status?.习阵次数 ?? 0}</li>
            <li>普通二进制 {status?.普通二进制就绪 ? "就绪" : "缺"}</li>
            <li>净化二进制 {status?.净化二进制就绪 ? "就绪" : "缺"}</li>
          </ul>
          {closeResult ? (
            <p className={closeResult.收工 ? "hint ok" : "hint"}>
              {closeResult.收工 ? "本轮跑过" : "本轮不算跑过"}：求解 +
              {closeResult.增量?.求解次数 ?? 0} · 净安 +
              {closeResult.增量?.净安次数 ?? 0} · 习阵 +
              {closeResult.增量?.习阵次数 ?? 0}
            </p>
          ) : (
            <p className="hint">开轮后跑松弛、净安、习阵，再点收工对三计数。</p>
          )}
        </div>
        <div>
          <h4>网况摘录</h4>
          <pre>{exportText || "摘要空。写出后显示纯文本行。"}</pre>
        </div>
      </div>
    );
  };

  return (
    <div className="pad">
      <header className="top">
        <div className="name">
          <strong>稳网</strong>
          <span>静网边载 · 邻格松弛 · 余量对照合取 · 不展示原始结构包</span>
        </div>
        <div className="ops">
          <button type="button" className="act solid" disabled={busy} onClick={runSolve}>
            跑松弛
          </button>
          <button type="button" className="act" disabled={busy} onClick={runAsan}>
            跑净安
          </button>
          <button type="button" className="act" disabled={busy} onClick={() => refresh()}>
            重读网况
          </button>
          <button
            type="button"
            className="act"
            disabled={busy}
            onClick={async () => {
              setBusy(true);
              try {
                await api("/api/round/open", {
                  method: "POST",
                  body: JSON.stringify({ 编号: caseId }),
                });
                setCloseResult(null);
                await refreshCase();
              } catch (e) {
                setErr(String(e.message || e));
              } finally {
                setBusy(false);
              }
            }}
          >
            开轮
          </button>
          <button
            type="button"
            className="act"
            disabled={busy}
            onClick={async () => {
              setBusy(true);
              try {
                const r = await api("/api/round/close", {
                  method: "POST",
                  body: JSON.stringify({}),
                });
                setCloseResult(r);
                setDetail("班次");
                await refresh();
              } catch (e) {
                setErr(String(e.message || e));
              } finally {
                setBusy(false);
              }
            }}
          >
            收工
          </button>
          <button
            type="button"
            className="act"
            disabled={busy}
            onClick={async () => {
              const ex = await api(`/api/export?编号=${encodeURIComponent(caseId)}`);
              setExportText(ex.文本 || "");
              setDetail("班次");
            }}
          >
            写出网况摘录
          </button>
        </div>
      </header>

      <section className="runway" aria-label="格场廊工况">
        <div className="runway-label">格场廊</div>
        <div className="chips">
          {(catalog.工况 || []).map((c) => (
            <button
              key={c.编号}
              type="button"
              className={caseId === c.编号 ? "chip on" : "chip"}
              onClick={() => setCaseId(c.编号)}
            >
              <span>{c.标题}</span>
              <small>
                {c.边载} · {c.松弛}
              </small>
            </button>
          ))}
        </div>
      </section>

      {err ? <div className="err">{err}</div> : null}

      <section className="hero">
        <HeatField samples={samples} w={sw} h={sh} title={currentCase?.标题 || "未选"} />
        <aside className="verdict" aria-label="裁决带">
          <div className="v-head">
            裁决
            {verdict.round != null ? <small>第 {verdict.round} 轮</small> : null}
          </div>
          <div className="v-item">
            <span>余量屏</span>
            <Stamp ok={solve ? !!solve.余量通过 : null}>
              {solve?.余量 != null ? Number(solve.余量).toExponential(2) : "—"}
            </Stamp>
          </div>
          <div className="v-item">
            <span>范数对读 · 最大</span>
            <Stamp ok={solve ? !!solve.最大对照通过 : null}>
              {solve?.最大对照误差 != null
                ? Number(solve.最大对照误差).toExponential(2)
                : "—"}
            </Stamp>
          </div>
          <div className="v-item">
            <span>范数对读 · 二范</span>
            <Stamp ok={solve ? !!solve.二范对照通过 : null}>
              {solve?.二范对照误差 != null
                ? Number(solve.二范对照误差).toExponential(2)
                : "—"}
            </Stamp>
          </div>
          <div className="v-item">
            <span>范数两行</span>
            <Stamp ok={solve ? verdict.pair.sameRound : null}>
              {verdict.pair.verdict}
            </Stamp>
          </div>
          <div className="v-item">
            <span>净安闸</span>
            <Stamp ok={verdict.asan ? !!verdict.asan.安检净 : null}>
              {verdict.asanLabel}
            </Stamp>
          </div>
          <div className="v-item">
            <span>耗时</span>
            <Stamp ok={g.求解耗时 ? !!g.求解耗时.通过 : solve ? !!solve.耗时通过 : null}>
              {solve?.耗时毫秒 != null ? `${Number(solve.耗时毫秒).toFixed(0)} ms` : "—"}
            </Stamp>
          </div>
          <div className="v-item">
            <span>整包</span>
            <Stamp ok={last ? !!verdict.packageOk : null}>
              {last ? (verdict.packageOk ? "齐" : "未齐") : "—"}
            </Stamp>
          </div>
          <p className="v-note">{solve?.摘要 || status?.说明 || ""}</p>
        </aside>
      </section>

      <section className="lower">
        <nav className="faces" aria-label="细况">
          {DETAIL.map((d) => (
            <button
              key={d.id}
              type="button"
              className={detail === d.id ? "face on" : "face"}
              onClick={() => setDetail(d.id)}
            >
              {d.title}
            </button>
          ))}
        </nav>
        <div className="sheet">{detailBody()}</div>
      </section>
    </div>
  );
}
