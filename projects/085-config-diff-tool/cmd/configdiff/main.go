// Command configdiff compares two JSON or YAML config files semantically.
//
//	configdiff [flags] OLD NEW
//
// Exit status follows diff(1): 0 if the configs are equivalent, 1 if they
// differ, 2 on usage or parse errors. That makes it a drop-in CI check, e.g.
// "fail the build if the rendered config drifted from the committed one".
package main

import (
	"errors"
	"flag"
	"fmt"
	"io"
	"os"
	"strings"

	"github.com/abubakaromar18/cs-projects/projects/085-config-diff-tool/internal/config"
	"github.com/abubakaromar18/cs-projects/projects/085-config-diff-tool/internal/diff"
	"github.com/abubakaromar18/cs-projects/projects/085-config-diff-tool/internal/report"
)

const (
	exitSame  = 0
	exitDiff  = 1
	exitError = 2
)

// multiFlag collects a repeatable string flag such as -ignore.
type multiFlag []string

func (m *multiFlag) String() string { return strings.Join(*m, ",") }
func (m *multiFlag) Set(v string) error {
	for _, part := range strings.Split(v, ",") {
		if part = strings.TrimSpace(part); part != "" {
			*m = append(*m, part)
		}
	}
	return nil
}

func main() {
	os.Exit(run(os.Args[1:], os.Stdin, os.Stdout, os.Stderr, isTerminal(os.Stdout)))
}

// run is main without the process-global side effects, so tests can drive it.
func run(args []string, stdin io.Reader, stdout, stderr io.Writer, tty bool) int {
	fs := flag.NewFlagSet("configdiff", flag.ContinueOnError)
	fs.SetOutput(stderr)
	var (
		output      = fs.String("o", "text", "output format: text or json")
		formatFlag  = fs.String("format", "auto", "input format for both files: auto, json or yaml")
		listKey     = fs.String("key", "", "match list items that are objects by this field (e.g. name)")
		ignoreOrder = fs.Bool("ignore-order", false, "compare lists as unordered multisets")
		colorFlag   = fs.String("color", "auto", "colourise text output: auto, always or never")
		quiet       = fs.Bool("q", false, "print nothing; only set the exit status")
		ignores     multiFlag
	)
	fs.Var(&ignores, "ignore", "path pattern to ignore (repeatable; * = one segment, ** = any)")
	fs.Usage = func() {
		fmt.Fprintln(stderr, "usage: configdiff [flags] OLD NEW   (use - for stdin)")
		fmt.Fprintln(stderr, "Semantically diff two JSON/YAML config files.")
		fmt.Fprintln(stderr, "\nflags:")
		fs.PrintDefaults()
		fmt.Fprintln(stderr, "\nexit status: 0 equal, 1 different, 2 error")
	}
	if err := fs.Parse(args); err != nil {
		if errors.Is(err, flag.ErrHelp) {
			return exitSame
		}
		return exitError
	}
	if fs.NArg() != 2 {
		fs.Usage()
		return exitError
	}
	oldName, newName := fs.Arg(0), fs.Arg(1)
	if oldName == "-" && newName == "-" {
		fmt.Fprintln(stderr, "configdiff: only one input can be stdin")
		return exitError
	}

	format, err := config.ParseFormat(*formatFlag)
	if err != nil {
		fmt.Fprintln(stderr, "configdiff:", err)
		return exitError
	}
	useColor, err := colorMode(*colorFlag, tty)
	if err != nil {
		fmt.Fprintln(stderr, "configdiff:", err)
		return exitError
	}
	if *output != "text" && *output != "json" {
		fmt.Fprintf(stderr, "configdiff: unknown output %q (want text or json)\n", *output)
		return exitError
	}

	oldTree, err := config.Load(oldName, format, stdin)
	if err != nil {
		fmt.Fprintln(stderr, "configdiff:", err)
		return exitError
	}
	newTree, err := config.Load(newName, format, stdin)
	if err != nil {
		fmt.Fprintln(stderr, "configdiff:", err)
		return exitError
	}

	changes := diff.Compare(oldTree, newTree, diff.Options{
		ListKey:     *listKey,
		IgnoreOrder: *ignoreOrder,
		Ignore:      diff.NewMatcher(ignores),
	})

	if !*quiet {
		if *output == "json" {
			err = report.JSON(stdout, oldName, newName, changes)
		} else {
			err = report.Text(stdout, oldName, newName, changes, useColor)
		}
		if err != nil {
			fmt.Fprintln(stderr, "configdiff:", err)
			return exitError
		}
	}
	if len(changes) > 0 {
		return exitDiff
	}
	return exitSame
}

// colorMode resolves -color, honouring the NO_COLOR convention in auto mode.
func colorMode(mode string, tty bool) (bool, error) {
	switch mode {
	case "always":
		return true, nil
	case "never":
		return false, nil
	case "auto":
		return tty && os.Getenv("NO_COLOR") == "", nil
	}
	return false, fmt.Errorf("unknown color mode %q (want auto, always or never)", mode)
}

func isTerminal(f *os.File) bool {
	st, err := f.Stat()
	return err == nil && st.Mode()&os.ModeCharDevice != 0
}
