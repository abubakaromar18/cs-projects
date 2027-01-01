package main

import (
	"fmt"
	"math"
	"regexp"
	"sort"
	"strconv"
	"strings"
)

// toYAML serialises a value as block-style YAML, matching the layout of
// Helm's toYaml (sigs.k8s.io/yaml): map keys sorted, sequences written at
// the same indentation as their parent key, and no trailing newline.
func toYAML(v interface{}) string {
	var b strings.Builder
	switch t := v.(type) {
	case map[string]interface{}:
		if len(t) == 0 {
			return "{}"
		}
		writeMap(&b, t, 0)
	case []interface{}:
		if len(t) == 0 {
			return "[]"
		}
		writeList(&b, t, 0)
	default:
		b.WriteString(scalar(v))
	}
	return strings.TrimSuffix(b.String(), "\n")
}

func writeMap(b *strings.Builder, m map[string]interface{}, ind int) {
	keys := make([]string, 0, len(m))
	for k := range m {
		keys = append(keys, k)
	}
	sort.Strings(keys)
	pad := strings.Repeat(" ", ind)
	for _, k := range keys {
		b.WriteString(pad + scalar(k) + ":")
		switch t := m[k].(type) {
		case map[string]interface{}:
			if len(t) == 0 {
				b.WriteString(" {}\n")
				continue
			}
			b.WriteString("\n")
			writeMap(b, t, ind+2)
		case []interface{}:
			if len(t) == 0 {
				b.WriteString(" []\n")
				continue
			}
			b.WriteString("\n")
			writeList(b, t, ind) // "key:\n- item", as go-yaml writes it
		default:
			b.WriteString(" " + scalar(t) + "\n")
		}
	}
}

// writeList emits each item as "- " followed by the item. A collection item
// is rendered two columns deeper, then its first line's indentation is
// replaced by the dash: this one trick handles maps in lists and lists in
// lists at any depth.
func writeList(b *strings.Builder, l []interface{}, ind int) {
	pad := strings.Repeat(" ", ind)
	for _, item := range l {
		var inner strings.Builder
		switch t := item.(type) {
		case map[string]interface{}:
			if len(t) == 0 {
				b.WriteString(pad + "- {}\n")
				continue
			}
			writeMap(&inner, t, ind+2)
		case []interface{}:
			if len(t) == 0 {
				b.WriteString(pad + "- []\n")
				continue
			}
			writeList(&inner, t, ind+2)
		default:
			b.WriteString(pad + "- " + scalar(t) + "\n")
			continue
		}
		s := inner.String()
		b.WriteString(pad + "- " + s[ind+2:])
	}
}

var (
	// Plain scalars YAML would read as something other than a string.
	reserved = regexp.MustCompile(`^(?i:true|false|yes|no|on|off|y|n|null|~|\.inf|-\.inf|\.nan)$`)
	numeric  = regexp.MustCompile(`^[-+]?(\.[0-9]+|[0-9][0-9_]*(\.[0-9]*)?)([eE][-+]?[0-9]+)?$|^0[xXoObB][0-9a-fA-F_]+$`)
)

func scalar(v interface{}) string {
	switch t := v.(type) {
	case nil:
		return "null"
	case bool:
		return strconv.FormatBool(t)
	case int:
		return strconv.Itoa(t)
	case int64:
		return strconv.FormatInt(t, 10)
	case float64:
		if t == math.Trunc(t) && math.Abs(t) < 1e15 {
			return strconv.FormatFloat(t, 'f', -1, 64)
		}
		return strconv.FormatFloat(t, 'g', -1, 64)
	case string:
		if needsQuotes(t) {
			return strconv.Quote(t) // a JSON-style string is valid YAML
		}
		return t
	default:
		return strconv.Quote(fmt.Sprint(v))
	}
}

// needsQuotes reports whether s cannot be written as a plain YAML scalar
// without changing its meaning or type.
func needsQuotes(s string) bool {
	if s == "" || reserved.MatchString(s) || numeric.MatchString(s) {
		return true
	}
	if s != strings.TrimSpace(s) || strings.ContainsAny(s, "\n\r\t\"\\") {
		return true
	}
	if strings.ContainsRune("-?:,[]{}#&*!|>'%@`", rune(s[0])) {
		return true
	}
	if strings.Contains(s, ": ") || strings.Contains(s, " #") || strings.HasSuffix(s, ":") {
		return true
	}
	for _, r := range s {
		if r < 0x20 || r == 0x7f {
			return true
		}
	}
	return false
}
