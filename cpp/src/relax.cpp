#include "laplacepad/relax.hpp"
#include <algorithm>
#include <cmath>

namespace laplacepad {

static double update_point(Grid& g, int i, int j, double omega, bool sor_blend) {
  const int k = g.idx(i, j);
  const double hx2 = g.hx * g.hx;
  const double hy2 = g.hy * g.hy;
  const double denom = 2.0 * (hx2 + hy2);
  const double rhs = g.f[k];
  const double neigh =
      hy2 * (g.u[g.idx(i - 1, j)] + g.u[g.idx(i + 1, j)]) +
      hx2 * (g.u[g.idx(i, j - 1)] + g.u[g.idx(i, j + 1)]);
  const double unew = (neigh - hx2 * hy2 * rhs) / denom;
  const double old = g.u[k];
  const double v = sor_blend ? (old + omega * (unew - old)) : unew;
  g.u[k] = v;
  return std::abs(v - old);
}

double sweep(Grid& g, RelaxKind kind, double omega) {
  double maxchg = 0.0;
  if (kind == RelaxKind::Jacobi) {
    std::vector<double> next = g.u;
    const double hx2 = g.hx * g.hx;
    const double hy2 = g.hy * g.hy;
    const double denom = 2.0 * (hx2 + hy2);
    for (int j = 1; j <= g.ny; ++j) {
      for (int i = 1; i <= g.nx; ++i) {
        const int k = g.idx(i, j);
        const double neigh =
            hy2 * (g.u[g.idx(i - 1, j)] + g.u[g.idx(i + 1, j)]) +
            hx2 * (g.u[g.idx(i, j - 1)] + g.u[g.idx(i, j + 1)]);
        const double unew = (neigh - hx2 * hy2 * g.f[k]) / denom;
        maxchg = std::max(maxchg, std::abs(unew - g.u[k]));
        next[k] = unew;
      }
    }
    g.u.swap(next);
    return maxchg;
  }

  const bool sor = (kind == RelaxKind::Sor);
  const double w = sor ? omega : 1.0;
  for (int j = 1; j <= g.ny; ++j) {
    for (int i = 1; i <= g.nx; ++i) {
      maxchg = std::max(maxchg, update_point(g, i, j, w, sor));
    }
  }
  return maxchg;
}

}  // namespace laplacepad
