#pragma once
#include "laplacepad/grid.hpp"
#include "laplacepad/types.hpp"

namespace laplacepad {

void load_field(Grid& g, FieldKind kind);
double exact_at(FieldKind kind, double x, double y);

}  // namespace laplacepad
