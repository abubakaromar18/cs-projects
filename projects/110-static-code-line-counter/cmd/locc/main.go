// Command locc counts blank, comment and code lines in source trees,
// grouped by language — a small, dependency-free take on cloc.
//
//	locc [flags] [path ...]
package main

import (
	"flag"
	"fmt"
	"io"
	"os"
	"strings"
	"time"

	"github.com/abubakaromar18/cs-projects/projects/110-static-code-line-counter/internal/lang"
	"github.com/abubakaromar18/cs-projects/projects/110-static-code-line-counter/internal/report"
	"github.com/abubakaromar18/cs-projects/projects/110-static-code-line-counter/internal/walker"
)

func main() {
	os.Exit(run(os.Args[1:], os.Stdout, os.Stderr))
}

// listFlag collects a repeatable, comma-separated flag.
type listFlag []string

func (l *listFlag) String() string { return strings.Join(*l, ",") }
func (l *listFlag) Set(v string) error {
	for _, p := range strings.Split(v, ",") {
		if p = strings.TrimSpace(p); p != "" {
			*l = append(*l, p)
		}
	}
	return nil
}

// run is main without the process exit, so it can be tested end to end.
func run(args []string, stdout, stderr io.Writer) int {
	fs := flag.NewFlagSet("locc", flag.ContinueOnError)
	fs.SetOutput(stderr)
	var (
		format    = fs.String("format", "table", "output format: table, json, csv, md")
		byFile    = fs.Bool("by-file", false, "report one row per file instead of per language")
		sortBy    = fs.String("sort", "code", "sort rows by: code, comment, blank, files, name")
		workers   = fs.Int("workers", 0, "number of counting goroutines (default: number of CPUs)")
		maxSize   = fs.Int64("max-size", 10<<20, "skip files larger than this many bytes (0 = no limit)")
		keepDup   = fs.Bool("keep-duplicates", false, "count files with identical content more than once")
		hidden    = fs.Bool("hidden", false, "descend into hidden (dot) directories")
		noDefault = fs.Bool("no-default-excludes", false, "do not skip node_modules, vendor, .git, ...")
		verbose   = fs.Bool("v", false, "list skipped files and timing on stderr")
		showLangs = fs.Bool("languages", false, "list supported languages and exit")
		excludes  listFlag
		only      listFlag
	)
	fs.Var(&excludes, "exclude-dir", "extra directory names to skip (repeatable, comma-separated)")
	fs.Var(&only, "include-lang", "only count these languages (repeatable, comma-separated)")
	fs.Usage = func() {
		fmt.Fprintln(stderr, "usage: locc [flags] [path ...]")
		fs.PrintDefaults()
	}
	if err := fs.Parse(args); err != nil {
		return 2
	}

	if *showLangs {
		for _, n := range lang.Names() {
			l := lang.ByName(n)
			fmt.Fprintf(stdout, "%-12s %s\n", n, strings.Join(append(l.Extensions, l.Filenames...), " "))
		}
		return 0
	}

	switch *format {
	case "table", "json", "csv", "md":
	default:
		fmt.Fprintf(stderr, "locc: unknown format %q\n", *format)
		return 2
	}
	key := report.SortKey(*sortBy)
	switch key {
	case report.SortCode, report.SortComment, report.SortBlank, report.SortFiles, report.SortName:
	default:
		fmt.Fprintf(stderr, "locc: unknown sort key %q\n", *sortBy)
		return 2
	}
	for _, n := range only {
		if lang.ByName(n) == nil {
			fmt.Fprintf(stderr, "locc: unknown language %q (see -languages)\n", n)
			return 2
		}
	}

	paths := fs.Args()
	if len(paths) == 0 {
		paths = []string{"."}
	}
	for _, p := range paths {
		if _, err := os.Stat(p); err != nil {
			fmt.Fprintf(stderr, "locc: %v\n", err)
			return 1
		}
	}

	opt := walker.Options{
		ExcludeDirs:   excludes,
		IncludeLangs:  only,
		MaxFileSize:   *maxSize,
		Workers:       *workers,
		KeepDuplicate: *keepDup,
		FollowHidden:  *hidden,
	}
	if !*noDefault {
		opt.ExcludeDirs = append(opt.ExcludeDirs, walker.DefaultExcludeDirs...)
	}

	start := time.Now()
	res := walker.Walk(paths, opt)
	elapsed := time.Since(start)

	for _, e := range res.Errors {
		fmt.Fprintf(stderr, "locc: warning: %v\n", e)
	}
	if *verbose {
		for _, s := range res.Skipped {
			fmt.Fprintf(stderr, "skipped %s (%s)\n", s.Path, s.Reason)
		}
		fmt.Fprintf(stderr, "counted %d files, skipped %d in %s\n", len(res.Files), len(res.Skipped), elapsed.Round(time.Millisecond))
	}

	var sum report.Summary
	firstCol := "Language"
	if *byFile {
		sum, firstCol = report.ByFile(res.Files, key), "File"
	} else {
		sum = report.ByLanguage(res.Files, key)
	}

	var err error
	switch *format {
	case "json":
		err = report.WriteJSON(stdout, sum)
	case "csv":
		err = report.WriteCSV(stdout, sum, firstCol)
	case "md":
		err = report.WriteMarkdown(stdout, sum, firstCol)
	default:
		err = report.WriteTable(stdout, sum, firstCol)
	}
	if err != nil {
		fmt.Fprintf(stderr, "locc: %v\n", err)
		return 1
	}
	return 0
}
