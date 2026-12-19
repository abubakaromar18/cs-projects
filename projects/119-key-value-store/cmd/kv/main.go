// Command kv is an interactive shell (and one-shot CLI) for the store.
//
//	kv -dir ./data                 # interactive REPL
//	kv -dir ./data put name Ada    # one-shot command
package main

import (
	"bufio"
	"errors"
	"flag"
	"fmt"
	"io"
	"os"
	"strings"

	"github.com/abubakaromar18/cs-projects/projects/119-key-value-store/store"
	"github.com/abubakaromar18/cs-projects/projects/119-key-value-store/wal"
)

const help = `commands:
  put <key> <value...>   set a key (value may contain spaces)
  get <key>              print a value
  del <key>              delete a key
  scan [prefix]          list keys in order, optionally by prefix
  batch                  start a batch; 'commit' or 'abort' to finish
  compact                snapshot memtable and truncate the log
  stats                  show counters
  help                   this text
  quit                   exit`

func main() {
	dir := flag.String("dir", "data", "data directory")
	noSync := flag.Bool("nosync", false, "skip fsync on every write (faster, less durable)")
	threshold := flag.Int64("compact-at", store.DefaultOptions.CompactThreshold, "auto-compact when the log exceeds N bytes (0 = never)")
	flag.Parse()

	opts := store.Options{Sync: wal.SyncAlways, CompactThreshold: *threshold}
	if *noSync {
		opts.Sync = wal.SyncNone
	}
	db, err := store.Open(*dir, opts)
	if err != nil {
		fmt.Fprintln(os.Stderr, "open:", err)
		os.Exit(1)
	}
	defer db.Close()

	if st := db.Stats(); st.TornTailOnOpen {
		fmt.Fprintln(os.Stderr, "note: discarded a torn record at the end of the log (crash recovery)")
	}

	sh := &shell{db: db, out: os.Stdout}
	if flag.NArg() > 0 {
		if err := sh.exec(flag.Args()); err != nil {
			fmt.Fprintln(os.Stderr, "error:", err)
			db.Close()
			os.Exit(1)
		}
		return
	}
	sh.prompt = isTerminal(os.Stdin)
	sh.repl(os.Stdin)
}

type shell struct {
	db    *store.Store
	out   io.Writer
	batch *store.Batch // non-nil while a batch is open
	// prompt enables the "kv> " prompt (only when stdin is a terminal).
	prompt bool
}

func (sh *shell) repl(in io.Reader) {
	sc := bufio.NewScanner(in)
	sc.Buffer(make([]byte, 1<<20), 1<<20)
	for {
		if sh.prompt {
			prompt := "kv> "
			if sh.batch != nil {
				prompt = fmt.Sprintf("kv(batch:%d)> ", sh.batch.Len())
			}
			fmt.Fprint(sh.out, prompt)
		}
		if !sc.Scan() {
			return
		}
		fields := strings.Fields(sc.Text())
		if len(fields) == 0 {
			continue
		}
		if fields[0] == "quit" || fields[0] == "exit" {
			return
		}
		if err := sh.exec(fields); err != nil {
			fmt.Fprintln(sh.out, "error:", err)
		}
	}
}

func (sh *shell) exec(args []string) error {
	cmd, rest := strings.ToLower(args[0]), args[1:]
	switch cmd {
	case "put", "set":
		if len(rest) < 2 {
			return errors.New("usage: put <key> <value>")
		}
		k, v := []byte(rest[0]), []byte(strings.Join(rest[1:], " "))
		if sh.batch != nil {
			sh.batch.Put(k, v)
			return nil
		}
		if err := sh.db.Put(k, v); err != nil {
			return err
		}
		fmt.Fprintln(sh.out, "OK")
	case "get":
		if len(rest) != 1 {
			return errors.New("usage: get <key>")
		}
		v, err := sh.db.Get([]byte(rest[0]))
		if errors.Is(err, store.ErrNotFound) {
			fmt.Fprintln(sh.out, "(nil)")
			return nil
		}
		if err != nil {
			return err
		}
		fmt.Fprintln(sh.out, string(v))
	case "del", "delete":
		if len(rest) != 1 {
			return errors.New("usage: del <key>")
		}
		if sh.batch != nil {
			sh.batch.Delete([]byte(rest[0]))
			return nil
		}
		if err := sh.db.Delete([]byte(rest[0])); err != nil {
			return err
		}
		fmt.Fprintln(sh.out, "OK")
	case "scan":
		prefix := ""
		if len(rest) > 0 {
			prefix = rest[0]
		}
		pairs, err := sh.db.Scan([]byte(prefix))
		if err != nil {
			return err
		}
		for _, p := range pairs {
			fmt.Fprintf(sh.out, "%s = %s\n", p.Key, p.Value)
		}
		fmt.Fprintf(sh.out, "(%d keys)\n", len(pairs))
	case "batch":
		if sh.batch != nil {
			return errors.New("batch already open")
		}
		sh.batch = store.NewBatch()
	case "commit":
		if sh.batch == nil {
			return errors.New("no open batch")
		}
		b := sh.batch
		sh.batch = nil
		if err := sh.db.Write(b); err != nil {
			return err
		}
		fmt.Fprintf(sh.out, "OK (%d ops)\n", b.Len())
	case "abort":
		sh.batch = nil
		fmt.Fprintln(sh.out, "batch discarded")
	case "compact":
		if err := sh.db.Compact(); err != nil {
			return err
		}
		fmt.Fprintln(sh.out, "OK")
	case "stats":
		st := sh.db.Stats()
		fmt.Fprintf(sh.out, "keys=%d wal_bytes=%d compactions=%d recovered_ops=%d\n",
			st.Keys, st.WALBytes, st.Compactions, st.RecoveredOps)
	case "help":
		fmt.Fprintln(sh.out, help)
	default:
		return fmt.Errorf("unknown command %q (try 'help')", cmd)
	}
	return nil
}

// isTerminal reports whether f looks like an interactive terminal, so the
// prompt is suppressed when input is piped.
func isTerminal(f *os.File) bool {
	fi, err := f.Stat()
	return err == nil && fi.Mode()&os.ModeCharDevice != 0
}
