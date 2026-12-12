/**
 * 纯函数：由后端「同一轮」载荷得出两行判定与整包。
 * 后端已把同轮合取算好；此处只做展示层的一致性复核，
 * 保证页面读数与接口读数不在一条线上自相矛盾。
 */

export const PAIR_GREEN = "两行在同一轮里一起是绿的";
export const PAIR_TORN = "两行拧在一起";

export function pairVerdict(solve) {
  if (!solve) {
    return { verdict: "未读", sameRound: false, max: null, l2: null };
  }
  const max = !!solve.最大对照通过;
  const l2 = !!solve.二范对照通过;
  let verdict;
  if (max && l2) verdict = PAIR_GREEN;
  else if (max || l2) verdict = PAIR_TORN;
  else verdict = "两行俱红";
  return { verdict, sameRound: max && l2 && !!solve.两行同轮, max, l2 };
}

/** 「同一轮」口径：净安须与求解同轮号，才允许并入整包。 */
export function sameRoundAsan(solve, asan) {
  if (!solve || !asan) return null;
  if (solve.轮号 == null || asan.轮号 == null) return null;
  return solve.轮号 === asan.轮号 ? asan : null;
}

export function packageVerdict(payload) {
  // payload: { 最近求解, 最近净安, 门闩, 整包 }
  const solve = payload?.最近求解;
  const gate = payload?.门闩 || {};
  const pair = pairVerdict(solve);
  const asan = sameRoundAsan(solve, payload?.最近净安);
  const asanGate = gate.内存净安 || {};
  const backendOk = !!payload?.整包;
  const consistent =
    backendOk ===
    (!!solve?.总通过 && pair.sameRound && !!asan && !!asan.安检净 && !!gate?.余量?.通过 && !!gate?.求解耗时?.通过);
  return {
    pair,
    asan: asan || null,
    asanGate,
    asanLabel: asan ? (asan.安检净 ? "净" : "红") : "未跑（非同轮）",
    packageOk: backendOk,
    consistent,
    round: payload?.轮号 ?? solve?.轮号 ?? null,
  };
}
