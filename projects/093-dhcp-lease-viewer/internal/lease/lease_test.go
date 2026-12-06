package lease

import (
	"bytes"
	"encoding/json"
	"net/netip"
	"os"
	"strings"
	"testing"
	"time"
)

// now is the fixed "current time" used throughout the tests.
var now = time.Date(2026, 12, 3, 12, 0, 0, 0, time.UTC)

func mustOpen(t *testing.T, path string) *os.File {
	t.Helper()
	f, err := os.Open(path)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { f.Close() })
	return f
}

func byIP(ls []Lease) map[string]Lease {
	m := map[string]Lease{}
	for _, l := range ls {
		m[l.IP.String()] = l
	}
	return m
}

func TestParseISCSample(t *testing.T) {
	ls, err := ParseISC(mustOpen(t, "../../testdata/dhcpd.leases"))
	if err != nil {
		t.Fatal(err)
	}
	if len(ls) != 5 {
		t.Fatalf("got %d leases, want 5 (duplicate .100 must collapse)", len(ls))
	}
	m := byIP(ls)

	laptop := m["192.168.1.100"]
	if want := time.Date(2026, 12, 3, 23, 0, 0, 0, time.UTC); !laptop.Ends.Equal(want) {
		t.Errorf("last entry should win: ends = %v, want %v", laptop.Ends, want)
	}
	if laptop.Hostname != "omars-laptop" || laptop.MAC != "3c:22:fb:1a:2b:3c" {
		t.Errorf("laptop = %+v", laptop)
	}
	if laptop.ClientID != "" {
		t.Errorf("superseding entry has no uid, got %q", laptop.ClientID)
	}
	// First-seen order is preserved.
	if ls[0].IP.String() != "192.168.1.100" || ls[4].IP.String() != "192.168.1.150" {
		t.Errorf("order = %v ... %v", ls[0].IP, ls[4].IP)
	}

	if got := m["192.168.1.101"].MAC; got != "b8:27:eb:00:0a:01" {
		t.Errorf("MAC not normalized: %q", got)
	}
	if got := m["192.168.1.102"].State; got != StateFree {
		t.Errorf(".102 state = %s, want free", got)
	}
	if got := m["192.168.1.103"].EffectiveState(now); got != StateExpired {
		t.Errorf(".103 effective state = %s, want expired", got)
	}
	nas := m["192.168.1.150"]
	if !nas.Infinite() || nas.EffectiveState(now) != StateActive || nas.Hostname != "nas" {
		t.Errorf("nas = %+v", nas)
	}
}

func TestParseISCEdgeCases(t *testing.T) {
	src := `
lease 10.0.0.5 { # trailing comment
  starts epoch 1796284800; # Thu Dec 03 08:00:00 2026
  ends epoch 1796328000;
  binding state abandoned;
  client-hostname "has \"quotes\" and ; semicolons {}";
}
failover peer "dhcp-failover" state {
  my state normal at 4 2026/12/03 08:00:00;
  partner state normal at 4 2026/12/03 08:00:00;
}
lease fd00::7 { binding state backup; }
`
	ls, err := ParseISC(strings.NewReader(src))
	if err != nil {
		t.Fatal(err)
	}
	if len(ls) != 2 {
		t.Fatalf("got %d leases, want 2", len(ls))
	}
	l := ls[0]
	if l.State != StateAbandon {
		t.Errorf("state = %s", l.State)
	}
	if !l.Starts.Equal(time.Date(2026, 12, 3, 8, 0, 0, 0, time.UTC)) {
		t.Errorf("epoch starts = %v", l.Starts)
	}
	if l.Hostname != `has \"quotes\" and ; semicolons {}` {
		t.Errorf("hostname = %q", l.Hostname)
	}
	if !ls[1].IP.Is6() || ls[1].State != StateBackup {
		t.Errorf("ipv6 lease = %+v", ls[1])
	}
}

func TestParseISCErrors(t *testing.T) {
	cases := map[string]string{
		"bad ip":       "lease 999.1.1.1 { }",
		"no brace":     "lease 10.0.0.1 binding state active;",
		"unclosed":     "lease 10.0.0.1 { binding state active;",
		"bad date":     "lease 10.0.0.1 { ends 4 2026/13/40 99:00:00; }",
		"missing semi": "lease 10.0.0.1 { binding state active }",
		"open string":  `lease 10.0.0.1 { client-hostname "oops; }`,
		"stray brace":  "}",
	}
	for name, src := range cases {
		t.Run(name, func(t *testing.T) {
			if _, err := ParseISC(strings.NewReader(src)); err == nil {
				t.Errorf("expected error for %q", src)
			}
		})
	}
}

