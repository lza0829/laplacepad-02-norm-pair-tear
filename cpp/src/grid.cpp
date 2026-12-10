#include "laplacepad/grid.hpp"
#include <cstddef>

namespace laplacepad {

void Grid::allocate(int nx_, int ny_, double x0_, double x1_, double y0_, double y1_) {
  nx = nx_;
  ny = ny_;
  x0 = x0_;
  x1 = x1_;
  y0 = y0_;
  y1 = y1_;
  hx = (x1 - x0) / (nx + 1);
  hy = (y1 - y0) / (ny + 1);
  const std::size_t n = static_cast<std::size_t>(nx + 2) * static_cast<std::size_t>(ny + 2);
  u.assign(n, 0.0);
  f.assign(n, 0.0);
}

void Grid::poison_oob_write() {
  // deliberate out-of-range write for net-safety drills
  volatile double* p = u.data();
  p[u.size() + 8] = 3.14;
}

}  // namespace laplacepad
