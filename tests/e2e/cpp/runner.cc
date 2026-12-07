// Roundtrip runner, commands: see tests/e2e/test_roundtrip.py.
#include "demo_order.h"

#include <chrono>
#include <fstream>
#include <iostream>
#include <iterator>
#include <stdexcept>

using demo::order::Iban;
using demo::order::Order;
using demo::order::Tree;

void check(bool ok, const std::string &message) {
  if (!ok) {
    throw std::runtime_error(message);
  }
}

template <class T> T unwrap(fory::Result<T, fory::Error> result) {
  check(result.ok(), result.ok() ? "" : result.error().to_string());
  return std::move(result).value();
}

void write(const std::string &path, const std::vector<uint8_t> &data) {
  std::ofstream(path, std::ios::binary)
      .write(reinterpret_cast<const char *>(data.data()), data.size());
}

std::vector<uint8_t> read(const std::string &path) {
  std::ifstream in(path, std::ios::binary);
  check(in.good(), "cannot read " + path);
  return {std::istreambuf_iterator<char>(in), {}};
}

void fill(Order::Line *line) {
  line->set_sku("A-1");
  line->mutable_price()->set_units(5);
  line->mutable_price()->set_currency("EUR");
  line->set_kind(Order::Line::Kind::ITEM);
  line->set_quantity(2);
}

Order sample_order() {
  Order order;
  order.set_id("o1");
  order.mutable_lines()->push_back(std::make_shared<Order::Line>());
  fill(order.mutable_lines()->back().get());
  auto &net = (*order.mutable_totals())["net"];
  net.set_units(10);
  net.set_currency("EUR");
  fill(&(*order.mutable_lines_by_pos())[1]);
  order.set_note("hi");
  order.set_status(demo::status::Status::PAID);
  Iban iban;
  iban.set_country("DE");
  iban.set_number("123");
  *order.mutable_payment() = Order::Payment::iban(iban);
  order.set_created_at(fory::serialization::Timestamp(std::chrono::seconds(1795521600)));
  order.set_ttl(fory::serialization::Duration(std::chrono::seconds(30)));
  order.set_sequence(123456789);
  order.set_default_kind(Order::Line::Kind::FEE);
  *order.mutable_tags() = {"a", "b"};
  *order.mutable_blob() = {0, 1};
  order.set_ratio(0.5);
  order.set_score(1.5f);
  order.set_urgent(true);
  order.set_delta(-3);
  order.set_big_delta(-4);
  order.set_f32(5);
  order.set_f64(6);
  order.set_sf32(-7);
  order.set_sf64(-8);
  order.set_u64(9);
  order.set_i32(10);
  return order;
}

Tree sample_tree() {
  auto child = std::make_shared<Tree>();
  Tree root;
  *root.mutable_children() = {child, child};
  (*root.mutable_named())["c"] = child;
  return root;
}

void run(const std::string &command, const std::string &dir) {
  const std::string order_file = dir + "/order.bin";
  const std::string tree_file = dir + "/tree.bin";
  if (command == "write") {
    write(order_file, unwrap(sample_order().to_bytes()));
    write(tree_file, unwrap(sample_tree().to_bytes()));
  } else if (command == "check-order") {
    Order order = unwrap(Order::from_bytes(read(order_file)));
    const Order expected = sample_order();
    // Generated == compares shared_ptr elements by address.
    check(order.lines().size() == 1 && *order.lines()[0] == *expected.lines()[0], "lines differ");
    *order.mutable_lines() = expected.lines();
    check(order == expected, "order differs");
  } else {
    const Tree root = unwrap(Tree::from_bytes(read(tree_file)));
    check(root.children().size() == 2, "tree: expected 2 children");
    const auto &child = root.children()[0];
    check(child == root.children()[1], "tree: children are not the same object");
    check(child == root.named().at("c"), "tree: named child is not the same object");
  }
}

int main(int, char **argv) {
  try {
    run(argv[1], argv[2]);
  } catch (const std::exception &e) {
    std::cerr << e.what() << std::endl;
    return 1;
  }
}
