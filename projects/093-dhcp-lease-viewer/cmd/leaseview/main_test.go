package main

import (
	"bytes"
	"strings"
	"testing"
	"time"
)

var now = time.Date(2026, 12, 3, 12, 0, 0, 0, time.UTC)

func runCLI(t *testing.T, stdin string, args ...string) (string, error) {
	t.Helper()
	var out bytes.Buffer
	err := run(args, strings.NewReader(stdin), &out, now)
	return out.String(), err
}

func TestDefaultShowsOnlyActive(t *testing.T) {
	out, err := runCLI(t, "", "-utc", "../../testdata/dhcpd.leases")
	if err != nil {
		t.Fatal(err)
	}
	if strings.Contains(out, "chromecast") || strings.Contains(out, "192.168.1.102") {
		t.Errorf("non-active lease shown by default:\n%s", out)
	}
	if !strings.Contains(out, "showing 3 leases: 3 active") {
		t.Errorf("summary missing:\n%s", out)
	}
}

func TestAllSortedByExpiry(t *testing.T) {
	out, err := runCLI(t, "", "-all", "-sort", "expiry", "-utc", "../../testdata/dhcpd.leases")
	if err != nil {
		t.Fatal(err)
	}
	lines := strings.Split(strings.TrimSpace(out), "\n")
	// header + 5 rows + blank + summary
	if len(lines) != 8 {
		t.Fatalf("got %d lines:\n%s", len(lines), out)
	}
	if !strings.HasPrefix(lines[1], "192.168.1.102") || !strings.HasPrefix(lines[5], "192.168.1.150") {
		t.Errorf("wrong order:\n%s", out)
	}
}

func TestStdinDnsmasqJSON(t *testing.T) {
	in := "1796328000 aa:bb:cc:dd:ee:ff 10.1.1.1 phone *\n"
	out, err := runCLI(t, in, "-json")
	if err != nil {
		t.Fatal(err)
	}
	if !strings.Contains(out, `"hostname": "phone"`) || !strings.Contains(out, `"source": "dnsmasq"`) {
		t.Errorf("unexpected JSON:\n%s", out)
	}
}

func TestMultipleFilesLaterWins(t *testing.T) {
	out, err := runCLI(t, "", "-all", "-q", "laptop", "-utc",
		"../../testdata/dhcpd.leases", "../../testdata/dnsmasq.leases")
	if err != nil {
		t.Fatal(err)
	}
	// 192.168.1.100 from ISC, 192.168.50.10 and fd00::1a2b from dnsmasq.
	if !strings.Contains(out, "showing 3 leases") {
		t.Errorf("got:\n%s", out)
	}
}

func TestFlagsAndErrors(t *testing.T) {
	if out, err := runCLI(t, "", "-state", "expired", "-subnet", "192.168.1.0/24", "../../testdata/dhcpd.leases"); err != nil ||
		!strings.Contains(out, "showing 1 lease: 1 expired") {
		t.Errorf("state/subnet filter: %v\n%s", err, out)
	}
	if out, err := runCLI(t, "", "-at", "2026-12-04T00:00:00Z", "../../testdata/dhcpd.leases"); err != nil ||
		!strings.Contains(out, "showing 2 leases: 2 active") {
		t.Errorf("-at: %v\n%s", err, out)
	}
	for _, args := range [][]string{
		{"-sort", "size", "../../testdata/dhcpd.leases"},
		{"-subnet", "nope", "../../testdata/dhcpd.leases"},
		{"-at", "yesterday"},
		{"-format", "csv", "../../testdata/dhcpd.leases"},
		{"does-not-exist.leases"},
	} {
		if _, err := runCLI(t, "", args...); err == nil {
			t.Errorf("expected error for %v", args)
		}
	}
	if out, err := runCLI(t, "", "-h"); err != nil || !strings.Contains(out, "usage: leaseview") {
		t.Errorf("-h: %v\n%s", err, out)
	}
}
