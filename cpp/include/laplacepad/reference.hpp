#pragma once
#include "laplacepad/grid.hpp"
#include "laplacepad/types.hpp"
#include <utility>

namespace laplacepad {

std::pair<double, double> error_vs_exact(const Grid& g, FieldKind kind);

}  // namespace laplacepad
