"""Roundtrip runner, commands: see tests/e2e/test_roundtrip.py."""

from __future__ import annotations

import datetime
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "out" / "python"))

from demo_common import Money  # noqa: E402
from demo_order import Iban, Order, Tree  # noqa: E402
from demo_status import Status  # noqa: E402


def sample_order() -> Order:
    line = Order.Line(
        sku="A-1", price=Money(units=5, currency="EUR"), kind=Order.Line.Kind.ITEM, quantity=2
    )
    return Order(
        id="o1",
        lines=[line],
        totals={"net": Money(units=10, currency="EUR")},
        lines_by_pos={1: line},
        note="hi",
        status=Status.PAID,
        payment=Order.Payment.iban(Iban(country="DE", number="123")),
        created_at=datetime.datetime(2026, 11, 24, 12, 0, tzinfo=datetime.timezone.utc),
        ttl=datetime.timedelta(seconds=30),
        sequence=123456789,
        first_line=None,
        default_kind=Order.Line.Kind.FEE,
        tags=["a", "b"],
        blob=b"\x00\x01",
        ratio=0.5,
        score=1.5,
        urgent=True,
        delta=-3,
        big_delta=-4,
        f32=5,
        f64=6,
        sf32=-7,
        sf64=-8,
        u64=9,
        i32=10,
    )


def sample_tree() -> Tree:
    child = Tree(parent=None, children=[], named={})
    return Tree(parent=None, children=[child, child], named={"c": child})


def main(command: str, directory: str) -> None:
    order_file = Path(directory) / "order.bin"
    tree_file = Path(directory) / "tree.bin"
    if command == "write":
        order_file.write_bytes(sample_order().to_bytes())
        tree_file.write_bytes(sample_tree().to_bytes())
        return
    if command == "check-order":
        order = Order.from_bytes(order_file.read_bytes())
        assert order == sample_order(), order
        return
    root = Tree.from_bytes(tree_file.read_bytes())
    assert len(root.children) == 2
    assert root.children[0] is root.children[1], "children are not the same object"
    assert root.children[0] is root.named["c"], "named child is not the same object"


if __name__ == "__main__":
    main(*sys.argv[1:])
