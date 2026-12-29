package evaluator

import (
	"bytes"
	"strings"
	"testing"

	"github.com/abubakaromar18/cs-projects/projects/140-tree-walking-interpreter/lexer"
	"github.com/abubakaromar18/cs-projects/projects/140-tree-walking-interpreter/object"
	"github.com/abubakaromar18/cs-projects/projects/140-tree-walking-interpreter/parser"
)

// run parses and evaluates src, returning the result and anything `puts` wrote.
func run(t *testing.T, src string) (object.Object, string) {
	t.Helper()
	p := parser.New(lexer.New(src))
	prog := p.ParseProgram()
	if len(p.Errors()) > 0 {
		t.Fatalf("parse %q: %v", src, p.Errors())
	}
	var out bytes.Buffer
	return New(&out).Eval(prog, object.NewEnvironment()), out.String()
}

// check compares the Inspect() of the result, which covers every type.
func check(t *testing.T, tests []struct{ in, want string }) {
	t.Helper()
	for _, tt := range tests {
		got, _ := run(t, tt.in)
		if got.Inspect() != tt.want {
			t.Errorf("%q: got %s, want %s", tt.in, got.Inspect(), tt.want)
		}
	}
}

func TestArithmetic(t *testing.T) {
	check(t, []struct{ in, want string }{
		{"5", "5"},
		{"-10", "-10"},
		{"5 + 5 + 5 + 5 - 10", "10"},
		{"2 * (5 + 10)", "30"},
		{"50 / 2 * 2 + 10", "60"},
		{"-50 + 100 + -50", "0"},
		{"(5 + 10 * 2 + 15 / 3) * 2 + -10", "50"},
		{"17 % 5", "2"},
		{"7 / 2", "3"},
	})
}

func TestBooleansAndLogic(t *testing.T) {
	check(t, []struct{ in, want string }{
		{"1 < 2", "true"},
		{"1 >= 2", "false"},
		{"2 <= 2", "true"},
		{"(1 < 2) == true", "true"},
		{"!true", "false"},
		{"!!5", "true"},
		{"!0", "true"},
		{`!""`, "true"},
		{"!null", "true"},
		{"true && false", "false"},
		{"false || 3", "true"},
		{`"a" == "a"`, "true"},
		{`"a" < "b"`, "true"},
		{"[1, [2]] == [1, [2]]", "true"},
		{"1 == true", "false"},
		{"null == null", "true"},
	})
}

func TestShortCircuit(t *testing.T) {
	// The right side would be a runtime error if it were evaluated.
	check(t, []struct{ in, want string }{
		{"false && undefinedThing", "false"},
		{"true || 1 / 0", "true"},
	})
}

func TestConditionals(t *testing.T) {
	check(t, []struct{ in, want string }{
		{"if (true) { 10 }", "10"},
		{"if (false) { 10 }", "null"},
		{"if (1 > 2) { 10 } else { 20 }", "20"},
		{"let x = 5; if (x < 3) { 1 } else if (x < 6) { 2 } else { 3 }", "2"},
	})
}

func TestReturn(t *testing.T) {
	check(t, []struct{ in, want string }{
		{"return 10; 9;", "10"},
		{"9; return 2 * 5; 9;", "10"},
		{"if (10 > 1) { if (10 > 1) { return 10; } return 1; }", "10"},
		{"let f = fn() { return; 5 }; f()", "null"},
		{"let f = fn(x) { if (x) { return 1; } 2 }; f(true) + f(false)", "3"},
	})
}

func TestLetAssignWhile(t *testing.T) {
	check(t, []struct{ in, want string }{
		{"let a = 5; let b = a * 2; b", "10"},
		{"let a = 1; a = a + 1; a", "2"},
		{"let i = 0; let s = 0; while (i < 5) { s = s + i; i = i + 1; } s", "10"},
		{"let f = fn() { let i = 0; while (true) { if (i == 3) { return i; } i = i + 1; } }; f()", "3"},
	})
}

func TestFunctionsAndClosures(t *testing.T) {
	check(t, []struct{ in, want string }{
		{"let identity = fn(x) { x; }; identity(5);", "5"},
		{"let add = fn(x, y) { x + y }; add(5 + 5, add(5, 5));", "20"},
		{"fn(x) { x * 2 }(4)", "8"},
		{"let adder = fn(x) { fn(y) { x + y } }; let add2 = adder(2); add2(3)", "5"},
		{"let counter = fn() { let n = 0; fn() { n = n + 1; n } }; let c = counter(); c(); c(); c()", "3"},
		{"let fact = fn(n) { if (n <= 1) { 1 } else { n * fact(n - 1) } }; fact(20)", "2432902008176640000"},
		// Parameters shadow outer bindings without modifying them.
		{"let x = 1; let f = fn(x) { x = 100; x }; f(5); x", "1"},
	})
}

