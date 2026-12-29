package parser

import (
	"strings"
	"testing"

	"github.com/abubakaromar18/cs-projects/projects/140-tree-walking-interpreter/ast"
	"github.com/abubakaromar18/cs-projects/projects/140-tree-walking-interpreter/lexer"
)

func parse(t *testing.T, src string) *ast.Program {
	t.Helper()
	p := New(lexer.New(src))
	prog := p.ParseProgram()
	if errs := p.Errors(); len(errs) > 0 {
		t.Fatalf("parse %q: %s", src, strings.Join(errs, "; "))
	}
	return prog
}

func TestLetAndReturn(t *testing.T) {
	prog := parse(t, "let x = 5; let y = x; return x + y; return;")
	if len(prog.Statements) != 4 {
		t.Fatalf("got %d statements", len(prog.Statements))
	}
	let, ok := prog.Statements[0].(*ast.LetStatement)
	if !ok || let.Name.Value != "x" || let.Value.String() != "5" {
		t.Errorf("bad let: %#v", prog.Statements[0])
	}
	if r, ok := prog.Statements[3].(*ast.ReturnStatement); !ok || r.ReturnValue != nil {
		t.Errorf("bare return should have nil value")
	}
}

func TestOperatorPrecedence(t *testing.T) {
	tests := []struct{ in, want string }{
		{"-a * b", "((-a) * b)"},
		{"!-a", "(!(-a))"},
		{"a + b + c", "((a + b) + c)"},
		{"a - b - c", "((a - b) - c)"},
		{"a + b * c + d / e - f", "(((a + (b * c)) + (d / e)) - f)"},
		{"a % b * c", "((a % b) * c)"},
		{"5 > 4 == 3 < 4", "((5 > 4) == (3 < 4))"},
		{"a <= b != c >= d", "((a <= b) != (c >= d))"},
		{"3 + 4 * 5 == 3 * 1 + 4 * 5", "((3 + (4 * 5)) == ((3 * 1) + (4 * 5)))"},
		{"a || b && c", "(a || (b && c))"},
		{"a == b && c != d || e", "(((a == b) && (c != d)) || e)"},
		{"(5 + 5) * 2", "((5 + 5) * 2)"},
		{"-(5 + 5)", "(-(5 + 5))"},
		{"a + add(b * c) + d", "((a + add((b * c))) + d)"},
		{"add(a, b, 1, 2 * 3, add(6, 7 * 8))", "add(a, b, 1, (2 * 3), add(6, (7 * 8)))"},
		{"a * [1, 2, 3, 4][b * c] * d", "((a * ([1, 2, 3, 4][(b * c)])) * d)"},
		{"add(a * b[2], b[1], 2 * [1, 2][1])", "add((a * (b[2])), (b[1]), (2 * ([1, 2][1])))"},
		{"f(x)(y)", "f(x)(y)"},
	}
	for _, tt := range tests {
		if got := parse(t, tt.in).String(); got != tt.want {
			t.Errorf("%q: got %q, want %q", tt.in, got, tt.want)
		}
	}
}

func TestIfElseChain(t *testing.T) {
	got := parse(t, "if (x < y) { x } else if (x > y) { y } else { 0 }").String()
	want := "if (x < y) { x } else { if (x > y) { y } else { 0 } }"
	if got != want {
		t.Errorf("got %q\nwant %q", got, want)
	}
}

func TestFunctionLiteral(t *testing.T) {
	tests := []struct {
		in     string
		params []string
	}{
		{"fn() {};", nil},
		{"fn(x) {};", []string{"x"}},
		{"fn(x, y, z) { x + y };", []string{"x", "y", "z"}},
	}
	for _, tt := range tests {
		prog := parse(t, tt.in)
		fn := prog.Statements[0].(*ast.ExpressionStatement).Expression.(*ast.FunctionLiteral)
		if len(fn.Parameters) != len(tt.params) {
			t.Fatalf("%q: got %d params", tt.in, len(fn.Parameters))
		}
		for i, p := range tt.params {
			if fn.Parameters[i].Value != p {
				t.Errorf("%q: param %d = %s", tt.in, i, fn.Parameters[i].Value)
			}
		}
	}
}

func TestCollections(t *testing.T) {
	tests := []struct{ in, want string }{
		{"[]", "[]"},
		{"[1, 2 * 2, 3 + 3,]", "[1, (2 * 2), (3 + 3)]"},
		{"{}", "{}"},
		{`{"one": 1, "two": 2 * 2, true: fn(x) { x }}`, `{"one": 1, "two": (2 * 2), true: fn(x) { x }}`},
		{`h["a"]`, `(h["a"])`},
	}
	for _, tt := range tests {
		if got := parse(t, tt.in).String(); got != tt.want {
			t.Errorf("%q: got %q, want %q", tt.in, got, tt.want)
		}
	}
}

func TestWhileAndAssign(t *testing.T) {
	got := parse(t, "while (i < 10) { i = i + 1; }").String()
	if want := "while ((i < 10)) { i = (i + 1); }"; got != want {
		t.Errorf("got %q, want %q", got, want)
	}
}

func TestErrors(t *testing.T) {
	tests := []struct{ in, wantSubstr string }{
		{"let = 5;", "expected IDENT"},
		{"let x 5;", "expected ="},
		{"if (x { }", "expected )"},
		{"fn(x, ) {}", "expected IDENT"},
		{"[1, 2", "expected ]"},
		{`{"a" 1}`, "expected :"},
		{"fn() { 1", "expected }"},
		{"+ 1", "unexpected +"},
		{"1 @ 2", "illegal token"},
	}
	for _, tt := range tests {
		p := New(lexer.New(tt.in))
		p.ParseProgram()
		joined := strings.Join(p.Errors(), "; ")
		if !strings.Contains(joined, tt.wantSubstr) {
			t.Errorf("%q: errors %q do not mention %q", tt.in, joined, tt.wantSubstr)
		}
	}
}
