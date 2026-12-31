# 144 · Log Analyzer

A fast, dependency-free command-line tool, written in Go, that turns web-server access logs (Apache/nginx **Common** and **Combined** formats, with an optional request-time column) into metrics: request volume, status-code breakdown, 5xx error rate, top endpoints, clients and user agents, latency percentiles and a traffic timeline. The output is a terminal report or JSON.

```
zcat /var/log/nginx/access.log.*.gz | loganalyzer -top 5
loganalyzer -json -status 5 access.log > errors.json
```

## Key CS concepts

| Concept | Where |
|---|---|
| **Hand-written single-pass scanner.** It parses each line left to right with a cursor and needs no regex, so it is fast and can report the column where a line broke. It also handles quoted fields with `\"` escapes. | `parser/parser.go` |
| **Fan-out / fan-in concurrency.** A reader goroutine sends *batches* of lines over a channel to N workers. Batching amortises the channel cost. Each worker keeps a private aggregator, so the hot path takes no locks. | `pipeline/pipeline.go` |
| **Mergeable aggregates (commutative monoids).** Counts add, and min/max and histograms combine, so per-worker results can be merged in any order. A test checks that 1, 4 or 16 workers give identical output. | `metrics/aggregator.go` |
| **Log-linear histogram for percentiles.** Buckets grow by a factor of 2^(1/8), which bounds the relative error at about 9% and keeps memory constant. Two histograms merge by adding their counts. This is the idea behind HDRHistogram and DDSketch. | `metrics/histogram.go` |
| **Top-K with a bounded min-heap.** This takes O(n log k) instead of sorting all n keys. It is cross-checked against a full sort. | `metrics/topk.go` |
| **Time bucketing** builds a requests-per-interval time series. | `Aggregator.Add` |
| **Fuzz testing.** `FuzzParse` checks that hostile input can never panic the parser. Lines are also capped at 1 MiB. | `parser/parser_test.go` |

## Layout

```
cmd/loganalyzer/   CLI: flags, file/stdin handling, filters
parser/            line → Entry
metrics/           Aggregator, Histogram, Counter/TopK
pipeline/          concurrent reader + worker pool
report/            Summary struct, text and JSON renderers
testdata/          sample.log (includes a corrupt line, a blank line, a CLF-only line)
```

## Build, run, test

You need Go 1.22 or newer. There are no third-party dependencies.

```bash
make build            # → bin/loganalyzer
make run              # analyse testdata/sample.log
make test             # unit + integration tests
make race             # tests under the race detector
make fuzz             # 30s of fuzzing the parser
make bench            # parser micro-benchmark (~1µs/line)
```

### Flags

| Flag | Default | Meaning |
|---|---|---|
| `-json` | false | Emit JSON instead of text |
| `-top N` | 10 | Size of each top-N list |
| `-workers N` | #CPUs | Parser goroutines |
| `-bucket D` | `1h` | Timeline bucket, such as `5m`. `0` turns it off |
| `-status 4,5` | – | Count only these status classes |
| `-path /api` | – | Count only paths with this prefix |
| `-v` | false | Print each line that fails to parse to stderr, with its line number |

## Example output

```
$ loganalyzer -top 3 testdata/sample.log
== Overview ==
  requests        18
  parse errors    1
  unique clients  4
  bytes served    125.7 KiB
  time range      2026-03-12T09:00:01Z → 2026-03-12T11:20:11Z
  avg rate        0.002 req/s (0.1 req/min)
  5xx error rate  11.11%

== Status ==
  2xx        12  ████████████████████
  3xx         1  ██
  4xx         3  █████
  5xx         2  ███

== Latency (ms, 17 samples) ==
  min 0.0  mean 245.1  p50 12.1  p90 1302.2  p99 2004.0  max 2004.0

== Top paths ==
         3  /
         3  /api/items
         3  /api/report

== Top 5xx paths ==
         2  /api/report

== Traffic ==
  2026-03-12 09:00       9  ████████████████████████████████████████
  2026-03-12 10:00       6  ███████████████████████████
  2026-03-12 11:00       3  █████████████
```

Query strings are removed before paths are counted, so `/api/items?page=1` and `/api/items?page=2` count as one endpoint. Percentiles are approximate, within about 9%. Min, max and mean are exact.

## Possible extensions

- Replace the exact unique-client map with **HyperLogLog** to count distinct IPs in constant memory.
- A `-follow` mode that tails a growing file and prints a rolling window, using a ring buffer of time buckets.
- User-defined formats from an nginx `log_format` string, compiled into a field plan.
- Read `.gz` files directly with `compress/gzip`, and parse several files in parallel.
- Anomaly alerts, such as an error rate more than 3σ above the moving average.
- Export metrics in Prometheus or OpenMetrics format.
