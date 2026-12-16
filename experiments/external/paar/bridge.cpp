// Format bridge only. EPFL mockturtle v0.3 owns all gate selection.
#include <mockturtle/algorithms/linear_resynthesis.hpp>
#include <sstream>
#include <string>

using Xag = mockturtle::xag_network;

extern "C" const char* convert(unsigned w, unsigned d, unsigned poly,
                               unsigned init, unsigned final_mask) try {
  if ((w != 8 && w != 16) || (d != 8 && d != 16) || !(poly & 1))
    return nullptr;
  Xag input;
  std::vector<Xag::signal> state, data;
  std::vector<std::string> names{"1'b0"};
  for (unsigned i = 0; i < w; ++i) {
    state.push_back(input.create_pi());
    names.push_back("crc_in[" + std::to_string(i) + "]");
  }
  for (unsigned i = 0; i < d; ++i) {
    data.push_back(input.create_pi());
    names.push_back("data_in[" + std::to_string(i) + "]");
  }

  // Paar requires a linear network with no NOTs. Propagate the constant
  // component separately by applying the same recurrence to zero data.
  for (unsigned k = d; k > 0; --k) {
    const auto fb = input.create_xor(state.back(), data[k - 1]);
    init = (init << 1) ^ (((init >> (w - 1)) & 1) ? poly : 0u);
    for (unsigned i = w - 1; i > 0; --i)
      state[i] = (poly >> i) & 1 ? input.create_xor(state[i - 1], fb) : state[i - 1];
    state[0] = fb;
  }
  for (const auto bit : state)
    input.create_po(bit);

  const auto out = mockturtle::linear_resynthesis_paar(input);
  std::ostringstream rtl;
  auto expr = [&](const auto f) {
    return (out.is_complemented(f) ? "~" : "") + names.at(out.node_to_index(out.get_node(f)));
  };
  out.foreach_gate([&](auto n) {
    const auto id = out.node_to_index(n);
    if (id != names.size() || !out.is_xor(n))
      throw std::logic_error("unexpected XAG");
    const auto wire = "p" + std::to_string(id);
    rtl << "wire " << wire << " = ";
    out.foreach_fanin(n, [&](auto f, auto i) { rtl << (i ? " ^ " : "") << expr(f); });
    rtl << ";\n";
    names.push_back(wire);
  });
  out.foreach_po([&](auto f, auto i) {
    rtl << "assign crc_out[" << i << "] = "
        << (((init ^ final_mask) >> i) & 1 ? "~" : "") << expr(f) << ";\n";
  });
  static thread_local std::string body;
  body = rtl.str();
  return body.c_str();
}
catch (...) {
  return nullptr;
}
