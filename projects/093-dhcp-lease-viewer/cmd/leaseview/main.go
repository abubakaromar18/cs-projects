// Command leaseview parses a DHCP server's lease database and prints the
// leases as a table or JSON.
//
//	leaseview [flags] [FILE ...]
//
// With no FILE (or "-"), it reads standard input. The format (ISC dhcpd or
// dnsmasq) is detected automatically unless -format is given.
package main

import (
	"errors"
	"flag"
	"fmt"
	"io"
	"net/netip"
	"os"
	"strings"
	"time"

	"github.com/abubakaromar18/cs-projects/projects/093-dhcp-lease-viewer/internal/lease"
)

func main() {
	if err := run(os.Args[1:], os.Stdin, os.Stdout, time.Now()); err != nil {
		fmt.Fprintln(os.Stderr, "leaseview:", err)
		os.Exit(1)
	}
}

// run is main without the process-level side effects, so it can be tested.
func run(args []string, stdin io.Reader, stdout io.Writer, now time.Time) error {
	fs := flag.NewFlagSet("leaseview", flag.ContinueOnError)
	fs.SetOutput(stdout)
	format := fs.String("format", "auto", "lease file format: auto, isc or dnsmasq")
	all := fs.Bool("all", false, "show every lease, not only active ones")
	states := fs.String("state", "", "comma-separated states to show (overrides -all), e.g. active,expired")
	query := fs.String("q", "", "only leases whose IP, MAC or hostname contains this text")
	subnet := fs.String("subnet", "", "only leases inside this CIDR, e.g. 192.168.1.0/24")
	sortBy := fs.String("sort", "ip", "sort by: ip, hostname, mac or expiry")
	asJSON := fs.Bool("json", false, "print JSON instead of a table")
	utc := fs.Bool("utc", false, "show times in UTC instead of local time")
	at := fs.String("at", "", "evaluate expiry as of this RFC 3339 time instead of now")
	fs.Usage = func() {
		fmt.Fprintln(stdout, "usage: leaseview [flags] [FILE ...]")
		fs.PrintDefaults()
	}
	if err := fs.Parse(args); err != nil {
		if errors.Is(err, flag.ErrHelp) {
			return nil
		}
		return err
	}

	if *at != "" {
		t, err := time.Parse(time.RFC3339, *at)
		if err != nil {
			return fmt.Errorf("-at: %w", err)
		}
		now = t
	}

	filter := lease.Filter{Query: *query}
	switch {
	case *states != "":
		for _, s := range strings.Split(*states, ",") {
			filter.States = append(filter.States, lease.State(strings.TrimSpace(s)))
		}
	case !*all:
		filter.States = []lease.State{lease.StateActive}
	}
	if *subnet != "" {
		p, err := netip.ParsePrefix(*subnet)
		if err != nil {
			return fmt.Errorf("-subnet: %w", err)
		}
		filter.Prefix = p.Masked()
	}

	// Read every input. Leases from later files override earlier ones for
	// the same IP, mirroring how the ISC journal itself works.
	files := fs.Args()
	if len(files) == 0 {
		files = []string{"-"}
	}
	var leases []lease.Lease
	index := map[netip.Addr]int{}
	for _, name := range files {
		ls, err := readFile(name, stdin, lease.Format(*format))
		if err != nil {
			return err
		}
		for _, l := range ls {
			if i, ok := index[l.IP]; ok {
				leases[i] = l
				continue
			}
			index[l.IP] = len(leases)
			leases = append(leases, l)
		}
	}

	shown := filter.Apply(leases, now)
	if err := lease.Sort(shown, lease.SortKey(*sortBy)); err != nil {
		return err
	}

	if *asJSON {
		return lease.WriteJSON(stdout, shown, now)
	}
	loc := time.Local
	if *utc {
		loc = time.UTC
	}
	if err := lease.WriteTable(stdout, shown, now, loc); err != nil {
		return err
	}
	fmt.Fprintln(stdout)
	fmt.Fprint(stdout, "showing ")
	return lease.WriteSummary(stdout, shown, now)
}

func readFile(name string, stdin io.Reader, f lease.Format) ([]lease.Lease, error) {
	if name == "-" {
		return lease.Parse(stdin, f)
	}
	fh, err := os.Open(name)
	if err != nil {
		return nil, err
	}
	defer fh.Close()
	ls, err := lease.Parse(fh, f)
	if err != nil {
		return nil, fmt.Errorf("%s: %w", name, err)
	}
	return ls, nil
}
