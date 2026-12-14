// Package report aggregates per-file results by language and renders them
// as an aligned text table, JSON, CSV or Markdown.
package report

import (
	"encoding/csv"
	"encoding/json"
	"fmt"
	"io"
	"sort"
	"strconv"
	"strings"

	"github.com/abubakaromar18/cs-projects/projects/110-static-code-line-counter/internal/counter"
	"github.com/abubakaromar18/cs-projects/projects/110-static-code-line-counter/internal/walker"
)

// Row is one line of the summary: a language (or a single file) and counts.
type Row struct {
	Name  string `json:"name"`
	Files int    `json:"files"`
	counter.Stats
}

// Summary is the aggregated report.
type Summary struct {
	Rows  []Row `json:"languages"`
	Total Row   `json:"total"`
}

// SortKey selects the ordering of rows.
type SortKey string

const (
	SortCode    SortKey = "code"
	SortComment SortKey = "comment"
	SortBlank   SortKey = "blank"
	SortFiles   SortKey = "files"
	SortName    SortKey = "name"
)

// ByLanguage groups file results by language using a hash map, then sorts.
func ByLanguage(files []walker.FileResult, key SortKey) Summary {
	agg := map[string]*Row{}
	for _, f := range files {
		r, ok := agg[f.Language]
		if !ok {
			r = &Row{Name: f.Language}
			agg[f.Language] = r
		}
		r.Files++
		r.Add(f.Stats)
	}
	rows := make([]Row, 0, len(agg))
	for _, r := range agg {
		rows = append(rows, *r)
	}
	return finish(rows, key)
}

// ByFile produces one row per file instead of per language.
func ByFile(files []walker.FileResult, key SortKey) Summary {
	rows := make([]Row, len(files))
	for i, f := range files {
		rows[i] = Row{Name: f.Path, Files: 1, Stats: f.Stats}
	}
	return finish(rows, key)
}

func finish(rows []Row, key SortKey) Summary {
	metric := func(r Row) int {
		switch key {
		case SortComment:
			return r.Comment
		case SortBlank:
			return r.Blank
		case SortFiles:
			return r.Files
		default:
			return r.Code
		}
	}
	sort.SliceStable(rows, func(i, j int) bool {
		if key != SortName {
			if a, b := metric(rows[i]), metric(rows[j]); a != b {
				return a > b // descending: biggest first
			}
		}
		return rows[i].Name < rows[j].Name
	})
	total := Row{Name: "SUM"}
	for _, r := range rows {
		total.Files += r.Files
		total.Add(r.Stats)
	}
	return Summary{Rows: rows, Total: total}
}

// WriteTable renders an aligned, cloc-style table: the name column is
// left-aligned and the numeric columns are right-aligned.
func WriteTable(w io.Writer, s Summary, firstCol string) error {
	width := len(firstCol)
	for _, r := range append(s.Rows, s.Total) {
		width = max(width, len(r.Name))
	}
	line := func(name string, cols ...any) {
		fmt.Fprintf(w, "%-*s %8v %10v %10v %10v\n", append([]any{width, name}, cols...)...)
	}
	rule := strings.Repeat("-", width+42)
	fmt.Fprintln(w, rule)
	line(firstCol, "files", "blank", "comment", "code")
	fmt.Fprintln(w, rule)
	for _, r := range s.Rows {
		line(r.Name, r.Files, r.Blank, r.Comment, r.Code)
	}
	fmt.Fprintln(w, rule)
	t := s.Total
	line(t.Name, t.Files, t.Blank, t.Comment, t.Code)
	_, err := fmt.Fprintln(w, rule)
	return err
}

// WriteJSON renders the summary as indented JSON.
func WriteJSON(w io.Writer, s Summary) error {
	enc := json.NewEncoder(w)
	enc.SetIndent("", "  ")
	return enc.Encode(s)
}

// WriteCSV renders a header row, one row per entry and a SUM row.
func WriteCSV(w io.Writer, s Summary, firstCol string) error {
	cw := csv.NewWriter(w)
	rec := func(r Row) []string {
		return []string{r.Name, strconv.Itoa(r.Files), strconv.Itoa(r.Blank), strconv.Itoa(r.Comment), strconv.Itoa(r.Code)}
	}
	_ = cw.Write([]string{firstCol, "files", "blank", "comment", "code"})
	for _, r := range s.Rows {
		_ = cw.Write(rec(r))
	}
	_ = cw.Write(rec(s.Total))
	cw.Flush()
	return cw.Error()
}

// WriteMarkdown renders a GitHub-flavoured Markdown table.
func WriteMarkdown(w io.Writer, s Summary, firstCol string) error {
	fmt.Fprintf(w, "| %s | files | blank | comment | code |\n", firstCol)
	fmt.Fprintln(w, "|:--|--:|--:|--:|--:|")
	for _, r := range s.Rows {
		fmt.Fprintf(w, "| %s | %d | %d | %d | %d |\n", r.Name, r.Files, r.Blank, r.Comment, r.Code)
	}
	t := s.Total
	_, err := fmt.Fprintf(w, "| **%s** | **%d** | **%d** | **%d** | **%d** |\n", t.Name, t.Files, t.Blank, t.Comment, t.Code)
	return err
}
