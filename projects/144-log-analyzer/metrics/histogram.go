package metrics

import (
	"math"
	"time"
)

// Histogram is a log-linear latency histogram.
//
// Storing every duration and sorting gives exact percentiles but costs
// O(n) memory. Instead we count samples in buckets whose widths grow
// geometrically: bucket i covers [base·γ^i, base·γ^(i+1)) with γ = 2^(1/8).
// Any value is therefore reported with at most ~9% relative error, memory
// is constant (a few hundred counters cover 1µs to hours), and two
// histograms merge by adding counts — which is what lets the concurrent
// pipeline combine per-worker results cheaply.
type Histogram struct {
	counts []uint64
	n      uint64
	sum    time.Duration
	min    time.Duration
	max    time.Duration
}

const (
	histBase       = time.Microsecond
	subBuckets     = 8 // buckets per power of two
	histBucketsMax = 40 * subBuckets
)

// NewHistogram returns an empty histogram.
func NewHistogram() *Histogram {
	return &Histogram{counts: make([]uint64, histBucketsMax), min: math.MaxInt64}
}

func bucketFor(d time.Duration) int {
	if d < histBase {
		return 0
	}
	i := int(math.Log2(float64(d)/float64(histBase)) * subBuckets)
	if i >= histBucketsMax {
		i = histBucketsMax - 1
	}
	return i
}

// bucketMid returns a representative value for bucket i: the geometric
// midpoint of its bounds, which minimises worst-case relative error.
func bucketMid(i int) time.Duration {
	lo := float64(histBase) * math.Pow(2, float64(i)/subBuckets)
	hi := float64(histBase) * math.Pow(2, float64(i+1)/subBuckets)
	return time.Duration(math.Sqrt(lo * hi))
}

// Record adds one sample.
func (h *Histogram) Record(d time.Duration) {
	h.counts[bucketFor(d)]++
	h.n++
	h.sum += d
	if d < h.min {
		h.min = d
	}
	if d > h.max {
		h.max = d
	}
}

// Merge adds all of other's samples into h.
func (h *Histogram) Merge(other *Histogram) {
	for i, c := range other.counts {
		h.counts[i] += c
	}
	h.n += other.n
	h.sum += other.sum
	if other.min < h.min {
		h.min = other.min
	}
	if other.max > h.max {
		h.max = other.max
	}
}

// Count is the number of samples recorded.
func (h *Histogram) Count() uint64 { return h.n }

// Mean is the exact arithmetic mean (we keep the true sum).
func (h *Histogram) Mean() time.Duration {
	if h.n == 0 {
		return 0
	}
	return h.sum / time.Duration(h.n)
}

// Min and Max are exact.
func (h *Histogram) Min() time.Duration {
	if h.n == 0 {
		return 0
	}
	return h.min
}

func (h *Histogram) Max() time.Duration { return h.max }

// Quantile returns an approximation of the q-th quantile (0 ≤ q ≤ 1),
// clamped to the exact observed [min, max] range.
func (h *Histogram) Quantile(q float64) time.Duration {
	if h.n == 0 {
		return 0
	}
	if q <= 0 {
		return h.min
	}
	if q >= 1 {
		return h.max
	}
	// Rank of the target sample, 1-based (nearest-rank method).
	rank := uint64(math.Ceil(q * float64(h.n)))
	var seen uint64
	for i, c := range h.counts {
		seen += c
		if seen >= rank {
			v := bucketMid(i)
			if v < h.min {
				v = h.min
			}
			if v > h.max {
				v = h.max
			}
			return v
		}
	}
	return h.max
}
