// Package stats aggregates parsed commits into a report: totals, ranked
// authors, file churn hotspots, activity histograms and streaks.
//
// Everything here is a pure function of the input commits, so it is easy to
// test without a git repository.
package stats

import (
	"sort"
	"strings"
	"time"

	"github.com/abubakaromar18/cs-projects/projects/135-git-stats-reporter/internal/gitlog"
)

// Summary holds repository-wide totals.
type Summary struct {
	Commits       int       `json:"commits"`
	Authors       int       `json:"authors"`
	FilesTouched  int       `json:"files_touched"`
	Added         int       `json:"added"`
	Deleted       int       `json:"deleted"`
	First         time.Time `json:"first"`
	Last          time.Time `json:"last"`
	ActiveDays    int       `json:"active_days"`
	SpanDays      int       `json:"span_days"`
	LongestStreak int       `json:"longest_streak_days"`
	BusFactor     int       `json:"bus_factor"`
}

// AuthorStats are per-contributor totals.
type AuthorStats struct {
	Name       string    `json:"name"`
	Email      string    `json:"email"`
	Commits    int       `json:"commits"`
	Added      int       `json:"added"`
	Deleted    int       `json:"deleted"`
	First      time.Time `json:"first"`
	Last       time.Time `json:"last"`
	ActiveDays int       `json:"active_days"`
	// Share of all commits, 0..1.
	Share float64 `json:"share"`
}

// FileStats describe how much a single path has changed (its "churn").
type FileStats struct {
	Path    string `json:"path"`
	Commits int    `json:"commits"`
	Added   int    `json:"added"`
	Deleted int    `json:"deleted"`
	Churn   int    `json:"churn"`
	Authors int    `json:"authors"`
}

// Period is a labeled count, used for the monthly timeline.
type Period struct {
	Label   string `json:"label"`
	Commits int    `json:"commits"`
	Added   int    `json:"added"`
	Deleted int    `json:"deleted"`
}

// Report is the complete result of Compute.
type Report struct {
	Summary Summary       `json:"summary"`
	Authors []AuthorStats `json:"authors"`
	Files   []FileStats   `json:"files"`
	Weekday [7]int        `json:"weekday"` // index 0 = Sunday, as time.Weekday
	Hour    [24]int       `json:"hour"`
	Monthly []Period      `json:"monthly"`
}

// Options tune aggregation.
type Options struct {
	// Location used for day/hour bucketing. Defaults to UTC.
	Location *time.Location
	// BusFactorThreshold is the share of commits that the smallest group of
	// top authors must cover to define the bus factor. Defaults to 0.5.
	BusFactorThreshold float64
}

// identity returns the key used to merge one person's commits. Email is a
// better identity than name (people change display names), compared
// case-insensitively; we fall back to the name when no email is present.
func identity(c gitlog.Commit) string {
	if e := strings.ToLower(strings.TrimSpace(c.Email)); e != "" {
		return e
	}
	return strings.ToLower(strings.TrimSpace(c.Author))
}

type authorAcc struct {
	AuthorStats
	names map[string]int // display name -> occurrences, to pick the most common
	days  map[string]struct{}
}

type fileAcc struct {
	FileStats
	authors map[string]struct{}
}

