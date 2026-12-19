// Package store is a persistent key-value store built on a write-ahead log.
//
// Design:
//
//   - The live data set is an in-memory map (the "memtable").
//   - Every mutation is appended to wal.log *before* the memtable changes,
//     so an acknowledged write survives a crash.
//   - When the log grows past a threshold the store compacts: it writes the
//     whole memtable to snapshot.tmp, fsyncs, atomically renames it to
//     snapshot.db, fsyncs the directory, and finally truncates the log.
//   - Opening the store loads the snapshot, then replays the log on top.
//
// Crash safety of compaction relies on replay being idempotent: if we crash
// after the rename but before the log is truncated, replaying the old log
// over the new snapshot re-applies operations whose final effect is already
// in the snapshot, producing the same state.
package store

import (
	"bytes"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"sort"
	"sync"

	"github.com/abubakaromar18/cs-projects/projects/119-key-value-store/wal"
)

const (
	walName      = "wal.log"
	snapshotName = "snapshot.db"
	snapshotTmp  = "snapshot.tmp"
	lockName     = "LOCK"
)

// ErrNotFound is returned by Get for missing keys.
var ErrNotFound = errors.New("store: key not found")

// ErrClosed is returned by operations on a closed store.
var ErrClosed = errors.New("store: closed")

// Options tunes durability and compaction.
type Options struct {
	// Sync selects the fsync policy for log appends.
	Sync wal.SyncMode
	// CompactThreshold triggers automatic compaction once the log exceeds
	// this many bytes. Zero disables automatic compaction.
	CompactThreshold int64
}

// DefaultOptions are durable with a 4 MiB compaction threshold.
var DefaultOptions = Options{Sync: wal.SyncAlways, CompactThreshold: 4 << 20}

// Stats reports internal counters.
type Stats struct {
	Keys           int
	WALBytes       int64
	Compactions    int
	RecoveredOps   int
	TornTailOnOpen bool
}

// Store is safe for concurrent use.
type Store struct {
	mu     sync.RWMutex
	dir    string
	opts   Options
	data   map[string][]byte
	log    *wal.Writer
	lock   *os.File
	closed bool
	stats  Stats
}

// Open loads (or initialises) a store in dir.
func Open(dir string, opts Options) (*Store, error) {
	if err := os.MkdirAll(dir, 0o755); err != nil {
		return nil, err
	}
	lock, err := acquireLock(filepath.Join(dir, lockName))
	if err != nil {
		return nil, err
	}
	s := &Store{dir: dir, opts: opts, data: make(map[string][]byte), lock: lock}

	// A leftover temp snapshot means a compaction died before its rename;
	// the real snapshot plus the log are still authoritative.
	_ = os.Remove(filepath.Join(dir, snapshotTmp))

	apply := func(ops []wal.Op) error {
		for _, op := range ops {
			s.applyLocked(op)
		}
		return nil
	}
	snapRes, err := wal.ReplayFile(filepath.Join(dir, snapshotName), apply)
	if err != nil {
		lock.Close()
		return nil, fmt.Errorf("load snapshot: %w", err)
	}
	if snapRes.TornTail {
		// Snapshots are written to a temp file and renamed, so a torn
		// snapshot indicates real corruption rather than a crash.
		lock.Close()
		return nil, fmt.Errorf("snapshot %s is corrupt", snapshotName)
	}

	ops := 0
	res, err := wal.ReplayFile(filepath.Join(dir, walName), func(batch []wal.Op) error {
		ops += len(batch)
		return apply(batch)
	})
	if err != nil {
		lock.Close()
		return nil, fmt.Errorf("replay wal: %w", err)
	}
	s.stats.RecoveredOps = ops
	s.stats.TornTailOnOpen = res.TornTail

	// Reopen the log positioned after the last valid frame, discarding any
	// torn tail so new appends start on a clean boundary.
	s.log, err = wal.OpenWriter(filepath.Join(dir, walName), res.ValidBytes, opts.Sync)
	if err != nil {
		lock.Close()
		return nil, err
	}
	return s, nil
}

func (s *Store) applyLocked(op wal.Op) {
	switch op.Type {
	case wal.OpPut:
		s.data[string(op.Key)] = op.Value
	case wal.OpDelete:
		delete(s.data, string(op.Key))
	}
}

// Get returns a copy of the value for key.
func (s *Store) Get(key []byte) ([]byte, error) {
	s.mu.RLock()
	defer s.mu.RUnlock()
	if s.closed {
		return nil, ErrClosed
	}
	v, ok := s.data[string(key)]
	if !ok {
		return nil, ErrNotFound
	}
	return bytes.Clone(v), nil
}

// Put sets key to value.
func (s *Store) Put(key, value []byte) error {
	b := NewBatch()
	b.Put(key, value)
	return s.Write(b)
}

// Delete removes key. Deleting a missing key is not an error.
func (s *Store) Delete(key []byte) error {
	b := NewBatch()
	b.Delete(key)
	return s.Write(b)
}

