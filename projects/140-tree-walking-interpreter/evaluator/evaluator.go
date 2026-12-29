// Package evaluator walks the AST and computes values directly — a
// tree-walking interpreter.
//
// Control flow (return) and runtime errors are represented as wrapper
// objects that bubble up through evalBlock/evalProgram until handled,
// instead of using Go panics.
package evaluator

import (
	"fmt"

	"github.com/abubakaromar18/cs-projects/projects/140-tree-walking-interpreter/ast"
	"github.com/abubakaromar18/cs-projects/projects/140-tree-walking-interpreter/object"
)

// Singletons: there is only ever one true, false and null.
var (
	NULL  = &object.Null{}
	TRUE  = &object.Boolean{Value: true}
	FALSE = &object.Boolean{Value: false}
)

// MaxCallDepth bounds recursion so runaway programs report an error
// instead of exhausting the Go stack.
const MaxCallDepth = 10000

// MaxLoopIterations guards `while` loops against running forever in the REPL.
var MaxLoopIterations = 10_000_000

// Interpreter carries evaluation state that is not part of the language's
// scopes (call depth, I/O for builtins).
type Interpreter struct {
	depth    int
	builtins map[string]*object.Builtin
}

// Eval evaluates node with a fresh Interpreter writing `puts` output to
// stdout. Use New for control over output.
func Eval(node ast.Node, env *object.Environment) object.Object {
	return New(nil).Eval(node, env)
}

// Eval dispatches on the concrete node type.
func (in *Interpreter) Eval(node ast.Node, env *object.Environment) object.Object {
	switch n := node.(type) {
	case *ast.Program:
		return in.evalProgram(n, env)
	case *ast.BlockStatement:
		return in.evalBlock(n, env)
	case *ast.ExpressionStatement:
		return in.Eval(n.Expression, env)
	case *ast.LetStatement:
		val := in.Eval(n.Value, env)
		if isError(val) {
			return val
		}
		env.Set(n.Name.Value, val)
		return NULL
	case *ast.AssignStatement:
		val := in.Eval(n.Value, env)
		if isError(val) {
			return val
		}
		if !env.Assign(n.Name.Value, val) {
			return newError("cannot assign to undefined variable: %s", n.Name.Value)
		}
		return NULL
	case *ast.ReturnStatement:
		if n.ReturnValue == nil {
			return &object.ReturnValue{Value: NULL}
		}
		val := in.Eval(n.ReturnValue, env)
		if isError(val) {
			return val
		}
		return &object.ReturnValue{Value: val}
	case *ast.WhileStatement:
		return in.evalWhile(n, env)

	case *ast.IntegerLiteral:
		return &object.Integer{Value: n.Value}
	case *ast.StringLiteral:
		return &object.String{Value: n.Value}
	case *ast.Boolean:
		return nativeBool(n.Value)
	case *ast.NullLiteral:
		return NULL
	case *ast.Identifier:
		return in.evalIdentifier(n, env)
	case *ast.PrefixExpression:
		right := in.Eval(n.Right, env)
		if isError(right) {
			return right
		}
		return evalPrefix(n.Operator, right)
	case *ast.InfixExpression:
		return in.evalInfixNode(n, env)
	case *ast.IfExpression:
		return in.evalIf(n, env)
	case *ast.FunctionLiteral:
		return &object.Function{Parameters: n.Parameters, Body: n.Body, Env: env}
	case *ast.CallExpression:
		fn := in.Eval(n.Function, env)
		if isError(fn) {
			return fn
		}
		args := in.evalExpressions(n.Arguments, env)
		if len(args) == 1 && isError(args[0]) {
			return args[0]
		}
		return in.applyFunction(fn, args)
	case *ast.ArrayLiteral:
		elems := in.evalExpressions(n.Elements, env)
		if len(elems) == 1 && isError(elems[0]) {
			return elems[0]
		}
		return &object.Array{Elements: elems}
	case *ast.IndexExpression:
		left := in.Eval(n.Left, env)
		if isError(left) {
			return left
		}
		idx := in.Eval(n.Index, env)
		if isError(idx) {
			return idx
		}
		return evalIndex(left, idx)
	case *ast.HashLiteral:
		return in.evalHashLiteral(n, env)
	}
	return newError("unknown node type %T", node)
}

// evalProgram unwraps a top-level return and stops at the first error.
func (in *Interpreter) evalProgram(p *ast.Program, env *object.Environment) object.Object {
	var result object.Object = NULL
	for _, s := range p.Statements {
		result = in.Eval(s, env)
		switch r := result.(type) {
		case *object.ReturnValue:
			return r.Value
		case *object.Error:
			return r
		}
	}
	return result
}

