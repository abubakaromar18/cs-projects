// Package walker finds source files under a set of paths and counts them
// concurrently with a fixed-size worker pool.
//
// Pipeline:
//
//	WalkDir ──paths──▶ [N workers: read, sniff, detect, hash, count] ──results──▶ collector
//
// Files with identical content are counted only once (detected with a
// SHA-256 content hash), matching cloc's duplicate-file handling.
package walker

import (
	"bytes"
	"crypto/sha256"
	"errors"
	"io/fs"
	"os"
	"path/filepath"
	"runtime"
	"sort"
	"strings"
	"sync"

	"github.com/abubakaromar18/cs-projects/projects/110-static-code-line-counter/internal/counter"
	"github.com/abubakaromar18/cs-projects/projects/110-static-code-line-counter/internal/lang"
)

// DefaultExcludeDirs are directory names that are skipped by default because
// they usually hold dependencies, build output or VCS metadata.
var DefaultExcludeDirs = []string{
	".git", ".hg", ".svn", "node_modules", "vendor", "target", "build", "dist",
	"__pycache__", ".venv", "venv", ".idea", ".vscode", ".gradle", "bin", "obj",
}

// Options control a walk.
type Options struct {
	ExcludeDirs   []string // directory base names to skip
	IncludeLangs  []string // when non-empty, only count these languages
	MaxFileSize   int64    // skip larger files; 0 means no limit
	Workers       int      // 0 means runtime.NumCPU()
	KeepDuplicate bool     // count files with identical content separately
	FollowHidden  bool     // descend into dot-directories
}

// FileResult is the outcome for a single counted file.
type FileResult struct {
	Path     string        `json:"path"`
	Language string        `json:"language"`
	Stats    counter.Stats `json:"stats"`
}

// Skipped explains why a file was not counted.
type Skipped struct {
	Path, Reason string
}

// Result is everything a walk produced.
type Result struct {
	Files   []FileResult
	Skipped []Skipped
	Errors  []error
}

// sniffLen is how many leading bytes are inspected for binary content and
// shebang lines (the same heuristic git uses).
const sniffLen = 8000

// Walk scans every path (file or directory) and counts recognised files.
func Walk(paths []string, opt Options) Result {
	workers := opt.Workers
	if workers <= 0 {
		workers = runtime.NumCPU()
	}
	exclude := map[string]bool{}
	for _, d := range opt.ExcludeDirs {
		exclude[d] = true
	}
	include := map[string]bool{}
	for _, n := range opt.IncludeLangs {
		include[strings.ToLower(n)] = true
	}

	jobs := make(chan string, 256)
	type outcome struct {
		file *FileResult
		skip *Skipped
		err  error
		hash [32]byte
	}
	out := make(chan outcome, 256)

	// Workers: each reads, classifies and counts one file at a time.
	var wg sync.WaitGroup
	for w := 0; w < workers; w++ {
		wg.Add(1)
		go func() {
			defer wg.Done()
			for path := range jobs {
				data, err := os.ReadFile(path)
				if err != nil {
					out <- outcome{err: err}
					continue
				}
				head := data
				if len(head) > sniffLen {
					head = head[:sniffLen]
				}
				if bytes.IndexByte(head, 0) >= 0 {
					out <- outcome{skip: &Skipped{path, "binary"}}
					continue
				}
				l := lang.Detect(path, head)
				if l == nil {
					out <- outcome{skip: &Skipped{path, "unknown language"}}
					continue
				}
				if len(include) > 0 && !include[strings.ToLower(l.Name)] {
					out <- outcome{skip: &Skipped{path, "filtered language"}}
					continue
				}
				out <- outcome{
					file: &FileResult{Path: path, Language: l.Name, Stats: counter.CountBytes(data, l)},
					hash: sha256.Sum256(data),
				}
			}
		}()
	}

	// Producer: walk the trees and feed the job queue.
	walkErrs := make(chan error, 1)
	go func() {
		var errs []error
		for _, root := range paths {
			err := filepath.WalkDir(root, func(p string, d fs.DirEntry, err error) error {
				if err != nil {
					errs = append(errs, err)
					if d != nil && d.IsDir() {
						return fs.SkipDir
					}
					return nil
				}
				if d.IsDir() {
					name := d.Name()
					if p != root && (exclude[name] || (!opt.FollowHidden && strings.HasPrefix(name, "."))) {
						return fs.SkipDir
					}
					return nil
				}
				if !d.Type().IsRegular() {
					return nil // symlinks, sockets, devices...
				}
				if opt.MaxFileSize > 0 {
					if info, err := d.Info(); err == nil && info.Size() > opt.MaxFileSize {
						out <- outcome{skip: &Skipped{p, "too large"}}
						return nil
					}
				}
				jobs <- p
				return nil
			})
			if err != nil {
				errs = append(errs, err)
			}
		}
		close(jobs)
		wg.Wait()
		close(out)
		if len(errs) > 0 {
			walkErrs <- errors.Join(errs...)
		}
		close(walkErrs)
	}()

	// Collector: runs on the calling goroutine.
	type hashed struct {
		FileResult
		hash [32]byte
	}
	var res Result
	var counted []hashed
	for o := range out {
		switch {
		case o.err != nil:
			res.Errors = append(res.Errors, o.err)
		case o.skip != nil:
			res.Skipped = append(res.Skipped, *o.skip)
		case o.file != nil:
			counted = append(counted, hashed{*o.file, o.hash})
		}
	}
	if e, ok := <-walkErrs; ok && e != nil {
		res.Errors = append(res.Errors, e)
	}

	// Workers finish in arbitrary order; sort by path so that output and
	// the choice of which duplicate is kept are deterministic.
	sort.Slice(counted, func(i, j int) bool { return counted[i].Path < counted[j].Path })
	seen := map[[32]byte]string{}
	for _, c := range counted {
		if first, dup := seen[c.hash]; dup && !opt.KeepDuplicate {
			res.Skipped = append(res.Skipped, Skipped{c.Path, "duplicate of " + first})
			continue
		}
		seen[c.hash] = c.Path
		res.Files = append(res.Files, c.FileResult)
	}
	sort.Slice(res.Skipped, func(i, j int) bool { return res.Skipped[i].Path < res.Skipped[j].Path })
	return res
}
