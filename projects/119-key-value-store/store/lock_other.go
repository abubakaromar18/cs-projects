//go:build !unix

package store

import (
	"errors"
	"os"
)

// ErrLocked means another process already has the directory open.
var ErrLocked = errors.New("store: directory is locked by another process")

// acquireLock falls back to an O_EXCL lock file on non-Unix platforms.
// A crash may leave the file behind; delete it manually in that case.
func acquireLock(path string) (*os.File, error) {
	f, err := os.OpenFile(path, os.O_RDWR|os.O_CREATE|os.O_EXCL, 0o644)
	if errors.Is(err, os.ErrExist) {
		return nil, ErrLocked
	}
	return f, err
}

func releaseLock(f *os.File) {
	name := f.Name()
	_ = f.Close()
	_ = os.Remove(name)
}
