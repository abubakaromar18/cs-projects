package metrics

import (
	"container/heap"
	"sort"
)

// Counter counts occurrences of string keys and can report the k most
// frequent ones.
type Counter map[string]uint64

// KV is one key with its count.
type KV struct {
	Key   string `json:"key"`
	Count uint64 `json:"count"`
}

// minHeap keeps the current best k items with the *smallest* at the root,
// so each new candidate is compared against the weakest member in O(1)
// and replaces it in O(log k). Overall TopK is O(n log k) instead of the
// O(n log n) of sorting everything.
type minHeap []KV

func (h minHeap) Len() int { return len(h) }
func (h minHeap) Less(i, j int) bool {
	if h[i].Count != h[j].Count {
		return h[i].Count < h[j].Count
	}
	return h[i].Key > h[j].Key // ties: alphabetically later is "smaller"
}
func (h minHeap) Swap(i, j int) { h[i], h[j] = h[j], h[i] }
func (h *minHeap) Push(x any)   { *h = append(*h, x.(KV)) }
func (h *minHeap) Pop() any {
	old := *h
	x := old[len(old)-1]
	*h = old[:len(old)-1]
	return x
}

// Merge adds other's counts into c.
func (c Counter) Merge(other Counter) {
	for k, v := range other {
		c[k] += v
	}
}

// TopK returns up to k entries ordered by count descending, then key
// ascending so output is deterministic.
func (c Counter) TopK(k int) []KV {
	if k <= 0 {
		return nil
	}
	h := make(minHeap, 0, k+1)
	for key, n := range c {
		item := KV{key, n}
		if h.Len() < k {
			heap.Push(&h, item)
		} else if less(h[0], item) {
			h[0] = item
			heap.Fix(&h, 0)
		}
	}
	out := []KV(h)
	sort.Slice(out, func(i, j int) bool { return less(out[j], out[i]) })
	return out
}

// less reports whether a ranks below b.
func less(a, b KV) bool {
	if a.Count != b.Count {
		return a.Count < b.Count
	}
	return a.Key > b.Key
}
