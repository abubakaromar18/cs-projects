# Key-Value Store

A persistent, crash-safe key-value store in Go, built around a **write-ahead log (WAL)**. Every mutation is checksummed and appended to disk before it touches memory. On restart the log is replayed to rebuild state. Snapshots compact the log, and recovery handles torn writes from a crash mid-append.

```
            Put / Delete / Batch
                    │
         ┌──────────▼──────────┐   1. append frame (CRC32C + len + ops)
         │      wal.log        │   2. fsync (SyncAlways)
         └──────────┬──────────┘
                    │ 3. apply
         ┌──────────▼──────────┐
         │ memtable (map, RW   │◄── Get / Scan
         │ mutex protected)    │
         └──────────┬──────────┘
                    │ log ≥ threshold → compact
         ┌──────────▼──────────┐   write snapshot.tmp → fsync → rename
         │    snapshot.db      │   → fsync dir → truncate wal.log
         └─────────────────────┘
```

## Features

- `Put`, `Get`, `Delete`, and sorted prefix `Scan`
- **Atomic batches**: a whole batch is one WAL frame, so after a crash it is either fully applied or not applied at all
- **Crash recovery**: a short or corrupt frame at the tail is detected by its length and CRC, then discarded, and the log is truncated back to a clean boundary
- **Snapshots and compaction**, either manual or automatic once the log passes a size threshold
- Configurable durability: `SyncAlways` (fsync every write) or `SyncNone`
- An exclusive `flock` on the data directory so two processes can't corrupt the same log
- Safe for concurrent use (readers share an `RWMutex`, writers serialise)
- An interactive CLI/REPL

## CS concepts demonstrated

| Concept | Where |
|---|---|
| Write-ahead logging / durability ordering | `store.Write`: log first, apply second |
| Binary framing and varint encoding | `wal.EncodeFrame`, `wal.EncodePayload` |
| Checksums (CRC-32C) for integrity | `wal.Replay` |
| Torn-write detection and repair | `wal.Replay` + `wal.OpenWriter(offset)` |
| Atomic file replacement (`rename` + dir fsync) | `store.compactLocked` |
| Idempotent recovery | replaying the log over a snapshot gives the same state |
| Log compaction | snapshot replaces the history of overwritten keys |
| Readers-writer locking, file locking | `sync.RWMutex`, `syscall.Flock` |

### Why compaction is crash-safe

Compaction does these steps in order: (1) write `snapshot.tmp`, (2) fsync it, (3) rename it to `snapshot.db`, (4) fsync the directory, (5) truncate `wal.log`. A crash at each point leaves the store safe:

- **Before step 3:** the old snapshot plus the log are still authoritative. The leftover `.tmp` is deleted on open.
- **Between 3 and 5:** the new snapshot already reflects the whole log. Replaying the log again on top is harmless, because each key's last op in the log equals its value in the snapshot. `TestCrashBetweenSnapshotAndLogReset` checks this case.

## Layout

```
wal/         frame format, writer, replay with torn-tail detection
store/       memtable, batches, snapshots, compaction, dir lock
cmd/kv/      CLI / REPL
```

## Build, run, test

Requires Go 1.22+.

```sh
make build        # → bin/kv
make run          # REPL against ./data
make test         # go test ./...
make race         # with the race detector
go test -bench . ./store
```

Tests cover payload round-trips, truncation at **every byte offset** of a log, bit-flip corruption, batch atomicity under a torn tail, recovery followed by further appends, manual and automatic compaction, a crash during compaction, a corrupt snapshot, prefix scans, defensive copies, the directory lock, and concurrent writers (under `-race`).

## Example

```text
$ printf 'put lang Go\nput user:1 Ada Lovelace\nput user:2 Alan Turing\nbatch\nput acct:a 90\nput acct:b 110\ncommit\nscan user:\nstats\n' | ./bin/kv -dir /tmp/kv
OK
OK
OK
OK (2 ops)
user:1 = Ada Lovelace
user:2 = Alan Turing
(2 keys)
keys=5 wal_bytes=105 compactions=0 recovered_ops=0

$ ./bin/kv -dir /tmp/kv get user:2          # state recovered from the WAL
Alan Turing

$ printf '\x01\x02\x03' >> /tmp/kv/wal.log  # simulate a torn write
$ ./bin/kv -dir /tmp/kv compact
note: discarded a torn record at the end of the log (crash recovery)
OK
$ ./bin/kv -dir /tmp/kv stats
keys=5 wal_bytes=0 compactions=0 recovered_ops=0
```

REPL commands: `put`, `get`, `del`, `scan [prefix]`, `batch` / `commit` / `abort`, `compact`, `stats`, `help`, `quit`. Flags: `-dir`, `-nosync`, `-compact-at N`.

## Library usage

```go
db, err := store.Open("data", store.DefaultOptions)
if err != nil { log.Fatal(err) }
defer db.Close()

db.Put([]byte("k"), []byte("v"))
v, err := db.Get([]byte("k"))

b := store.NewBatch()
b.Put([]byte("from"), []byte("90"))
b.Put([]byte("to"), []byte("110"))
db.Write(b) // all-or-nothing
```

## Possible extensions

- Group commit: batch fsyncs across concurrent writers to raise throughput
- Replace the in-memory map with an LSM tree (sorted memtable, SSTables, bloom filters) so the data set can be larger than RAM
- A TCP server speaking a RESP-like protocol
- MVCC snapshots and transactions with read isolation
- Segmented WAL files and background compaction that doesn't block writers
- TTLs and key expiry
