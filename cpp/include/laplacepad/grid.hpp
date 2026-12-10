#pragma once
#include "laplacepad/types.hpp"
#include <vector>

namespace laplacepad {

struct Grid {
  int nx = 0;  // interior
  int ny = 0;
  double x0 = 0, x1 = 1, y0 = 0, y1 = 1;
  double hx = 0, hy = 0;
  std::vector<double> u;  // size (nx+2)*(ny+2)
  std::vector<double> f;  // same size; source term

  void allocate(int nx_, int ny_, double x0_, double x1_, double y0_, double y1_);
  int idx(int i, int j) const { return j * (nx + 2) + i; }
  void poison_oob_write();
};

}  // namespace laplacepad
