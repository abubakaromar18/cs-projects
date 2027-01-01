package main

import (
	"bytes"
	"crypto/sha256"
	"encoding/base64"
	"encoding/hex"
	"errors"
	"fmt"
	"reflect"
	"strconv"
	"strings"
	"text/template"
)

// funcMap returns the Helm/Sprig functions the chart uses. Argument order
// follows Sprig, where the piped value is always the LAST argument:
// `.x | trunc 63` calls trunc(63, .x).
func funcMap(root *template.Template) template.FuncMap {
	return template.FuncMap{
		// --- Helm-specific ---
		"include": func(name string, data interface{}) (string, error) {
			var buf bytes.Buffer
			if err := root.ExecuteTemplate(&buf, name, data); err != nil {
				return "", err
			}
			return buf.String(), nil
		},
		"tpl": func(text string, data interface{}) (string, error) {
			// Render a string as a template, with access to the chart's
			// named templates (Helm clones the set for the same reason).
			t, err := root.Clone()
			if err != nil {
				return "", err
			}
			t, err = t.New("tpl").Parse(text)
			if err != nil {
				return "", err
			}
			var buf bytes.Buffer
			if err := t.Execute(&buf, data); err != nil {
				return "", err
			}
			return strings.ReplaceAll(buf.String(), "<no value>", ""), nil
		},
		"required": func(msg string, v interface{}) (interface{}, error) {
			if v == nil || v == "" {
				return nil, errors.New(msg)
			}
			return v, nil
		},
		"fail":   func(msg string) (string, error) { return "", errors.New(msg) },
		"toYaml": toYAML,

		// --- Sprig: defaults and logic ---
		"default":  defaultFn,
		"empty":    isEmpty,
		"coalesce": coalesce,
		"ternary": func(a, b interface{}, cond bool) interface{} {
			if cond {
				return a
			}
			return b
		},
		"hasKey": func(m map[string]interface{}, key string) bool {
			_, ok := m[key]
			return ok
		},
		"dict": dict,
		"list": func(v ...interface{}) []interface{} { return v },

		// --- Sprig: strings ---
		"quote":      func(v interface{}) string { return strconv.Quote(strval(v)) },
		"squote":     func(v interface{}) string { return "'" + strval(v) + "'" },
		"toString":   strval,
		"lower":      strings.ToLower,
		"upper":      strings.ToUpper,
		"trim":       strings.TrimSpace,
		"trunc":      trunc,
		"trimSuffix": func(suffix, s string) string { return strings.TrimSuffix(s, suffix) },
		"trimPrefix": func(prefix, s string) string { return strings.TrimPrefix(s, prefix) },
		"hasPrefix":  func(prefix, s string) bool { return strings.HasPrefix(s, prefix) },
		"contains":   func(substr, s string) bool { return strings.Contains(s, substr) },
		"replace":    func(old, new, s string) string { return strings.ReplaceAll(s, old, new) },
		"indent":     indent,
		"nindent":    func(n int, s string) string { return "\n" + indent(n, s) },

		// --- Sprig: encoding and conversion ---
		"b64enc": func(s string) string { return base64.StdEncoding.EncodeToString([]byte(s)) },
		"sha256sum": func(s string) string {
			sum := sha256.Sum256([]byte(s))
			return hex.EncodeToString(sum[:])
		},
		"int": toInt,
	}
}

// strval converts any value to its string form, as Sprig's toString does.
func strval(v interface{}) string {
	switch t := v.(type) {
	case string:
		return t
	case []byte:
		return string(t)
	case nil:
		return ""
	case fmt.Stringer:
		return t.String()
	default:
		return fmt.Sprintf("%v", v)
	}
}

// isEmpty is Sprig's notion of "empty": the zero value of the type, or a
// collection with no elements. This is what makes `default` treat 0, false
// and "" alike.
func isEmpty(v interface{}) bool {
	if v == nil {
		return true
	}
	rv := reflect.ValueOf(v)
	switch rv.Kind() {
	case reflect.Array, reflect.Map, reflect.Slice, reflect.String:
		return rv.Len() == 0
	case reflect.Bool:
		return !rv.Bool()
	case reflect.Int, reflect.Int8, reflect.Int16, reflect.Int32, reflect.Int64:
		return rv.Int() == 0
	case reflect.Uint, reflect.Uint8, reflect.Uint16, reflect.Uint32, reflect.Uint64:
		return rv.Uint() == 0
	case reflect.Float32, reflect.Float64:
		return rv.Float() == 0
	case reflect.Ptr, reflect.Interface:
		return rv.IsNil()
	}
	return false
}

// defaultFn implements `default D GIVEN`: GIVEN unless it is empty.
func defaultFn(d interface{}, given ...interface{}) interface{} {
	if len(given) == 0 || isEmpty(given[0]) {
		return d
	}
	return given[0]
}

func coalesce(v ...interface{}) interface{} {
	for _, x := range v {
		if !isEmpty(x) {
			return x
		}
	}
	return nil
}

func dict(pairs ...interface{}) (map[string]interface{}, error) {
	if len(pairs)%2 != 0 {
		return nil, errors.New("dict expects an even number of arguments")
	}
	m := make(map[string]interface{}, len(pairs)/2)
	for i := 0; i < len(pairs); i += 2 {
		m[strval(pairs[i])] = pairs[i+1]
	}
	return m, nil
}

// trunc keeps the first n bytes (Sprig's trunc; negative n keeps the last).
func trunc(n int, s string) string {
	if n < 0 && len(s)+n > 0 {
		return s[len(s)+n:]
	}
	if n >= 0 && len(s) > n {
		return s[:n]
	}
	return s
}

// indent prefixes every line of s, including empty ones, with n spaces.
func indent(n int, s string) string {
	pad := strings.Repeat(" ", n)
	return pad + strings.ReplaceAll(s, "\n", "\n"+pad)
}

// toInt converts numbers and numeric strings, returning 0 for anything else
// (Sprig uses cast.ToInt, which behaves the same way).
func toInt(v interface{}) int {
	switch t := v.(type) {
	case int:
		return t
	case int64:
		return int(t)
	case float64:
		return int(t)
	case bool:
		if t {
			return 1
		}
		return 0
	case string:
		i, err := strconv.Atoi(strings.TrimSpace(t))
		if err != nil {
			return 0
		}
		return i
	}
	return 0
}
