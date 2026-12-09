// Command collatz explores Collatz (3n+1) trajectories from the terminal.
//
// Usage:
//
//	collatz seq   [-chart] [-log] N
//	collatz stats N
//	collatz range [-workers K] [-top T] [-hist B] LO HI
//	collatz svg   [-o FILE] [-log] N
package main

import (
	"errors"
	"flag"
	"fmt"
	"io"
	"os"
	"sort"
	"strconv"
	"strings"

	"github.com/abubakaromar18/cs-projects/projects/100-collatz-explorer/internal/chart"
	"github.com/abubakaromar18/cs-projects/projects/100-collatz-explorer/internal/collatz"
)

const usage = `collatz — explore the 3n+1 problem

Commands:
  seq   [-chart] [-log] N            print the trajectory of N (optionally plotted)
  stats N                            summary statistics for one starting value
  range [-workers K] [-top T] [-hist B] LO HI
                                     scan every start in [LO, HI] in parallel
  svg   [-o FILE] [-log] N           write the trajectory of N as an SVG chart
`

func main() {
	if err := run(os.Args[1:], os.Stdout); err != nil {
		fmt.Fprintln(os.Stderr, "error:", err)
		os.Exit(1)
	}
}

// run is separated from main so tests can drive the CLI end-to-end.
func run(args []string, out io.Writer) error {
	if len(args) == 0 {
		fmt.Fprint(out, usage)
		return errors.New("missing command")
	}
	cmd, rest := args[0], args[1:]
	switch cmd {
	case "seq":
		return cmdSeq(rest, out)
	case "stats":
		return cmdStats(rest, out)
	case "range":
		return cmdRange(rest, out)
	case "svg":
		return cmdSVG(rest, out)
	case "help", "-h", "--help":
		fmt.Fprint(out, usage)
		return nil
	default:
		return fmt.Errorf("unknown command %q (try 'collatz help')", cmd)
	}
}

func parseN(s string) (uint64, error) {
	n, err := strconv.ParseUint(strings.ReplaceAll(s, "_", ""), 10, 64)
	if err != nil || n == 0 {
		return 0, fmt.Errorf("%q is not a positive integer", s)
	}
	return n, nil
}

func newFlags(name string, out io.Writer) *flag.FlagSet {
	fs := flag.NewFlagSet(name, flag.ContinueOnError)
	fs.SetOutput(out)
	return fs
}

func cmdSeq(args []string, out io.Writer) error {
	fs := newFlags("seq", out)
	plot := fs.Bool("chart", false, "draw a terminal chart instead of listing values")
	logY := fs.Bool("log", false, "use a log10 y axis for the chart")
	width := fs.Int("width", 72, "chart width in columns")
	height := fs.Int("height", 16, "chart height in rows")
	if err := fs.Parse(args); err != nil {
		return err
	}
	if fs.NArg() != 1 {
		return errors.New("seq needs exactly one N")
	}
	n, err := parseN(fs.Arg(0))
	if err != nil {
		return err
	}
	seq, err := collatz.Sequence(n)
	if err != nil {
		return err
	}
	if *plot {
		fmt.Fprintf(out, "Trajectory of %d (%d steps)\n", n, len(seq)-1)
		fmt.Fprint(out, chart.Line(seq, *width, *height, *logY))
		return nil
	}
	parts := make([]string, len(seq))
	for i, v := range seq {
		parts[i] = strconv.FormatUint(v, 10)
	}
	fmt.Fprintln(out, strings.Join(parts, " → "))
	return nil
}

func cmdStats(args []string, out io.Writer) error {
	if len(args) != 1 {
		return errors.New("stats needs exactly one N")
	}
	n, err := parseN(args[0])
	if err != nil {
		return err
	}
	st, err := collatz.Analyze(n)
	if err != nil {
		return err
	}
	printStats(out, st)
	return nil
}

