// Package wal implements an append-only write-ahead log.
//
// Every mutation is encoded as a self-describing, checksummed frame and
// appended to the log before it is applied in memory. On restart the log is
// replayed to rebuild state. Because a crash can interrupt a write halfway,
// the reader treats a short or corrupt frame at the tail as the end of the
// log and reports the offset of the last good byte so the caller can
// truncate the garbage away.
//
// Frame layout (little-endian):
//
//	+----------+----------+----------------------+
//	| CRC32 4B | Len 4B   | Payload (Len bytes)  |
//	+----------+----------+----------------------+
//
// The CRC (Castagnoli) covers the payload only. A payload holds one or more
// operations, which is how batches are made atomic: either the whole frame
// is valid and every op in it is applied, or none are.
//
// Operation layout inside a payload:
//
//	op(1B) | uvarint keyLen | key | uvarint valLen | value
package wal

import (
	"bufio"
	"encoding/binary"
	"errors"
	"fmt"
	"hash/crc32"
	"io"
	"os"
)

// OpType identifies the kind of mutation stored in a record.
type OpType byte

const (
	OpPut    OpType = 1
	OpDelete OpType = 2
)

// MaxFrameSize bounds a single frame so a corrupt length field cannot make
// the reader allocate gigabytes.
const MaxFrameSize = 64 << 20 // 64 MiB

const headerSize = 8

var crcTable = crc32.MakeTable(crc32.Castagnoli)

// ErrCorrupt is returned (wrapped) when a frame fails validation.
var ErrCorrupt = errors.New("wal: corrupt frame")

// Op is a single mutation.
type Op struct {
	Type  OpType
	Key   []byte
	Value []byte // nil for deletes
}

// SyncMode controls how aggressively appends are flushed to stable storage.
type SyncMode int

const (
	// SyncAlways fsyncs after every append: durable, slower.
	SyncAlways SyncMode = iota
	// SyncNone leaves flushing to the OS: fast, may lose recent writes on
	// power loss (but never corrupts earlier ones).
	SyncNone
)

// EncodePayload serialises a group of ops into a frame payload.
func EncodePayload(ops []Op) []byte {
	size := 0
	for _, op := range ops {
		size += 1 + 2*binary.MaxVarintLen64 + len(op.Key) + len(op.Value)
	}
	buf := make([]byte, 0, size)
	for _, op := range ops {
		buf = append(buf, byte(op.Type))
		buf = binary.AppendUvarint(buf, uint64(len(op.Key)))
		buf = append(buf, op.Key...)
		buf = binary.AppendUvarint(buf, uint64(len(op.Value)))
		buf = append(buf, op.Value...)
	}
	return buf
}

// DecodePayload parses a frame payload back into ops.
func DecodePayload(p []byte) ([]Op, error) {
	var ops []Op
	for len(p) > 0 {
		t := OpType(p[0])
		if t != OpPut && t != OpDelete {
			return nil, fmt.Errorf("%w: unknown op type %d", ErrCorrupt, t)
		}
		p = p[1:]
		key, rest, err := readBytes(p)
		if err != nil {
			return nil, err
		}
		val, rest, err := readBytes(rest)
		if err != nil {
			return nil, err
		}
		p = rest
		op := Op{Type: t, Key: key}
		if t == OpPut {
			op.Value = val
		}
		ops = append(ops, op)
	}
	return ops, nil
}

// readBytes reads a uvarint length prefix followed by that many bytes.
// The returned slice is a copy so callers may retain it.
func readBytes(p []byte) ([]byte, []byte, error) {
	n, w := binary.Uvarint(p)
	if w <= 0 || n > uint64(len(p)-w) {
		return nil, nil, fmt.Errorf("%w: bad length", ErrCorrupt)
	}
	p = p[w:]
	out := make([]byte, n)
	copy(out, p[:n])
	return out, p[n:], nil
}

// EncodeFrame wraps a payload with its checksum and length header.
func EncodeFrame(payload []byte) []byte {
	frame := make([]byte, headerSize+len(payload))
	binary.LittleEndian.PutUint32(frame[0:4], crc32.Checksum(payload, crcTable))
	binary.LittleEndian.PutUint32(frame[4:8], uint32(len(payload)))
	copy(frame[headerSize:], payload)
	return frame
}