// Compute aggregates commits into a Report. Commits may be in any order.
func Compute(commits []gitlog.Commit, opt Options) Report {
	loc := opt.Location
	if loc == nil {
		loc = time.UTC
	}
	threshold := opt.BusFactorThreshold
	if threshold <= 0 || threshold > 1 {
		threshold = 0.5
	}

	var r Report
	authors := map[string]*authorAcc{}
	files := map[string]*fileAcc{}
	days := map[string]struct{}{}
	months := map[string]*Period{}

	for _, c := range commits {
		t := c.Time.In(loc)
		day := t.Format("2006-01-02")
		month := t.Format("2006-01")
		added, deleted := c.Added(), c.Deleted()

		// Totals and time range.
		r.Summary.Commits++
		r.Summary.Added += added
		r.Summary.Deleted += deleted
		if r.Summary.First.IsZero() || c.Time.Before(r.Summary.First) {
			r.Summary.First = c.Time
		}
		if c.Time.After(r.Summary.Last) {
			r.Summary.Last = c.Time
		}
		days[day] = struct{}{}
		r.Weekday[t.Weekday()]++
		r.Hour[t.Hour()]++

		p := months[month]
		if p == nil {
			p = &Period{Label: month}
			months[month] = p
		}
		p.Commits++
		p.Added += added
		p.Deleted += deleted

		// Per-author.
		id := identity(c)
		a := authors[id]
		if a == nil {
			a = &authorAcc{names: map[string]int{}, days: map[string]struct{}{}}
			a.Email = c.Email
			a.First = c.Time
			authors[id] = a
		}
		a.names[c.Author]++
		a.days[day] = struct{}{}
		a.Commits++
		a.Added += added
		a.Deleted += deleted
		if c.Time.Before(a.First) {
			a.First = c.Time
		}
		if c.Time.After(a.Last) {
			a.Last = c.Time
		}

		// Per-file churn. A file listed twice in one commit counts once.
		seen := map[string]bool{}
		for _, f := range c.Files {
			fa := files[f.Path]
			if fa == nil {
				fa = &fileAcc{authors: map[string]struct{}{}}
				fa.Path = f.Path
				files[f.Path] = fa
			}
			if !seen[f.Path] {
				fa.Commits++
				seen[f.Path] = true
			}
			fa.Added += f.Added
			fa.Deleted += f.Deleted
			fa.authors[id] = struct{}{}
		}
	}

	// Finalize authors.
	for _, a := range authors {
		a.Name = mostCommon(a.names)
		a.ActiveDays = len(a.days)
		if r.Summary.Commits > 0 {
			a.Share = float64(a.Commits) / float64(r.Summary.Commits)
		}
		r.Authors = append(r.Authors, a.AuthorStats)
	}
	sort.Slice(r.Authors, func(i, j int) bool {
		x, y := r.Authors[i], r.Authors[j]
		if x.Commits != y.Commits {
			return x.Commits > y.Commits
		}
		if x.Added+x.Deleted != y.Added+y.Deleted {
			return x.Added+x.Deleted > y.Added+y.Deleted
		}
		return x.Name < y.Name
	})

	// Finalize files, ranked by churn (lines added + deleted).
	for _, f := range files {
		f.Churn = f.Added + f.Deleted
		f.Authors = len(f.authors)
		r.Files = append(r.Files, f.FileStats)
	}
	sort.Slice(r.Files, func(i, j int) bool {
		x, y := r.Files[i], r.Files[j]
		if x.Churn != y.Churn {
			return x.Churn > y.Churn
		}
		if x.Commits != y.Commits {
			return x.Commits > y.Commits
		}
		return x.Path < y.Path
	})

	// Monthly timeline, chronological, with empty months filled in so a
	// chart of it has an honest x-axis.
	r.Monthly = fillMonths(months)

	r.Summary.Authors = len(r.Authors)
	r.Summary.FilesTouched = len(r.Files)
	r.Summary.ActiveDays = len(days)
	r.Summary.LongestStreak = LongestStreak(days)
	if r.Summary.Commits > 0 {
		first := dayStart(r.Summary.First.In(loc))
		last := dayStart(r.Summary.Last.In(loc))
		r.Summary.SpanDays = daysBetween(first, last) + 1
	}
	r.Summary.BusFactor = BusFactor(r.Authors, threshold)
	return r
}

// BusFactor returns the smallest number of top contributors (authors must be
// sorted by commits, descending) whose combined commits reach threshold of
// the total. A low value means knowledge is concentrated in few people.
func BusFactor(sorted []AuthorStats, threshold float64) int {
	total := 0
	for _, a := range sorted {
		total += a.Commits
	}
	if total == 0 {
		return 0
	}
	sum := 0
	for i, a := range sorted {
		sum += a.Commits
		if float64(sum) >= threshold*float64(total) {
			return i + 1
		}
	}
	return len(sorted)
}

// LongestStreak returns the longest run of consecutive calendar days present
// in the set of "YYYY-MM-DD" keys. It sorts the days and does one linear scan.
func LongestStreak(days map[string]struct{}) int {
	if len(days) == 0 {
		return 0
	}
	list := make([]time.Time, 0, len(days))
	for d := range days {
		t, err := time.Parse("2006-01-02", d)
		if err == nil {
			list = append(list, t)
		}
	}
	sort.Slice(list, func(i, j int) bool { return list[i].Before(list[j]) })
	best, run := 1, 1
	for i := 1; i < len(list); i++ {
		if daysBetween(list[i-1], list[i]) == 1 {
			run++
			if run > best {
				best = run
			}
		} else {
			run = 1
		}
	}
	return best
}

func fillMonths(m map[string]*Period) []Period {
	if len(m) == 0 {
		return nil
	}
	keys := make([]string, 0, len(m))
	for k := range m {
		keys = append(keys, k)
	}
	sort.Strings(keys)
	start, _ := time.Parse("2006-01", keys[0])
	end, _ := time.Parse("2006-01", keys[len(keys)-1])
	var out []Period
	for t := start; !t.After(end); t = t.AddDate(0, 1, 0) {
		label := t.Format("2006-01")
		if p, ok := m[label]; ok {
			out = append(out, *p)
		} else {
			out = append(out, Period{Label: label})
		}
	}
	return out
}

func mostCommon(counts map[string]int) string {
	best, bestN := "", -1
	for name, n := range counts {
		if n > bestN || (n == bestN && name < best) {
			best, bestN = name, n
		}
	}
	return best
}

func dayStart(t time.Time) time.Time {
	return time.Date(t.Year(), t.Month(), t.Day(), 0, 0, 0, 0, time.UTC)
}

// daysBetween counts calendar days from a to b, using UTC dates so DST
// transitions can't produce 23- or 25-hour "days".
func daysBetween(a, b time.Time) int {
	a, b = dayStart(a), dayStart(b)
	return int(b.Sub(a).Hours() / 24)
}
