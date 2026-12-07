//! Roundtrip runner, see tests/e2e/test_roundtrip.py: `write <dir>`, `check-order <dir>` or `check-tree <dir>`.
#![allow(dead_code)] // generated code

#[path = "../../out/rust/demo_common.rs"]
mod demo_common;
#[path = "../../out/rust/demo_order.rs"]
mod demo_order;
#[path = "../../out/rust/demo_status.rs"]
mod demo_status;

use std::{collections::HashMap, env, fs, path::Path, sync::Arc};

use demo_common::Money;
use demo_order::{order, Iban, Order, Tree};
use demo_status::Status;

fn money(units: u64) -> Money {
    Money { units, currency: "EUR".into() }
}

fn sample_order() -> Order {
    let line = order::Line {
        sku: "A-1".into(),
        price: Some(money(5)),
        kind: order::line::Kind::Item,
        quantity: 2,
    };
    Order {
        id: "o1".into(),
        lines: vec![Arc::new(line.clone())],
        totals: HashMap::from([("net".into(), money(10))]),
        lines_by_pos: HashMap::from([(1, line)]),
        note: Some("hi".into()),
        status: Status::Paid,
        payment: Some(order::Payment::Iban(Iban { country: "DE".into(), number: "123".into() })),
        created_at: fory::Timestamp::from_epoch_seconds(1795521600),
        ttl: fory::Duration::new(30, 0).unwrap(),
        sequence: 123456789,
        first_line: None,
        default_kind: order::line::Kind::Fee,
        tags: vec!["a".into(), "b".into()],
        blob: vec![0, 1],
        ratio: 0.5,
        score: 1.5,
        urgent: true,
        delta: -3,
        big_delta: -4,
        f32: 5,
        f64: 6,
        sf32: -7,
        sf64: -8,
        u64: 9,
        i32: 10,
    }
}

fn sample_tree() -> Tree {
    let child = Arc::new(Tree::default());
    Tree {
        parent: None,
        children: vec![child.clone(), child.clone()],
        named: HashMap::from([("c".into(), child)]),
    }
}

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args: Vec<String> = env::args().collect();
    let order_file = Path::new(&args[2]).join("order.bin");
    let tree_file = Path::new(&args[2]).join("tree.bin");
    if args[1] == "write" {
        fs::write(order_file, sample_order().to_bytes()?)?;
        fs::write(tree_file, sample_tree().to_bytes()?)?;
        return Ok(());
    }
    if args[1] == "check-order" {
        assert_eq!(Order::from_bytes(&fs::read(order_file)?)?, sample_order());
        return Ok(());
    }
    let root = Tree::from_bytes(&fs::read(tree_file)?)?;
    assert_eq!(root.children.len(), 2);
    assert!(Arc::ptr_eq(&root.children[0], &root.children[1]), "children are not the same object");
    assert!(Arc::ptr_eq(&root.children[0], &root.named["c"]), "named child is not the same object");
    Ok(())
}
