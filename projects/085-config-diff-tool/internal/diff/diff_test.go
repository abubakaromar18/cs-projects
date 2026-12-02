package diff

import (
	"encoding/json"
	"math"
	"strings"
	"testing"
)

func tree(t *testing.T, s string) any {
	t.Helper()
	var v any
	if err := json.Unmarshal([]byte(s), &v); err != nil {
		t.Fatalf("bad test JSON %s: %v", s, err)
	}
	return v
}

// render flattens changes to "op path old new" strings for easy assertions.
func render(cs []Change) []string {
	out := make([]string, len(cs))
	for i, c := range cs {
		switch c.Op {
		case Added:
			out[i] = "+ " + c.Path.String() + " " + Format(c.New)
		case Removed:
			out[i] = "- " + c.Path.String() + " " + Format(c.Old)
		default:
			out[i] = "~ " + c.Path.String() + " " + Format(c.Old) + " " + Format(c.New)
		}
	}
	return out
}

func assertChanges(t *testing.T, got []Change, want ...string) {
	t.Helper()
	g := render(got)
	if strings.Join(g, "\n") != strings.Join(want, "\n") {
		t.Errorf("changes mismatch\n got:\n  %s\nwant:\n  %s", strings.Join(g, "\n  "), strings.Join(want, "\n  "))
	}
}

func TestCompareMaps(t *testing.T) {
	a := tree(t, `{"a":1,"b":{"c":"x","d":true},"gone":null}`)
	b := tree(t, `{"b":{"d":false,"c":"x"},"a":1,"new":[1]}`)
	assertChanges(t, Compare(a, b, Options{}),
		`~ b.d true false`,
		`- gone null`,
		`+ new [1]`,
	)
}

func TestKeyOrderIsIrrelevant(t *testing.T) {
	a := tree(t, `{"x":1,"y":{"p":1,"q":2}}`)
	b := tree(t, `{"y":{"q":2,"p":1},"x":1.0}`)
	if cs := Compare(a, b, Options{}); len(cs) != 0 {
		t.Errorf("expected no changes, got %v", render(cs))
	}
}

func TestTypeChange(t *testing.T) {
	cs := Compare(tree(t, `{"port":5432}`), tree(t, `{"port":"5432"}`), Options{})
	if len(cs) != 1 || !cs[0].TypeChanged() {
		t.Fatalf("expected one type change, got %v", render(cs))
	}
	// A container replaced by a scalar is a leaf change, not a descent.
	assertChanges(t, Compare(tree(t, `{"a":{"b":1}}`), tree(t, `{"a":"flat"}`), Options{}),
		`~ a {"b":1} "flat"`)
}

func TestRootScalars(t *testing.T) {
	assertChanges(t, Compare("a", "b", Options{}), `~ (root) "a" "b"`)
	if cs := Compare(nil, nil, Options{}); len(cs) != 0 {
		t.Errorf("nil vs nil should be equal")
	}
}

func TestListsPositional(t *testing.T) {
	a := tree(t, `{"xs":[1,2,3]}`)
	b := tree(t, `{"xs":[1,5]}`)
	assertChanges(t, Compare(a, b, Options{}),
		`~ xs[1] 2 5`,
		`- xs[2] 3`,
	)
}

func TestListIndicesSortNumerically(t *testing.T) {
	var a, b []any
	for i := 0; i < 12; i++ {
		a = append(a, float64(i))
		b = append(b, float64(i+100))
	}
	cs := Compare(a, b, Options{})
	if cs[1].Path.String() != "[1]" || cs[2].Path.String() != "[2]" || cs[11].Path.String() != "[11]" {
		t.Errorf("indices not in numeric order: %v", render(cs))
	}
}

func TestListKeyMatching(t *testing.T) {
	a := tree(t, `{"c":[{"name":"web","img":"v1"},{"name":"db","img":"pg"}]}`)
	b := tree(t, `{"c":[{"name":"cache","img":"redis"},{"name":"web","img":"v2"}]}`)
	assertChanges(t, Compare(a, b, Options{ListKey: "name"}),
		`+ c[name=cache] {"img":"redis","name":"cache"}`,
		`- c[name=db] {"img":"pg","name":"db"}`,
		`~ c[name=web].img "v1" "v2"`,
	)
}

