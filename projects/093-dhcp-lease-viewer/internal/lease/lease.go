// Package lease models DHCP leases and parses them from the two lease
// database formats most commonly found on Linux routers and servers:
//
//   - ISC dhcpd's dhcpd.leases (a brace-delimited, append-only journal)
//   - dnsmasq's dnsmasq.leases (one whitespace-separated record per line)
//
// Both parsers produce the same Lease value so the rest of the program
// (filtering, sorting, rendering) never needs to know where a lease came from.
package lease

import (
	"bytes"
	"fmt"
	"io"
	"net/netip"
	"sort"
	"strings"
	"time"
)

// State is a normalized binding state. ISC dhcpd reports several states;
// dnsmasq only stores live leases, so everything it reports is Active
// (or Expired once its end time has passed).
type State string

const (
	StateActive   State = "active"
	StateFree     State = "free"
	StateExpired  State = "expired"
	StateReleased State = "released"
	StateAbandon  State = "abandoned"
	StateBackup   State = "backup"
	StateReserved State = "reserved"
	StateUnknown  State = "unknown"
)

// Lease is one IP-address binding handed out by a DHCP server.
type Lease struct {
	IP       netip.Addr `json:"ip"`
	MAC      string     `json:"mac,omitempty"`
	Hostname string     `json:"hostname,omitempty"`
	ClientID string     `json:"client_id,omitempty"`
	Starts   time.Time  `json:"starts,omitempty"`
	// Ends is the zero time when the lease never expires (infinite lease).
	Ends  time.Time `json:"ends,omitempty"`
	State State     `json:"state"`
	// Source names the format the lease was read from ("isc" or "dnsmasq").
	Source string `json:"source"`
}

// Infinite reports whether the lease has no expiry time.
func (l Lease) Infinite() bool { return l.Ends.IsZero() }

// EffectiveState returns the lease state as seen at time now. A lease the
// server last recorded as "active" but whose end time has passed is
// reported as expired: the server simply hasn't rewritten the file yet.
func (l Lease) EffectiveState(now time.Time) State {
	if l.State == StateActive && !l.Infinite() && !now.Before(l.Ends) {
		return StateExpired
	}
	return l.State
}

// Remaining returns how long until the lease expires (negative if it already
// has). For infinite leases it returns ok=false.
func (l Lease) Remaining(now time.Time) (d time.Duration, ok bool) {
	if l.Infinite() {
		return 0, false
	}
	return l.Ends.Sub(now), true
}

// Format identifies a lease file format.
type Format string

const (
	FormatAuto    Format = "auto"
	FormatISC     Format = "isc"
	FormatDnsmasq Format = "dnsmasq"
)

// Parse reads a lease file in the given format. With FormatAuto the format
// is sniffed from the content (see Detect).
func Parse(r io.Reader, f Format) ([]Lease, error) {
	data, err := io.ReadAll(r)
	if err != nil {
		return nil, err
	}
	if f == FormatAuto || f == "" {
		f = Detect(data)
	}
	switch f {
	case FormatISC:
		return ParseISC(bytes.NewReader(data))
	case FormatDnsmasq:
		return ParseDnsmasq(bytes.NewReader(data))
	default:
		return nil, fmt.Errorf("unknown lease format %q", f)
	}
}

// Detect guesses the format of a lease file. ISC files are built from
// "lease <ip> {" blocks; dnsmasq files are lines that start with a Unix
// timestamp. An empty file is treated as dnsmasq (both parse to nothing).
func Detect(data []byte) Format {
	for _, line := range strings.Split(string(data), "\n") {
		line = strings.TrimSpace(line)
		if line == "" || strings.HasPrefix(line, "#") {
			continue
		}
		if strings.HasPrefix(line, "lease ") || strings.HasPrefix(line, "server-duid") ||
			strings.HasPrefix(line, "authoring-byte-order") || strings.HasPrefix(line, "failover ") ||
			strings.HasPrefix(line, "host ") {
			return FormatISC
		}
		return FormatDnsmasq
	}
	return FormatDnsmasq
}

// SortKey selects the field used by Sort.
type SortKey string

const (
	SortIP       SortKey = "ip"
	SortHostname SortKey = "hostname"
	SortMAC      SortKey = "mac"
	SortExpiry   SortKey = "expiry"
)

// Sort orders leases in place by key. Ties are broken by IP so output is
// deterministic. Infinite leases sort after all finite ones for SortExpiry.
func Sort(ls []Lease, key SortKey) error {
	var less func(a, b Lease) int
	switch key {
	case SortIP, "":
		less = func(a, b Lease) int { return 0 }
	case SortHostname:
		less = func(a, b Lease) int {
			return strings.Compare(strings.ToLower(a.Hostname), strings.ToLower(b.Hostname))
		}
	case SortMAC:
		less = func(a, b Lease) int { return strings.Compare(a.MAC, b.MAC) }
	case SortExpiry:
		less = func(a, b Lease) int {
			switch {
			case a.Infinite() && b.Infinite():
				return 0
			case a.Infinite():
				return 1
			case b.Infinite():
				return -1
			}
			return a.Ends.Compare(b.Ends)
		}
	default:
		return fmt.Errorf("unknown sort key %q (want ip, hostname, mac or expiry)", key)
	}
	sort.SliceStable(ls, func(i, j int) bool {
		if c := less(ls[i], ls[j]); c != 0 {
			return c < 0
		}
		return ls[i].IP.Less(ls[j].IP)
	})
	return nil
}

// Filter describes which leases to keep.
type Filter struct {
	// States, if non-empty, keeps only leases whose effective state is listed.
	States []State
	// Query, if non-empty, keeps leases whose IP, MAC or hostname contains
	// it (case-insensitive substring match).
	Query string
	// Prefix, if valid, keeps only leases inside that subnet.
	Prefix netip.Prefix
}

// Apply returns the leases that match f as seen at time now.
func (f Filter) Apply(ls []Lease, now time.Time) []Lease {
	q := strings.ToLower(f.Query)
	out := make([]Lease, 0, len(ls))
	for _, l := range ls {
		if len(f.States) > 0 && !containsState(f.States, l.EffectiveState(now)) {
			continue
		}
		if f.Prefix.IsValid() && !f.Prefix.Contains(l.IP) {
			continue
		}
		if q != "" && !strings.Contains(strings.ToLower(l.IP.String()), q) &&
			!strings.Contains(strings.ToLower(l.MAC), q) &&
			!strings.Contains(strings.ToLower(l.Hostname), q) {
			continue
		}
		out = append(out, l)
	}
	return out
}

func containsState(ss []State, s State) bool {
	for _, x := range ss {
		if x == s {
			return true
		}
	}
	return false
}

// NormalizeMAC lower-cases a MAC address and zero-pads each octet, so
// "0:1A:2b:3:4:5" becomes "00:1a:2b:03:04:05". Values that aren't
// colon-separated hex are returned lower-cased but otherwise unchanged.
func NormalizeMAC(s string) string {
	s = strings.ToLower(strings.TrimSpace(s))
	parts := strings.Split(s, ":")
	if len(parts) < 2 {
		return s
	}
	for i, p := range parts {
		if len(p) == 0 || len(p) > 2 || strings.Trim(p, "0123456789abcdef") != "" {
			return s
		}
		if len(p) == 1 {
			parts[i] = "0" + p
		}
	}
	return strings.Join(parts, ":")
}
