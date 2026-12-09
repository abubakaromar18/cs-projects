package collatz

import (
	"errors"
	"math"
	"slices"
	"testing"
)

func TestNext(t *testing.T) {
	cases := map[uint64]uint64{1: 4, 2: 1, 3: 10, 10: 5, 27: 82}
	for in, want := range cases {
		got, err := Next(in)
		if err != nil || got != want {
			t.Errorf("Next(%d) = %d, %v; want %d", in, got, err, want)
		}
	}
	if _, err := Next(0); !errors.Is(err, ErrZero) {
		t.Errorf("Next(0) err = %v; want ErrZero", err)
	}
	// Largest odd value whose 3n+1 still fits, and the first that doesn't.
	ok := uint64(math.MaxUint64-1) / 3
	if ok%2 == 0 {
		ok--
	}
	if _, err := Next(ok); err != nil {
		t.Errorf("Next(%d) unexpected err %v", ok, err)
	}
	if _, err := Next(ok + 2); !errors.Is(err, ErrOverflow) {
		t.Errorf("Next(%d) err = %v; want ErrOverflow", ok+2, err)
	}
}

func TestSequence(t *testing.T) {
	got, err := Sequence(6)
	if err != nil {
		t.Fatal(err)
	}
	want := []uint64{6, 3, 10, 5, 16, 8, 4, 2, 1}
	if !slices.Equal(got, want) {
		t.Errorf("Sequence(6) = %v; want %v", got, want)
	}
	if one, _ := Sequence(1); !slices.Equal(one, []uint64{1}) {
		t.Errorf("Sequence(1) = %v", one)
	}
}

func TestAnalyzeKnownValues(t *testing.T) {
	// 27 is the classic example: 111 steps, peak 9232 (OEIS A006577, A025586).
	st, err := Analyze(27)
	if err != nil {
		t.Fatal(err)
	}
	if st.Steps != 111 || st.Peak != 9232 {
		t.Errorf("Analyze(27) steps=%d peak=%d; want 111, 9232", st.Steps, st.Peak)
	}
	if st.Odd+st.Even != st.Steps {
		t.Errorf("odd+even = %d; want %d", st.Odd+st.Even, st.Steps)
	}
	if st.Odd != 41 || st.Even != 70 {
		t.Errorf("odd/even = %d/%d; want 41/70", st.Odd, st.Even)
	}
	// Stopping time of 27 is 96 (OEIS A126241 / Wikipedia).
	if st.StoppingTime != 96 {
		t.Errorf("StoppingTime(27) = %d; want 96", st.StoppingTime)
	}
	seq, _ := Sequence(27)
	if seq[st.PeakStep] != st.Peak {
		t.Errorf("PeakStep %d points at %d, not peak", st.PeakStep, seq[st.PeakStep])
	}
}

func TestAnalyzeMatchesSequence(t *testing.T) {
	for n := uint64(1); n <= 2000; n++ {
		st, err := Analyze(n)
		if err != nil {
			t.Fatal(err)
		}
		seq, _ := Sequence(n)
		if st.Steps != len(seq)-1 {
			t.Fatalf("n=%d steps %d vs len %d", n, st.Steps, len(seq)-1)
		}
		if st.Peak != slices.Max(seq) {
			t.Fatalf("n=%d peak mismatch", n)
		}
	}
}

func TestStepCounterMatchesAnalyze(t *testing.T) {
	sc := NewStepCounter(500)
	// Query in a scrambled order so the cache is exercised from both sides.
	for _, n := range []uint64{97, 1, 27, 871, 3, 6171, 2, 77031, 500, 499} {
		got, err := sc.Steps(n)
		if err != nil {
			t.Fatal(err)
		}
		st, _ := Analyze(n)
		if got != st.Steps {
			t.Errorf("Steps(%d) = %d; want %d", n, got, st.Steps)
		}
		// Ask again: the memoized answer must be identical.
		if again, _ := sc.Steps(n); again != got {
			t.Errorf("Steps(%d) second call = %d; want %d", n, again, got)
		}
	}
}

func TestScan(t *testing.T) {
	res, err := Scan(1, 10000, 4)
	if err != nil {
		t.Fatal(err)
	}
	if len(res.Steps) != 10000 {
		t.Fatalf("len(Steps) = %d", len(res.Steps))
	}
	// Under 10,000 the longest trajectory starts at 6171 (261 steps).
	if res.MaxSteps.Start != 6171 || res.MaxSteps.Steps != 261 {
		t.Errorf("MaxSteps = %d (%d steps); want 6171 (261)", res.MaxSteps.Start, res.MaxSteps.Steps)
	}
	// Cross-check the highest peak against a brute-force search.
	var bestN, bestP uint64
	for n := uint64(1); n <= 10000; n++ {
		st, _ := Analyze(n)
		if st.Peak > bestP {
			bestN, bestP = n, st.Peak
		}
	}
	if res.MaxPeak.Start != bestN || res.MaxPeak.Peak != bestP {
		t.Errorf("MaxPeak = %d/%d; want %d/%d", res.MaxPeak.Start, res.MaxPeak.Peak, bestN, bestP)
	}
	// Delay records (OEIS A006877) start 1, 2, 3, 6, 7, 9, 18, 25, 27, 54, 73, 97.
	wantRec := []uint64{1, 2, 3, 6, 7, 9, 18, 25, 27, 54, 73, 97}
	for i, w := range wantRec {
		if res.DelayRecords[i].N != w {
			t.Errorf("DelayRecords[%d] = %d; want %d", i, res.DelayRecords[i].N, w)
		}
	}
}

func TestScanWorkerCountsAgree(t *testing.T) {
	a, err := Scan(500, 3000, 1)
	if err != nil {
		t.Fatal(err)
	}
	b, err := Scan(500, 3000, 7)
	if err != nil {
		t.Fatal(err)
	}
	if !slices.Equal(a.Steps, b.Steps) || a.MeanSteps != b.MeanSteps {
		t.Error("results differ between 1 and 7 workers")
	}
}

func TestScanErrors(t *testing.T) {
	if _, err := Scan(0, 5, 1); !errors.Is(err, ErrZero) {
		t.Errorf("Scan(0,5) err = %v", err)
	}
	if _, err := Scan(10, 5, 1); err == nil {
		t.Error("Scan(10,5) expected error")
	}
}

func BenchmarkScan100k(b *testing.B) {
	for i := 0; i < b.N; i++ {
		if _, err := Scan(1, 100_000, 0); err != nil {
			b.Fatal(err)
		}
	}
}
