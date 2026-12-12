#include "laplacepad/casebook.hpp"
#include "laplacepad/runner.hpp"

#include <algorithm>
#include <cstdlib>
#include <iostream>
#include <string>

#ifdef LAPLACEPAD_ASAN_BUILD
static constexpr bool kAsanBuild = true;
#else
static constexpr bool kAsanBuild = false;
#endif

static void print_kv(const laplacepad::RunReport& r, const laplacepad::CaseSpec& c) {
  std::cout << "工况编号=" << r.case_id << "\n";
  std::cout << "工况标题=" << c.title_zh << "\n";
  std::cout << "总通过=" << (r.overall_ok ? "是" : "否") << "\n";
  std::cout << "松弛方式=" << r.relax_zh << "\n";
  std::cout << "横格=" << r.nx << "\n";
  std::cout << "纵格=" << r.ny << "\n";
  std::cout << "横步=" << r.hx << "\n";
  std::cout << "纵步=" << r.hy << "\n";
  std::cout << "迭代轮次=" << r.iters << "\n";
  std::cout << "余量=" << r.residual << "\n";
  std::cout << "余量通过=" << (r.gate_residual.ok ? "是" : "否") << "\n";
  std::cout << "最大对照误差=" << r.max_abs_err << "\n";
  std::cout << "最大对照通过=" << (r.gate_error.ok ? "是" : "否") << "\n";
  std::cout << "二范对照误差=" << r.l2_err << "\n";
  std::cout << "二范对照通过=" << (r.gate_l2.ok ? "是" : "否") << "\n";
  std::cout << "两行同轮=" << ((r.gate_error.ok && r.gate_l2.ok) ? "是" : "否") << "\n";
  std::cout << "对读判定=" << r.pair_note_zh << "\n";
  std::cout << "耗时毫秒=" << r.elapsed_ms << "\n";
  std::cout << "耗时通过=" << (r.gate_time.ok ? "是" : "否") << "\n";
  std::cout << "净化编译=" << (r.asan_build ? "是" : "否") << "\n";
  std::cout << "越界写=" << (r.oob_triggered ? "是" : "否") << "\n";
  std::cout << "格点数=" << r.field_flat.size() << "\n";
  std::cout << "摘要=" << r.summary_zh << "\n";
  // downsample field for UI heat map (max ~24x24 samples encoded as row chunks)
  const int nxb = r.nx + 2;
  const int nyb = r.ny + 2;
  const int sx = std::max(1, nxb / 24);
  const int sy = std::max(1, nyb / 24);
  std::cout << "场抽样=";
  bool first = true;
  for (int j = 0; j < nyb; j += sy) {
    for (int i = 0; i < nxb; i += sx) {
      if (!first) std::cout << ",";
      first = false;
      std::cout << r.field_flat[static_cast<size_t>(j * nxb + i)];
    }
  }
  std::cout << "\n";
  std::cout << "场抽样宽=" << ((nxb + sx - 1) / sx) << "\n";
  std::cout << "场抽样高=" << ((nyb + sy - 1) / sy) << "\n";
}

int main(int argc, char** argv) {
  std::string case_id = "harmonic_xy";
  std::string format = "kv";
  double time_limit = 20000.0;
  for (int i = 1; i < argc; ++i) {
    const std::string a = argv[i];
    if (a == "--case" && i + 1 < argc) case_id = argv[++i];
    else if (a == "--format" && i + 1 < argc) format = argv[++i];
    else if (a == "--time-limit-ms" && i + 1 < argc) time_limit = std::atof(argv[++i]);
    else if (a == "--list") {
      for (const auto& c : laplacepad::all_cases()) {
        std::cout << c.id << "\t" << c.title_zh << "\n";
      }
      return 0;
    }
  }

  auto opt = laplacepad::find_case(case_id);
  if (!opt) {
    std::cerr << "未知工况: " << case_id << "\n";
    return 2;
  }
  auto rep = laplacepad::run_case(*opt, time_limit, kAsanBuild);
  if (format == "kv") print_kv(rep, *opt);
  return rep.overall_ok ? 0 : 1;
}
