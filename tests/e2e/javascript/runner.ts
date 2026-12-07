// Roundtrip runner, see tests/e2e/test_roundtrip.py: `write <dir>`, `check-order <dir>` or `check-tree <dir>`.
import assert from "node:assert/strict";
import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";

import { deserializeOrder, deserializeTree, Order, serializeOrder, serializeTree, Tree } from "./demo/order/order";
import { Status } from "./demo/status/status";

function sampleOrder(): Order {
  // A new object per use: the runtime writes a repeated object as a reference even
  // in fields without `ref`, which Go and Rust cannot read.
  const line = (): Order.Line => ({
    sku: "A-1",
    price: { units: 5n, currency: "EUR" },
    kind: Order.Line.Kind.ITEM,
    quantity: 2,
  });
  return {
    id: "o1",
    lines: [line()],
    totals: new Map([["net", { units: 10n, currency: "EUR" }]]),
    linesByPos: new Map([[1, line()]]),
    note: "hi",
    status: Status.PAID,
    payment: { case: Order.PaymentCase.IBAN, value: { country: "DE", number_: "123" } },
    createdAt: new Date("2026-11-24T12:00:00Z"),
    ttl: 30_000, // milliseconds
    sequence: 123456789n,
    firstLine: null,
    defaultKind: Order.Line.Kind.FEE,
    tags: ["a", "b"],
    blob: new Uint8Array([0, 1]),
    ratio: 0.5,
    score: 1.5,
    urgent: true,
    delta: -3,
    bigDelta: -4n,
    f32: 5,
    f64: 6n,
    sf32: -7,
    sf64: -8n,
    u64: 9n,
    i32: 10,
  };
}

function sampleTree(): Tree {
  const child: Tree = { parent: null, children: [], named: new Map() };
  return { parent: null, children: [child, child], named: new Map([["c", child]]) };
}

const [command, dir] = process.argv.slice(2);
const orderFile = join(dir, "order.bin");
const treeFile = join(dir, "tree.bin");
if (command === "write") {
  writeFileSync(orderFile, serializeOrder(sampleOrder()));
  writeFileSync(treeFile, serializeTree(sampleTree()));
} else if (command === "check-order") {
  const order = deserializeOrder(readFileSync(orderFile));
  // Plain copies: the runtime returns its own classes and a Buffer view.
  assert.deepEqual({ ...order, blob: new Uint8Array(order.blob) }, sampleOrder());
} else {
  const root = deserializeTree(readFileSync(treeFile));
  assert.equal(root.children.length, 2);
  assert.ok(root.children[0] === root.children[1], "children are not the same object");
  assert.ok(root.children[0] === root.named.get("c"), "named child is not the same object");
}
