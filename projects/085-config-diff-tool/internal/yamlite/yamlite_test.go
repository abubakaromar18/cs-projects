package yamlite

import (
	"encoding/json"
	"math"
	"reflect"
	"strings"
	"testing"
)

// fromJSON builds an expected tree using encoding/json, which produces the
// exact value shapes yamlite promises to match.
func fromJSON(t *testing.T, s string) any {
	t.Helper()
	var v any
	if err := json.Unmarshal([]byte(s), &v); err != nil {
		t.Fatalf("bad test JSON: %v", err)
	}
	return v
}

func TestParse(t *testing.T) {
	tests := []struct {
		name string
		yaml string
		want string // JSON
	}{
		{"empty", "", `null`},
		{"comment only", "# nothing here\n", `null`},
		{"scalar", "hello", `"hello"`},
		{"flat map", "a: 1\nb: two\nc: true\nd: ~\n", `{"a":1,"b":"two","c":true,"d":null}`},
		{"nested map", "a:\n  b:\n    c: 3\n  d: 4\n", `{"a":{"b":{"c":3},"d":4}}`},
		{"empty value is null", "a:\nb: 1\n", `{"a":null,"b":1}`},
		{"block seq", "- 1\n- two\n- false\n", `[1,"two",false]`},
		{"seq under key", "xs:\n  - a\n  - b\n", `{"xs":["a","b"]}`},
		{"seq at key indent", "xs:\n- a\n- b\ny: 1\n", `{"xs":["a","b"],"y":1}`},
		{"seq of maps", "- name: a\n  port: 1\n- name: b\n  port: 2\n",
			`[{"name":"a","port":1},{"name":"b","port":2}]`},
		{"seq of maps with nested seq", "- name: a\n  args:\n  - x\n  - y\n- name: b\n",
			`[{"name":"a","args":["x","y"]},{"name":"b"}]`},
		{"nested seqs", "- - 1\n  - 2\n- - 3\n", `[[1,2],[3]]`},
		{"dash alone", "-\n  a: 1\n- 2\n", `[{"a":1},2]`},
		{"flow seq", "xs: [1, 'two', \"three\", [4]]", `{"xs":[1,"two","three",[4]]}`},
		{"flow map", "m: {a: 1, b: [x, y], c: {d: null}}", `{"m":{"a":1,"b":["x","y"],"c":{"d":null}}}`},
		{"empty flows", "a: []\nb: {}\n", `{"a":[],"b":{}}`},
		{"comments", "a: 1 # one\n# full line\nb: \"x # not a comment\"\nc: x#y\n",
			`{"a":1,"b":"x # not a comment","c":"x#y"}`},
		{"quoted keys", "\"a.b\": 1\n'c d': 2\n", `{"a.b":1,"c d":2}`},
		{"quoted escapes", `s: "tab\there \"q\""` + "\nt: 'it''s'\n", `{"s":"tab\there \"q\"","t":"it's"}`},
		{"numbers", "i: 42\nn: -7\nf: 3.5\ne: 1e3\nh: 0x1F\no: 0o17\n",
			`{"i":42,"n":-7,"f":3.5,"e":1000,"h":31,"o":15}`},
		{"numeric-looking strings", "v: 1.2.3\nip: 10.0.0.1\nver: \"42\"\nx: Inf\n",
			`{"v":"1.2.3","ip":"10.0.0.1","ver":"42","x":"Inf"}`},
		{"urls are not keys", "url: http://example.com:8080/x\n", `{"url":"http://example.com:8080/x"}`},
		{"document marker", "---\na: 1\n...\nignored: true\n", `{"a":1}`},
		{"literal block", "s: |\n  line1\n  line2\nt: 1\n", `{"s":"line1\nline2\n","t":1}`},
		{"literal keep indent", "s: |\n  a\n    b\n", `{"s":"a\n  b\n"}`},
		{"literal strip", "s: |-\n  a\n  b\n", `{"s":"a\nb"}`},
		{"folded block", "s: >\n  one\n  two\n\n  three\n", `{"s":"one two\nthree\n"}`},
		{"block with blank lines", "s: |\n  a\n\n  b\nn: 1\n", `{"s":"a\n\nb\n","n":1}`},
		{"crlf", "a: 1\r\nb: 2\r\n", `{"a":1,"b":2}`},
		{"bool case", "a: True\nb: FALSE\nc: yes\n", `{"a":true,"b":false,"c":"yes"}`},
	}
	for _, tt := range tests {
		t.Run(tt.name, func(t *testing.T) {
			got, err := Parse([]byte(tt.yaml))
			if err != nil {
				t.Fatalf("Parse error: %v", err)
			}
			want := fromJSON(t, tt.want)
			if !reflect.DeepEqual(got, want) {
				g, _ := json.Marshal(got)
				t.Errorf("got  %s\nwant %s", g, tt.want)
			}
		})
	}
}

func TestSpecialFloats(t *testing.T) {
	v, err := Parse([]byte("a: .inf\nb: -.inf\nc: .nan\n"))
	if err != nil {
		t.Fatal(err)
	}
	m := v.(map[string]any)
	if !math.IsInf(m["a"].(float64), 1) || !math.IsInf(m["b"].(float64), -1) || !math.IsNaN(m["c"].(float64)) {
		t.Errorf("special floats wrong: %#v", m)
	}
}

func TestParseErrors(t *testing.T) {
	tests := []struct {
		name, yaml, wantSub string
	}{
		{"tab indent", "a:\n\tb: 1\n", "tabs"},
		{"duplicate key", "a: 1\na: 2\n", "duplicate key"},
		{"bad indent", "a: 1\n  b: 2\n", "indentation"},
		{"multi doc", "a: 1\n---\nb: 2\n", "multiple documents"},
		{"anchor", "a: &x 1\n", "anchors"},
		{"alias", "a: *x\n", "anchors"},
		{"tag", "a: !!str 1\n", "tags"},
		{"unterminated flow", "a: [1, 2\n", "unterminated"},
		{"unterminated quote", "a: \"oops\n", "unterminated"},
		{"flow dup key", "a: {x: 1, x: 2}\n", "duplicate key"},
	}
	for _, tt := range tests {
		t.Run(tt.name, func(t *testing.T) {
			_, err := Parse([]byte(tt.yaml))
			if err == nil {
				t.Fatalf("expected error containing %q", tt.wantSub)
			}
			if !strings.Contains(err.Error(), tt.wantSub) {
				t.Errorf("error %q does not contain %q", err, tt.wantSub)
			}
		})
	}
}

func TestErrorLineNumber(t *testing.T) {
	_, err := Parse([]byte("a: 1\nb: 2\nb: 3\n"))
	var ye *Error
	if e, ok := err.(*Error); ok {
		ye = e
	}
	if ye == nil || ye.Line != 3 {
		t.Fatalf("want *Error on line 3, got %v", err)
	}
}
