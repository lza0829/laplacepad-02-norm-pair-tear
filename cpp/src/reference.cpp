#include "laplacepad/reference.hpp"
#include "laplacepad/boundary.hpp"
#include <cmath>

namespace laplacepad {

std::pair<double, double> error_vs_exact(const Grid& g, FieldKind kind) {
  double maxe = 0.0;
  double sum2 = 0.0;
  int count = 0;
  for (int j = 1; j <= g.ny; ++j) {
    for (int i = 1; i <= g.nx; ++i) {
      const double x = g.x0 + i * g.hx;
      const double y = g.y0 + j * g.hy;
      const double e = std::abs(g.u[g.idx(i, j)] - exact_at(kind, x, y));
      maxe = e > maxe ? e : maxe;
      sum2 += e * e;
      ++count;
    }
  }
  const double l2 = count ? std::sqrt(sum2 / count) : 0.0;
  return {maxe, l2};
}

}  // namespace laplacepad
