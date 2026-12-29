package object

// Environment is a lexical scope: a map of bindings plus a link to the
// enclosing scope. Lookups walk outward; this chain is what makes closures
// work.
type Environment struct {
	store map[string]Object
	outer *Environment
}

// NewEnvironment creates a top-level scope.
func NewEnvironment() *Environment {
	return &Environment{store: make(map[string]Object)}
}

// NewEnclosedEnvironment creates a child scope, e.g. for a function call.
func NewEnclosedEnvironment(outer *Environment) *Environment {
	env := NewEnvironment()
	env.outer = outer
	return env
}

// Get resolves name in this scope or any enclosing one.
func (e *Environment) Get(name string) (Object, bool) {
	if obj, ok := e.store[name]; ok {
		return obj, true
	}
	if e.outer != nil {
		return e.outer.Get(name)
	}
	return nil, false
}

// Set defines name in this scope (used by `let` and parameter binding).
func (e *Environment) Set(name string, val Object) Object {
	e.store[name] = val
	return val
}

// Assign updates the nearest existing binding of name. It returns false if
// the name is not defined anywhere.
func (e *Environment) Assign(name string, val Object) bool {
	for env := e; env != nil; env = env.outer {
		if _, ok := env.store[name]; ok {
			env.store[name] = val
			return true
		}
	}
	return false
}