func TestStringsArraysHashes(t *testing.T) {
	check(t, []struct{ in, want string }{
		{`"Hello" + " " + "World!"`, "Hello World!"},
		{`"héllo"[1]`, "é"},
		{`"abc"[-1]`, "c"},
		{"[1, 2 * 2, 3 + 3]", "[1, 4, 6]"},
		{"[1, 2, 3][1 + 1]", "3"},
		{"[1, 2, 3][3]", "null"},
		{"[1, 2, 3][-1]", "3"},
		{"[1] + [2, 3]", "[1, 2, 3]"},
		{`["a", 1]`, `["a", 1]`},
		{`let h = {"one": 1, 2: "two", true: 3}; h["one"] + h[true]`, "4"},
		{`{"a": 1}["b"]`, "null"},
		{`{"b": 2, "a": 1}`, `{"a": 1, "b": 2}`},
		{`let k = "x"; {k: 1}["x"]`, "1"},
	})
}

func TestBuiltins(t *testing.T) {
	check(t, []struct{ in, want string }{
		{`len("")`, "0"},
		{`len("héllo")`, "5"},
		{"len([1, 2, 3])", "3"},
		{`len({"a": 1})`, "1"},
		{"first([1, 2, 3])", "1"},
		{"first([])", "null"},
		{"last([1, 2, 3])", "3"},
		{"rest([1, 2, 3])", "[2, 3]"},
		{"rest([])", "null"},
		{"push([1], 2)", "[1, 2]"},
		{"let a = [1]; let b = push(a, 2); a", "[1]"}, // push does not mutate
		{`keys({"b": 1, "a": 2})`, `["a", "b"]`},
		{`type(1) + " " + type("s") + " " + type(fn(){}) + " " + type(len)`, "INTEGER STRING FUNCTION BUILTIN"},
		{`str(42) + "!"`, "42!"},
	})
}

func TestPuts(t *testing.T) {
	res, out := run(t, `puts("a", 1, [2]); puts(true)`)
	if res != NULL {
		t.Errorf("puts should return null, got %s", res.Inspect())
	}
	if out != "a 1 [2]\ntrue\n" {
		t.Errorf("output %q", out)
	}
}

func TestErrors(t *testing.T) {
	tests := []struct{ in, want string }{
		{"5 + true;", "type mismatch: INTEGER + BOOLEAN"},
		{"5 + true; 5;", "type mismatch: INTEGER + BOOLEAN"},
		{"-true", "unknown operator: -BOOLEAN"},
		{"true + false;", "unknown operator: BOOLEAN + BOOLEAN"},
		{`"a" - "b"`, "unknown operator: STRING - STRING"},
		{"if (10 > 1) { if (10 > 1) { return true + false; } return 1; }", "unknown operator: BOOLEAN + BOOLEAN"},
		{"foobar", "identifier not found: foobar"},
		{"x = 1", "cannot assign to undefined variable: x"},
		{"1 / 0", "division by zero"},
		{"5 % 0", "division by zero"},
		{"let f = fn(x) { x }; f()", "wrong number of arguments: want=1, got=0"},
		{"5()", "not a function: INTEGER"},
		{`{fn(x) { x }: 1}`, "unusable as hash key: FUNCTION"},
		{`{"a": 1}[[1]]`, "unusable as hash key: ARRAY"},
		{`[1]["a"]`, "array index must be INTEGER, got STRING"},
		{"1[0]", "index operator not supported: INTEGER"},
		{"len(1)", "len: argument not supported, got INTEGER"},
		{`len("a", "b")`, "len: wrong number of arguments: want=1, got=2"},
		{"push(1, 1)", "push: first argument must be ARRAY, got INTEGER"},
		{"[1, foo, 3]", "identifier not found: foo"},
		{"let f = fn() { f() }; f()", "maximum call depth"},
	}
	for _, tt := range tests {
		got, _ := run(t, tt.in)
		e, ok := got.(*object.Error)
		if !ok {
			t.Errorf("%q: expected error, got %s", tt.in, got.Inspect())
			continue
		}
		if !strings.Contains(e.Message, tt.want) {
			t.Errorf("%q: error %q, want %q", tt.in, e.Message, tt.want)
		}
	}
}

func TestLoopLimit(t *testing.T) {
	old := MaxLoopIterations
	MaxLoopIterations = 100
	defer func() { MaxLoopIterations = old }()
	got, _ := run(t, "while (true) { 1 }")
	if e, ok := got.(*object.Error); !ok || !strings.Contains(e.Message, "exceeded") {
		t.Errorf("expected loop-limit error, got %s", got.Inspect())
	}
}

// TestHigherOrderProgram runs a realistic multi-function program end to end.
func TestHigherOrderProgram(t *testing.T) {
	src := `
let map = fn(arr, f) {
  let iter = fn(arr, acc) {
    if (len(arr) == 0) { acc } else { iter(rest(arr), push(acc, f(first(arr)))) }
  };
  iter(arr, [])
};
let reduce = fn(arr, init, f) {
  if (len(arr) == 0) { init } else { reduce(rest(arr), f(init, first(arr)), f) }
};
let doubled = map([1, 2, 3, 4], fn(x) { x * 2 });
puts(doubled);
reduce(doubled, 0, fn(a, b) { a + b })`
	got, out := run(t, src)
	if got.Inspect() != "20" || out != "[2, 4, 6, 8]\n" {
		t.Errorf("got %s, output %q", got.Inspect(), out)
	}
}
