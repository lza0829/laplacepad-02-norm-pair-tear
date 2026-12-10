#pragma once
#include "laplacepad/types.hpp"
#include <optional>
#include <vector>

namespace laplacepad {

std::vector<CaseSpec> all_cases();
std::optional<CaseSpec> find_case(const std::string& id);

}  // namespace laplacepad
