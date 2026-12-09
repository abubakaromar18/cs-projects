// Package collatz implements the Collatz (3n+1) map and tools for studying
// the trajectories it produces.
//
// The Collatz map is
//
//	T(n) = n / 2      if n is even
//	T(n) = 3n + 1     if n is odd
//
// The (still unproven) Collatz conjecture states that iterating T from any
// positive integer eventually reaches 1. Every function here works on uint64
// and reports ErrOverflow rather than silently wrapping if a trajectory
// would exceed the 64-bit range.
package collatz

import (
	"errors"
	"math/bits"
)

// ErrOverflow is returned when 3n+1 does not fit in a uint64.
var ErrOverflow = errors.New("collatz: trajectory overflows uint64")

// ErrZero is returned for n == 0, which is outside the domain of the map.
var ErrZero = errors.New("collatz: n must be a positive integer")

// Next applies one step of the Collatz map. It detects overflow on the odd
// branch using math/bits so that callers never see a wrapped value.
func Next(n uint64) (uint64, error) {
	if n == 0 {
		return 0, ErrZero
	}
	if n&1 == 0 {
		return n >> 1, nil
	}
	hi, lo := bits.Mul64(n, 3)
	if hi != 0 {
		return 0, ErrOverflow
	}
	sum, carry := bits.Add64(lo, 1, 0)
	if carry != 0 {
		return 0, ErrOverflow
	}
	return sum, nil
}

// Sequence returns the full trajectory from n down to 1, inclusive of both
// endpoints. Sequence(1) is []uint64{1}.
func Sequence(n uint64) ([]uint64, error) {
	if n == 0 {
		return nil, ErrZero
	}
	seq := []uint64{n}
	for n != 1 {
		var err error
		if n, err = Next(n); err != nil {
			return seq, err
		}
		seq = append(seq, n)
	}
	return seq, nil
}

// Stats summarises a single trajectory.
type Stats struct {
	Start uint64 // the starting value n
	// Steps is the total stopping time: the number of applications of T
	// needed to reach 1.
	Steps int
	// StoppingTime is the number of steps until the trajectory first drops
	// below its starting value (0 for n == 1, by convention).
	StoppingTime int
	Peak         uint64 // the largest value reached
	PeakStep     int    // index at which Peak first occurs
	Odd          int    // number of 3n+1 steps
	Even         int    // number of n/2 steps
}

// Expansion is Peak / Start, a common measure of how "wild" a trajectory is.
func (s Stats) Expansion() float64 {
	return float64(s.Peak) / float64(s.Start)
}

// Analyze walks the trajectory of n without allocating the whole sequence.
func Analyze(n uint64) (Stats, error) {
	if n == 0 {
		return Stats{}, ErrZero
	}
	st := Stats{Start: n, Peak: n}
	stopped := n == 1
	cur := n
	for cur != 1 {
		if cur&1 == 1 {
			st.Odd++
		} else {
			st.Even++
		}
		next, err := Next(cur)
		if err != nil {
			return st, err
		}
		cur = next
		st.Steps++
		if cur > st.Peak {
			st.Peak, st.PeakStep = cur, st.Steps
		}
		if !stopped && cur < n {
			st.StoppingTime, stopped = st.Steps, true
		}
	}
	return st, nil
}
