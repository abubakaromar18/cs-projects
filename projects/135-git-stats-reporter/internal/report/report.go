// Package report renders a stats.Report as plain text (with ASCII bar
// charts), Markdown, or JSON.
package report

import (
	"encoding/json"
	"fmt"
	"io"
	"strings"
	"text/tabwriter"
	"time"

	"github.com/abubakaromar18/cs-projects/projects/135-git-stats-reporter/internal/stats"
)

// Options control what is printed.
type Options struct {
	Top      int // how many authors/files to list (0 = 10)
	BarWidth int // width of histogram bars (0 = 30)
}

func (o Options) top() int {
	if o.Top <= 0 {
		return 10
	}
	return o.Top
}

func (o Options) width() int {
	if o.BarWidth <= 0 {
		return 30
	}
	return o.BarWidth
}

// JSON writes the full report as indented JSON. Top limits the author and
// file lists so the output stays readable on large repositories.
func JSON(w io.Writer, r stats.Report, o Options) error {
	r.Authors = limit(r.Authors, o.top())
	r.Files = limit(r.Files, o.top())
	enc := json.NewEncoder(w)
	enc.SetIndent("", "  ")
	return enc.Encode(r)
}

func limit[T any](s []T, n int) []T {
	if len(s) > n {
		return s[:n]
	}
	return s
}

// Text writes a human-readable report.
func Text(w io.Writer, r stats.Report, o Options) error {
	s := r.Summary
	if s.Commits == 0 {
		_, err := fmt.Fprintln(w, "No commits found.")
		return err
	}
	p := &printer{w: w}
	p.f("Summary\n=======\n")
	tw := tabwriter.NewWriter(w, 0, 0, 2, ' ', 0)
	fmt.Fprintf(tw, "Commits\t%d\n", s.Commits)
	fmt.Fprintf(tw, "Authors\t%d\n", s.Authors)
	fmt.Fprintf(tw, "Files touched\t%d\n", s.FilesTouched)
	fmt.Fprintf(tw, "Lines\t+%d / -%d (net %+d)\n", s.Added, s.Deleted, s.Added-s.Deleted)
	fmt.Fprintf(tw, "First commit\t%s\n", s.First.Format(time.DateOnly))
	fmt.Fprintf(tw, "Last commit\t%s\n", s.Last.Format(time.DateOnly))
	fmt.Fprintf(tw, "Active days\t%d of %d (%.0f%%)\n", s.ActiveDays, s.SpanDays, pct(s.ActiveDays, s.SpanDays))
	fmt.Fprintf(tw, "Longest streak\t%d day(s)\n", s.LongestStreak)
	fmt.Fprintf(tw, "Bus factor\t%d\n", s.BusFactor)
	tw.Flush()

	p.f("\nTop authors\n===========\n")
	tw = tabwriter.NewWriter(w, 0, 0, 2, ' ', tabwriter.AlignRight)
	fmt.Fprintln(tw, "#\tAuthor\tCommits\tShare\tAdded\tDeleted\tDays\t")
	for i, a := range limit(r.Authors, o.top()) {
		fmt.Fprintf(tw, "%d\t%s\t%d\t%.1f%%\t+%d\t-%d\t%d\t\n",
			i+1, truncate(a.Name, 28), a.Commits, a.Share*100, a.Added, a.Deleted, a.ActiveDays)
	}
	tw.Flush()

	p.f("\nChurn hotspots\n==============\n")
	tw = tabwriter.NewWriter(w, 0, 0, 2, ' ', tabwriter.AlignRight)
	fmt.Fprintln(tw, "#\tChurn\tCommits\tAuthors\t  Path")
	for i, f := range limit(r.Files, o.top()) {
		fmt.Fprintf(tw, "%d\t%d\t%d\t%d\t  %s\n", i+1, f.Churn, f.Commits, f.Authors, truncate(f.Path, 60))
	}
	tw.Flush()

	p.f("\nCommits by weekday\n==================\n")
	days := []string{"Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"}
	// Print Monday-first, which reads more naturally as a work week.
	order := []int{1, 2, 3, 4, 5, 6, 0}
	labels := make([]string, 7)
	values := make([]int, 7)
	for i, d := range order {
		labels[i], values[i] = days[d], r.Weekday[d]
	}
	p.histogram(labels, values, o.width())

	p.f("\nCommits by hour\n===============\n")
	hl := make([]string, 24)
	hv := make([]int, 24)
	for h := 0; h < 24; h++ {
		hl[h], hv[h] = fmt.Sprintf("%02d", h), r.Hour[h]
	}
	p.histogram(hl, hv, o.width())

	p.f("\nMonthly activity\n================\n")
	ml := make([]string, len(r.Monthly))
	mv := make([]int, len(r.Monthly))
	for i, m := range r.Monthly {
		ml[i], mv[i] = m.Label, m.Commits
	}
	p.histogram(ml, mv, o.width())
	return p.err
}

