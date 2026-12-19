package store

import (
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"sync"
	"testing"

	"github.com/abubakaromar18/cs-projects/projects/119-key-value-store/wal"
)

var testOpts = Options{Sync: wal.SyncNone}

func mustOpen(t *testing.T, dir string, opts Options) *Store {
	t.Helper()
	s, err := Open(dir, opts)
	if err != nil {
		t.Fatal(err)
	}
	return s
}

func mustGet(t *testing.T, s *Store, k, want string) {
	t.Helper()
	v, err := s.Get([]byte(k))
	if err != nil {
		t.Fatalf("get %q: %v", k, err)
	}
	if string(v) != want {
		t.Fatalf("get %q = %q want %q", k, v, want)
	}
}

func TestBasicCRUD(t *testing.T) {
	s := mustOpen(t, t.TempDir(), testOpts)
	defer s.Close()
	s.Put([]byte("a"), []byte("1"))
	mustGet(t, s, "a", "1")
	s.Put([]byte("a"), []byte("2"))
	mustGet(t, s, "a", "2")
	s.Delete([]byte("a"))
	if _, err := s.Get([]byte("a")); !errors.Is(err, ErrNotFound) {
		t.Fatalf("want ErrNotFound, got %v", err)
	}
	if err := s.Put(nil, []byte("x")); err == nil {
		t.Fatal("empty key should be rejected")
	}
}

func TestPersistAcrossReopen(t *testing.T) {
	dir := t.TempDir()
	s := mustOpen(t, dir, testOpts)
	for i := 0; i < 100; i++ {
		s.Put([]byte(fmt.Sprintf("k%03d", i)), []byte(fmt.Sprint(i)))
	}
	s.Delete([]byte("k050"))
	s.Close()

	s = mustOpen(t, dir, testOpts)
	defer s.Close()
	if s.Len() != 99 {
		t.Fatalf("len=%d", s.Len())
	}
	mustGet(t, s, "k042", "42")
	if _, err := s.Get([]byte("k050")); !errors.Is(err, ErrNotFound) {
		t.Fatal("deleted key resurrected")
	}
	if s.Stats().RecoveredOps != 101 {
		t.Fatalf("recovered=%d", s.Stats().RecoveredOps)
	}
}

func TestBatchAtomicity(t *testing.T) {
	dir := t.TempDir()
	s := mustOpen(t, dir, testOpts)
	b := NewBatch()
	b.Put([]byte("from"), []byte("90"))
	b.Put([]byte("to"), []byte("110"))
	b.Delete([]byte("pending"))
	if err := s.Write(b); err != nil {
		t.Fatal(err)
	}
	s.Close()

	// Chop one byte off the log: the whole batch frame is now torn, so
	// neither put may survive.
	walPath := filepath.Join(dir, walName)
	data, _ := os.ReadFile(walPath)
	os.WriteFile(walPath, data[:len(data)-1], 0o644)

	s = mustOpen(t, dir, testOpts)
	defer s.Close()
	if s.Len() != 0 {
		t.Fatalf("partial batch applied: %d keys", s.Len())
	}
	if !s.Stats().TornTailOnOpen {
		t.Fatal("torn tail not reported")
	}
}

func TestCrashRecoveryKeepsPrefix(t *testing.T) {
	dir := t.TempDir()
	s := mustOpen(t, dir, testOpts)
	s.Put([]byte("a"), []byte("1"))
	s.Put([]byte("b"), []byte("2"))
	s.Close()
	walPath := filepath.Join(dir, walName)
	f, _ := os.OpenFile(walPath, os.O_APPEND|os.O_WRONLY, 0)
	f.Write([]byte{0xde, 0xad, 0xbe, 0xef, 0x10}) // half-written frame
	f.Close()

	s = mustOpen(t, dir, testOpts)
	mustGet(t, s, "a", "1")
	mustGet(t, s, "b", "2")
	s.Put([]byte("c"), []byte("3")) // appends after the truncated tail
	s.Close()

	s = mustOpen(t, dir, testOpts)
	defer s.Close()
	mustGet(t, s, "c", "3")
	if s.Stats().TornTailOnOpen {
		t.Fatal("tail should have been repaired")
	}
}

func TestCompaction(t *testing.T) {
	dir := t.TempDir()
	s := mustOpen(t, dir, testOpts)
	for i := 0; i < 1000; i++ {
		s.Put([]byte("hot"), []byte(fmt.Sprint(i))) // same key, many versions
	}
	s.Put([]byte("cold"), []byte("c"))
	before := s.Stats().WALBytes
	if err := s.Compact(); err != nil {
		t.Fatal(err)
	}
	if s.Stats().WALBytes != 0 || before == 0 {
		t.Fatalf("wal not truncated: before=%d after=%d", before, s.Stats().WALBytes)
	}
	s.Put([]byte("after"), []byte("x"))
	s.Close()

	snap, _ := os.Stat(filepath.Join(dir, snapshotName))
	if snap.Size() >= before {
		t.Fatalf("snapshot (%d) not smaller than log (%d)", snap.Size(), before)
	}
	s = mustOpen(t, dir, testOpts)
	defer s.Close()
	mustGet(t, s, "hot", "999")
	mustGet(t, s, "cold", "c")
	mustGet(t, s, "after", "x")
}