// evalBlock does NOT unwrap returns, so they keep bubbling to the function.
func (in *Interpreter) evalBlock(b *ast.BlockStatement, env *object.Environment) object.Object {
	var result object.Object = NULL
	for _, s := range b.Statements {
		result = in.Eval(s, env)
		if result != nil {
			if t := result.Type(); t == object.RETURN || t == object.ERROR {
				return result
			}
		}
	}
	return result
}

func (in *Interpreter) evalWhile(w *ast.WhileStatement, env *object.Environment) object.Object {
	for i := 0; ; i++ {
		if i >= MaxLoopIterations {
			return newError("while loop exceeded %d iterations", MaxLoopIterations)
		}
		cond := in.Eval(w.Condition, env)
		if isError(cond) {
			return cond
		}
		if !isTruthy(cond) {
			return NULL
		}
		res := in.evalBlock(w.Body, env)
		if t := res.Type(); t == object.RETURN || t == object.ERROR {
			return res
		}
	}
}

func (in *Interpreter) evalIdentifier(id *ast.Identifier, env *object.Environment) object.Object {
	if val, ok := env.Get(id.Value); ok {
		return val
	}
	if b, ok := in.builtins[id.Value]; ok {
		return b
	}
	return newError("identifier not found: %s", id.Value)
}

func (in *Interpreter) evalIf(ie *ast.IfExpression, env *object.Environment) object.Object {
	cond := in.Eval(ie.Condition, env)
	if isError(cond) {
		return cond
	}
	if isTruthy(cond) {
		return in.Eval(ie.Consequence, env)
	}
	if ie.Alternative != nil {
		return in.Eval(ie.Alternative, env)
	}
	return NULL
}

// evalExpressions evaluates left to right; on error it returns just [err].
func (in *Interpreter) evalExpressions(exps []ast.Expression, env *object.Environment) []object.Object {
	out := make([]object.Object, 0, len(exps))
	for _, e := range exps {
		v := in.Eval(e, env)
		if isError(v) {
			return []object.Object{v}
		}
		out = append(out, v)
	}
	return out
}

func (in *Interpreter) applyFunction(fn object.Object, args []object.Object) object.Object {
	switch f := fn.(type) {
	case *object.Function:
		if len(args) != len(f.Parameters) {
			return newError("wrong number of arguments: want=%d, got=%d", len(f.Parameters), len(args))
		}
		if in.depth >= MaxCallDepth {
			return newError("maximum call depth (%d) exceeded", MaxCallDepth)
		}
		// New scope whose parent is the *defining* environment: lexical scoping.
		callEnv := object.NewEnclosedEnvironment(f.Env)
		for i, p := range f.Parameters {
			callEnv.Set(p.Value, args[i])
		}
		in.depth++
		result := in.Eval(f.Body, callEnv)
		in.depth--
		if rv, ok := result.(*object.ReturnValue); ok {
			return rv.Value
		}
		return result
	case *object.Builtin:
		return f.Fn(args...)
	}
	return newError("not a function: %s", fn.Type())
}

func (in *Interpreter) evalHashLiteral(h *ast.HashLiteral, env *object.Environment) object.Object {
	pairs := make(map[object.HashKey]object.HashPair, len(h.Pairs))
	for _, p := range h.Pairs {
		key := in.Eval(p.Key, env)
		if isError(key) {
			return key
		}
		hk, ok := key.(object.Hashable)
		if !ok {
			return newError("unusable as hash key: %s", key.Type())
		}
		val := in.Eval(p.Value, env)
		if isError(val) {
			return val
		}
		pairs[hk.HashKey()] = object.HashPair{Key: key, Value: val}
	}
	return &object.Hash{Pairs: pairs}
}

// ---- operators ----

func evalPrefix(op string, right object.Object) object.Object {
	switch op {
	case "!":
		return nativeBool(!isTruthy(right))
	case "-":
		i, ok := right.(*object.Integer)
		if !ok {
			return newError("unknown operator: -%s", right.Type())
		}
		return &object.Integer{Value: -i.Value}
	}
	return newError("unknown operator: %s%s", op, right.Type())
}

// evalInfixNode handles short-circuit && and || before evaluating the right side.
func (in *Interpreter) evalInfixNode(n *ast.InfixExpression, env *object.Environment) object.Object {
	left := in.Eval(n.Left, env)
	if isError(left) {
		return left
	}
	switch n.Operator {
	case "&&":
		if !isTruthy(left) {
			return FALSE
		}
		right := in.Eval(n.Right, env)
		if isError(right) {
			return right
		}
		return nativeBool(isTruthy(right))
	case "||":
		if isTruthy(left) {
			return TRUE
		}
		right := in.Eval(n.Right, env)
		if isError(right) {
			return right
		}
		return nativeBool(isTruthy(right))
	}
	right := in.Eval(n.Right, env)
	if isError(right) {
		return right
	}
	return evalInfix(n.Operator, left, right)
}

