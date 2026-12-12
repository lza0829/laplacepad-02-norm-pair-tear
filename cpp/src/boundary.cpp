#include "laplacepad/boundary.hpp"
#include <cmath>

namespace laplacepad {

double exact_at(FieldKind kind, double x, double y) {
  switch (kind) {
    case FieldKind::HarmonicXY:
      return x * y;
    case FieldKind::PoissonQuad:
      return x * x + y * y;
    case FieldKind::SineMode:
      return std::sin(3.141592653589793 * x) * std::sin(3.141592653589793 * y);
    case FieldKind::ZeroInterior:
      return 0.0;
  }
  return 0.0;
}

static double source_at(FieldKind kind, double x, double y) {
  switch (kind) {
    case FieldKind::HarmonicXY:
      return 0.0;
    case FieldKind::PoissonQuad:
      return 4.0;
    case FieldKind::SineMode: {
      const double pi = 3.141592653589793;
      // u = sin(pi x) sin(pi y)  =>  Δu = -2 pi^2 sin(pi x) sin(pi y)
      return -2.0 * pi * pi * std::sin(pi * x) * std::sin(pi * y);
    }
    case FieldKind::ZeroInterior:
      return 0.0;
  }
  return 0.0;
}

void load_field(Grid& g, FieldKind kind) {
  for (int j = 0; j <= g.ny + 1; ++j) {
    for (int i = 0; i <= g.nx + 1; ++i) {
      const double x = g.x0 + i * g.hx;
      const double y = g.y0 + j * g.hy;
      const int k = g.idx(i, j);
      g.f[k] = source_at(kind, x, y);
      const bool border = (i == 0 || j == 0 || i == g.nx + 1 || j == g.ny + 1);
      if (border) {
        g.u[k] = exact_at(kind, x, y);
      } else {
        g.u[k] = 0.0;  // cold start interior
      }
    }
  }
}

}  // namespace laplacepad
