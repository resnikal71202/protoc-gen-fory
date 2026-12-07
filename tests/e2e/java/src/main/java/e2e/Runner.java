package e2e;

import com.example.demo.common.Money;
import com.example.demo.order.Iban;
import com.example.demo.order.Order;
import com.example.demo.order.Tree;
import com.example.demo.status.Status;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Duration;
import java.time.Instant;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/** Roundtrip runner, commands: see tests/e2e/test_roundtrip.py. */
public final class Runner {
    public static void main(String[] args) throws Exception {
        Path order = Path.of(args[1], "order.bin");
        Path tree = Path.of(args[1], "tree.bin");
        if (args[0].equals("write")) {
            Files.write(order, order().toBytes());
            Files.write(tree, tree().toBytes());
            return;
        }
        if (args[0].equals("check-order")) {
            Order actual = Order.fromBytes(Files.readAllBytes(order));
            check(order().equals(actual), "order differs: " + actual);
            return;
        }
        Tree root = Tree.fromBytes(Files.readAllBytes(tree));
        check(root.getChildren().size() == 2, "tree: expected 2 children");
        Tree child = root.getChildren().get(0);
        check(child == root.getChildren().get(1), "tree: children are not the same object");
        check(child == root.getNamed().get("c"), "tree: named child is not the same object");
    }

    private static Order order() {
        Order.Line line = new Order.Line();
        line.setSku("A-1");
        line.setPrice(money(5));
        line.setKind(Order.Line.Kind.ITEM);
        line.setQuantity(2);
        Iban iban = new Iban();
        iban.setCountry("DE");
        iban.setNumber("123");
        Order order = new Order();
        order.setId("o1");
        order.setLines(List.of(line));
        order.setTotals(Map.of("net", money(10)));
        order.setLinesByPos(Map.of(1L, line));
        order.setNote("hi");
        order.setStatus(Status.PAID);
        order.setPayment(Order.Payment.ofIban(iban));
        order.setCreatedAt(Instant.parse("2026-11-24T12:00:00Z"));
        order.setTtl(Duration.ofSeconds(30));
        order.setSequence(123456789);
        order.setDefaultKind(Order.Line.Kind.FEE);
        order.setTags(List.of("a", "b"));
        order.setBlob(new byte[] {0, 1});
        order.setRatio(0.5);
        order.setScore(1.5f);
        order.setUrgent(true);
        order.setDelta(-3);
        order.setBigDelta(-4);
        order.setF32(5);
        order.setF64(6);
        order.setSf32(-7);
        order.setSf64(-8);
        order.setU64(9);
        order.setI32(10);
        return order;
    }

    private static Money money(long units) {
        Money money = new Money();
        money.setUnits(units);
        money.setCurrency("EUR");
        return money;
    }

    private static Tree tree() {
        Tree child = new Tree();
        child.setChildren(List.of());
        child.setNamed(new HashMap<>());
        Tree root = new Tree();
        root.setChildren(List.of(child, child));
        root.setNamed(new HashMap<>(Map.of("c", child)));
        return root;
    }

    private static void check(boolean ok, String message) {
        if (!ok) throw new AssertionError(message);
    }
}
