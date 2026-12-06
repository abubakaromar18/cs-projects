package lease

import (
	"bufio"
	"fmt"
	"io"
	"net/netip"
	"strconv"
	"strings"
	"time"
)

// ParseDnsmasq parses a dnsmasq.leases file. Each IPv4 line is:
//
//	<expiry-unix-time> <mac> <ip> <hostname|*> <client-id|*>
//
// An expiry of 0 means an infinite lease. IPv6 leases follow a
// "duid <server-duid>" line and use the IAID in place of the MAC; we record
// the IAID in ClientID and leave MAC empty. Blank lines and '#' comments
// are skipped.
func ParseDnsmasq(r io.Reader) ([]Lease, error) {
	sc := bufio.NewScanner(r)
	var out []Lease
	lineNo := 0
	for sc.Scan() {
		lineNo++
		line := strings.TrimSpace(sc.Text())
		if line == "" || strings.HasPrefix(line, "#") {
			continue
		}
		f := strings.Fields(line)
		if f[0] == "duid" {
			continue // server DUID marker before IPv6 leases
		}
		if len(f) < 4 {
			return nil, fmt.Errorf("line %d: expected at least 4 fields, got %d", lineNo, len(f))
		}
		secs, err := strconv.ParseInt(f[0], 10, 64)
		if err != nil || secs < 0 {
			return nil, fmt.Errorf("line %d: bad expiry %q", lineNo, f[0])
		}
		ip, err := netip.ParseAddr(f[2])
		if err != nil {
			return nil, fmt.Errorf("line %d: bad IP %q", lineNo, f[2])
		}
		l := Lease{IP: ip, State: StateActive, Source: string(FormatDnsmasq)}
		if secs != 0 {
			l.Ends = time.Unix(secs, 0).UTC()
		}
		if ip.Is4() {
			l.MAC = NormalizeMAC(f[1])
		} else {
			l.ClientID = "iaid:" + f[1]
		}
		if f[3] != "*" {
			l.Hostname = f[3]
		}
		if len(f) >= 5 && f[4] != "*" {
			if ip.Is4() {
				l.ClientID = f[4]
			} else {
				l.ClientID += " duid:" + f[4]
			}
		}
		out = append(out, l)
	}
	if err := sc.Err(); err != nil {
		return nil, err
	}
	return out, nil
}
