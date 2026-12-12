#pragma once
#include <cstddef>
#include <string>
#include <vector>

namespace laplacepad {

enum class RelaxKind : int { Jacobi = 0, GaussSeidel = 1, Sor = 2 };
enum class FieldKind : int {
  HarmonicXY = 0,
  PoissonQuad = 1,
  SineMode = 2,
  ZeroInterior = 3
};

struct CaseSpec {
  std::string id;
  std::string title_zh;
  int nx = 32;          // interior points in x
  int ny = 32;
  double x0 = 0.0, x1 = 1.0, y0 = 0.0, y1 = 1.0;
  FieldKind field = FieldKind::HarmonicXY;
  RelaxKind relax = RelaxKind::GaussSeidel;
  double omega = 1.0;   // SOR factor
  int max_iters = 4000;
  double residual_limit = 1e-6;
  double err_limit = 5e-3;
  double l2_limit = 5e-3;
  bool force_oob = false;
  bool ignore_residual_gate = false;
  bool expect_diverge = false;
  double time_budget_scale = 1.0;
};

struct GateResult {
  bool ok = false;
  double actual = 0.0;
  double limit = 0.0;
  std::string note_zh;
};

struct RunReport {
  std::string case_id;
  bool overall_ok = false;
  double hx = 0.0, hy = 0.0;
  int iters = 0;
  double residual = 0.0;
  double max_abs_err = 0.0;
  double l2_err = 0.0;
  double elapsed_ms = 0.0;
  bool asan_build = false;
  bool oob_triggered = false;
  int nx = 0, ny = 0;
  std::vector<double> field_flat; // (nx+2)*(ny+2) row-major including boundaries
  GateResult gate_residual;
  GateResult gate_error;
  GateResult gate_l2;
  GateResult gate_time;
  std::string summary_zh;
  std::string pair_note_zh;  // 两行判定
  std::string relax_zh;
};

}  // namespace laplacepad
