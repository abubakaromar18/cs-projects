// Package report renders a list of changes as human-readable text or JSON.
package report

import (
	"encoding/json"
	"fmt"
	"io"
	"math"

	"github.com/abubakaromar18/cs-projects/projects/085-config-diff-tool/internal/diff"
)

// ANSI colours, used only when Text is asked for colour.
const (
	red    = "\x1b[31m"
	green  = "\x1b[32m"
	yellow = "\x1b[33m"
	dim    = "\x1b[2m"
	reset  = "\x1b[0m"
)

// Summary counts changes by kind.
type Summary struct {
	Added   int `json:"added"`
	Removed int `json:"removed"`
	Changed int `json:"changed"`
}

// Total is the number of changes of any kind.
func (s Summary) Total() int { return s.Added + s.Removed + s.Changed }

// Summarize tallies changes.
func Summarize(changes []diff.Change) Summary {
	var s Summary
	for _, c := range changes {
		switch c.Op {
		case diff.Added:
			s.Added++
		case diff.Removed:
			s.Removed++
		case diff.Changed:
			s.Changed++
		}
	}
	return s
}

// Text writes one line per change, in a style borrowed from unified diffs:
//
//   - path: value          (added)
//   - path: value          (removed)
//     ~ path: old -> new     (changed; type changes are annotated)
func Text(w io.Writer, oldName, newName string, changes []diff.Change, color bool) error {
	paint := func(code, s string) string {
		if !color {
			return s
		}
		return code + s + reset
	}
	if len(changes) == 0 {
		_, err := fmt.Fprintf(w, "No semantic differences between %s and %s.\n", oldName, newName)
		return err
	}
	fmt.Fprintf(w, "%s\n%s\n", paint(red, "--- "+oldName), paint(green, "+++ "+newName))
	for _, c := range changes {
		var line string
		switch c.Op {
		case diff.Added:
			line = paint(green, fmt.Sprintf("+ %s: %s", c.Path, diff.Format(c.New)))
		case diff.Removed:
			line = paint(red, fmt.Sprintf("- %s: %s", c.Path, diff.Format(c.Old)))
		case diff.Changed:
			line = paint(yellow, fmt.Sprintf("~ %s: %s -> %s", c.Path, diff.Format(c.Old), diff.Format(c.New)))
			if c.TypeChanged() {
				line += paint(dim, fmt.Sprintf("  (type %s -> %s)", diff.TypeName(c.Old), diff.TypeName(c.New)))
			}
		}
		if _, err := fmt.Fprintln(w, line); err != nil {
			return err
		}
	}
	s := Summarize(changes)
	_, err := fmt.Fprintf(w, "\n%d change(s): %d added, %d removed, %d changed\n",
		s.Total(), s.Added, s.Removed, s.Changed)
	return err
}

// jsonChange is the wire form of a Change. Old/New are omitted when absent
// so that "added" entries don't carry a misleading "old": null.
type jsonChange struct {
	Op          diff.Op `json:"op"`
	Path        string  `json:"path"`
	Old         any     `json:"old,omitempty"`
	New         any     `json:"new,omitempty"`
	TypeChanged bool    `json:"type_changed,omitempty"`
}

type jsonReport struct {
	Old     string       `json:"old"`
	New     string       `json:"new"`
	Equal   bool         `json:"equal"`
	Summary Summary      `json:"summary"`
	Changes []jsonChange `json:"changes"`
}

// JSON writes a machine-readable report, suitable for CI tooling.
func JSON(w io.Writer, oldName, newName string, changes []diff.Change) error {
	r := jsonReport{
		Old: oldName, New: newName,
		Equal:   len(changes) == 0,
		Summary: Summarize(changes),
		Changes: make([]jsonChange, 0, len(changes)),
	}
	for _, c := range changes {
		jc := jsonChange{Op: c.Op, Path: c.Path.String(), TypeChanged: c.TypeChanged()}
		if c.Op != diff.Added {
			jc.Old = jsonSafe(c.Old)
			if c.Old == nil {
				jc.Old = json.RawMessage("null") // keep explicit nulls visible
			}
		}
		if c.Op != diff.Removed {
			jc.New = jsonSafe(c.New)
			if c.New == nil {
				jc.New = json.RawMessage("null")
			}
		}
		r.Changes = append(r.Changes, jc)
	}
	enc := json.NewEncoder(w)
	enc.SetIndent("", "  ")
	return enc.Encode(r)
}

// jsonSafe replaces the YAML-only floats (.inf, .nan) with strings, since
// encoding/json refuses to encode them.
func jsonSafe(v any) any {
	switch t := v.(type) {
	case float64:
		if math.IsInf(t, 0) || math.IsNaN(t) {
			return diff.Format(t)
		}
	case []any:
		out := make([]any, len(t))
		for i, x := range t {
			out[i] = jsonSafe(x)
		}
		return out
	case map[string]any:
		out := make(map[string]any, len(t))
		for k, x := range t {
			out[k] = jsonSafe(x)
		}
		return out
	}
	return v
}
