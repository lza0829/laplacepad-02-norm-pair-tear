#pragma once
#include "laplacepad/grid.hpp"
#include "laplacepad/types.hpp"

namespace laplacepad {

// one sweep; returns max |change|
double sweep(Grid& g, RelaxKind kind, double omega);

}  // namespace laplacepad
