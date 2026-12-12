#include "laplacepad/runner.hpp"

#include "laplacepad/boundary.hpp"
#include "laplacepad/grid.hpp"
#include "laplacepad/reference.hpp"
#include "laplacepad/relax.hpp"
#include "laplacepad/residual.hpp"

#include <chrono>
#include <sstream>

namespace laplacepad {

static const char* relax_name(RelaxKind k) {
  switch (k) {
    case RelaxKind::Jacobi: return "同拍松";
    case RelaxKind::GaussSeidel: return "扫行松";
    case RelaxKind::Sor: return "加速松";
  }
  return "松弛";
}

RunReport run_case(const CaseSpec& spec, double time_limit_ms, bool asan_build) {
  using clock = std::chrono::steady_clock;
  const auto t0 = clock::now();

  RunReport rep;
  rep.case_id = spec.id;
  rep.asan_build = asan_build;
  rep.relax_zh = relax_name(spec.relax);
  rep.nx = spec.nx;
  rep.ny = spec.ny;

  Grid g;
  g.allocate(spec.nx, spec.ny, spec.x0, spec.x1, spec.y0, spec.y1);
  rep.hx = g.hx;
  rep.hy = g.hy;
  load_field(g, spec.field);

  if (spec.force_oob) {
    rep.oob_triggered = true;
    g.poison_oob_write();
  }

  double res = max_residual(g);
  int it = 0;
  for (; it < spec.max_iters; ++it) {
    sweep(g, spec.relax, spec.omega);
    res = max_residual(g);
    if (res <= spec.residual_limit) break;
  }
  rep.iters = it + (it < spec.max_iters ? 1 : 0);
  if (it >= spec.max_iters) rep.iters = spec.max_iters;
  rep.residual = res;

  rep.gate_residual.actual = res;
  rep.gate_residual.limit = spec.residual_limit;
  if (spec.ignore_residual_gate) {
    rep.gate_residual.ok = true;
    rep.gate_residual.note_zh = "余量门被旁路（坏路径演练）";
  } else if (spec.expect_diverge) {
    rep.gate_residual.ok = false;
    rep.gate_residual.note_zh = "加速因子烫手，预期余量不收";
  } else {
    rep.gate_residual.ok = res <= spec.residual_limit + 1e-15;
    rep.gate_residual.note_zh = rep.gate_residual.ok ? "余量在门内" : "余量超门";
  }

  auto err = error_vs_exact(g, spec.field);
  rep.max_abs_err = err.first;
  rep.l2_err = err.second;
  rep.gate_error.actual = rep.max_abs_err;
  rep.gate_error.limit = spec.err_limit;
  rep.gate_error.ok = rep.max_abs_err <= spec.err_limit + 1e-15;
  rep.gate_error.note_zh = rep.gate_error.ok ? "最大对照在门内" : "最大对照超门";

  rep.gate_l2.actual = rep.l2_err;
  rep.gate_l2.limit = spec.l2_limit;
  rep.gate_l2.ok = rep.l2_err <= spec.l2_limit + 1e-15;
  rep.gate_l2.note_zh = rep.gate_l2.ok ? "二范对照在门内" : "二范对照超门";

  if (spec.field == FieldKind::ZeroInterior && spec.force_oob) {
    rep.gate_error.ok = true;
    rep.gate_l2.ok = true;
  }

  rep.field_flat = g.u;

  const auto t1 = clock::now();
  rep.elapsed_ms = std::chrono::duration<double, std::milli>(t1 - t0).count();
  const double budget = time_limit_ms * spec.time_budget_scale;
  rep.gate_time.actual = rep.elapsed_ms;
  rep.gate_time.limit = budget;
  rep.gate_time.ok = rep.elapsed_ms <= budget;
  rep.gate_time.note_zh = rep.gate_time.ok ? "耗时合规" : "耗时超限";

  rep.overall_ok = rep.gate_residual.ok && rep.gate_error.ok && rep.gate_l2.ok &&
                   rep.gate_time.ok && !spec.force_oob && !spec.expect_diverge;

  // 范数对读：同一轮结论，两行须同时绿。
  const bool max_ok = rep.gate_error.ok;
  const bool l2_ok = rep.gate_l2.ok;
  if (max_ok && l2_ok) {
    rep.pair_note_zh = "两行在同一轮里一起是绿的";
  } else if (max_ok && !l2_ok) {
    rep.pair_note_zh = "两行拧在一起（最大绿·二范红）";
  } else if (!max_ok && l2_ok) {
    rep.pair_note_zh = "两行拧在一起（最大红·二范绿）";
  } else {
    rep.pair_note_zh = "两行俱红";
  }

  std::ostringstream oss;
  if (rep.overall_ok) {
    oss << "工况「" << spec.title_zh << "」整包过（" << rep.relax_zh << "·" << rep.iters << " 轮·两行同绿）";
  } else {
    oss << "工况「" << spec.title_zh << "」未齐";
    if (!rep.gate_residual.ok) oss << "；余量红";
    if (!rep.gate_error.ok) oss << "；最大对照红";
    if (!rep.gate_l2.ok) oss << "；二范对照红";
    if (!rep.gate_time.ok) oss << "；耗时红";
    if (spec.force_oob) oss << "；触发越界写";
    if (spec.expect_diverge) oss << "；加速因子烫手";
    oss << "；" << rep.pair_note_zh;
  }
  rep.summary_zh = oss.str();
  return rep;
}

}  // namespace laplacepad
