package report

import (
	"bytes"
	"encoding/json"
	"strings"
	"testing"

	"github.com/abubakaromar18/cs-projects/projects/110-static-code-line-counter/internal/counter"
	"github.com/abubakaromar18/cs-projects/projects/110-static-code-line-counter/internal/walker"
)

var files = []walker.FileResult{
	{Path: "a.go", Language: "Go", Stats: counter.Stats{Blank: 1, Comment: 2, Code: 10}},
	{Path: "b.go", Language: "Go", Stats: counter.Stats{Blank: 1, Comment: 0, Code: 5}},
	{Path: "c.py", Language: "Python", Stats: counter.Stats{Blank: 3, Comment: 9, Code: 20}},
	{Path: "d.sh", Language: "Shell", Stats: counter.Stats{Blank: 0, Comment: 1, Code: 2}},
}

func names(s Summary) string {
	var n []string
	for _, r := range s.Rows {
		n = append(n, r.Name)
	}
	return strings.Join(n, ",")
}

func TestByLanguage(t *testing.T) {
	s := ByLanguage(files, SortCode)
	if names(s) != "Python,Go,Shell" {
		t.Fatalf("order = %s", names(s))
	}
	if g := s.Rows[1]; g.Files != 2 || g.Code != 15 || g.Comment != 2 || g.Blank != 2 {
		t.Fatalf("Go row = %+v", g)
	}
	if s.Total.Files != 4 || s.Total.Code != 37 || s.Total.Comment != 12 || s.Total.Blank != 5 {
		t.Fatalf("total = %+v", s.Total)
	}
}

func TestSortKeys(t *testing.T) {
	cases := map[SortKey]string{
		SortName:    "Go,Python,Shell",
		SortFiles:   "Go,Python,Shell",
		SortComment: "Python,Go,Shell",
		SortBlank:   "Python,Go,Shell",
	}
	for k, want := range cases {
		if got := names(ByLanguage(files, k)); got != want {
			t.Errorf("sort %s: got %s want %s", k, got, want)
		}
	}
	if got := names(ByFile(files, SortCode)); got != "c.py,a.go,b.go,d.sh" {
		t.Errorf("by file: %s", got)
	}
}

func TestWriters(t *testing.T) {
	s := ByLanguage(files, SortCode)

	var buf bytes.Buffer
	if err := WriteTable(&buf, s, "Language"); err != nil {
		t.Fatal(err)
	}
	out := buf.String()
	for _, want := range []string{"Language", "Python", "SUM", "37"} {
		if !strings.Contains(out, want) {
			t.Errorf("table missing %q:\n%s", want, out)
		}
	}

	buf.Reset()
	if err := WriteJSON(&buf, s); err != nil {
		t.Fatal(err)
	}
	var decoded struct {
		Languages []struct {
			Name  string `json:"name"`
			Files int    `json:"files"`
			Code  int    `json:"code"`
		} `json:"languages"`
		Total struct{ Code int } `json:"total"`
	}
	if err := json.Unmarshal(buf.Bytes(), &decoded); err != nil {
		t.Fatal(err)
	}
	if len(decoded.Languages) != 3 || decoded.Languages[0].Code != 20 || decoded.Total.Code != 37 {
		t.Fatalf("json = %+v", decoded)
	}

	buf.Reset()
	if err := WriteCSV(&buf, s, "Language"); err != nil {
		t.Fatal(err)
	}
	lines := strings.Split(strings.TrimSpace(buf.String()), "\n")
	if lines[0] != "Language,files,blank,comment,code" || lines[len(lines)-1] != "SUM,4,5,12,37" {
		t.Fatalf("csv = %q", lines)
	}

	buf.Reset()
	if err := WriteMarkdown(&buf, s, "Language"); err != nil {
		t.Fatal(err)
	}
	if !strings.Contains(buf.String(), "| Python | 1 | 3 | 9 | 20 |") {
		t.Fatalf("markdown = %s", buf.String())
	}
}
