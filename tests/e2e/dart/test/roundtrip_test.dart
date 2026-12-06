// Generated Dart code: compiles with package:fory and survives a roundtrip.
//
// Needs `scripts/ci/compile.sh dart` first (copies tests/e2e/out/dart to lib/).
import 'dart:typed_data';

import 'package:fory/fory.dart';
import 'package:fory_e2e/demo/common/common.dart' as common;
import 'package:fory_e2e/demo/order/order.dart' as order;
import 'package:fory_e2e/demo/status/status.dart' as status;
import 'package:test/test.dart';

order.Order sampleOrder() {
  final line = order.Order_Line()
    ..sku = 'A-1'
    ..price = (common.Money()
      ..units = Uint64(5)
      ..currency = 'EUR')
    ..kind = order.Order_Line_Kind.item
    ..quantity = 2;
  return order.Order()
    ..id = 'o1'
    ..lines = [line]
    ..totals = {
      'net': common.Money()
        ..units = Uint64(10)
        ..currency = 'EUR',
    }
    ..linesByPos = {1: line}
    ..note = 'hi'
    ..status = status.Status.paid
    ..tags = ['a', 'b']
    ..blob = Uint8List.fromList([0, 1])
    ..ratio = 0.5
    ..urgent = true
    ..delta = -3
    ..bigDelta = Int64(-4)
    ..sequence = Int64(123456789);
}

void main() {
  test('order roundtrip', () {
    final original = sampleOrder();
    final back = order.Order.fromBytes(original.toBytes());
    expect(back.id, original.id);
    expect(back.lines.single.sku, 'A-1');
    expect(back.lines.single.price!.units, Uint64(5));
    expect(back.totals['net']!.currency, 'EUR');
    expect(back.linesByPos[1]!.quantity, 2);
    expect(back.note, 'hi');
    expect(back.status, status.Status.paid);
    expect(back.tags, ['a', 'b']);
    expect(back.blob, [0, 1]);
    expect(back.delta, -3);
    expect(back.bigDelta, Int64(-4));
    expect(back.sequence, Int64(123456789));
  });
}
