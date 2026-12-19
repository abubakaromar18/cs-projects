package main

import (
	"bytes"
	"strings"
	"testing"

	"github.com/abubakaromar18/cs-projects/projects/119-key-value-store/store"
	"github.com/abubakaromar18/cs-projects/projects/119-key-value-store/wal"
)

func TestShellSession(t *testing.T) {
	db, err := store.Open(t.TempDir(), store.Options{Sync: wal.SyncNone})
	if err != nil {
		t.Fatal(err)
	}
	defer db.Close()
	var out bytes.Buffer
	sh := &shell{db: db, out: &out}
	script := strings.Join([]string{
		"put greeting hello world",
		"get greeting",
		"batch",
		"put a 1",
		"put b 2",
		"commit",
		"scan",
		"del a",
		"get a",
		"bogus",
		"quit",
		"get b", // never reached
	}, "\n")
	sh.repl(strings.NewReader(script))
	want := "OK\nhello world\nOK (2 ops)\na = 1\nb = 2\ngreeting = hello world\n(3 keys)\nOK\n(nil)\nerror: unknown command \"bogus\" (try 'help')\n"
	if out.String() != want {
		t.Fatalf("output:\n%s\nwant:\n%s", out.String(), want)
	}
}