// Batch groups mutations that are logged and applied atomically.
type Batch struct{ ops []wal.Op }

// NewBatch returns an empty batch.
func NewBatch() *Batch { return &Batch{} }

// Put queues a put. Key and value are copied.
func (b *Batch) Put(key, value []byte) {
	if value == nil {
		value = []byte{}
	}
	b.ops = append(b.ops, wal.Op{Type: wal.OpPut, Key: bytes.Clone(key), Value: bytes.Clone(value)})
}

// Delete queues a delete.
func (b *Batch) Delete(key []byte) {
	b.ops = append(b.ops, wal.Op{Type: wal.OpDelete, Key: bytes.Clone(key)})
}

// Len reports the number of queued ops.
func (b *Batch) Len() int { return len(b.ops) }

// Write durably logs then applies a batch.
func (s *Store) Write(b *Batch) error {
	if b.Len() == 0 {
		return nil
	}
	for _, op := range b.ops {
		if len(op.Key) == 0 {
			return errors.New("store: empty key")
		}
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	if s.closed {
		return ErrClosed
	}
	// Log first: if this fails the memtable is untouched.
	if err := s.log.Append(b.ops); err != nil {
		return fmt.Errorf("wal append: %w", err)
	}
	for _, op := range b.ops {
		s.applyLocked(op)
	}
	if s.opts.CompactThreshold > 0 && s.log.Size() >= s.opts.CompactThreshold {
		return s.compactLocked()
	}
	return nil
}

// Pair is a key/value returned by Scan.
type Pair struct {
	Key   []byte
	Value []byte
}

// Scan returns all pairs whose key starts with prefix, in key order.
// An empty prefix returns everything.
func (s *Store) Scan(prefix []byte) ([]Pair, error) {
	s.mu.RLock()
	defer s.mu.RUnlock()
	if s.closed {
		return nil, ErrClosed
	}
	keys := make([]string, 0, len(s.data))
	for k := range s.data {
		if bytes.HasPrefix([]byte(k), prefix) {
			keys = append(keys, k)
		}
	}
	sort.Strings(keys)
	out := make([]Pair, len(keys))
	for i, k := range keys {
		out[i] = Pair{Key: []byte(k), Value: bytes.Clone(s.data[k])}
	}
	return out, nil
}

// Len returns the number of live keys.
func (s *Store) Len() int {
	s.mu.RLock()
	defer s.mu.RUnlock()
	return len(s.data)
}

// Compact writes a snapshot and truncates the log.
func (s *Store) Compact() error {
	s.mu.Lock()
	defer s.mu.Unlock()
	if s.closed {
		return ErrClosed
	}
	return s.compactLocked()
}

func (s *Store) compactLocked() error {
	tmp := filepath.Join(s.dir, snapshotTmp)
	f, err := os.OpenFile(tmp, os.O_WRONLY|os.O_CREATE|os.O_TRUNC, 0o644)
	if err != nil {
		return err
	}
	// Write the snapshot as frames of puts, sorted for determinism and
	// chunked so no single frame gets huge.
	keys := make([]string, 0, len(s.data))
	for k := range s.data {
		keys = append(keys, k)
	}
	sort.Strings(keys)
	const chunk = 512
	for i := 0; i < len(keys); i += chunk {
		end := min(i+chunk, len(keys))
		ops := make([]wal.Op, 0, end-i)
		for _, k := range keys[i:end] {
			ops = append(ops, wal.Op{Type: wal.OpPut, Key: []byte(k), Value: s.data[k]})
		}
		if _, err := f.Write(wal.EncodeFrame(wal.EncodePayload(ops))); err != nil {
			f.Close()
			return err
		}
	}
	if err := f.Sync(); err != nil {
		f.Close()
		return err
	}
	if err := f.Close(); err != nil {
		return err
	}
	if err := os.Rename(tmp, filepath.Join(s.dir, snapshotName)); err != nil {
		return err
	}
	if err := syncDir(s.dir); err != nil {
		return err
	}
	// Only now is it safe to drop the log.
	if err := s.log.Reset(); err != nil {
		return err
	}
	s.stats.Compactions++
	return nil
}

// Stats returns a snapshot of internal counters.
func (s *Store) Stats() Stats {
	s.mu.RLock()
	defer s.mu.RUnlock()
	st := s.stats
	st.Keys = len(s.data)
	if s.log != nil {
		st.WALBytes = s.log.Size()
	}
	return st
}

// Close flushes the log and releases the directory lock.
func (s *Store) Close() error {
	s.mu.Lock()
	defer s.mu.Unlock()
	if s.closed {
		return nil
	}
	s.closed = true
	err := s.log.Close()
	releaseLock(s.lock)
	return err
}

func syncDir(dir string) error {
	d, err := os.Open(dir)
	if err != nil {
		return err
	}
	defer d.Close()
	return d.Sync()
}