func TestParseDnsmasqSample(t *testing.T) {
	ls, err := ParseDnsmasq(mustOpen(t, "../../testdata/dnsmasq.leases"))
	if err != nil {
		t.Fatal(err)
	}
	if len(ls) != 5 {
		t.Fatalf("got %d leases, want 5", len(ls))
	}
	m := byIP(ls)
	if l := m["192.168.50.10"]; l.Hostname != "omars-laptop" || l.ClientID != "01:3c:22:fb:1a:2b:3c" {
		t.Errorf("laptop = %+v", l)
	}
	if l := m["192.168.50.12"]; l.Hostname != "" || l.EffectiveState(now) != StateExpired {
		t.Errorf(".12 = %+v state %s", l, l.EffectiveState(now))
	}
	if l := m["192.168.50.2"]; !l.Infinite() {
		t.Errorf("expiry 0 should be infinite: %+v", l)
	}
	v6 := m["fd00::1a2b"]
	if v6.MAC != "" || !strings.HasPrefix(v6.ClientID, "iaid:23456789 duid:") {
		t.Errorf("ipv6 = %+v", v6)
	}
}

func TestParseDnsmasqErrors(t *testing.T) {
	for _, src := range []string{
		"123 aa:bb:cc:dd:ee:ff 10.0.0.1",          // too few fields
		"soon aa:bb:cc:dd:ee:ff 10.0.0.1 host *",  // bad expiry
		"123 aa:bb:cc:dd:ee:ff 10.0.0.300 host *", // bad IP
	} {
		if _, err := ParseDnsmasq(strings.NewReader(src)); err == nil {
			t.Errorf("expected error for %q", src)
		}
	}
}

func TestDetectAndParse(t *testing.T) {
	for _, tc := range []struct {
		path string
		want Format
	}{
		{"../../testdata/dhcpd.leases", FormatISC},
		{"../../testdata/dnsmasq.leases", FormatDnsmasq},
	} {
		data, err := os.ReadFile(tc.path)
		if err != nil {
			t.Fatal(err)
		}
		if got := Detect(data); got != tc.want {
			t.Errorf("Detect(%s) = %s, want %s", tc.path, got, tc.want)
		}
		ls, err := Parse(bytes.NewReader(data), FormatAuto)
		if err != nil || len(ls) != 5 {
			t.Errorf("Parse(%s) = %d leases, %v", tc.path, len(ls), err)
		}
	}
	if _, err := Parse(strings.NewReader(""), "csv"); err == nil {
		t.Error("expected error for unknown format")
	}
}

func sample(t *testing.T) []Lease {
	t.Helper()
	ls, err := ParseISC(mustOpen(t, "../../testdata/dhcpd.leases"))
	if err != nil {
		t.Fatal(err)
	}
	return ls
}

func ips(ls []Lease) string {
	var s []string
	for _, l := range ls {
		s = append(s, l.IP.String())
	}
	return strings.Join(s, " ")
}

func TestSort(t *testing.T) {
	cases := map[SortKey]string{
		SortIP:       "192.168.1.100 192.168.1.101 192.168.1.102 192.168.1.103 192.168.1.150",
		SortHostname: "192.168.1.102 192.168.1.103 192.168.1.150 192.168.1.100 192.168.1.101",
		SortExpiry:   "192.168.1.102 192.168.1.103 192.168.1.100 192.168.1.101 192.168.1.150",
		SortMAC:      "192.168.1.150 192.168.1.103 192.168.1.100 192.168.1.101 192.168.1.102",
	}
	for key, want := range cases {
		ls := sample(t)
		if err := Sort(ls, key); err != nil {
			t.Fatal(err)
		}
		if got := ips(ls); got != want {
			t.Errorf("sort %s:\n got %s\nwant %s", key, got, want)
		}
	}
	if err := Sort(nil, "colour"); err == nil {
		t.Error("expected error for unknown sort key")
	}
}

