//go:build unix

package store

import (
	"errors"
	"os"
	"syscall"
)

// ErrLocked means another process (or Store) already has the directory open.
var ErrLocked = errors.New("store: directory is locked by another process")

// acquireLock takes an exclusive, non-blocking flock on path so two
// processes can never interleave writes to the same log.
func acquireLock(path string) (*os.File, error) {
	f, err := os.OpenFile(path, os.O_RDWR|os.O_CREATE, 0o644)
	if err != nil {
		return nil, err
	}
	if err := syscall.Flock(int(f.Fd()), syscall.LOCK_EX|syscall.LOCK_NB); err != nil {
		f.Close()
		if errors.Is(err, syscall.EWOULDBLOCK) {
			return nil, ErrLocked
		}
		return nil, err
	}
	return f, nil
}

func releaseLock(f *os.File) {
	_ = syscall.Flock(int(f.Fd()), syscall.LOCK_UN)
	_ = f.Close()
}