func evalInfix(op string, left, right object.Object) object.Object {
	switch {
	case left.Type() == object.INTEGER && right.Type() == object.INTEGER:
		return evalIntegerInfix(op, left.(*object.Integer).Value, right.(*object.Integer).Value)
	case left.Type() == object.STRING && right.Type() == object.STRING:
		return evalStringInfix(op, left.(*object.String).Value, right.(*object.String).Value)
	case left.Type() == object.ARRAY && right.Type() == object.ARRAY && op == "+":
		l, r := left.(*object.Array).Elements, right.(*object.Array).Elements
		out := make([]object.Object, 0, len(l)+len(r))
		return &object.Array{Elements: append(append(out, l...), r...)}
	case op == "==":
		return nativeBool(objectsEqual(left, right))
	case op == "!=":
		return nativeBool(!objectsEqual(left, right))
	case left.Type() != right.Type():
		return newError("type mismatch: %s %s %s", left.Type(), op, right.Type())
	}
	return newError("unknown operator: %s %s %s", left.Type(), op, right.Type())
}

func evalIntegerInfix(op string, l, r int64) object.Object {
	switch op {
	case "+":
		return &object.Integer{Value: l + r}
	case "-":
		return &object.Integer{Value: l - r}
	case "*":
		return &object.Integer{Value: l * r}
	case "/":
		if r == 0 {
			return newError("division by zero")
		}
		return &object.Integer{Value: l / r}
	case "%":
		if r == 0 {
			return newError("division by zero")
		}
		return &object.Integer{Value: l % r}
	case "<":
		return nativeBool(l < r)
	case ">":
		return nativeBool(l > r)
	case "<=":
		return nativeBool(l <= r)
	case ">=":
		return nativeBool(l >= r)
	case "==":
		return nativeBool(l == r)
	case "!=":
		return nativeBool(l != r)
	}
	return newError("unknown operator: INTEGER %s INTEGER", op)
}

func evalStringInfix(op string, l, r string) object.Object {
	switch op {
	case "+":
		return &object.String{Value: l + r}
	case "==":
		return nativeBool(l == r)
	case "!=":
		return nativeBool(l != r)
	case "<":
		return nativeBool(l < r)
	case ">":
		return nativeBool(l > r)
	}
	return newError("unknown operator: STRING %s STRING", op)
}

// objectsEqual is structural for scalars and collections, identity otherwise.
func objectsEqual(a, b object.Object) bool {
	if a.Type() != b.Type() {
		return false
	}
	switch av := a.(type) {
	case *object.Integer:
		return av.Value == b.(*object.Integer).Value
	case *object.String:
		return av.Value == b.(*object.String).Value
	case *object.Boolean:
		return av.Value == b.(*object.Boolean).Value
	case *object.Null:
		return true
	case *object.Array:
		bv := b.(*object.Array)
		if len(av.Elements) != len(bv.Elements) {
			return false
		}
		for i := range av.Elements {
			if !objectsEqual(av.Elements[i], bv.Elements[i]) {
				return false
			}
		}
		return true
	}
	return a == b
}

func evalIndex(left, index object.Object) object.Object {
	switch l := left.(type) {
	case *object.Array:
		i, ok := index.(*object.Integer)
		if !ok {
			return newError("array index must be INTEGER, got %s", index.Type())
		}
		idx := i.Value
		if idx < 0 { // negative indices count from the end
			idx += int64(len(l.Elements))
		}
		if idx < 0 || idx >= int64(len(l.Elements)) {
			return NULL
		}
		return l.Elements[idx]
	case *object.String:
		i, ok := index.(*object.Integer)
		if !ok {
			return newError("string index must be INTEGER, got %s", index.Type())
		}
		runes := []rune(l.Value)
		idx := i.Value
		if idx < 0 {
			idx += int64(len(runes))
		}
		if idx < 0 || idx >= int64(len(runes)) {
			return NULL
		}
		return &object.String{Value: string(runes[idx])}
	case *object.Hash:
		hk, ok := index.(object.Hashable)
		if !ok {
			return newError("unusable as hash key: %s", index.Type())
		}
		if pair, ok := l.Pairs[hk.HashKey()]; ok {
			return pair.Value
		}
		return NULL
	}
	return newError("index operator not supported: %s", left.Type())
}

// ---- helpers ----

func nativeBool(b bool) *object.Boolean {
	if b {
		return TRUE
	}
	return FALSE
}

// isTruthy: null, false, 0 and "" are falsy; everything else is truthy.
func isTruthy(o object.Object) bool {
	switch v := o.(type) {
	case *object.Null:
		return false
	case *object.Boolean:
		return v.Value
	case *object.Integer:
		return v.Value != 0
	case *object.String:
		return v.Value != ""
	}
	return true
}

func isError(o object.Object) bool { return o != nil && o.Type() == object.ERROR }

func newError(format string, a ...any) *object.Error {
	return &object.Error{Message: fmt.Sprintf(format, a...)}
}
