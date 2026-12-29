// Command monkey runs Monkey programs from a file, or starts a REPL.
//
//	monkey              # interactive REPL
//	monkey script.mk    # run a file
//	monkey -e 'puts(1 + 2)'
package main

import (
	"flag"
	"fmt"
	"os"

	"github.com/abubakaromar18/cs-projects/projects/140-tree-walking-interpreter/repl"
)

func main() {
	expr := flag.String("e", "", "evaluate the given source and exit")
	flag.Parse()

	var src string
	switch {
	case *expr != "":
		src = *expr
	case flag.NArg() > 0:
		data, err := os.ReadFile(flag.Arg(0))
		if err != nil {
			fmt.Fprintln(os.Stderr, err)
			os.Exit(1)
		}
		src = string(data)
	default:
		fmt.Println("Monkey REPL — Ctrl-D to exit")
		repl.Start(os.Stdin, os.Stdout)
		return
	}
	if err := repl.Run(src, os.Stdout); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
