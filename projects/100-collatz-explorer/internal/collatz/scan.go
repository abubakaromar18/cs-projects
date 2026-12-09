package collatz

import (
	"fmt"
	"runtime"
	"sync"
)

// StepCounter computes total stopping times with memoization. Values below
// the cache limit are remembered, so later queries whose trajectories pass
// through an already-solved number finish early. It is not safe for
// concurrent use; Scan gives each worker its own counter.
type StepCounter struct {
	cache []int32 // cache[n] = steps(n); 0 means "unknown" (except n=1)
	path  []uint64
}

// NewStepCounter creates a counter that memoizes results for n < limit.
func NewStepCounter(limit uint64) *StepCounter {
	if limit < 2 {
		limit = 2
	}
	return &StepCounter{cache: make([]int32, limit)}
}

// Steps returns the total stopping time of n.
//
// The trajectory is walked until it hits 1 or a cached value; then the
// recorded path is unwound backwards, filling in the cache along the way.
func (c *StepCounter) Steps(n uint64) (int, error) {
	if n == 0 {
		return 0, ErrZero
	}
	c.path = c.path[:0]
	cur := n
	base := 0
	for cur != 1 {
		if cur < uint64(len(c.cache)) && c.cache[cur] != 0 {
			base = int(c.cache[cur])
			break
		}
		c.path = append(c.path, cur)
		next, err := Next(cur)
		if err != nil {
			return 0, err
		}
		cur = next
	}
	// Unwind: the last element of path is one step from cur.
	for i := len(c.path) - 1; i >= 0; i-- {
		base++
		if v := c.path[i]; v < uint64(len(c.cache)) {
			c.cache[v] = int32(base)
		}
	}
	return base, nil
}

// Record is a value that set a new record within a scanned range.
type Record struct {
	N     uint64
	Value uint64 // steps for delay records, peak for path records
}

// RangeResult aggregates statistics over an interval [Lo, Hi].
type RangeResult struct {
	Lo, Hi       uint64
	Steps        []int // Steps[i] is the total stopping time of Lo+i
	MaxSteps     Stats // the trajectory with the most steps
	MaxPeak      Stats // the trajectory reaching the highest value
	MeanSteps    float64
	DelayRecords []Record // n whose step count beats every smaller n in range
	PathRecords  []Record // n whose peak beats every smaller n in range
}

// Scan analyses every integer in [lo, hi] using a pool of goroutines. The
// range is split into contiguous chunks; each worker owns a memoizing
// StepCounter so no locking is needed on the hot path. Pass workers <= 0 to
// use GOMAXPROCS.
func Scan(lo, hi uint64, workers int) (*RangeResult, error) {
	if lo == 0 {
		return nil, ErrZero
	}
	if hi < lo {
		return nil, fmt.Errorf("collatz: empty range [%d, %d]", lo, hi)
	}
	count := hi - lo + 1
	if count > 50_000_000 {
		return nil, fmt.Errorf("collatz: range of %d values is too large (max 50,000,000)", count)
	}
	if workers <= 0 {
		workers = runtime.GOMAXPROCS(0)
	}
	if uint64(workers) > count {
		workers = int(count)
	}

	steps := make([]int, count)
	peaks := make([]uint64, count)
	cacheLimit := min(hi+1, 1<<22) // cap memory at ~16 MiB per worker

	chunk := (count + uint64(workers) - 1) / uint64(workers)
	var wg sync.WaitGroup
	errs := make([]error, workers)
	for w := 0; w < workers; w++ {
		start := uint64(w) * chunk
		end := min(start+chunk, count)
		if start >= end {
			continue
		}
		wg.Add(1)
		go func(w int, start, end uint64) {
			defer wg.Done()
			sc := NewStepCounter(cacheLimit)
			for i := start; i < end; i++ {
				n := lo + i
				s, err := sc.Steps(n)
				if err != nil {
					errs[w] = fmt.Errorf("n=%d: %w", n, err)
					return
				}
				steps[i] = s
				p, err := peak(n)
				if err != nil {
					errs[w] = fmt.Errorf("n=%d: %w", n, err)
					return
				}
				peaks[i] = p
			}
		}(w, start, end)
	}
	wg.Wait()
	for _, err := range errs {
		if err != nil {
			return nil, err
		}
	}

	// Sequential pass for records and aggregates (cheap compared to above).
	res := &RangeResult{Lo: lo, Hi: hi, Steps: steps}
	var total float64
	bestSteps, bestPeak := -1, uint64(0)
	var bestStepsN, bestPeakN uint64
	for i, s := range steps {
		n := lo + uint64(i)
		total += float64(s)
		if s > bestSteps {
			bestSteps, bestStepsN = s, n
			res.DelayRecords = append(res.DelayRecords, Record{N: n, Value: uint64(s)})
		}
		if peaks[i] > bestPeak {
			bestPeak, bestPeakN = peaks[i], n
			res.PathRecords = append(res.PathRecords, Record{N: n, Value: peaks[i]})
		}
	}
	res.MeanSteps = total / float64(count)
	var err error
	if res.MaxSteps, err = Analyze(bestStepsN); err != nil {
		return nil, err
	}
	if res.MaxPeak, err = Analyze(bestPeakN); err != nil {
		return nil, err
	}
	return res, nil
}

// peak returns the maximum value on n's trajectory. It walks all the way to
// 1 rather than stopping early, because shortcuts based on smaller starting
// values would quietly assume the conjecture itself.
func peak(n uint64) (uint64, error) {
	p := n
	for n != 1 {
		var err error
		if n, err = Next(n); err != nil {
			return 0, err
		}
		if n > p {
			p = n
		}
	}
	return p, nil
}
