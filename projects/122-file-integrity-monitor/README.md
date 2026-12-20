# File Integrity Monitor (`fim`)

A dependency-free file integrity monitor in Rust, in the spirit of Tripwire and AIDE.
`fim` records a **baseline** of a directory tree (a SHA-256 hash, size, permissions
and mtime for every file and symlink). It seals that baseline with **HMAC-SHA256**.
Later runs re-scan the tree and raise alerts for anything that was added, removed,
modified, re-permissioned or moved.

SHA-256, HMAC, glob matching, JSON output and date formatting are all written from
scratch with only `std`, so you can read every security-relevant line in this folder.

> Defensive tool: it only reads files you point it at on your own machine.

## Features

- **Content hashing** with a streaming SHA-256 (constant memory, 64 KiB reads), checked against the NIST/FIPS 180-4 test vectors.
- **Tamper-evident baseline.** With `FIM_KEY` or `--key-file`, the baseline carries an HMAC seal. Someone who can change your files still can't rewrite the recorded hashes without the key. A bad seal exits with code `3` before any record is trusted.
- **Change classification** with severities:
  - `CRIT`: content or type changed, file deleted, or a permission change that *adds* setuid, setgid or world-write.
  - `WARN`: new file, rename/move, or other permission change.
  - `INFO`: mtime-only change (hidden unless you pass `--all`).
- **Rename detection.** A removed file and an added file with the same hash are reported as one `moved` event.
- **Symlink-safe.** Links are recorded, not followed: the link target is hashed, so retargeting a link is caught and a link can't escape the root.
- **Ignore rules** from `--ignore` and `ROOT/.fimignore`, using a simplified gitignore syntax (`*`, `?`, `**`). The rules are stored inside the sealed baseline, so they can't be widened quietly later.
- **`watch` mode** polls the tree and reports each event exactly once.
- **`--quick` mode** skips re-hashing when size and mtime are unchanged (the rsync heuristic). This is a deliberate speed-vs-trust trade-off, and a test covers it.
- **Atomic baseline writes** (temp file + rename), plus `--json` output and stable exit codes for cron or CI.

## Key CS concepts

| Concept | Where |
|---|---|
| Merkle–Damgård hashing, message padding, the compression function | `src/sha256.rs` |
| HMAC construction (RFC 2104) and constant-time comparison | `src/sha256.rs` |
| Authenticated serialization: verify before parsing | `src/baseline.rs` |
| Iterative DFS of a filesystem, `lstat` vs `stat` | `src/scan.rs` |
| O(n+m) merge-join diff over sorted maps, hash-based rename matching | `src/diff.rs` |
| Backtracking wildcard matching | `src/glob.rs` |
| Civil-date conversion from Unix time (Hinnant's algorithm) | `src/app.rs` |
| Threat modelling: mtime forgery, setuid footholds, baseline tampering | throughout |

## Build, run, test

```bash
cargo build --release
cargo test               # 30 unit tests + 13 end-to-end CLI tests
cargo clippy --all-targets
```

```
fim init   [ROOT] [-b FILE] [--ignore PATTERN]... [--force]
fim check  [ROOT] [-b FILE] [--quick] [--json] [--all]
fim update [ROOT] [-b FILE]          # accept current state as the new baseline
fim watch  [ROOT] [-b FILE] [--interval SECS] [--count N] [--quick]
fim hash   FILE...                   # sha256sum-compatible
```

Exit codes: `0` clean · `1` violations · `2` usage/I/O error · `3` baseline failed verification.

## Example

```console
$ export FIM_KEY=demo-key
$ fim init site
baseline written to fim.baseline: 3 entries under /tmp/demo/site (HMAC-sealed)

$ echo hacked > site/index.html
$ chmod 4755 site/run.sh
$ mv site/conf/app.conf site/conf/app.conf.bak
$ echo x > site/drop.php
$ fim check; echo "exit=$?"
[WARN] moved     conf/app.conf -> conf/app.conf.bak
[WARN] added     drop.php (file, 2 bytes)
[CRIT] modified  index.html [content 3 -> 7 bytes]
[CRIT] modified  run.sh [permissions 755 -> 4755]
4 files checked (4 hashed): 1 added, 0 removed, 2 modified, 1 moved — 4 violation(s), 2 critical
exit=1

$ sed -i 's/\t3\t/\t4\t/' fim.baseline     # attacker edits the baseline
$ fim check; echo "exit=$?"
ALERT: baseline seal does not verify: file was modified or the key is wrong
exit=3
```

### Baseline format

The baseline is plain text, with one TAB-separated record per line, sorted by path. The last line is the seal:

```
# fim-baseline v1
# root: /tmp/demo/site
# created: 1766241000
f   644   3   1766240990   <sha256>   conf/app.conf
# seal: hmac-sha256:<hex>
```

## Security notes

- Keep the key off the monitored host, or on read-only media, if you can. An attacker with root and the key can forge a baseline.
- Without a key the seal is a plain SHA-256. That catches corruption and truncation but not deliberate rewrites, so `check` prints a note when this is the case.
- `--quick` trusts mtime, which `touch -d` can forge. Use full hashing (the default) for security checks.

## Possible extensions

- Extended attributes, ACLs and owner/group (uid/gid) tracking.
- inotify/kqueue-based watching instead of polling.
- Parallel hashing across a thread pool for large trees.
- Signing baselines with Ed25519 so verifiers don't need the secret key.
- Syslog or webhook alert sinks, and a systemd timer unit.
