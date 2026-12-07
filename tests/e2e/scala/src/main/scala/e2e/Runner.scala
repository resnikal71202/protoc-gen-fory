// Roundtrip runner, commands: see tests/e2e/test_roundtrip.py.
package e2e

import demo.common.Money
import demo.order.{Iban, Order, Tree}
import demo.status.Status

import java.nio.file.{Files, Path}
import java.time.{Duration, Instant}

object Runner {
  def main(args: Array[String]): Unit = {
    val orderFile = Path.of(args(1), "order.bin")
    val treeFile = Path.of(args(1), "tree.bin")
    args(0) match {
      case "write" =>
        Files.write(orderFile, sampleOrder.toBytes())
        Files.write(treeFile, sampleTree.toBytes())
      case "check-order" =>
        val expected = sampleOrder
        val actual = Order.fromBytes(Files.readAllBytes(orderFile))
        check(actual.blob.sameElements(expected.blob), "blob differs")
        // Case classes compare arrays by identity.
        check(actual.copy(blob = expected.blob) == expected, s"order differs: $actual")
      case "check-tree" =>
        val root = Tree.fromBytes(Files.readAllBytes(treeFile))
        check(root.children.size == 2, "tree: expected 2 children")
        check(root.children(0) eq root.children(1), "tree: children are not the same object")
        check(root.children(0) eq root.named("c"), "tree: named child is not the same object")
    }
  }

  private def money(units: Long) = Money(units, "EUR")

  private def sampleOrder: Order = {
    // A new object per use: the runtime writes a repeated object as a reference even
    // in fields without `ref`, which Go and Rust cannot read.
    def line = Order.Line(sku = "A-1", price = Some(money(5)), kind = Order.Line.Kind.Item, quantity = 2)
    Order(
      id = "o1",
      lines = List(line),
      totals = Map("net" -> money(10)),
      linesByPos = Map(1L -> line),
      note = Some("hi"),
      status = Status.Paid,
      createdAt = Instant.parse("2026-11-24T12:00:00Z"),
      ttl = Duration.ofSeconds(30),
      sequence = 123456789,
      firstLine = None,
      defaultKind = Order.Line.Kind.Fee,
      tags = List("a", "b"),
      blob = Array[Byte](0, 1),
      ratio = 0.5,
      score = 1.5f,
      urgent = true,
      delta = -3,
      bigDelta = -4,
      f32 = 5,
      f64 = 6,
      sf32 = -7,
      sf64 = -8,
      u64 = 9,
      i32 = 10,
      payment = Some(Order.Payment.Iban(Iban(country = "DE", number = "123")))
    )
  }

  private def sampleTree: Tree = {
    val child = new Tree()
    val root = new Tree()
    root.children = List(child, child)
    root.named = Map("c" -> child)
    root
  }

  private def check(ok: Boolean, message: => String): Unit =
    if (!ok) throw new AssertionError(message)
}