// Writer appends frames to a log file.
type Writer struct {
	f    *os.File
	mode SyncMode
	size int64
}

// OpenWriter opens (or creates) the log at path for appending. The file is
// positioned at offset, which should be the end of the last valid frame as
// reported by Replay; anything after it is truncated.
func OpenWriter(path string, offset int64, mode SyncMode) (*Writer, error) {
	f, err := os.OpenFile(path, os.O_RDWR|os.O_CREATE, 0o644)
	if err != nil {
		return nil, err
	}
	if err := f.Truncate(offset); err != nil {
		f.Close()
		return nil, err
	}
	if _, err := f.Seek(offset, io.SeekStart); err != nil {
		f.Close()
		return nil, err
	}
	return &Writer{f: f, mode: mode, size: offset}, nil
}

// Append writes ops as a single atomic frame.
func (w *Writer) Append(ops []Op) error {
	payload := EncodePayload(ops)
	if len(payload) > MaxFrameSize {
		return fmt.Errorf("wal: frame of %d bytes exceeds limit", len(payload))
	}
	frame := EncodeFrame(payload)
	if _, err := w.f.Write(frame); err != nil {
		return err
	}
	w.size += int64(len(frame))
	if w.mode == SyncAlways {
		return w.f.Sync()
	}
	return nil
}

// Size returns the current length of the log in bytes.
func (w *Writer) Size() int64 { return w.size }

// Sync forces buffered data to stable storage.
func (w *Writer) Sync() error { return w.f.Sync() }

// Reset truncates the log to zero length (used after a snapshot).
func (w *Writer) Reset() error {
	if err := w.f.Truncate(0); err != nil {
		return err
	}
	if _, err := w.f.Seek(0, io.SeekStart); err != nil {
		return err
	}
	w.size = 0
	return w.f.Sync()
}

// Close syncs and closes the underlying file.
func (w *Writer) Close() error {
	if err := w.f.Sync(); err != nil {
		w.f.Close()
		return err
	}
	return w.f.Close()
}

// ReplayResult summarises a replay.
type ReplayResult struct {
	Frames     int   // number of valid frames applied
	ValidBytes int64 // offset just past the last valid frame
	TornTail   bool  // true if trailing bytes were ignored
}

// Replay reads every valid frame from r in order and calls fn for each
// group of ops. It stops cleanly at EOF or at the first short/corrupt frame
// (a torn tail from a crash). Errors returned by fn abort the replay.
func Replay(r io.Reader, fn func([]Op) error) (ReplayResult, error) {
	br := bufio.NewReader(r)
	var res ReplayResult
	header := make([]byte, headerSize)
	for {
		if _, err := io.ReadFull(br, header); err != nil {
			if err == io.ErrUnexpectedEOF {
				res.TornTail = true
			}
			return res, nil // io.EOF: clean end
		}
		sum := binary.LittleEndian.Uint32(header[0:4])
		n := binary.LittleEndian.Uint32(header[4:8])
		if n > MaxFrameSize {
			res.TornTail = true
			return res, nil
		}
		payload := make([]byte, n)
		if _, err := io.ReadFull(br, payload); err != nil {
			res.TornTail = true
			return res, nil
		}
		if crc32.Checksum(payload, crcTable) != sum {
			res.TornTail = true
			return res, nil
		}
		ops, err := DecodePayload(payload)
		if err != nil {
			res.TornTail = true
			return res, nil
		}
		if err := fn(ops); err != nil {
			return res, err
		}
		res.Frames++
		res.ValidBytes += int64(headerSize) + int64(n)
	}
}

// ReplayFile is a convenience wrapper around Replay for a path. A missing
// file is treated as an empty log.
func ReplayFile(path string, fn func([]Op) error) (ReplayResult, error) {
	f, err := os.Open(path)
	if errors.Is(err, os.ErrNotExist) {
		return ReplayResult{}, nil
	}
	if err != nil {
		return ReplayResult{}, err
	}
	defer f.Close()
	return Replay(f, fn)
}
