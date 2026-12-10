#include "laplacepad/residual.hpp"
#include <algorithm>
#include <cmath>

namespace laplacepad {

double max_residual(const Grid& g) {
  double m = 0.0;
  const double hx2 = g.hx * g.hx;
  const double hy2 = g.hy * g.hy;
  for (int j = 1; j <= g.ny; ++j) {
    for (int i = 1; i <= g.nx; ++i) {
      const int k = g.idx(i, j);
      const double lap =
          (g.u[g.idx(i - 1, j)] - 2.0 * g.u[k] + g.u[g.idx(i + 1, j)]) / hx2 +
          (g.u[g.idx(i, j - 1)] - 2.0 * g.u[k] + g.u[g.idx(i, j + 1)]) / hy2;
      m = std::max(m, std::abs(lap - g.f[k]));
    }
  }
  return m;
}

}  // namespace laplacepad
