// Roundtrip runner, see tests/e2e/test_roundtrip.py: `write <dir>`, `check-order <dir>` or `check-tree <dir>`.
package main

import (
	"log"
	"os"
	"path/filepath"
	"reflect"
	"time"

	"example.com/demo/common"
	"example.com/demo/order"
	"example.com/demo/status"
	"github.com/apache/fory/go/fory/optional"
)

func sampleOrder() *order.Order {
	line := order.Order_Line{
		Sku:      "A-1",
		Price:    &common.Money{Units: 5, Currency: "EUR"},
		Kind:     order.Order_Line_KindItem,
		Quantity: 2,
	}
	payment := order.IbanOrder_Payment(&order.Iban{Country: "DE", Number: "123"})
	return &order.Order{
		Id:          "o1",
		Lines:       []*order.Order_Line{&line},
		Totals:      map[string]common.Money{"net": {Units: 10, Currency: "EUR"}},
		LinesByPos:  map[uint32]order.Order_Line{1: line},
		Note:        optional.Some("hi"),
		Status:      status.StatusPaid,
		Payment:     &payment,
		CreatedAt:   time.Date(2026, 11, 24, 12, 0, 0, 0, time.UTC),
		Ttl:         30 * time.Second,
		Sequence:    123456789,
		DefaultKind: order.Order_Line_KindFee,
		Tags:        []string{"a", "b"},
		Blob:        []byte{0, 1},
		Ratio:       0.5,
		Score:       1.5,
		Urgent:      true,
		Delta:       -3,
		BigDelta:    -4,
		F32:         5,
		F64:         6,
		Sf32:        -7,
		Sf64:        -8,
		U64:         9,
		I32:         10,
	}
}

func sampleTree() *order.Tree {
	child := &order.Tree{Children: []*order.Tree{}, Named: map[string]*order.Tree{}}
	return &order.Tree{
		Children: []*order.Tree{child, child},
		Named:    map[string]*order.Tree{"c": child},
	}
}

func must[T any](value T, err error) T {
	if err != nil {
		log.Fatal(err)
	}
	return value
}

func main() {
	orderFile := filepath.Join(os.Args[2], "order.bin")
	treeFile := filepath.Join(os.Args[2], "tree.bin")
	if os.Args[1] == "write" {
		must(0, os.WriteFile(orderFile, must(sampleOrder().ToBytes()), 0o644))
		must(0, os.WriteFile(treeFile, must(sampleTree().ToBytes()), 0o644))
		return
	}

	if os.Args[1] == "check-order" {
		var actual order.Order
		must(0, actual.FromBytes(must(os.ReadFile(orderFile))))
		actual.CreatedAt = actual.CreatedAt.UTC() // same instant, comparable location
		if expected := sampleOrder(); !reflect.DeepEqual(&actual, expected) {
			log.Fatalf("order differs:\n got %+v\nwant %+v", actual, *expected)
		}
		return
	}
	var root order.Tree
	must(0, root.FromBytes(must(os.ReadFile(treeFile))))
	if len(root.Children) != 2 || root.Children[0] != root.Children[1] || root.Children[0] != root.Named["c"] {
		log.Fatalf("tree: children are not the same object: %+v", root)
	}
}
