package wal

import (
	"bytes"
	"os"
	"path/filepath"
	"testing"
)

func TestPayloadRoundTrip(t *testing.T) {
	in := []Op{
		{Type: OpPut, Key: []byte("a"), Value: []byte("1")},
		{Type: OpDelete, Key: []byte("b")},
		{Type: OpPut, Key: []byte("empty"), Value: []byte{}},
		{Type: OpPut, Key: bytes.Repeat([]byte("k"), 300), Value: bytes.Repeat([]byte("v"), 70000)},
	}
	out, err := DecodePayload(EncodePayload(in))
	if err != nil {
		t.Fatal(err)
	}
	if len(out) != len(in) {
		t.Fatalf("got %d ops, want %d", len(out), len(in))
	}
	for i := range in {
		if out[i].Type != in[i].Type || !bytes.Equal(out[i].Key, in[i].Key) || !bytes.Equal(out[i].Value, in[i].Value) {
			t.Errorf("op %d mismatch", i)
		}
	}
}

func TestDecodeRejectsGarbage(t *testing.T) {
	for _, p := range [][]byte{{9}, {1, 5, 'a'}, {1, 1, 'a', 10}} {
		if _, err := DecodePayload(p); err == nil {
			t.Errorf("expected error for %v", p)
		}
	}
}

func writeLog(t *testing.T, path string, n int) {
	t.Helper()
	w, err := OpenWriter(path, 0, SyncNone)
	if err != nil {
		t.Fatal(err)
	}
	for i := 0; i < n; i++ {
		if err := w.Append([]Op{{Type: OpPut, Key: []byte{byte('a' + i)}, Value: []byte("x")}}); err != nil {
			t.Fatal(err)
		}
	}
	if err := w.Close(); err != nil {
		t.Fatal(err)
	}
}

func TestReplayAll(t *testing.T) {
	path := filepath.Join(t.TempDir(), "wal.log")
	writeLog(t, path, 5)
	count := 0
	res, err := ReplayFile(path, func(ops []Op) error { count += len(ops); return nil })
	if err != nil {
		t.Fatal(err)
	}
	fi, _ := os.Stat(path)
	if count != 5 || res.Frames != 5 || res.TornTail || res.ValidBytes != fi.Size() {
		t.Fatalf("unexpected result %+v count=%d size=%d", res, count, fi.Size())
	}
}

// Every possible truncation point must yield a clean prefix of the frames.
func TestReplayTruncatedAtEveryByte(t *testing.T) {
	dir := t.TempDir()
	path := filepath.Join(dir, "wal.log")
	writeLog(t, path, 3)
	full, _ := os.ReadFile(path)
	frameLen := len(full) / 3
	for cut := 0; cut <= len(full); cut++ {
		p := filepath.Join(dir, "cut.log")
		os.WriteFile(p, full[:cut], 0o644)
		res, err := ReplayFile(p, func([]Op) error { return nil })
		if err != nil {
			t.Fatal(err)
		}
		wantFrames := cut / frameLen
		if res.Frames != wantFrames {
			t.Fatalf("cut=%d: frames=%d want %d", cut, res.Frames, wantFrames)
		}
		if res.TornTail != (cut%frameLen != 0) {
			t.Fatalf("cut=%d: tornTail=%v", cut, res.TornTail)
		}
	}
}

func TestReplayStopsAtCorruption(t *testing.T) {
	path := filepath.Join(t.TempDir(), "wal.log")
	writeLog(t, path, 3)
	data, _ := os.ReadFile(path)
	frameLen := len(data) / 3
	data[frameLen+headerSize] ^= 0xFF // flip a payload byte in frame 2
	os.WriteFile(path, data, 0o644)
	res, _ := ReplayFile(path, func([]Op) error { return nil })
	if res.Frames != 1 || !res.TornTail || res.ValidBytes != int64(frameLen) {
		t.Fatalf("unexpected %+v", res)
	}
}

func TestOpenWriterTruncatesTail(t *testing.T) {
	path := filepath.Join(t.TempDir(), "wal.log")
	writeLog(t, path, 2)
	f, _ := os.OpenFile(path, os.O_APPEND|os.O_WRONLY, 0)
	f.Write([]byte{1, 2, 3}) // garbage
	f.Close()
	res, _ := ReplayFile(path, func([]Op) error { return nil })
	w, err := OpenWriter(path, res.ValidBytes, SyncNone)
	if err != nil {
		t.Fatal(err)
	}
	w.Append([]Op{{Type: OpDelete, Key: []byte("z")}})
	w.Close()
	res, _ = ReplayFile(path, func([]Op) error { return nil })
	if res.Frames != 3 || res.TornTail {
		t.Fatalf("unexpected %+v", res)
	}
}

func TestMissingFileIsEmpty(t *testing.T) {
	res, err := ReplayFile(filepath.Join(t.TempDir(), "nope"), func([]Op) error { return nil })
	if err != nil || res.Frames != 0 {
		t.Fatalf("got %+v %v", res, err)
	}
}
