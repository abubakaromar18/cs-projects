// Package pipeline runs parsing and aggregation concurrently.
//
// Shape (fan-out / fan-in):
//
//	reader ──batches──▶ worker 1 ─┐
//	          (chan)   worker 2 ─┼─▶ merge ─▶ *metrics.Aggregator
//	                   worker N ─┘
//
// Lines are sent in batches rather than one at a time: a channel send
// costs on the order of 100ns, which would dominate the work of parsing a
// short line. Each worker owns a private Aggregator, so the hot path takes
// no locks at all; results are merged once at the end.
package pipeline

import (
	"bufio"
	"errors"
	"fmt"
	"io"
	"runtime"
	"sync"
	"time"

	"github.com/abubakaromar18/cs-projects/projects/144-log-analyzer/metrics"
	"github.com/abubakaromar18/cs-projects/projects/144-log-analyzer/parser"
)

// Options configures a run.
type Options struct {
	Workers    int           // <= 0 means runtime.NumCPU()
	BatchSize  int           // lines per batch; <= 0 means 1024
	BucketSize time.Duration // traffic time-series bucket
	// OnError, if set, is called (from worker goroutines, serialised by a
	// mutex) for each line that fails to parse. lineNo is 1-based.
	OnError func(lineNo int, line string, err error)
	// Filter, if set, drops entries for which it returns false.
	Filter func(parser.Entry) bool
}

type batch struct {
	firstLine int
	lines     []string
}

// maxLineLen bounds a single line; longer lines are reported as an error
// by bufio.Scanner rather than exhausting memory.
const maxLineLen = 1 << 20

// Run reads every line from r and returns the aggregated metrics.
func Run(r io.Reader, opt Options) (*metrics.Aggregator, error) {
	if opt.Workers <= 0 {
		opt.Workers = runtime.NumCPU()
	}
	if opt.BatchSize <= 0 {
		opt.BatchSize = 1024
	}

	batches := make(chan batch, opt.Workers*2) // small buffer smooths bursts
	results := make(chan *metrics.Aggregator, opt.Workers)
	var errMu sync.Mutex

	var wg sync.WaitGroup
	for w := 0; w < opt.Workers; w++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			agg := metrics.New(opt.BucketSize)
			for b := range batches {
				for i, line := range b.lines {
					e, err := parser.Parse(line)
					if errors.Is(err, parser.ErrEmpty) {
						continue
					}
					if err != nil {
						agg.AddError()
						if opt.OnError != nil {
							errMu.Lock()
							opt.OnError(b.firstLine+i, line, err)
							errMu.Unlock()
						}
						continue
					}
					if opt.Filter != nil && !opt.Filter(e) {
						continue
					}
					agg.Add(e)
				}
			}
			results <- agg
		}()
	}

	// Reader: runs in this goroutine so its error is easy to return.
	sc := bufio.NewScanner(r)
	sc.Buffer(make([]byte, 64*1024), maxLineLen)
	lineNo := 0
	cur := batch{firstLine: 1, lines: make([]string, 0, opt.BatchSize)}
	for sc.Scan() {
		lineNo++
		cur.lines = append(cur.lines, sc.Text())
		if len(cur.lines) == opt.BatchSize {
			batches <- cur
			cur = batch{firstLine: lineNo + 1, lines: make([]string, 0, opt.BatchSize)}
		}
	}
	if len(cur.lines) > 0 {
		batches <- cur
	}
	close(batches)
	readErr := sc.Err()

	// Close results once all workers have sent theirs.
	go func() { wg.Wait(); close(results) }()

	total := metrics.New(opt.BucketSize)
	for agg := range results {
		total.Merge(agg)
	}
	if readErr != nil {
		return total, fmt.Errorf("reading input after line %d: %w", lineNo, readErr)
	}
	return total, nil
}
