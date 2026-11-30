// Package report renders an audit result as human-readable text or JSON.
package report

import (
	"encoding/json"
	"fmt"
	"io"
	"strings"

	"github.com/abubakaromar18/cs-projects/projects/082-security-headers-checker/internal/audit"
)

// Meta describes what was audited.
type Meta struct {
	Target     string   `json:"target"`
	StatusCode int      `json:"status_code,omitempty"`
	HTTPS      bool     `json:"https"`
	Redirects  []string `json:"redirects,omitempty"`
}

// ANSI colour codes, used only when colour is enabled.
const (
	reset  = "\033[0m"
	bold   = "\033[1m"
	red    = "\033[31m"
	yellow = "\033[33m"
	green  = "\033[32m"
	cyan   = "\033[36m"
)

func statusColor(s audit.Status) string {
	switch s {
	case audit.Pass:
		return green
	case audit.Warn:
		return yellow
	case audit.Fail:
		return red
	default:
		return cyan
	}
}

func gradeColor(g string) string {
	switch g[0] {
	case 'A':
		return green
	case 'B', 'C':
		return yellow
	default:
		return red
	}
}

// Text writes a formatted report. Long header values are truncated so the
// output stays readable in a terminal.
func Text(w io.Writer, m Meta, r audit.Result, color bool) error {
	c := func(code, s string) string {
		if !color {
			return s
		}
		return code + s + reset
	}

	var b strings.Builder
	fmt.Fprintf(&b, "%s %s\n", c(bold, "Security headers for"), m.Target)
	if m.StatusCode != 0 {
		fmt.Fprintf(&b, "HTTP status: %d   TLS: %v\n", m.StatusCode, m.HTTPS)
	}
	for i, hop := range m.Redirects {
		fmt.Fprintf(&b, "  redirect %d -> %s\n", i+1, hop)
	}
	b.WriteString(strings.Repeat("-", 72) + "\n")

	for _, f := range r.Findings {
		tag := fmt.Sprintf("[%s]", f.Status)
		points := ""
		if f.Max > 0 {
			points = fmt.Sprintf(" (%d/%d)", f.Earned, f.Max)
		} else if f.Earned < 0 {
			points = fmt.Sprintf(" (%d)", f.Earned)
		}
		fmt.Fprintf(&b, "%s %s%s\n", c(statusColor(f.Status), tag), c(bold, f.Header), points)
		fmt.Fprintf(&b, "       %s\n", f.Message)
		if f.Value != "" {
			fmt.Fprintf(&b, "       value: %s\n", truncate(f.Value, 90))
		}
	}

	b.WriteString(strings.Repeat("-", 72) + "\n")
	n := r.Counts()
	fmt.Fprintf(&b, "Score: %d/100   Grade: %s   (%d pass, %d warn, %d fail, %d info)\n",
		r.Score, c(gradeColor(r.Grade), r.Grade), n[audit.Pass], n[audit.Warn], n[audit.Fail], n[audit.Info])

	_, err := io.WriteString(w, b.String())
	return err
}

// JSON writes the report as indented JSON for use in scripts or CI.
func JSON(w io.Writer, m Meta, r audit.Result) error {
	enc := json.NewEncoder(w)
	enc.SetIndent("", "  ")
	return enc.Encode(struct {
		Meta
		audit.Result
	}{m, r})
}

func truncate(s string, n int) string {
	if len(s) <= n {
		return s
	}
	return s[:n-3] + "..."
}
