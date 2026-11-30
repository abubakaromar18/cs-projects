// Command secheaders audits the HTTP security headers of a site you own or
// are authorised to test, or of a saved header dump.
//
//	secheaders https://localhost:8443
//	secheaders -follow -json https://my-site.example
//	curl -sI https://my-site.example | secheaders -file -
//
// Exit codes: 0 ok, 1 usage/fetch error, 2 score below -fail-under.
package main

import (
	"context"
	"flag"
	"fmt"
	"io"
	"os"
	"time"

	"github.com/abubakaromar18/cs-projects/projects/082-security-headers-checker/internal/audit"
	"github.com/abubakaromar18/cs-projects/projects/082-security-headers-checker/internal/fetch"
	"github.com/abubakaromar18/cs-projects/projects/082-security-headers-checker/internal/report"
)

func main() {
	os.Exit(run(os.Args[1:], os.Stdin, os.Stdout, os.Stderr))
}

// run holds all CLI logic so it can be tested without spawning a process.
func run(args []string, stdin io.Reader, stdout, stderr io.Writer) int {
	fs := flag.NewFlagSet("secheaders", flag.ContinueOnError)
	fs.SetOutput(stderr)
	var (
		file      = fs.String("file", "", "audit a saved raw header dump instead of fetching (- for stdin)")
		assumeTLS = fs.Bool("https", true, "with -file: treat the dump as an HTTPS response")
		follow    = fs.Bool("follow", false, "follow redirects and audit the final response")
		timeout   = fs.Duration("timeout", 10*time.Second, "request timeout")
		asJSON    = fs.Bool("json", false, "emit JSON instead of text")
		noColor   = fs.Bool("no-color", false, "disable ANSI colours")
		failUnder = fs.Int("fail-under", 0, "exit with status 2 if the score is below this value (for CI)")
	)
	fs.Usage = func() {
		fmt.Fprintln(stderr, "usage: secheaders [flags] <url>\n       secheaders [flags] -file <dump|->")
		fs.PrintDefaults()
	}
	if err := fs.Parse(args); err != nil {
		return 1
	}

	var (
		resp *fetch.Response
		err  error
	)
	switch {
	case *file != "":
		resp, err = readDump(*file, stdin)
		if err == nil {
			resp.HTTPS = *assumeTLS
			resp.URL = *file
		}
	case fs.NArg() == 1:
		ctx, cancel := context.WithTimeout(context.Background(), *timeout)
		defer cancel()
		resp, err = fetch.URL(ctx, fs.Arg(0), fetch.Options{Timeout: *timeout, FollowRedirects: *follow})
	default:
		fs.Usage()
		return 1
	}
	if err != nil {
		fmt.Fprintln(stderr, "error:", err)
		return 1
	}

	result := audit.Run(audit.Input{Headers: resp.Headers, HTTPS: resp.HTTPS})
	meta := report.Meta{Target: resp.URL, StatusCode: resp.StatusCode, HTTPS: resp.HTTPS, Redirects: resp.Redirects}
	if *asJSON {
		err = report.JSON(stdout, meta, result)
	} else {
		err = report.Text(stdout, meta, result, !*noColor && isTerminal(stdout))
	}
	if err != nil {
		fmt.Fprintln(stderr, "error:", err)
		return 1
	}
	if result.Score < *failUnder {
		fmt.Fprintf(stderr, "score %d is below threshold %d\n", result.Score, *failUnder)
		return 2
	}
	return 0
}

func readDump(path string, stdin io.Reader) (*fetch.Response, error) {
	if path == "-" {
		return fetch.ParseRaw(stdin)
	}
	f, err := os.Open(path)
	if err != nil {
		return nil, err
	}
	defer f.Close()
	return fetch.ParseRaw(f)
}

// isTerminal reports whether w is a character device (a TTY), so colour codes
// are not written into pipes or files.
func isTerminal(w io.Writer) bool {
	f, ok := w.(*os.File)
	if !ok {
		return false
	}
	info, err := f.Stat()
	return err == nil && info.Mode()&os.ModeCharDevice != 0
}
