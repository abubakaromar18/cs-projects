package stats

import (
	"testing"
	"time"

	"github.com/abubakaromar18/cs-projects/projects/135-git-stats-reporter/internal/gitlog"
)

func at(s string) time.Time {
	t, err := time.Parse(time.RFC3339, s)
	if err != nil {
		panic(err)
	}
	return t
}

func fc(path string, a, d int) gitlog.FileChange {
	return gitlog.FileChange{Path: path, Added: a, Deleted: d}
}

func fixture() []gitlog.Commit {
	return []gitlog.Commit{
		{Author: "Ada", Email: "ada@x.io", Time: at("2024-01-01T09:00:00Z"), Files: []gitlog.FileChange{fc("main.go", 100, 0), fc("README.md", 10, 0)}},
		{Author: "Ada L.", Email: "ADA@x.io", Time: at("2024-01-02T09:30:00Z"), Files: []gitlog.FileChange{fc("main.go", 20, 5)}},
		{Author: "Bob", Email: "bob@x.io", Time: at("2024-01-03T22:00:00Z"), Files: []gitlog.FileChange{fc("main.go", 1, 1), fc("util.go", 50, 0)}},
		{Author: "Ada", Email: "ada@x.io", Time: at("2024-01-10T09:00:00Z"), Files: []gitlog.FileChange{fc("util.go", 2, 2)}},
		{Author: "Cy", Email: "", Time: at("2024-03-05T15:00:00Z"), Files: []gitlog.FileChange{fc("docs.md", 5, 0)}},
	}
}

func TestComputeSummary(t *testing.T) {
	r := Compute(fixture(), Options{})
	s := r.Summary
	if s.Commits != 5 || s.Authors != 3 || s.FilesTouched != 4 {
		t.Errorf("summary counts: %+v", s)
	}
	if s.Added != 188 || s.Deleted != 8 {
		t.Errorf("lines: +%d -%d", s.Added, s.Deleted)
	}
	if !s.First.Equal(at("2024-01-01T09:00:00Z")) || !s.Last.Equal(at("2024-03-05T15:00:00Z")) {
		t.Errorf("range: %v .. %v", s.First, s.Last)
	}
	if s.ActiveDays != 5 || s.LongestStreak != 3 {
		t.Errorf("active=%d streak=%d", s.ActiveDays, s.LongestStreak)
	}
	// Jan 1 .. Mar 5 2024 inclusive (leap year): 31 + 29 + 5 = 65.
	if s.SpanDays != 65 {
		t.Errorf("span = %d", s.SpanDays)
	}
	// Ada alone has 3/5 = 60% >= 50%.
	if s.BusFactor != 1 {
		t.Errorf("bus factor = %d", s.BusFactor)
	}
}

func TestComputeAuthorsMergedByEmail(t *testing.T) {
	r := Compute(fixture(), Options{})
	a := r.Authors[0]
	if a.Name != "Ada" || a.Commits != 3 || a.Added != 132 || a.Deleted != 7 || a.ActiveDays != 3 {
		t.Errorf("top author: %+v", a)
	}
	if a.Share != 0.6 {
		t.Errorf("share = %v", a.Share)
	}
	// Bob and Cy have one commit each; Bob wins on lines changed.
	if r.Authors[1].Name != "Bob" || r.Authors[2].Name != "Cy" {
		t.Errorf("author order: %v, %v", r.Authors[1].Name, r.Authors[2].Name)
	}
}

func TestComputeFiles(t *testing.T) {
	r := Compute(fixture(), Options{})
	f := r.Files[0]
	if f.Path != "main.go" || f.Churn != 127 || f.Commits != 3 || f.Authors != 2 {
		t.Errorf("top file: %+v", f)
	}
	if r.Files[1].Path != "util.go" || r.Files[1].Churn != 54 {
		t.Errorf("second file: %+v", r.Files[1])
	}
}

func TestComputeHistogramsAndTimezone(t *testing.T) {
	r := Compute(fixture(), Options{})
	if r.Hour[9] != 3 || r.Hour[22] != 1 || r.Hour[15] != 1 {
		t.Errorf("hours: %v", r.Hour)
	}
	// 2024-01-01 was a Monday; Jan 3, Jan 10 are Wednesdays; Mar 5 a Tuesday.
	if r.Weekday[time.Monday] != 1 || r.Weekday[time.Tuesday] != 2 || r.Weekday[time.Wednesday] != 2 {
		t.Errorf("weekday: %v", r.Weekday)
	}
	// Bob's 22:00 UTC commit is the next day 07:00 in Tokyo.
	tokyo := time.FixedZone("JST", 9*3600)
	r2 := Compute(fixture(), Options{Location: tokyo})
	if r2.Hour[7] != 1 || r2.Weekday[time.Thursday] != 1 {
		t.Errorf("tz bucketing: hours=%v weekday=%v", r2.Hour, r2.Weekday)
	}
}

func TestMonthlyFillsGaps(t *testing.T) {
	r := Compute(fixture(), Options{})
	if len(r.Monthly) != 3 {
		t.Fatalf("monthly = %+v", r.Monthly)
	}
	want := []struct {
		label string
		n     int
	}{{"2024-01", 4}, {"2024-02", 0}, {"2024-03", 1}}
	for i, w := range want {
		if r.Monthly[i].Label != w.label || r.Monthly[i].Commits != w.n {
			t.Errorf("month %d = %+v, want %v", i, r.Monthly[i], w)
		}
	}
}

func TestEmpty(t *testing.T) {
	r := Compute(nil, Options{})
	if r.Summary.Commits != 0 || r.Summary.BusFactor != 0 || r.Summary.SpanDays != 0 || r.Monthly != nil {
		t.Errorf("empty report: %+v", r)
	}
}

func TestBusFactor(t *testing.T) {
	as := []AuthorStats{{Commits: 30}, {Commits: 30}, {Commits: 20}, {Commits: 20}}
	if got := BusFactor(as, 0.5); got != 2 {
		t.Errorf("0.5 -> %d", got)
	}
	if got := BusFactor(as, 0.8); got != 3 {
		t.Errorf("0.8 -> %d", got)
	}
	if got := BusFactor(as, 1); got != 4 {
		t.Errorf("1.0 -> %d", got)
	}
}

func TestLongestStreak(t *testing.T) {
	days := map[string]struct{}{}
	for _, d := range []string{"2024-02-27", "2024-02-28", "2024-02-29", "2024-03-01", "2024-03-03", "2024-12-31", "2025-01-01"} {
		days[d] = struct{}{}
	}
	// Crosses a leap day and a month boundary.
	if got := LongestStreak(days); got != 4 {
		t.Errorf("streak = %d, want 4", got)
	}
	if LongestStreak(nil) != 0 {
		t.Error("empty streak should be 0")
	}
}

func TestDuplicateFileInOneCommitCountsOnce(t *testing.T) {
	cs := []gitlog.Commit{{Author: "A", Email: "a", Time: at("2024-01-01T00:00:00Z"),
		Files: []gitlog.FileChange{fc("x", 1, 0), fc("x", 2, 0)}}}
	r := Compute(cs, Options{})
	if r.Files[0].Commits != 1 || r.Files[0].Added != 3 {
		t.Errorf("file: %+v", r.Files[0])
	}
}
