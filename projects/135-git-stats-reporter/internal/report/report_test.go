package report

import (
	"bytes"
	"encoding/json"
	"strings"
	"testing"
	"time"

	"github.com/abubakaromar18/cs-projects/projects/135-git-stats-reporter/internal/gitlog"
	"github.com/abubakaromar18/cs-projects/projects/135-git-stats-reporter/internal/stats"
)

func sampleReport() stats.Report {
	t0 := time.Date(2024, 5, 6, 10, 0, 0, 0, time.UTC) // a Monday
	var cs []gitlog.Commit
	for i := 0; i < 12; i++ {
		who := []string{"Ada", "Bob", "Cy|Pipe"}[i%3]
		cs = append(cs, gitlog.Commit{
			Author: who, Email: strings.ToLower(who) + "@x.io",
			Time:  t0.Add(time.Duration(i) * 26 * time.Hour),
			Files: []gitlog.FileChange{{Path: "file" + string(rune('a'+i%5)) + ".go", Added: i + 1, Deleted: i / 2}},
		})
	}
	return stats.Compute(cs, stats.Options{})
}

func TestText(t *testing.T) {
	var buf bytes.Buffer
	if err := Text(&buf, sampleReport(), Options{Top: 2}); err != nil {
		t.Fatal(err)
	}
	out := buf.String()
	for _, want := range []string{"Summary", "Commits", "12", "Top authors", "Churn hotspots", "Commits by weekday", "Mon", "Commits by hour", "Monthly activity", "2024-05", "█"} {
		if !strings.Contains(out, want) {
			t.Errorf("text output missing %q\n%s", want, out)
		}
	}
	// Top=2 means exactly two numbered author rows.
	section := out[strings.Index(out, "Top authors"):strings.Index(out, "Churn hotspots")]
	if rows := strings.Count(section, "%"); rows != 2 {
		t.Errorf("expected only 2 authors:\n%s", section)
	}
}

func TestTextEmpty(t *testing.T) {
	var buf bytes.Buffer
	_ = Text(&buf, stats.Compute(nil, stats.Options{}), Options{})
	if strings.TrimSpace(buf.String()) != "No commits found." {
		t.Errorf("got %q", buf.String())
	}
}

func TestMarkdownEscapesPipes(t *testing.T) {
	var buf bytes.Buffer
	if err := Markdown(&buf, sampleReport(), Options{}); err != nil {
		t.Fatal(err)
	}
	out := buf.String()
	if !strings.Contains(out, `Cy\|Pipe`) || !strings.Contains(out, "## Churn hotspots") {
		t.Errorf("markdown:\n%s", out)
	}
}

func TestJSONRoundTrip(t *testing.T) {
	var buf bytes.Buffer
	if err := JSON(&buf, sampleReport(), Options{Top: 1}); err != nil {
		t.Fatal(err)
	}
	var back stats.Report
	if err := json.Unmarshal(buf.Bytes(), &back); err != nil {
		t.Fatal(err)
	}
	if back.Summary.Commits != 12 || len(back.Authors) != 1 || len(back.Files) != 1 {
		t.Errorf("json: %+v", back.Summary)
	}
}

func TestBar(t *testing.T) {
	cases := []struct {
		v, max, w int
		want      string
	}{
		{0, 10, 10, ""},
		{10, 10, 10, strings.Repeat("█", 10)},
		{5, 10, 10, strings.Repeat("█", 5)},
		{1, 1000, 10, "▏"}, // tiny but non-zero still visible
		{3, 16, 2, "▍"},    // 3*2*8/16 = 3 eighths
		{5, 0, 10, ""},
	}
	for _, c := range cases {
		if got := Bar(c.v, c.max, c.w); got != c.want {
			t.Errorf("Bar(%d,%d,%d) = %q, want %q", c.v, c.max, c.w, got, c.want)
		}
	}
}

func TestTruncate(t *testing.T) {
	if truncate("héllo wörld", 5) != "héll…" || truncate("abc", 5) != "abc" {
		t.Error("truncate is not rune-aware")
	}
}
