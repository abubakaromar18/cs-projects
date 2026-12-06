# DHCP Lease Viewer

`leaseview` is a small Go command-line tool that reads a DHCP server's lease
database and shows who is on your network: IP, MAC address, hostname, binding
state and how long each lease has left. It understands the two lease files
you're most likely to find on a Linux router or home server:

| Server     | Typical path                         | Format                                  |
|------------|--------------------------------------|-----------------------------------------|
| ISC dhcpd  | `/var/lib/dhcp/dhcpd.leases`         | brace-delimited, append-only journal    |
| dnsmasq    | `/var/lib/misc/dnsmasq.leases`       | one whitespace-separated line per lease |

The format is detected automatically. It only reads files, so it's safe to
point at a live server's lease database.

## Key CS concepts

- **Lexing and recursive-descent parsing.** The ISC format is a small
  language: `lease <ip> { stmt; ... }` blocks, quoted strings with escapes,
  `#` comments and nested blocks such as `on commit { ... }` or
  `failover peer ... { ... }`. `internal/lease/isc.go` has a hand-written
  lexer (tokens: words, strings, `{`, `}`, `;`) and a parser that turns
  lease blocks into structs and skips anything it doesn't need, keeping
  braces balanced.
- **Journal / log-structured storage.** dhcpd never rewrites a lease in
  place. It appends a new block, so the **last** block for an address wins.
  The parser keeps a map from IP to latest lease plus a slice for first-seen
  order: O(n) time, and the output order stays stable.
- **Derived state vs stored state.** A lease the file calls `active` may
  already have expired. `EffectiveState(now)` works out the real state, and
  every function takes `now` as a parameter, so tests are deterministic.
- **Networking types.** `net/netip` handles IPv4 and IPv6 addresses, sorts
  them numerically (so `.9` comes before `.100`) and checks subnet
  membership (`-subnet 192.168.1.0/24`). MAC addresses are normalized
  (`b8:27:eb:0:a:1` → `b8:27:eb:00:0a:01`).
- **Clean CLI design.** `main` is a thin wrapper around
  `run(args, stdin, stdout, now)`, so the whole command, including flags,
  is tested without starting a subprocess.

## Layout

```
cmd/leaseview/        CLI entry point (flags, multi-file merge) + tests
internal/lease/
  lease.go            Lease type, states, format detection, filter, sort
  isc.go              ISC dhcpd.leases lexer + parser
  dnsmasq.go          dnsmasq.leases parser (IPv4 + IPv6)
  render.go           table, summary and JSON output
  lease_test.go       unit tests
testdata/             sample lease files (private addresses only)
```

## Build, run, test

Requires Go 1.22+.

```sh
make test      # go test -race ./...
make build     # -> bin/leaseview
make run       # show every lease in testdata/dhcpd.leases

# on a real server (read-only access is enough)
sudo bin/leaseview /var/lib/dhcp/dhcpd.leases
cat /var/lib/misc/dnsmasq.leases | bin/leaseview -json
```

### Flags

| Flag                | Meaning                                                    |
|---------------------|------------------------------------------------------------|
| `-all`              | show all leases, not only active ones                      |
| `-state a,b`        | show only these effective states (e.g. `expired,free`)     |
| `-q text`           | substring match on IP, MAC or hostname (case-insensitive)  |
| `-subnet CIDR`      | only leases inside a subnet                                |
| `-sort key`         | `ip` (default), `hostname`, `mac` or `expiry`              |
| `-json`             | JSON output with `remaining_seconds` (null = infinite)     |
| `-utc`              | show times in UTC instead of local time                    |
| `-at RFC3339`       | evaluate expiry as of another moment                       |
| `-format f`         | force `isc` or `dnsmasq` instead of auto-detecting         |

You can pass several files. If two files have a lease for the same IP, the
later file wins.

## Example output

```
$ leaseview -all -utc -at 2026-12-03T12:00:00Z testdata/dhcpd.leases
IP             MAC                HOSTNAME      STATE    EXPIRES           REMAINING
192.168.1.100  3c:22:fb:1a:2b:3c  omars-laptop  active   2026-12-03 23:00  11h0m
192.168.1.101  b8:27:eb:00:0a:01  raspberrypi   active   2026-12-04 09:15  21h15m
192.168.1.102  f0:18:98:aa:bb:cc  -             free     2026-11-30 13:00  2d23h ago
192.168.1.103  00:1a:11:fe:dc:ba  chromecast    expired  2026-12-03 10:00  2h0m ago
192.168.1.150  00:11:32:de:ad:01  nas           active   never             ∞

showing 5 leases: 3 active, 1 expired, 1 free
```

`192.168.1.100` appears twice in the sample file. The table shows only its
later (renewed) entry.

## Possible extensions

- `-watch` mode that re-reads the file with `fsnotify` and shows new or expired leases as they happen.
- Look up the vendor from the MAC's OUI prefix (e.g. `b8:27:eb` → Raspberry Pi).
- Support Kea's CSV lease files (`kea-leases4.csv`) and ISC `host` reservations.
- Subnet utilisation report: leases used vs pool size per subnet.
- Export to `/etc/hosts` format or Prometheus metrics.
