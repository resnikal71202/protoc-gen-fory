// Roundtrip runner, see tests/e2e/test_roundtrip.py: `write <dir>`, `check-order <dir>` or `check-tree <dir>`.
import 'dart:io';
import 'dart:typed_data';

import 'package:fory/fory.dart';
import 'package:fory_e2e/demo/common/common.dart';
import 'package:fory_e2e/demo/order/order.dart';
import 'package:fory_e2e/demo/status/status.dart';

Money money(int units) =>
    Money()
      ..units = Uint64(units)
      ..currency = 'EUR';

Order sampleOrder() {
  final line =
      Order_Line()
        ..sku = 'A-1'
        ..price = money(5)
        ..kind = Order_Line_Kind.item
        ..quantity = 2;
  return Order()
    ..id = 'o1'
    ..lines = [line]
    ..totals = {'net': money(10)}
    ..linesByPos = {1: line}
    ..note = 'hi'
    ..status = Status.paid
    ..payment = Order_Payment.iban(
      Iban()
        ..country = 'DE'
        ..number = '123',
    )
    ..createdAt = Timestamp(Int64(1795521600), 0)
    ..ttl = const Duration(seconds: 30)
    ..sequence = Int64(123456789)
    ..defaultKind = Order_Line_Kind.fee
    ..tags = ['a', 'b']
    ..blob = Uint8List.fromList([0, 1])
    ..ratio = 0.5
    ..score = Float32(1.5)
    ..urgent = true
    ..delta = -3
    ..bigDelta = Int64(-4)
    ..f32 = 5
    ..f64 = Uint64(6)
    ..sf32 = -7
    ..sf64 = Int64(-8)
    ..u64 = Uint64(9)
    ..i32 = 10;
}

Tree sampleTree() {
  final child = Tree();
  return Tree()
    ..children = [child, child]
    ..named = {'c': child};
}

/// Generated `==` compares lists and maps by identity, so compare element by element.
List<Object?> flatten(Order o) => [
  o.id,
  o.lines.length,
  ...o.lines,
  for (final e in o.totals.entries) ...[e.key, e.value],
  for (final e in o.linesByPos.entries) ...[e.key, e.value],
  o.note,
  o.status,
  o.payment,
  o.createdAt,
  o.ttl,
  o.sequence,
  o.firstLine,
  o.defaultKind,
  o.tags.length,
  ...o.tags,
  o.blob.length,
  ...o.blob,
  o.ratio,
  o.score,
  o.urgent,
  o.delta,
  o.bigDelta,
  o.f32,
  o.f64,
  o.sf32,
  o.sf64,
  o.u64,
  o.i32,
];

void check(bool ok, String message) {
  if (!ok) throw StateError(message);
}

void main(List<String> args) {
  final orderFile = File('${args[1]}/order.bin');
  final treeFile = File('${args[1]}/tree.bin');
  if (args[0] == 'write') {
    // Not toBytes(): it does not track references, which Java cannot read.
    final fory = OrderForyModule.getFory();
    orderFile.writeAsBytesSync(fory.serialize(sampleOrder(), trackRef: true));
    treeFile.writeAsBytesSync(fory.serialize(sampleTree(), trackRef: true));
    return;
  }
  if (args[0] == 'check-order') {
    final actual = flatten(Order.fromBytes(orderFile.readAsBytesSync()));
    final expected = flatten(sampleOrder());
    check(actual.length == expected.length, 'order differs: $actual');
    for (var i = 0; i < expected.length; i++) {
      check(
        actual[i] == expected[i],
        'order differs: ${actual[i]}, expected ${expected[i]}',
      );
    }
    return;
  }
  final root = Tree.fromBytes(treeFile.readAsBytesSync());
  check(root.children.length == 2, 'tree: expected 2 children');
  final child = root.children[0];
  check(
    identical(child, root.children[1]),
    'tree: children are not the same object',
  );
  check(
    identical(child, root.named['c']),
    'tree: named child is not the same object',
  );
}
