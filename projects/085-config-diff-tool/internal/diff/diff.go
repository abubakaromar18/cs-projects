// Package diff computes a semantic diff between two decoded config trees.
//
// Unlike a line-based diff, it walks both trees in parallel and reports
// changes by *path*: reordering keys, reformatting, or switching between
// JSON and YAML produces no diff at all, while a changed port number is
// reported as exactly one change at server.port.
package diff

import (
	"encoding/json"
	"fmt"
	"math"
	"sort"
	"strconv"
)

// Op is the kind of change at a path.
type Op string

const (
	Added   Op = "added"
	Removed Op = "removed"
	Changed Op = "changed"
)

// Change is a single difference between the old and new trees.
type Change struct {
	Op   Op
	Path Path
	Old  any // nil for Added
	New  any // nil for Removed
}

// TypeChanged reports whether a Changed entry also changed the value's type
// (e.g. the string "8080" became the number 8080), which is often a bug.
func (c Change) TypeChanged() bool {
	return c.Op == Changed && TypeName(c.Old) != TypeName(c.New)
}

// Options tune how lists are compared and which paths are skipped.
type Options struct {
	// ListKey, when set, matches list items that are objects by the value
	// of this field instead of by position. This is how you diff lists such
	// as Kubernetes containers, where order is incidental and "name" is the
	// identity: inserting one item no longer shifts every later index.
	ListKey string
	// IgnoreOrder treats every list as a multiset: [a, b] equals [b, a].
	IgnoreOrder bool
	// Ignore skips matching paths entirely (see Matcher).
	Ignore *Matcher
}

// Compare returns all changes from old to new, sorted by path.
func Compare(old, new any, opts Options) []Change {
	d := &differ{opts: opts}
	d.walk(nil, old, new)
	// Children were emitted in a deterministic order already; a stable sort
	// by rendered path keeps the report easy to scan.
	sort.SliceStable(d.changes, func(i, j int) bool {
		return lessPath(d.changes[i].Path, d.changes[j].Path)
	})
	return d.changes
}

type differ struct {
	opts    Options
	changes []Change
}

func (d *differ) emit(c Change) {
	if !d.opts.Ignore.Ignored(c.Path) {
		d.changes = append(d.changes, c)
	}
}

// walk is the core recursion: same-shaped containers are descended into,
// anything else is compared as a leaf.
func (d *differ) walk(path Path, a, b any) {
	if d.opts.Ignore.Ignored(path) {
		return
	}
	switch av := a.(type) {
	case map[string]any:
		if bv, ok := b.(map[string]any); ok {
			d.walkMap(path, av, bv)
			return
		}
	case []any:
		if bv, ok := b.([]any); ok {
			d.walkList(path, av, bv)
			return
		}
	}
	if !Equal(a, b) {
		d.emit(Change{Op: Changed, Path: path, Old: a, New: b})
	}
}

func (d *differ) walkMap(path Path, a, b map[string]any) {
	for _, k := range unionKeys(a, b) {
		av, inA := a[k]
		bv, inB := b[k]
		p := path.withKey(k)
		switch {
		case inA && !inB:
			d.emit(Change{Op: Removed, Path: p, Old: av})
		case !inA && inB:
			d.emit(Change{Op: Added, Path: p, New: bv})
		default:
			d.walk(p, av, bv)
		}
	}
}

func (d *differ) walkList(path Path, a, b []any) {
	if d.opts.ListKey != "" {
		if ka, okA := keyIndex(a, d.opts.ListKey); okA {
			if kb, okB := keyIndex(b, d.opts.ListKey); okB {
				d.walkKeyedList(path, a, b, ka, kb)
				return
			}
		}
	}
	if d.opts.IgnoreOrder {
		d.walkMultiset(path, a, b)
		return
	}
	// Positional comparison: pairwise, then the tail is added or removed.
	n := min(len(a), len(b))
	for i := 0; i < n; i++ {
		d.walk(path.withIndex(i), a[i], b[i])
	}
	for i := n; i < len(a); i++ {
		d.emit(Change{Op: Removed, Path: path.withIndex(i), Old: a[i]})
	}
	for i := n; i < len(b); i++ {
		d.emit(Change{Op: Added, Path: path.withIndex(i), New: b[i]})
	}
}

// keyIndex maps each item's identity (its ListKey field) to its position.
// It fails if any item isn't an object with a unique scalar key, in which
// case the caller falls back to positional comparison.
func keyIndex(list []any, key string) (map[string]int, bool) {
	idx := make(map[string]int, len(list))
	for i, item := range list {
		m, ok := item.(map[string]any)
		if !ok {
			return nil, false
		}
		v, ok := m[key]
		if !ok {
			return nil, false
		}
		switch v.(type) {
		case map[string]any, []any:
			return nil, false
		}
		id := idOf(v)
		if _, dup := idx[id]; dup {
			return nil, false
		}
		idx[id] = i
	}
	return idx, true
}

