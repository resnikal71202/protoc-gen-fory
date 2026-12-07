// Roundtrip runner, commands: see tests/e2e/test_roundtrip.py.
package e2e

import demo.common.Money
import demo.order.Iban
import demo.order.Order
import demo.order.OrderLine
import demo.order.OrderLineKind
import demo.order.OrderPayment
import demo.order.Tree
import demo.status.Status
import java.io.File
import java.time.Instant
import kotlin.time.Duration.Companion.seconds

fun main(args: Array<String>) {
    val (command, dir) = args
    val orderFile = File(dir, "order.bin")
    val treeFile = File(dir, "tree.bin")
    when (command) {
        "write" -> {
            orderFile.writeBytes(sampleOrder().toBytes())
            treeFile.writeBytes(sampleTree().toBytes())
        }
        "check-order" -> {
            val expected = sampleOrder()
            val actual = Order.fromBytes(orderFile.readBytes())
            check(actual.blob.contentEquals(expected.blob)) { "blob differs" }
            // Data classes compare arrays by identity.
            check(actual.copy(blob = expected.blob) == expected) { "order differs: $actual" }
        }
        "check-tree" -> {
            val root = Tree.fromBytes(treeFile.readBytes())
            check(root.children.size == 2) { "tree: expected 2 children" }
            check(root.children[0] === root.children[1]) { "tree: children are not the same object" }
            check(root.children[0] === root.named["c"]) { "tree: named child is not the same object" }
        }
        else -> error(command)
    }
}

private fun money(units: ULong) = Money(units, "EUR")

private fun sampleOrder(): Order {
    // A new object per use: the runtime writes a repeated object as a reference even
    // in fields without `ref`, which Go and Rust cannot read.
    fun line() = OrderLine(sku = "A-1", price = money(5u), kind = OrderLineKind.Item, quantity = 2u)
    return Order(
        id = "o1",
        lines = listOf(line()),
        totals = mapOf("net" to money(10u)),
        linesByPos = mapOf(1u to line()),
        note = "hi",
        status = Status.Paid,
        createdAt = Instant.parse("2026-11-24T12:00:00Z"),
        ttl = 30.seconds,
        sequence = 123456789,
        firstLine = null,
        defaultKind = OrderLineKind.Fee,
        tags = listOf("a", "b"),
        blob = byteArrayOf(0, 1),
        ratio = 0.5,
        score = 1.5f,
        urgent = true,
        delta = -3,
        bigDelta = -4,
        f32 = 5u,
        f64 = 6u,
        sf32 = -7,
        sf64 = -8,
        u64 = 9u,
        i32 = 10u,
        payment = OrderPayment.Iban(Iban(country = "DE", number = "123")),
    )
}

private fun sampleTree(): Tree {
    val child = Tree()
    return Tree().apply {
        children = listOf(child, child)
        named = mapOf("c" to child)
    }
}
