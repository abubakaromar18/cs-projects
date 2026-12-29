package evaluator

import (
	"fmt"
	"io"
	"os"
	"sort"
	"strings"

	"github.com/abubakaromar18/cs-projects/projects/140-tree-walking-interpreter/object"
)

// New creates an Interpreter whose `puts` builtin writes to out
// (stdout if out is nil).
func New(out io.Writer) *Interpreter {
	if out == nil {
		out = os.Stdout
	}
	in := &Interpreter{}
	in.builtins = map[string]*object.Builtin{
		"len":   {Name: "len", Fn: builtinLen},
		"first": {Name: "first", Fn: builtinFirst},
		"last":  {Name: "last", Fn: builtinLast},
		"rest":  {Name: "rest", Fn: builtinRest},
		"push":  {Name: "push", Fn: builtinPush},
		"keys":  {Name: "keys", Fn: builtinKeys},
		"type":  {Name: "type", Fn: builtinType},
		"str":   {Name: "str", Fn: builtinStr},
		"puts": {Name: "puts", Fn: func(args ...object.Object) object.Object {
			parts := make([]string, len(args))
			for i, a := range args {
				parts[i] = a.Inspect()
			}
			fmt.Fprintln(out, strings.Join(parts, " "))
			return NULL
		}},
	}
	return in
}

func arity(name string, want int, args []object.Object) *object.Error {
	if len(args) != want {
		return newError("%s: wrong number of arguments: want=%d, got=%d", name, want, len(args))
	}
	return nil
}

func builtinLen(args ...object.Object) object.Object {
	if err := arity("len", 1, args); err != nil {
		return err
	}
	switch a := args[0].(type) {
	case *object.String:
		return &object.Integer{Value: int64(len([]rune(a.Value)))}
	case *object.Array:
		return &object.Integer{Value: int64(len(a.Elements))}
	case *object.Hash:
		return &object.Integer{Value: int64(len(a.Pairs))}
	}
	return newError("len: argument not supported, got %s", args[0].Type())
}

func arrayArg(name string, args []object.Object) (*object.Array, *object.Error) {
	if err := arity(name, 1, args); err != nil {
		return nil, err
	}
	arr, ok := args[0].(*object.Array)
	if !ok {
		return nil, newError("%s: argument must be ARRAY, got %s", name, args[0].Type())
	}
	return arr, nil
}

func builtinFirst(args ...object.Object) object.Object {
	arr, err := arrayArg("first", args)
	if err != nil {
		return err
	}
	if len(arr.Elements) == 0 {
		return NULL
	}
	return arr.Elements[0]
}

func builtinLast(args ...object.Object) object.Object {
	arr, err := arrayArg("last", args)
	if err != nil {
		return err
	}
	if len(arr.Elements) == 0 {
		return NULL
	}
	return arr.Elements[len(arr.Elements)-1]
}

// builtinRest returns a new array without the first element (arrays are
// treated as immutable values).
func builtinRest(args ...object.Object) object.Object {
	arr, err := arrayArg("rest", args)
	if err != nil {
		return err
	}
	if len(arr.Elements) == 0 {
		return NULL
	}
	out := make([]object.Object, len(arr.Elements)-1)
	copy(out, arr.Elements[1:])
	return &object.Array{Elements: out}
}

// builtinPush returns a new array with the value appended.
func builtinPush(args ...object.Object) object.Object {
	if err := arity("push", 2, args); err != nil {
		return err
	}
	arr, ok := args[0].(*object.Array)
	if !ok {
		return newError("push: first argument must be ARRAY, got %s", args[0].Type())
	}
	out := make([]object.Object, len(arr.Elements), len(arr.Elements)+1)
	copy(out, arr.Elements)
	return &object.Array{Elements: append(out, args[1])}
}

// builtinKeys returns a hash's keys in a stable (sorted by display) order.
func builtinKeys(args ...object.Object) object.Object {
	if err := arity("keys", 1, args); err != nil {
		return err
	}
	h, ok := args[0].(*object.Hash)
	if !ok {
		return newError("keys: argument must be HASH, got %s", args[0].Type())
	}
	keys := make([]object.Object, 0, len(h.Pairs))
	for _, p := range h.Pairs {
		keys = append(keys, p.Key)
	}
	sort.Slice(keys, func(i, j int) bool {
		if keys[i].Type() != keys[j].Type() {
			return keys[i].Type() < keys[j].Type()
		}
		return keys[i].Inspect() < keys[j].Inspect()
	})
	return &object.Array{Elements: keys}
}

func builtinType(args ...object.Object) object.Object {
	if err := arity("type", 1, args); err != nil {
		return err
	}
	return &object.String{Value: string(args[0].Type())}
}

func builtinStr(args ...object.Object) object.Object {
	if err := arity("str", 1, args); err != nil {
		return err
	}
	return &object.String{Value: args[0].Inspect()}
}
