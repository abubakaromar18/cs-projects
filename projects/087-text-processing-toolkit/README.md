# 087 · Text Processing Toolkit (Perl)

`logkit` is a small, dependency-free Perl tool that turns raw log files into
readable reports. It recognises three common formats with regular expressions,
normalises them into a common record shape, filters them, and prints summary
statistics as plain text, Markdown or JSON.

| Format     | Example line |
|------------|--------------|
| `combined` | `192.0.2.10 - alice [02/Dec/2026:10:05:09 +0000] "GET /api/report HTTP/1.1" 500 128 "-" "Mozilla/5.0"` |
| `app`      | `2026-12-02T09:12:47Z ERROR [billing] charge failed user=42 amount=9.99 reason="card declined"` |
| `syslog`   | `Dec  2 09:47:55 web01 sshd[3101]: Failed password for root from 203.0.113.42 port 52110 ssh2` |

The format is detected per line, so you can feed mixed files in one run.

## CS concepts demonstrated

- **Regular expressions as parsers.** Each format is one `qr{...}x` pattern with
  **named captures** (`(?<ip>...)`, read back through `%+`). The `/x` flag keeps
  each pattern commented and readable.
- **Normalisation into one record shape.** Per-format hooks convert types,
  turn timestamps with time zones into UTC epoch seconds (`Time::Local::timegm`),
  derive a severity level (HTTP 5xx → `ERROR`) and pull out `key=value` pairs.
- **Hash-based aggregation.** A single pass fills frequency tables, the
  idiomatic Perl way to count things. Ties sort by key so output is deterministic.
- **Message templating ("log signatures").** Variable parts such as IPs, hex,
  numbers and quoted strings become tokens, so `user=42 failed` and `user=7 failed`
  count as the same event. The order of the substitutions matters, and the tests check it.
- **Composable filters.** Regex include/exclude, minimum severity, and
  per-field predicates (`--where status=^5`) are combined with AND, like a tiny query language.
- **Unix CLI conventions.** It reads files or STDIN. In `--lines` mode it exits
  with status 1 when nothing matches, like `grep`. Warnings go to STDERR and
  options use `Getopt::Long`.

## Layout

```
bin/logkit              CLI entry point
lib/LogKit/Parser.pm    format regexes, detection, normalisation
lib/LogKit/Report.pm    filters, aggregation, text/Markdown/JSON renderers
examples/*.log          sample logs (documentation IP ranges only)
t/*.t                   Test::More suites (parser, report, CLI end-to-end)
```

## Build, run, test

Requires Perl 5.16 or newer. Only core modules are used, so there is nothing to install.

```sh
make test                    # or: prove -l t
make demo                    # reports on the bundled examples
perl bin/logkit --help
```

### Examples

```sh
logkit examples/access.log                          # full text report
logkit -n 3 examples/app.log examples/auth.log      # mixed formats, top 3
logkit --where status=^5 --lines examples/access.log # grep 5xx lines
logkit -l error -o json examples/app.log            # errors only, JSON
logkit -o md -f syslog examples/auth.log > report.md
tail -f /var/log/nginx/access.log | logkit          # works on STDIN (report printed at EOF)
```

Sample output:

```
============================================================
LOG REPORT
============================================================
Records:       14
Errors:        2 (14.29%)
Time range:    2026-12-02T09:01:12Z .. 2026-12-02T11:30:45Z
Formats:       combined=14
Levels:        ERROR=2, INFO=8, WARN=4
HTTP status:   2xx=8, 4xx=4, 5xx=2
Bytes sent:    142.5 KB

Top client IPs:
  6  192.0.2.10
  3  198.51.100.7
  3  203.0.113.42
  2  192.0.2.11

...

Requests per hour (UTC):
  2026-12-02 09:00     8 ##############################
  2026-12-02 10:00     4 ###############
  2026-12-02 11:00     2 ########
```

## Tests

85 assertions across three files:

- `t/01-parser.t` covers each format, time zone conversion, optional fields,
  `key=value` extraction, forced formats and junk lines.
- `t/02-report.t` covers `top_n` ordering, signatures, aggregation numbers,
  every filter type and all three renderers.
- `t/03-cli.t` runs `bin/logkit` as a subprocess and checks its output and exit codes.

## Possible extensions

- Add a `--follow` mode that reprints a rolling report while tailing a file.
- Let users define formats in a config file (name + regex + field types).
- Report percentiles of response time when logs include `$request_time`.
- Flag anomalies, such as an IP whose failed-login rate is far above the median.
- Detect gzip input and read it through `IO::Uncompress::Gunzip`.
