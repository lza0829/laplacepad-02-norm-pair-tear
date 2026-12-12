#include "laplacepad/casebook.hpp"

namespace laplacepad {

std::vector<CaseSpec> all_cases() {
  std::vector<CaseSpec> v;

  auto add = [&](CaseSpec c) { v.push_back(std::move(c)); };

  add({"harmonic_xy", "交乘静网", 24, 24, 0, 1, 0, 1, FieldKind::HarmonicXY,
       RelaxKind::GaussSeidel, 1.0, 5000, 1e-6, 5e-3, 5e-3, false, false, false, 1.0});

  add({"poisson_quad", "二次源静网", 24, 24, 0, 1, 0, 1, FieldKind::PoissonQuad,
       RelaxKind::GaussSeidel, 1.0, 6000, 1e-5, 8e-3, 8e-3, false, false, false, 1.0});

  add({"sine_mode", "正弦模静网", 28, 28, 0, 1, 0, 1, FieldKind::SineMode,
       RelaxKind::GaussSeidel, 1.0, 8000, 2e-5, 1e-2, 1e-2, false, false, false, 1.0});

  add({"jacobi_safe", "同拍松安全", 20, 20, 0, 1, 0, 1, FieldKind::HarmonicXY,
       RelaxKind::Jacobi, 1.0, 12000, 5e-5, 1e-2, 1e-2, false, false, false, 1.0});

  add({"sor_safe", "加速松安全", 24, 24, 0, 1, 0, 1, FieldKind::HarmonicXY,
       RelaxKind::Sor, 1.6, 3000, 1e-6, 5e-3, 5e-3, false, false, false, 1.0});

  add({"fine_mesh", "细格静网", 40, 40, 0, 1, 0, 1, FieldKind::PoissonQuad,
       RelaxKind::GaussSeidel, 1.0, 20000, 5e-5, 1.5e-2, 1.5e-2, false, false, false, 1.2});

  add({"coarse_mesh", "粗格静网", 12, 12, 0, 1, 0, 1, FieldKind::HarmonicXY,
       RelaxKind::GaussSeidel, 1.0, 2000, 1e-6, 2e-2, 2e-2, false, false, false, 1.0});

  add({"rect_wide", "扁矩静网", 36, 16, 0, 2, 0, 1, FieldKind::HarmonicXY,
       RelaxKind::GaussSeidel, 1.0, 8000, 2e-5, 1e-2, 1e-2, false, false, false, 1.0});

  add({"residual_hot", "余量烫手", 20, 20, 0, 1, 0, 1, FieldKind::SineMode,
       RelaxKind::Jacobi, 1.0, 80, 1e-10, 1e-2, 1e-2, false, false, false, 1.0});

  add({"omega_hot", "加速因子烫", 20, 20, 0, 1, 0, 1, FieldKind::HarmonicXY,
       RelaxKind::Sor, 1.98, 200, 1e-8, 5e-3, 5e-3, false, false, true, 1.0});

  add({"oob_drill", "越界写演练", 16, 16, 0, 1, 0, 1, FieldKind::ZeroInterior,
       RelaxKind::GaussSeidel, 1.0, 10, 1e-3, 1.0, 1.0, true, true, false, 1.0});

  add({"bypass_residual", "余量旁路演练", 16, 16, 0, 1, 0, 1, FieldKind::SineMode,
       RelaxKind::Jacobi, 1.0, 30, 1e-12, 1e-2, 1e-2, false, true, false, 1.0});

  add({"sine_torn", "正弦拧花", 12, 12, 0, 1, 0, 1, FieldKind::SineMode,
       RelaxKind::GaussSeidel, 1.0, 400, 1.7e-3, 7e-3, 1.5e-3, false, false, false, 1.0});

  add({"quad_torn", "二次拧花", 12, 12, 0, 1, 0, 1, FieldKind::PoissonQuad,
       RelaxKind::GaussSeidel, 1.0, 400, 3.5e-3, 1e-4, 2e-4, false, false, false, 1.0});

  return v;
}

std::optional<CaseSpec> find_case(const std::string& id) {
  for (const auto& c : all_cases()) {
    if (c.id == id) return c;
  }
  return std::nullopt;
}

}  // namespace laplacepad