// Markdown writes a report suitable for pasting into a README or PR.
func Markdown(w io.Writer, r stats.Report, o Options) error {
	s := r.Summary
	p := &printer{w: w}
	p.f("# Git statistics\n\n")
	if s.Commits == 0 {
		p.f("No commits found.\n")
		return p.err
	}
	p.f("| Metric | Value |\n|---|---|\n")
	p.f("| Commits | %d |\n| Authors | %d |\n| Files touched | %d |\n", s.Commits, s.Authors, s.FilesTouched)
	p.f("| Lines | +%d / -%d |\n", s.Added, s.Deleted)
	p.f("| Range | %s → %s |\n", s.First.Format(time.DateOnly), s.Last.Format(time.DateOnly))
	p.f("| Active days | %d of %d |\n| Longest streak | %d |\n| Bus factor | %d |\n\n",
		s.ActiveDays, s.SpanDays, s.LongestStreak, s.BusFactor)

	p.f("## Top authors\n\n| # | Author | Commits | Share | Added | Deleted |\n|---:|---|---:|---:|---:|---:|\n")
	for i, a := range limit(r.Authors, o.top()) {
		p.f("| %d | %s | %d | %.1f%% | +%d | -%d |\n", i+1, mdEscape(a.Name), a.Commits, a.Share*100, a.Added, a.Deleted)
	}
	p.f("\n## Churn hotspots\n\n| # | Path | Churn | Commits | Authors |\n|---:|---|---:|---:|---:|\n")
	for i, f := range limit(r.Files, o.top()) {
		p.f("| %d | `%s` | %d | %d | %d |\n", i+1, f.Path, f.Churn, f.Commits, f.Authors)
	}
	return p.err
}

// printer remembers the first write error so callers check once at the end.
type printer struct {
	w   io.Writer
	err error
}

func (p *printer) f(format string, args ...any) {
	if p.err != nil {
		return
	}
	_, p.err = fmt.Fprintf(p.w, format, args...)
}

// histogram draws one horizontal bar per label, scaled to the largest value.
func (p *printer) histogram(labels []string, values []int, width int) {
	max, lw := 0, 0
	for i, v := range values {
		if v > max {
			max = v
		}
		if len(labels[i]) > lw {
			lw = len(labels[i])
		}
	}
	for i, v := range values {
		p.f("%-*s %s %d\n", lw, labels[i], Bar(v, max, width), v)
	}
}

// Bar renders v relative to max as a bar of at most width cells, using
// eighth-block characters for sub-cell precision. A non-zero value always
// gets at least a sliver so it is distinguishable from zero.
func Bar(v, max, width int) string {
	if max <= 0 || v <= 0 || width <= 0 {
		return ""
	}
	eighths := v * width * 8 / max
	if eighths == 0 {
		eighths = 1
	}
	partial := []string{"", "▏", "▎", "▍", "▌", "▋", "▊", "▉"}
	return strings.Repeat("█", eighths/8) + partial[eighths%8]
}

func pct(a, b int) float64 {
	if b == 0 {
		return 0
	}
	return float64(a) * 100 / float64(b)
}

func truncate(s string, n int) string {
	r := []rune(s)
	if len(r) <= n {
		return s
	}
	return string(r[:n-1]) + "…"
}

func mdEscape(s string) string {
	return strings.ReplaceAll(s, "|", `\|`)
}
