// Roundtrip runner, commands: see tests/e2e/test_roundtrip.py.
using System;
using System.IO;
using System.Text.Json;
using demo.common;
using demo.order;
using demo.status;

string orderFile = Path.Combine(args[1], "order.bin");
string treeFile = Path.Combine(args[1], "tree.bin");
switch (args[0])
{
    case "write":
        File.WriteAllBytes(orderFile, SampleOrder().ToBytes());
        File.WriteAllBytes(treeFile, SampleTree().ToBytes());
        break;
    case "check-order":
        string actual = ToText(Order.FromBytes(File.ReadAllBytes(orderFile)));
        string expected = ToText(SampleOrder());
        Check(actual == expected, $"order differs:\n got {actual}\nwant {expected}");
        break;
    case "check-tree":
        Tree root = Tree.FromBytes(File.ReadAllBytes(treeFile));
        Check(root.Children.Count == 2, "tree: expected 2 children");
        Check(ReferenceEquals(root.Children[0], root.Children[1]), "tree: children are not the same object");
        Check(ReferenceEquals(root.Children[0], root.Named["c"]), "tree: named child is not the same object");
        break;
    default:
        throw new ArgumentException(args[0]);
}

static Order SampleOrder()
{
    // A new object per use: the runtime writes a repeated object as a reference even
    // in fields without `ref`, which Go and Rust cannot read.
    static Order.Line Line() => new()
    {
        Sku = "A-1",
        Price = new Money { Units = 5, Currency = "EUR" },
        KindValue = Order.Line.Kind.Item,
        Quantity = 2,
    };
    return new Order
    {
        Id = "o1",
        Lines = [Line()],
        Totals = new() { ["net"] = new Money { Units = 10, Currency = "EUR" } },
        LinesByPos = new() { [1] = Line() },
        Note = "hi",
        Status = Status.Paid,
        PaymentValue = new Order.Payment.Iban(new Iban { Country = "DE", Number = "123" }),
        CreatedAt = new DateTimeOffset(2026, 11, 24, 12, 0, 0, TimeSpan.Zero),
        Ttl = TimeSpan.FromSeconds(30),
        Sequence = 123456789,
        DefaultKind = Order.Line.Kind.Fee,
        Tags = ["a", "b"],
        Blob = [0, 1],
        Ratio = 0.5,
        Score = 1.5f,
        Urgent = true,
        Delta = -3,
        BigDelta = -4,
        F32 = 5,
        F64 = 6,
        Sf32 = -7,
        Sf64 = -8,
        U64 = 9,
        I32 = 10,
    };
}

static Tree SampleTree()
{
    Tree child = new();
    return new Tree { Children = [child, child], Named = new() { ["c"] = child } };
}

// Generated classes have no Equals. JSON leaves out the value of the oneof, so it is added.
static string ToText(Order order) =>
    JsonSerializer.Serialize(order) + JsonSerializer.Serialize((order.PaymentValue as Order.Payment.Iban)?.Value);

static void Check(bool ok, string message)
{
    if (!ok) throw new InvalidOperationException(message);
}
