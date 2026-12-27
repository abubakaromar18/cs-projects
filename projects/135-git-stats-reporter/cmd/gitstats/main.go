// Command gitstats reports commit activity, top authors and file churn for a
// git repository by parsing `git log --numstat`.
//
//	gitstats [flags] [path ...]
//
// Paths, if given, restrict the analysis to those files or directories.
package main

import (
	"context"
	"errors"
	"flag"
	"fmt"
	"io"
	"os"
	"os/signal"
	"path"
	"strings"
	"time"

	"github.com/abubakaromar18/cs-projects/projects/135-git-stats-reporter/internal/gitlog"
	"github.com/abubakaromar18/cs-projects/projects/135-git-stats-reporter/internal/report"
	"github.com/abubakaromar18/cs-projects/projects/135-git-stats-reporter/internal/stats"
)

func main() {
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt)
	defer stop()
	if err := run(ctx, os.Args[1:], os.Stdin, os.Stdout); err != nil {
		if errors.Is(err, flag.ErrHelp) {
			os.Exit(0)
		}
		fmt.Fprintln(os.Stderr, "gitstats:", err)
		os.Exit(1)
	}
}

// run is main without the process-level side effects, so it can be tested.
func run(ctx context.Context, args []string, stdin io.Reader, stdout io.Writer) error {
	fs := flag.NewFlagSet("gitstats", flag.ContinueOnError)
	var (
		repo     = fs.String("repo", ".", "path to the git repository")
		since    = fs.String("since", "", `only commits after this date (e.g. "2024-01-01", "6 months ago")`)
		until    = fs.String("until", "", "only commits before this date")
		rev      = fs.String("rev", "", "revision or range to analyze (default HEAD)")
		author   = fs.String("author", "", "only commits whose author name or email contains this (case-insensitive)")
		format   = fs.String("format", "text", "output format: text, markdown or json")
		top      = fs.Int("top", 10, "number of authors and files to list")
		width    = fs.Int("width", 30, "histogram bar width")
		tz       = fs.String("tz", "Local", `time zone for day/hour buckets, e.g. "UTC" or "America/Chicago"`)
		merges   = fs.Bool("merges", false, "include merge commits")
		max      = fs.Int("n", 0, "limit to the N most recent commits (0 = all)")
		exclude  = fs.String("exclude", "", `comma-separated globs of paths to ignore, e.g. "*.lock,package-lock.json,vendor/*"`)
		fromFile = fs.String("input", "", `read pre-generated "git log" output from this file ("-" for stdin) instead of running git`)
	)
	fs.Usage = func() {
		fmt.Fprintf(fs.Output(), "Usage: gitstats [flags] [path ...]\n\nFlags:\n")
		fs.PrintDefaults()
		fmt.Fprintf(fs.Output(), "\nTo produce input for -input:\n  git log --numstat %q > log.txt\n", gitlog.Format)
	}
	if err := fs.Parse(args); err != nil {
		return err
	}

	loc, err := time.LoadLocation(*tz)
	if err != nil {
		return fmt.Errorf("bad -tz: %w", err)
	}

	var commits []gitlog.Commit
	if *fromFile != "" {
		var r io.Reader = stdin
		if *fromFile != "-" {
			f, err := os.Open(*fromFile)
			if err != nil {
				return err
			}
			defer f.Close()
			r = f
		}
		commits, err = gitlog.Parse(r)
	} else {
		commits, err = gitlog.Read(ctx, gitlog.Options{
			RepoDir: *repo, Since: *since, Until: *until, Rev: *rev,
			Paths: fs.Args(), NoMerges: !*merges, MaxCommits: *max,
		})
	}
	if err != nil {
		return err
	}
	commits = filterAuthor(commits, *author)
	commits = excludePaths(commits, splitList(*exclude))

	rep := stats.Compute(commits, stats.Options{Location: loc})
	ropt := report.Options{Top: *top, BarWidth: *width}
	switch strings.ToLower(*format) {
	case "text", "txt":
		return report.Text(stdout, rep, ropt)
	case "md", "markdown":
		return report.Markdown(stdout, rep, ropt)
	case "json":
		return report.JSON(stdout, rep, ropt)
	default:
		return fmt.Errorf("unknown -format %q (want text, markdown or json)", *format)
	}
}

// filterAuthor keeps commits whose author name or email contains needle.
// We filter here rather than with git's --author so the same filter also
// applies to -input files.
func filterAuthor(cs []gitlog.Commit, needle string) []gitlog.Commit {
	needle = strings.ToLower(strings.TrimSpace(needle))
	if needle == "" {
		return cs
	}
	out := cs[:0:0]
	for _, c := range cs {
		if strings.Contains(strings.ToLower(c.Author), needle) || strings.Contains(strings.ToLower(c.Email), needle) {
			out = append(out, c)
		}
	}
	return out
}

// excludePaths drops file changes matching any glob. A glob is tried against
// both the full path and the base name, so "*.lock" matches "a/b/c.lock".
// Commits keep their header even if every file is excluded: they still count
// as activity, they just contribute no lines.
func excludePaths(cs []gitlog.Commit, globs []string) []gitlog.Commit {
	if len(globs) == 0 {
		return cs
	}
	for i := range cs {
		kept := cs[i].Files[:0:0]
		for _, f := range cs[i].Files {
			if !matchAny(f.Path, globs) {
				kept = append(kept, f)
			}
		}
		cs[i].Files = kept
	}
	return cs
}

func matchAny(p string, globs []string) bool {
	for _, g := range globs {
		if ok, _ := path.Match(g, p); ok {
			return true
		}
		if ok, _ := path.Match(g, path.Base(p)); ok {
			return true
		}
		// "dir/*" style globs should also cover nested files: "dir/**".
		if strings.HasSuffix(g, "/*") && strings.HasPrefix(p, strings.TrimSuffix(g, "*")) {
			return true
		}
	}
	return false
}

func splitList(s string) []string {
	var out []string
	for _, part := range strings.Split(s, ",") {
		if part = strings.TrimSpace(part); part != "" {
			out = append(out, part)
		}
	}
	return out
}
