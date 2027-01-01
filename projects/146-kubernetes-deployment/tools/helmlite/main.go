// Command helmlite renders a Helm chart's templates the way `helm template`
// does, using only the Go standard library.
//
// Helm is itself a thin layer over Go's text/template: it parses every file
// under templates/ into one template set (so any file can `include` a
// named template defined in another), executes each non-partial file with
// the built-in objects .Values, .Release, .Chart, .Capabilities and
// .Template, and adds a function library (Sprig plus include/tpl/required/
// fail/toYaml). helmlite reproduces that pipeline and the subset of functions
// the webapp chart uses, so the chart can be rendered and tested on a
// machine where the real helm binary cannot be installed.
//
// It deliberately does NOT parse YAML or merge values: the Python test
// harness does that (PyYAML is available, a Go YAML parser is not in the
// standard library) and sends one JSON document on stdin:
//
//	{"chartDir": "...", "values": {...}, "chart": {...},
//	 "release": {...}, "notes": false}
//
// The rendered manifests are written to stdout in `helm template` format:
// each document is preceded by "---" and a "# Source: <file>" comment.
package main

import (
	"bytes"
	"encoding/json"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"sort"
	"strings"
	"text/template"
)

// Input is the JSON request read from stdin.
type Input struct {
	ChartDir string                 `json:"chartDir"`
	Values   map[string]interface{} `json:"values"`
	Chart    map[string]interface{} `json:"chart"`
	Release  map[string]interface{} `json:"release"`
	// Notes renders templates/NOTES.txt instead of the manifests.
	Notes bool `json:"notes"`
}

func main() {
	in, err := decodeInput(os.Stdin)
	if err != nil {
		fmt.Fprintln(os.Stderr, "helmlite: bad input:", err)
		os.Exit(2)
	}
	out, err := Render(in)
	if err != nil {
		fmt.Fprintln(os.Stderr, "Error:", err)
		os.Exit(1)
	}
	fmt.Print(out)
}

// decodeInput reads the request, keeping integers as int64 rather than the
// float64 that encoding/json uses by default. Templates compare and print
// numbers (`replicas: 3`, `gt .x 1`), and a float would print as "3" but
// fail `eq` against an int literal.
func decodeInput(r io.Reader) (*Input, error) {
	dec := json.NewDecoder(r)
	dec.UseNumber()
	var in Input
	if err := dec.Decode(&in); err != nil {
		return nil, err
	}
	in.Values = normalize(in.Values).(map[string]interface{})
	if in.Chart != nil {
		in.Chart = normalize(in.Chart).(map[string]interface{})
	}
	if in.Release != nil {
		in.Release = normalize(in.Release).(map[string]interface{})
	}
	return &in, nil
}

// normalize walks decoded JSON and turns json.Number into int64 or float64.
func normalize(v interface{}) interface{} {
	switch t := v.(type) {
	case map[string]interface{}:
		if t == nil {
			return map[string]interface{}{}
		}
		for k, x := range t {
			t[k] = normalize(x)
		}
		return t
	case []interface{}:
		for i, x := range t {
			t[i] = normalize(x)
		}
		return t
	case json.Number:
		if i, err := t.Int64(); err == nil {
			return i
		}
		f, _ := t.Float64()
		return f
	default:
		return v
	}
}

// Render executes the chart and returns the combined output.
func Render(in *Input) (string, error) {
	chartName, _ := in.Chart["Name"].(string)
	if chartName == "" {
		chartName = filepath.Base(in.ChartDir)
	}
	files, err := loadTemplates(in.ChartDir, chartName)
	if err != nil {
		return "", err
	}

	// One template set for the whole chart. The function map is attached
	// before parsing (the parser rejects unknown functions), and include/tpl
	// close over the set so they can execute any named template.
	root := template.New("helmlite")
	root.Funcs(funcMap(root))
	names := make([]string, 0, len(files))
	for name := range files {
		names = append(names, name)
	}
	sort.Strings(names)
	for _, name := range names {
		if _, err := root.New(name).Parse(files[name]); err != nil {
			return "", fmt.Errorf("parse error: %w", err)
		}
	}

	release := map[string]interface{}{
		"Name": "release-name", "Namespace": "default", "Service": "Helm",
		"IsInstall": true, "IsUpgrade": false, "Revision": int64(1),
	}
	for k, v := range in.Release {
		release[k] = v
	}
	basePath := chartName + "/templates"

	var out strings.Builder
	for _, name := range names {
		base := filepath.Base(name)
		isNotes := base == "NOTES.txt"
		// Partials (_helpers.tpl) only define named templates.
		if strings.HasPrefix(base, "_") || isNotes != in.Notes {
			continue
		}
		data := map[string]interface{}{
			"Values":  in.Values,
			"Release": release,
			"Chart":   in.Chart,
			"Capabilities": map[string]interface{}{
				"KubeVersion": map[string]interface{}{
					"Version": "v1.30.0", "Major": "1", "Minor": "30",
				},
			},
			"Template": map[string]interface{}{"Name": name, "BasePath": basePath},
		}
		var buf bytes.Buffer
		if err := root.ExecuteTemplate(&buf, name, data); err != nil {
			return "", fmt.Errorf("execution error: %w", err)
		}
		// Helm erases the "<no value>" that text/template prints for a
		// missing map key, so an unset optional value renders as empty.
		text := strings.ReplaceAll(buf.String(), "<no value>", "")
		if in.Notes {
			out.WriteString(text)
			continue
		}
		if strings.TrimSpace(text) == "" {
			continue // a template disabled by its `if` renders nothing
		}
		fmt.Fprintf(&out, "---\n# Source: %s\n%s\n", name, strings.Trim(text, "\n"))
	}
	return out.String(), nil
}

// loadTemplates reads every file under <chartDir>/templates, keyed by the
// name Helm gives it: "<chart>/templates/<relative path>".
func loadTemplates(chartDir, chartName string) (map[string]string, error) {
	dir := filepath.Join(chartDir, "templates")
	files := map[string]string{}
	err := filepath.WalkDir(dir, func(path string, d os.DirEntry, err error) error {
		if err != nil || d.IsDir() {
			return err
		}
		switch filepath.Ext(path) {
		case ".yaml", ".yml", ".tpl", ".txt":
		default:
			return nil
		}
		rel, err := filepath.Rel(dir, path)
		if err != nil {
			return err
		}
		body, err := os.ReadFile(path)
		if err != nil {
			return err
		}
		files[chartName+"/templates/"+filepath.ToSlash(rel)] = string(body)
		return nil
	})
	if err != nil {
		return nil, fmt.Errorf("reading templates: %w", err)
	}
	if len(files) == 0 {
		return nil, fmt.Errorf("no templates found in %s", dir)
	}
	return files, nil
}
