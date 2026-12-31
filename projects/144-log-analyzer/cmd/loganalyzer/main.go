// Command loganalyzer summarises web-server access logs.
//
//	loganalyzer [flags] [file ...]
//
// With no files (or "-") it reads standard input, so it composes with
// other tools:  zcat access.log.*.gz | loganalyzer -json
package main

import (
	"flag"
	"fmt"
	"io"
	"os"
	"strings"
	"time"

	"github.com/abubakaromar18/cs-projects/projects/144-log-analyzer/parser"
	"github.com/abubakaromar18/cs-projects/projects/144-log-analyzer/pipeline"
	"github.com/abubakaromar18/cs-projects/projects/144-log-analyzer/report"
)

func main() {
	os.Exit(run(os.Args[1:], os.Stdin, os.Stdout, os.Stderr))
}

// run is main without the process-global side effects, so it can be tested.
func run(args []string, stdin io.Reader, stdout, stderr io.Writer) int {
	fs := flag.NewFlagSet("loganalyzer", flag.ContinueOnError)
	fs.SetOutput(stderr)
	asJSON := fs.Bool("json", false, "emit JSON instead of a text report")
	top := fs.Int("top", 10, "how many entries to show in each top-N list")
	workers := fs.Int("workers", 0, "parser goroutines (0 = number of CPUs)")
	bucket := fs.Duration("bucket", time.Hour, "time-series bucket size (0 disables)")
	verbose := fs.Bool("v", false, "print each unparseable line to stderr")
	status := fs.String("status", "", "only count these status classes, e.g. 4,5 or 2")
	pathPrefix := fs.String("path", "", "only count requests whose path starts with this prefix")
	fs.Usage = func() {
		fmt.Fprintln(stderr, "usage: loganalyzer [flags] [file ...]")
		fs.PrintDefaults()
	}
	if err := fs.Parse(args); err != nil {
		return 2
	}

	filter, err := buildFilter(*status, *pathPrefix)
	if err != nil {
		fmt.Fprintln(stderr, "loganalyzer:", err)
		return 2
	}

	// Concatenate all inputs into one stream.
	var readers []io.Reader
	var closers []io.Closer
	defer func() {
		for _, c := range closers {
			c.Close()
		}
	}()
	files := fs.Args()
	if len(files) == 0 {
		files = []string{"-"}
	}
	for _, name := range files {
		if name == "-" {
			readers = append(readers, stdin)
			continue
		}
		f, err := os.Open(name)
		if err != nil {
			fmt.Fprintln(stderr, "loganalyzer:", err)
			return 1
		}
		closers = append(closers, f)
		// A trailing newline guards against a last line without one being
		// glued to the first line of the next file.
		readers = append(readers, f, strings.NewReader("\n"))
	}

	opt := pipeline.Options{Workers: *workers, BucketSize: *bucket, Filter: filter}
	if *verbose {
		opt.OnError = func(n int, line string, err error) {
			fmt.Fprintf(stderr, "line %d: %v: %s\n", n, err, line)
		}
	}
	agg, err := pipeline.Run(io.MultiReader(readers...), opt)
	if err != nil {
		fmt.Fprintln(stderr, "loganalyzer:", err)
		return 1
	}

	sum := report.Summarize(agg, *top)
	if *asJSON {
		err = report.WriteJSON(stdout, sum)
	} else {
		err = report.WriteText(stdout, sum)
	}
	if err != nil {
		fmt.Fprintln(stderr, "loganalyzer:", err)
		return 1
	}
	return 0
}

// buildFilter turns the -status and -path flags into a predicate.
func buildFilter(status, prefix string) (func(parser.Entry) bool, error) {
	var classes [6]bool
	any := false
	if status != "" {
		for _, s := range strings.Split(status, ",") {
			s = strings.TrimSuffix(strings.TrimSpace(s), "xx")
			if len(s) != 1 || s[0] < '1' || s[0] > '5' {
				return nil, fmt.Errorf("bad -status value %q (want e.g. 4,5)", s)
			}
			classes[s[0]-'0'] = true
			any = true
		}
	}
	if !any && prefix == "" {
		return nil, nil
	}
	return func(e parser.Entry) bool {
		if any && !classes[e.Status/100] {
			return false
		}
		return strings.HasPrefix(e.Path, prefix)
	}, nil
}