func (d *differ) walkKeyedList(path Path, a, b []any, ka, kb map[string]int) {
	sel := func(id string) Path { return path.withSelector(d.opts.ListKey + "=" + id) }
	// Visit in old-list order, then items that only exist in the new list.
	for _, item := range a {
		id := idOf(item.(map[string]any)[d.opts.ListKey])
		if j, ok := kb[id]; ok {
			d.walk(sel(id), item, b[j])
		} else {
			d.emit(Change{Op: Removed, Path: sel(id), Old: item})
		}
	}
	for _, item := range b {
		id := idOf(item.(map[string]any)[d.opts.ListKey])
		if _, ok := ka[id]; !ok {
			d.emit(Change{Op: Added, Path: sel(id), New: item})
		}
	}
}

// walkMultiset compares lists ignoring order. Each item is reduced to a
// canonical JSON string (encoding/json sorts map keys), and the two lists'
// item counts are compared like bags.
func (d *differ) walkMultiset(path Path, a, b []any) {
	remaining := map[string]int{}
	for _, item := range b {
		remaining[canonical(item)]++
	}
	matchedInB := map[string]int{}
	for i, item := range a {
		c := canonical(item)
		if remaining[c] > 0 {
			remaining[c]--
			matchedInB[c]++
		} else {
			d.emit(Change{Op: Removed, Path: path.withIndex(i), Old: item})
		}
	}
	for j, item := range b {
		c := canonical(item)
		if matchedInB[c] > 0 {
			matchedInB[c]--
		} else {
			d.emit(Change{Op: Added, Path: path.withIndex(j), New: item})
		}
	}
}

// idOf renders a list item's identity for use in a [key=id] selector.
// Simple strings stay bare (name=web) so they're easy to type in -ignore.
func idOf(v any) string {
	if s, ok := v.(string); ok && isIdent(s) {
		return s
	}
	return Format(v)
}

func canonical(v any) string {
	if f, ok := v.(float64); ok && (math.IsInf(f, 0) || math.IsNaN(f)) {
		return Format(f) // JSON can't encode these
	}
	b, err := json.Marshal(v)
	if err != nil {
		return fmt.Sprintf("%#v", v)
	}
	return string(b)
}

func unionKeys(a, b map[string]any) []string {
	keys := make([]string, 0, len(a)+len(b))
	for k := range a {
		keys = append(keys, k)
	}
	for k := range b {
		if _, ok := a[k]; !ok {
			keys = append(keys, k)
		}
	}
	sort.Strings(keys)
	return keys
}

// Equal is deep equality over decoded config values. Numbers compare by
// value (so YAML 8080 equals JSON 8080.0), and NaN equals NaN so that an
// unchanged ".nan" is not reported as a difference.
func Equal(a, b any) bool {
	switch av := a.(type) {
	case nil:
		return b == nil
	case bool:
		bv, ok := b.(bool)
		return ok && av == bv
	case string:
		bv, ok := b.(string)
		return ok && av == bv
	case float64:
		bv, ok := b.(float64)
		return ok && (av == bv || math.IsNaN(av) && math.IsNaN(bv))
	case []any:
		bv, ok := b.([]any)
		if !ok || len(av) != len(bv) {
			return false
		}
		for i := range av {
			if !Equal(av[i], bv[i]) {
				return false
			}
		}
		return true
	case map[string]any:
		bv, ok := b.(map[string]any)
		if !ok || len(av) != len(bv) {
			return false
		}
		for k, x := range av {
			y, ok := bv[k]
			if !ok || !Equal(x, y) {
				return false
			}
		}
		return true
	}
	return false
}

// TypeName names a value's type in config terms.
func TypeName(v any) string {
	switch v.(type) {
	case nil:
		return "null"
	case bool:
		return "bool"
	case string:
		return "string"
	case float64:
		return "number"
	case []any:
		return "list"
	case map[string]any:
		return "object"
	}
	return fmt.Sprintf("%T", v)
}

// Format renders a value compactly for reports: strings are quoted, numbers
// drop a trailing ".0", containers are shown as JSON.
func Format(v any) string {
	switch t := v.(type) {
	case nil:
		return "null"
	case string:
		return strconv.Quote(t)
	case float64:
		switch {
		case math.IsInf(t, 1):
			return ".inf"
		case math.IsInf(t, -1):
			return "-.inf"
		case math.IsNaN(t):
			return ".nan"
		}
		return strconv.FormatFloat(t, 'f', -1, 64)
	case bool:
		return strconv.FormatBool(t)
	}
	return canonical(v)
}

// lessPath orders paths segment by segment; list indices sort numerically.
func lessPath(a, b Path) bool {
	for i := 0; i < len(a) && i < len(b); i++ {
		x, y := a[i], b[i]
		if x.Kind == IndexSeg && y.Kind == IndexSeg {
			if x.Index != y.Index {
				return x.Index < y.Index
			}
			continue
		}
		if sx, sy := segText(x), segText(y); sx != sy {
			return sx < sy
		}
	}
	return len(a) < len(b)
}
