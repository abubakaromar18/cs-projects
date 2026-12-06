package lease

import (
	"encoding/json"
	"fmt"
	"io"
	"strings"
	"text/tabwriter"
	"time"
)

// HumanDuration formats a duration compactly: "3d4h", "2h15m", "45s".
// Negative durations get an "ago" suffix.
func HumanDuration(d time.Duration) string {
	suffix := ""
	if d < 0 {
		d, suffix = -d, " ago"
	}
	d = d.Round(time.Second)
	days := d / (24 * time.Hour)
	d -= days * 24 * time.Hour
	h := d / time.Hour
	d -= h * time.Hour
	m := d / time.Minute
	s := (d - m*time.Minute) / time.Second
	var out string
	switch {
	case days > 0:
		out = fmt.Sprintf("%dd%dh", days, h)
	case h > 0:
		out = fmt.Sprintf("%dh%dm", h, m)
	case m > 0:
		out = fmt.Sprintf("%dm%ds", m, s)
	default:
		out = fmt.Sprintf("%ds", s)
	}
	return out + suffix
}

// WriteTable renders leases as an aligned text table. Times are shown in loc.
func WriteTable(w io.Writer, ls []Lease, now time.Time, loc *time.Location) error {
	tw := tabwriter.NewWriter(w, 0, 0, 2, ' ', 0)
	fmt.Fprintln(tw, "IP\tMAC\tHOSTNAME\tSTATE\tEXPIRES\tREMAINING")
	for _, l := range ls {
		expires, remaining := "never", "∞"
		if d, ok := l.Remaining(now); ok {
			expires = l.Ends.In(loc).Format("2006-01-02 15:04")
			remaining = HumanDuration(d)
		}
		fmt.Fprintf(tw, "%s\t%s\t%s\t%s\t%s\t%s\n",
			l.IP, dash(l.MAC), dash(l.Hostname), l.EffectiveState(now), expires, remaining)
	}
	return tw.Flush()
}

// WriteSummary prints a one-line count of leases per effective state,
// e.g. "5 leases: 3 active, 1 expired, 1 free".
func WriteSummary(w io.Writer, ls []Lease, now time.Time) error {
	order := []State{StateActive, StateExpired, StateFree, StateReleased, StateAbandon, StateBackup, StateReserved, StateUnknown}
	counts := map[State]int{}
	for _, l := range ls {
		counts[l.EffectiveState(now)]++
	}
	var parts []string
	for _, s := range order {
		if counts[s] > 0 {
			parts = append(parts, fmt.Sprintf("%d %s", counts[s], s))
		}
	}
	noun := "leases"
	if len(ls) == 1 {
		noun = "lease"
	}
	line := fmt.Sprintf("%d %s", len(ls), noun)
	if len(parts) > 0 {
		line += ": " + strings.Join(parts, ", ")
	}
	_, err := fmt.Fprintln(w, line)
	return err
}

// jsonLease is the JSON shape: it adds the computed effective state and
// remaining seconds, and uses null for infinite expiry.
type jsonLease struct {
	IP               string     `json:"ip"`
	MAC              string     `json:"mac,omitempty"`
	Hostname         string     `json:"hostname,omitempty"`
	ClientID         string     `json:"client_id,omitempty"`
	Starts           *time.Time `json:"starts,omitempty"`
	Ends             *time.Time `json:"ends"`
	State            State      `json:"state"`
	RemainingSeconds *int64     `json:"remaining_seconds"`
	Source           string     `json:"source"`
}

// WriteJSON renders leases as an indented JSON array.
func WriteJSON(w io.Writer, ls []Lease, now time.Time) error {
	out := make([]jsonLease, 0, len(ls))
	for _, l := range ls {
		j := jsonLease{
			IP: l.IP.String(), MAC: l.MAC, Hostname: l.Hostname, ClientID: l.ClientID,
			State: l.EffectiveState(now), Source: l.Source,
		}
		if !l.Starts.IsZero() {
			s := l.Starts
			j.Starts = &s
		}
		if d, ok := l.Remaining(now); ok {
			e := l.Ends
			secs := int64(d / time.Second)
			j.Ends, j.RemainingSeconds = &e, &secs
		}
		out = append(out, j)
	}
	enc := json.NewEncoder(w)
	enc.SetIndent("", "  ")
	return enc.Encode(out)
}

func dash(s string) string {
	if s == "" {
		return "-"
	}
	return s
}