func TestListKeyFallsBackToPositional(t *testing.T) {
	// Items without the key field (or with duplicate keys) can't be matched
	// by identity, so the lists are compared by index instead.
	a := tree(t, `[{"name":"x"},{"other":1}]`)
	b := tree(t, `[{"name":"y"},{"other":1}]`)
	assertChanges(t, Compare(a, b, Options{ListKey: "name"}), `~ [0].name "x" "y"`)

	dup := tree(t, `[{"name":"x","v":1},{"name":"x","v":2}]`)
	dup2 := tree(t, `[{"name":"x","v":1},{"name":"x","v":3}]`)
	assertChanges(t, Compare(dup, dup2, Options{ListKey: "name"}), `~ [1].v 2 3`)
}

func TestListKeyNonIdentSelector(t *testing.T) {
	a := tree(t, `[{"id":7,"v":1},{"id":"a b","v":1}]`)
	b := tree(t, `[{"id":7,"v":2},{"id":"a b","v":2}]`)
	assertChanges(t, Compare(a, b, Options{ListKey: "id"}),
		`~ [id="a b"].v 1 2`,
		`~ [id=7].v 1 2`,
	)
}

func TestIgnoreOrder(t *testing.T) {
	a := tree(t, `{"tags":["a","b","b",{"k":1}]}`)
	b := tree(t, `{"tags":[{"k":1},"b","c","a"]}`)
	assertChanges(t, Compare(a, b, Options{IgnoreOrder: true}),
		`- tags[2] "b"`,
		`+ tags[2] "c"`,
	)
	same := tree(t, `[3,1,2]`)
	if cs := Compare(tree(t, `[1,2,3]`), same, Options{IgnoreOrder: true}); len(cs) != 0 {
		t.Errorf("reordered list should be equal, got %v", render(cs))
	}
}

func TestIgnorePatterns(t *testing.T) {
	a := tree(t, `{"metadata":{"ts":1,"labels":{"x":1}},"spec":{"a":{"password":"p1","n":1},"b":{"password":"p2"}},"xs":[1,2]}`)
	b := tree(t, `{"metadata":{"ts":2,"labels":{"x":2}},"spec":{"a":{"password":"q1","n":2},"b":{"password":"q2"}},"xs":[9,2]}`)
	opts := Options{Ignore: NewMatcher([]string{"metadata", "**.password", "xs[0]"})}
	assertChanges(t, Compare(a, b, opts), `~ spec.a.n 1 2`)

	opts = Options{Ignore: NewMatcher([]string{"spec.*.password"})}
	cs := render(Compare(a, b, opts))
	for _, c := range cs {
		if strings.Contains(c, "password") {
			t.Errorf("password change not ignored: %s", c)
		}
	}
}

func TestMatcher(t *testing.T) {
	p := Path{}.withKey("servers").withKey("eu.west").withIndex(3).withKey("port")
	cases := map[string]bool{
		"servers":                      true,
		`servers["eu.west"]`:           true,
		`servers["eu.west"][3].port`:   true,
		`servers.*[3]`:                 true,
		"servers.*.*.port":             true,
		"**.port":                      true,
		"**":                           true,
		"servers.eu":                   false,
		"port":                         false,
		`servers["eu.west"][4]`:        false,
		`servers["eu.west"][3].port.x`: false,
	}
	for pat, want := range cases {
		if got := NewMatcher([]string{pat}).Ignored(p); got != want {
			t.Errorf("pattern %q on %s: got %v want %v", pat, p, got, want)
		}
	}
	var nilMatcher *Matcher
	if nilMatcher.Ignored(p) {
		t.Error("nil matcher must ignore nothing")
	}
}

func TestPathString(t *testing.T) {
	p := Path{}.withKey("a").withKey("b c").withIndex(0).withSelector("name=web").withKey("d")
	if got, want := p.String(), `a["b c"][0][name=web].d`; got != want {
		t.Errorf("got %s want %s", got, want)
	}
	if (Path{}).String() != "(root)" {
		t.Error("empty path should render as (root)")
	}
}

func TestEqualNaN(t *testing.T) {
	if !Equal(math.NaN(), math.NaN()) {
		t.Error("NaN should equal NaN for diff purposes")
	}
	if Equal(1.0, "1") || Equal(nil, false) || Equal([]any{}, map[string]any{}) {
		t.Error("values of different types must not be equal")
	}
}

func TestFormat(t *testing.T) {
	cases := map[string]any{
		`"hi"`:          "hi",
		"8080":          8080.0,
		"0.5":           0.5,
		"null":          nil,
		"true":          true,
		".inf":          math.Inf(1),
		`{"a":[1,"x"]}`: map[string]any{"a": []any{1.0, "x"}},
	}
	for want, v := range cases {
		if got := Format(v); got != want {
			t.Errorf("Format(%#v) = %s, want %s", v, got, want)
		}
	}
}
