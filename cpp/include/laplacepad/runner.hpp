#pragma once
#include "laplacepad/types.hpp"

namespace laplacepad {

RunReport run_case(const CaseSpec& spec, double time_limit_ms, bool asan_build);

}  // namespace laplacepad
