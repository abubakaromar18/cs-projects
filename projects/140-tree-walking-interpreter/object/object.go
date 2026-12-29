// Package object defines the runtime values of the Monkey interpreter.
package object

import (
	"fmt"
	"hash/fnv"
	"sort"
	"strings"

	"github.com/abubakaromar18/cs-projects/projects/140-tree-walking-interpreter/ast"
)

// Type names a runtime type; it is what the `type` builtin reports.
type Type string

const (
	INTEGER  Type = "INTEGER"
	BOOLEAN  Type = "BOOLEAN"
	STRING   Type = "STRING"
	NULL     Type = "NULL"
	RETURN   Type = "RETURN_VALUE"
	ERROR    Type = "ERROR"
	FUNCTION Type = "FUNCTION"
	BUILTIN  Type = "BUILTIN"
	ARRAY    Type = "ARRAY"
	HASH     Type = "HASH"
)

// Object is every runtime value.
type Object interface {
	Type() Type
	Inspect() string
}

// Hashable values may be used as hash keys.
type Hashable interface {
	HashKey() HashKey
}

// HashKey is a comparable summary of a hashable value.
type HashKey struct {
	Type  Type
	Value uint64
}

type Integer struct{ Value int64 }

func (i *Integer) Type() Type       { return INTEGER }
func (i *Integer) Inspect() string  { return fmt.Sprintf("%d", i.Value) }
func (i *Integer) HashKey() HashKey { return HashKey{INTEGER, uint64(i.Value)} }

type Boolean struct{ Value bool }

func (b *Boolean) Type() Type      { return BOOLEAN }
func (b *Boolean) Inspect() string { return fmt.Sprintf("%t", b.Value) }
func (b *Boolean) HashKey() HashKey {
	if b.Value {
		return HashKey{BOOLEAN, 1}
	}
	return HashKey{BOOLEAN, 0}
}

type String struct{ Value string }

func (s *String) Type() Type      { return STRING }
func (s *String) Inspect() string { return s.Value }
func (s *String) HashKey() HashKey {
	h := fnv.New64a()
	h.Write([]byte(s.Value))
	return HashKey{STRING, h.Sum64()}
}

type Null struct{}

func (n *Null) Type() Type      { return NULL }
func (n *Null) Inspect() string { return "null" }

// ReturnValue wraps a value while it unwinds out of nested blocks.
type ReturnValue struct{ Value Object }

func (r *ReturnValue) Type() Type      { return RETURN }
func (r *ReturnValue) Inspect() string { return r.Value.Inspect() }

// Error is a runtime error; it propagates like a return until the top level.
type Error struct{ Message string }

func (e *Error) Type() Type      { return ERROR }
func (e *Error) Inspect() string { return "ERROR: " + e.Message }

// Function is a closure: parameters, body, and the environment it was
// defined in.
type Function struct {
	Parameters []*ast.Identifier
	Body       *ast.BlockStatement
	Env        *Environment
}

func (f *Function) Type() Type { return FUNCTION }
func (f *Function) Inspect() string {
	params := make([]string, len(f.Parameters))
	for i, p := range f.Parameters {
		params[i] = p.String()
	}
	return "fn(" + strings.Join(params, ", ") + ") " + f.Body.String()
}

// BuiltinFunction is implemented in Go.
type BuiltinFunction func(args ...Object) Object

type Builtin struct {
	Name string
	Fn   BuiltinFunction
}

func (b *Builtin) Type() Type      { return BUILTIN }
func (b *Builtin) Inspect() string { return "builtin " + b.Name }

type Array struct{ Elements []Object }

func (a *Array) Type() Type { return ARRAY }
func (a *Array) Inspect() string {
	parts := make([]string, len(a.Elements))
	for i, e := range a.Elements {
		parts[i] = inspectNested(e)
	}
	return "[" + strings.Join(parts, ", ") + "]"
}

// HashPair keeps the original key so the hash can be printed.
type HashPair struct {
	Key   Object
	Value Object
}

type Hash struct{ Pairs map[HashKey]HashPair }

func (h *Hash) Type() Type { return HASH }

// Inspect sorts entries so output is deterministic (Go maps are not).
func (h *Hash) Inspect() string {
	parts := make([]string, 0, len(h.Pairs))
	for _, p := range h.Pairs {
		parts = append(parts, inspectNested(p.Key)+": "+inspectNested(p.Value))
	}
	sort.Strings(parts)
	return "{" + strings.Join(parts, ", ") + "}"
}

// inspectNested quotes strings inside collections so ["a"] differs from [a].
func inspectNested(o Object) string {
	if s, ok := o.(*String); ok {
		return fmt.Sprintf("%q", s.Value)
	}
	return o.Inspect()
}