func TestAutoCompaction(t *testing.T) {
	dir := t.TempDir()
	s := mustOpen(t, dir, Options{Sync: wal.SyncNone, CompactThreshold: 1024})
	for i := 0; i < 500; i++ {
		s.Put([]byte(fmt.Sprintf("k%d", i%10)), []byte("some-value"))
	}
	st := s.Stats()
	if st.Compactions == 0 || st.WALBytes >= 1024 {
		t.Fatalf("auto compaction did not run: %+v", st)
	}
	s.Close()
	s = mustOpen(t, dir, testOpts)
	defer s.Close()
	if s.Len() != 10 {
		t.Fatalf("len=%d", s.Len())
	}
}

// Simulates a crash after the snapshot rename but before the log reset:
// replaying the stale log over the snapshot must be idempotent.
func TestCrashBetweenSnapshotAndLogReset(t *testing.T) {
	dir := t.TempDir()
	s := mustOpen(t, dir, testOpts)
	s.Put([]byte("x"), []byte("1"))
	s.Put([]byte("x"), []byte("2"))
	s.Put([]byte("y"), []byte("gone"))
	s.Delete([]byte("y"))
	s.Close()
	oldLog, _ := os.ReadFile(filepath.Join(dir, walName))

	s = mustOpen(t, dir, testOpts)
	s.Compact()
	s.Close()
	os.WriteFile(filepath.Join(dir, walName), oldLog, 0o644) // "un-truncate"
	os.WriteFile(filepath.Join(dir, snapshotTmp), []byte("junk"), 0o644)

	s = mustOpen(t, dir, testOpts)
	defer s.Close()
	mustGet(t, s, "x", "2")
	if s.Len() != 1 {
		t.Fatalf("len=%d", s.Len())
	}
	if _, err := os.Stat(filepath.Join(dir, snapshotTmp)); !os.IsNotExist(err) {
		t.Fatal("stale temp snapshot not cleaned up")
	}
}

func TestCorruptSnapshotRefusesToOpen(t *testing.T) {
	dir := t.TempDir()
	s := mustOpen(t, dir, testOpts)
	s.Put([]byte("a"), []byte("1"))
	s.Compact()
	s.Close()
	p := filepath.Join(dir, snapshotName)
	data, _ := os.ReadFile(p)
	data[len(data)-1] ^= 0xFF
	os.WriteFile(p, data, 0o644)
	if _, err := Open(dir, testOpts); err == nil {
		t.Fatal("expected error on corrupt snapshot")
	}
}

func TestScanOrderAndPrefix(t *testing.T) {
	s := mustOpen(t, t.TempDir(), testOpts)
	defer s.Close()
	for _, k := range []string{"user:3", "user:1", "order:9", "user:2"} {
		s.Put([]byte(k), []byte("v"))
	}
	pairs, _ := s.Scan([]byte("user:"))
	got := ""
	for _, p := range pairs {
		got += string(p.Key) + ","
	}
	if got != "user:1,user:2,user:3," {
		t.Fatalf("scan = %s", got)
	}
	all, _ := s.Scan(nil)
	if len(all) != 4 {
		t.Fatalf("all=%d", len(all))
	}
}

func TestReturnedValuesAreCopies(t *testing.T) {
	s := mustOpen(t, t.TempDir(), testOpts)
	defer s.Close()
	val := []byte("abc")
	s.Put([]byte("k"), val)
	val[0] = 'X'
	got, _ := s.Get([]byte("k"))
	got[1] = 'Y'
	mustGet(t, s, "k", "abc")
}

func TestDirectoryLock(t *testing.T) {
	dir := t.TempDir()
	s := mustOpen(t, dir, testOpts)
	if _, err := Open(dir, testOpts); !errors.Is(err, ErrLocked) {
		t.Fatalf("want ErrLocked, got %v", err)
	}
	s.Close()
	s2 := mustOpen(t, dir, testOpts)
	s2.Close()
}

func TestClosedStore(t *testing.T) {
	s := mustOpen(t, t.TempDir(), testOpts)
	s.Close()
	if err := s.Put([]byte("a"), []byte("b")); !errors.Is(err, ErrClosed) {
		t.Fatalf("got %v", err)
	}
	if _, err := s.Get([]byte("a")); !errors.Is(err, ErrClosed) {
		t.Fatalf("got %v", err)
	}
}

func TestConcurrentAccess(t *testing.T) {
	dir := t.TempDir()
	s := mustOpen(t, dir, Options{Sync: wal.SyncNone, CompactThreshold: 4096})
	var wg sync.WaitGroup
	for w := 0; w < 8; w++ {
		wg.Add(1)
		go func(w int) {
			defer wg.Done()
			for i := 0; i < 200; i++ {
				k := []byte(fmt.Sprintf("w%d-%d", w, i))
				if err := s.Put(k, []byte("v")); err != nil {
					t.Error(err)
					return
				}
				s.Get(k)
				if i%50 == 0 {
					s.Scan([]byte(fmt.Sprintf("w%d-", w)))
				}
			}
		}(w)
	}
	wg.Wait()
	s.Close()
	s = mustOpen(t, dir, testOpts)
	defer s.Close()
	if s.Len() != 1600 {
		t.Fatalf("len=%d", s.Len())
	}
}

func BenchmarkPutNoSync(b *testing.B) {
	s, _ := Open(b.TempDir(), Options{Sync: wal.SyncNone})
	defer s.Close()
	val := make([]byte, 100)
	b.ResetTimer()
	for i := 0; i < b.N; i++ {
		s.Put([]byte(fmt.Sprintf("key-%d", i)), val)
	}
}