func printStats(out io.Writer, st collatz.Stats) {
	fmt.Fprintf(out, "start           %d\n", st.Start)
	fmt.Fprintf(out, "total steps     %d\n", st.Steps)
	fmt.Fprintf(out, "stopping time   %d\n", st.StoppingTime)
	fmt.Fprintf(out, "peak            %d (at step %d, %.1f× start)\n", st.Peak, st.PeakStep, st.Expansion())
	fmt.Fprintf(out, "odd / even      %d / %d\n", st.Odd, st.Even)
}

func cmdRange(args []string, out io.Writer) error {
	fs := newFlags("range", out)
	workers := fs.Int("workers", 0, "goroutines to use (0 = GOMAXPROCS)")
	top := fs.Int("top", 5, "how many longest trajectories to list")
	bins := fs.Int("hist", 12, "histogram bins for step counts (0 = none)")
	if err := fs.Parse(args); err != nil {
		return err
	}
	if fs.NArg() != 2 {
		return errors.New("range needs LO and HI")
	}
	lo, err := parseN(fs.Arg(0))
	if err != nil {
		return err
	}
	hi, err := parseN(fs.Arg(1))
	if err != nil {
		return err
	}
	res, err := collatz.Scan(lo, hi, *workers)
	if err != nil {
		return err
	}

	fmt.Fprintf(out, "Scanned %d starting values in [%d, %d]\n", hi-lo+1, lo, hi)
	fmt.Fprintf(out, "mean steps      %.2f\n", res.MeanSteps)
	fmt.Fprintf(out, "most steps      %d (%d steps)\n", res.MaxSteps.Start, res.MaxSteps.Steps)
	fmt.Fprintf(out, "highest peak    %d (peak %d)\n", res.MaxPeak.Start, res.MaxPeak.Peak)

	if *top > 0 {
		idx := make([]int, len(res.Steps))
		for i := range idx {
			idx[i] = i
		}
		sort.SliceStable(idx, func(a, b int) bool { return res.Steps[idx[a]] > res.Steps[idx[b]] })
		fmt.Fprintf(out, "\nTop %d by steps:\n", min(*top, len(idx)))
		for _, i := range idx[:min(*top, len(idx))] {
			fmt.Fprintf(out, "  %-12d %d\n", res.Lo+uint64(i), res.Steps[i])
		}
	}

	fmt.Fprintf(out, "\nDelay records:  %s\n", formatRecords(res.DelayRecords))
	fmt.Fprintf(out, "Path records:   %s\n", formatRecords(res.PathRecords))

	if *bins > 0 {
		fmt.Fprintln(out, "\nDistribution of total steps:")
		fmt.Fprint(out, chart.Histogram(res.Steps, *bins, 40))
	}
	return nil
}

func formatRecords(rs []collatz.Record) string {
	parts := make([]string, len(rs))
	for i, r := range rs {
		parts[i] = strconv.FormatUint(r.N, 10)
	}
	return strings.Join(parts, ", ")
}

func cmdSVG(args []string, out io.Writer) error {
	fs := newFlags("svg", out)
	file := fs.String("o", "", "output file (default: collatz-N.svg)")
	logY := fs.Bool("log", false, "use a log10 y axis")
	if err := fs.Parse(args); err != nil {
		return err
	}
	if fs.NArg() != 1 {
		return errors.New("svg needs exactly one N")
	}
	n, err := parseN(fs.Arg(0))
	if err != nil {
		return err
	}
	seq, err := collatz.Sequence(n)
	if err != nil {
		return err
	}
	path := *file
	if path == "" {
		path = fmt.Sprintf("collatz-%d.svg", n)
	}
	title := fmt.Sprintf("Collatz trajectory of %d — %d steps, peak %d", n, len(seq)-1, maxOf(seq))
	if err := os.WriteFile(path, []byte(chart.SVG(seq, title, 900, 420, *logY)), 0o644); err != nil {
		return err
	}
	fmt.Fprintf(out, "wrote %s\n", path)
	return nil
}

func maxOf(s []uint64) uint64 {
	m := s[0]
	for _, v := range s {
		m = max(m, v)
	}
	return m
}
