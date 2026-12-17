/**
 * Binary min-heap of integer ids in [0, capacity) that supports decrease-key.
 *
 * A plain heap cannot find an entry to update it, so many Dijkstra versions push
 * duplicates and skip stale ones later. Here `slot` records where each id sits,
 * which makes `contains` O(1) and an update O(log n), and keeps at most one entry per id.
 *
 * Entries are ordered by priority, then by tie-breaker.
 */
export class IndexedHeap {
  private readonly heap: number[] = [];
  private readonly slot: Int32Array;
  private readonly priority: Float64Array;
  private readonly tie: Float64Array;

  constructor(capacity: number) {
    this.slot = new Int32Array(capacity).fill(-1);
    this.priority = new Float64Array(capacity);
    this.tie = new Float64Array(capacity);
  }

  get size(): number {
    return this.heap.length;
  }

  contains(id: number): boolean {
    return this.slot[id] !== -1;
  }

  /** Inserts an id, or changes its priority if it is already present. */
  set(id: number, priority: number, tie = 0): void {
    this.priority[id] = priority;
    this.tie[id] = tie;
    if (!this.contains(id)) {
      this.slot[id] = this.heap.length;
      this.heap.push(id);
    }
    // Only one of these moves the entry; the other returns immediately.
    this.siftUp(this.slot[id]!);
    this.siftDown(this.slot[id]!);
  }

  /** Removes and returns the id with the lowest priority. */
  pop(): number | undefined {
    const top = this.heap[0];
    if (top === undefined) return undefined;
    const last = this.heap.pop()!;
    this.slot[top] = -1;
    if (last !== top) {
      this.place(last, 0);
      this.siftDown(0);
    }
    return top;
  }

  private before(a: number, b: number): boolean {
    const difference = this.priority[a]! - this.priority[b]!;
    return difference < 0 || (difference === 0 && this.tie[a]! < this.tie[b]!);
  }

  private place(id: number, at: number): void {
    this.heap[at] = id;
    this.slot[id] = at;
  }

  private siftUp(at: number): void {
    const id = this.heap[at]!;
    while (at > 0) {
      const parent = (at - 1) >> 1;
      if (!this.before(id, this.heap[parent]!)) break;
      this.place(this.heap[parent]!, at);
      at = parent;
    }
    this.place(id, at);
  }

  private siftDown(at: number): void {
    const id = this.heap[at]!;
    for (;;) {
      let child = 2 * at + 1;
      if (child >= this.heap.length) break;
      if (child + 1 < this.heap.length && this.before(this.heap[child + 1]!, this.heap[child]!)) child++;
      if (!this.before(this.heap[child]!, id)) break;
      this.place(this.heap[child]!, at);
      at = child;
    }
    this.place(id, at);
  }
}
