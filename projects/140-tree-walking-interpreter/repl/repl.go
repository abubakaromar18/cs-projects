// Package repl implements the read-eval-print loop and a file runner.
package repl

import (
	"bufio"
	"fmt"
	"io"
	"strings"

	"github.com/abubakaromar18/cs-projects/projects/140-tree-walking-interpreter/evaluator"
	"github.com/abubakaromar18/cs-projects/projects/140-tree-walking-interpreter/lexer"
	"github.com/abubakaromar18/cs-projects/projects/140-tree-walking-interpreter/object"
	"github.com/abubakaromar18/cs-projects/projects/140-tree-walking-interpreter/parser"
)

const prompt = ">> "
const continuation = ".. "

// Start runs an interactive session. State persists across lines, and input
// with unbalanced brackets continues onto the next line.
func Start(in io.Reader, out io.Writer) {
	scanner := bufio.NewScanner(in)
	env := object.NewEnvironment()
	interp := evaluator.New(out)
	var buf strings.Builder

	fmt.Fprint(out, prompt)
	for scanner.Scan() {
		buf.WriteString(scanner.Text())
		buf.WriteString("\n")
		if depth(buf.String()) > 0 {
			fmt.Fprint(out, continuation)
			continue
		}
		src := buf.String()
		buf.Reset()

		p := parser.New(lexer.New(src))
		program := p.ParseProgram()
		if errs := p.Errors(); len(errs) > 0 {
			printErrors(out, errs)
		} else if res := interp.Eval(program, env); res != nil && res != evaluator.NULL {
			fmt.Fprintln(out, res.Inspect())
		}
		fmt.Fprint(out, prompt)
	}
	fmt.Fprintln(out)
}

// Run executes a whole program and returns an error for syntax or runtime
// failures.
func Run(src string, out io.Writer) error {
	p := parser.New(lexer.New(src))
	program := p.ParseProgram()
	if errs := p.Errors(); len(errs) > 0 {
		return fmt.Errorf("syntax errors:\n  %s", strings.Join(errs, "\n  "))
	}
	res := evaluator.New(out).Eval(program, object.NewEnvironment())
	if e, ok := res.(*object.Error); ok {
		return fmt.Errorf("runtime error: %s", e.Message)
	}
	return nil
}

func printErrors(out io.Writer, errs []string) {
	fmt.Fprintln(out, "syntax error(s):")
	for _, e := range errs {
		fmt.Fprintln(out, "  "+e)
	}
}

// depth counts unclosed (, [ and { outside string literals.
func depth(src string) int {
	d, inStr, esc := 0, false, false
	for _, r := range src {
		switch {
		case esc:
			esc = false
		case inStr && r == '\\':
			esc = true
		case r == '"':
			inStr = !inStr
		case inStr:
		case r == '(' || r == '[' || r == '{':
			d++
		case r == ')' || r == ']' || r == '}':
			d--
		}
	}
	return d
}
