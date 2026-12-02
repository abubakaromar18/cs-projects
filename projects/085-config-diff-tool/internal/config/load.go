// Package config loads JSON or YAML files into a common in-memory tree:
// map[string]any, []any, string, float64, bool and nil.
//
// Normalising both formats to the same shapes is what makes the diff
// "semantic": key order, quoting style, indentation, comments and
// JSON-vs-YAML syntax all disappear, and only the data is compared.
package config

import (
	"bytes"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"strings"

	"github.com/abubakaromar18/cs-projects/projects/085-config-diff-tool/internal/yamlite"
)

// Format identifies a config file syntax.
type Format string

const (
	JSON Format = "json"
	YAML Format = "yaml"
	Auto Format = "auto"
)

// ParseFormat validates a user-supplied format name.
func ParseFormat(s string) (Format, error) {
	switch strings.ToLower(s) {
	case "", "auto":
		return Auto, nil
	case "json":
		return JSON, nil
	case "yaml", "yml":
		return YAML, nil
	}
	return "", fmt.Errorf("unknown format %q (want auto, json or yaml)", s)
}

// DetectFormat picks a format from the file extension, falling back to
// sniffing the content: JSON documents start with '{' or '['.
func DetectFormat(name string, data []byte) Format {
	switch strings.ToLower(filepath.Ext(name)) {
	case ".json":
		return JSON
	case ".yaml", ".yml":
		return YAML
	}
	trimmed := bytes.TrimSpace(data)
	if len(trimmed) > 0 && (trimmed[0] == '{' || trimmed[0] == '[') && json.Valid(trimmed) {
		return JSON
	}
	return YAML
}

// Decode parses data in the given format (Auto sniffs it).
func Decode(name string, data []byte, f Format) (any, error) {
	if f == Auto {
		f = DetectFormat(name, data)
	}
	switch f {
	case JSON:
		var v any
		dec := json.NewDecoder(bytes.NewReader(data))
		if err := dec.Decode(&v); err != nil {
			return nil, fmt.Errorf("%s: invalid JSON: %w", name, err)
		}
		// Reject trailing garbage such as a second document.
		if _, err := dec.Token(); !errors.Is(err, io.EOF) {
			return nil, fmt.Errorf("%s: invalid JSON: unexpected data after top-level value", name)
		}
		return v, nil
	case YAML:
		v, err := yamlite.Parse(data)
		if err != nil {
			return nil, fmt.Errorf("%s: %w", name, err)
		}
		return v, nil
	}
	return nil, fmt.Errorf("unsupported format %q", f)
}

// Load reads and decodes a file. The name "-" means standard input.
func Load(name string, f Format, stdin io.Reader) (any, error) {
	var data []byte
	var err error
	if name == "-" {
		data, err = io.ReadAll(stdin)
	} else {
		data, err = os.ReadFile(name)
	}
	if err != nil {
		return nil, err
	}
	return Decode(name, data, f)
}