func TestFilter(t *testing.T) {
	ls := sample(t)
	cases := []struct {
		name string
		f    Filter
		want string
	}{
		{"all", Filter{}, "192.168.1.100 192.168.1.101 192.168.1.102 192.168.1.103 192.168.1.150"},
		{"active", Filter{States: []State{StateActive}}, "192.168.1.100 192.168.1.101 192.168.1.150"},
		{"expired+free", Filter{States: []State{StateExpired, StateFree}}, "192.168.1.102 192.168.1.103"},
		{"query hostname", Filter{Query: "PI"}, "192.168.1.101"},
		{"query mac", Filter{Query: "de:ad"}, "192.168.1.150"},
		{"subnet", Filter{Prefix: netip.MustParsePrefix("192.168.1.128/25")}, "192.168.1.150"},
		{"other subnet", Filter{Prefix: netip.MustParsePrefix("10.0.0.0/8")}, ""},
	}
	for _, tc := range cases {
		if got := ips(tc.f.Apply(ls, now)); got != tc.want {
			t.Errorf("%s: got %q want %q", tc.name, got, tc.want)
		}
	}
}

func TestNormalizeMAC(t *testing.T) {
	cases := map[string]string{
		"0:1A:2b:3:4:5":     "00:1a:2b:03:04:05",
		"AA:BB:CC:DD:EE:FF": "aa:bb:cc:dd:ee:ff",
		"not-a-mac":         "not-a-mac",
		"zz:11":             "zz:11",
	}
	for in, want := range cases {
		if got := NormalizeMAC(in); got != want {
			t.Errorf("NormalizeMAC(%q) = %q, want %q", in, got, want)
		}
	}
}

func TestHumanDuration(t *testing.T) {
	cases := map[time.Duration]string{
		45 * time.Second:              "45s",
		2*time.Minute + 5*time.Second: "2m5s",
		3*time.Hour + 15*time.Minute:  "3h15m",
		49 * time.Hour:                "2d1h",
		-(90 * time.Minute):           "1h30m ago",
		1500 * time.Millisecond:       "2s",
	}
	for d, want := range cases {
		if got := HumanDuration(d); got != want {
			t.Errorf("HumanDuration(%v) = %q, want %q", d, got, want)
		}
	}
}

func TestWriteTableAndSummary(t *testing.T) {
	ls := sample(t)
	var buf bytes.Buffer
	if err := WriteTable(&buf, ls, now, time.UTC); err != nil {
		t.Fatal(err)
	}
	out := buf.String()
	for _, want := range []string{
		"IP", "HOSTNAME",
		"omars-laptop", "2026-12-03 23:00", "11h0m",
		"chromecast", "expired", "2h0m ago",
		"never", "∞",
		"192.168.1.102  f0:18:98:aa:bb:cc  -", // free lease without hostname
	} {
		if !strings.Contains(out, want) {
			t.Errorf("table missing %q:\n%s", want, out)
		}
	}
	buf.Reset()
	if err := WriteSummary(&buf, ls, now); err != nil {
		t.Fatal(err)
	}
	if got := buf.String(); got != "5 leases: 3 active, 1 expired, 1 free\n" {
		t.Errorf("summary = %q", got)
	}
	buf.Reset()
	_ = WriteSummary(&buf, nil, now)
	if got := buf.String(); got != "0 leases\n" {
		t.Errorf("empty summary = %q", got)
	}
}

func TestWriteJSON(t *testing.T) {
	ls := sample(t)
	var buf bytes.Buffer
	if err := WriteJSON(&buf, ls, now); err != nil {
		t.Fatal(err)
	}
	var got []map[string]any
	if err := json.Unmarshal(buf.Bytes(), &got); err != nil {
		t.Fatalf("invalid JSON: %v\n%s", err, buf.String())
	}
	if len(got) != 5 {
		t.Fatalf("len = %d", len(got))
	}
	if got[0]["remaining_seconds"].(float64) != 11*3600 {
		t.Errorf("remaining_seconds = %v", got[0]["remaining_seconds"])
	}
	nas := got[4]
	if nas["ends"] != nil || nas["remaining_seconds"] != nil {
		t.Errorf("infinite lease should have null ends: %v", nas)
	}
	if got[3]["state"] != "expired" {
		t.Errorf("effective state not used: %v", got[3]["state"])
	}
}
