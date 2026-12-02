# 085 · Config Diff Tool

`configdiff` is a dependency-free Go CLI that compares two **JSON or YAML**
config files by meaning instead of by line. Reordered keys, different
indentation, comments, quoting style, even YAML-vs-JSON syntax produce **no
diff**. A changed port, an added container or a number that turned into a
string shows up as exactly one change at a readable path such as
`database.port`.

```
$ configdiff testdata/app-v1.yaml testdata/app-v1.json
No semantic differences between testdata/app-v1.yaml and testdata/app-v1.json.

$ configdiff -key name -ignore metadata testdata/app-v1.yaml testdata/app-v2.yaml
--- testdata/app-v1.yaml
+++ testdata/app-v2.yaml
+ containers[name=metrics]: {"image":"prom-exporter:0.9","name":"metrics"}
~ containers[name=web].env[0]: "LOG_LEVEL=info" -> "LOG_LEVEL=debug"
~ containers[name=web].image: "checkout:1.4.0" -> "checkout:1.5.0"
~ database.pool.max: 10 -> 20
~ database.port: 5432 -> "5432"  (type number -> string)
+ features[2]: "wishlist"
- service.debug: false
~ service.replicas: 2 -> 3

8 change(s): 2 added, 1 removed, 5 changed
```

Running `diff -u` on the same two YAML files prints 50 noisy lines,
because v2 reorders every section. Without `-key name`, inserting the
`metrics` container at the top also shifts every later list index, which
produces 13 changes instead of 8.

## Features

- **YAML and JSON in, in any combination.** The format comes from the file
  extension, or is sniffed from the content (`-` reads stdin).
- **A YAML parser written from scratch** (`internal/yamlite`) that handles the
  subset real configs use: block maps and lists, `- key: v` items, flow
  `[..]`/`{..}`, quoted strings, `|`/`>` block scalars with chomping,
  comments, and core-schema typing (`null`, `true`, `0x1F`, `.inf`...).
  Anything unsupported (anchors, tags, multiple documents) is **rejected
  with a line number** rather than misread.
- **Path-based report**: `+` added, `-` removed, `~` changed. Type changes
  such as `5432 -> "5432"` are flagged, since they're a classic config bug.
- **List strategies**:
  - by position (default)
  - `-key name` matches objects by an identity field, as Kubernetes does
    with `containers`
  - `-ignore-order` treats lists as multisets
- **Ignore patterns**: `-ignore metadata`, `-ignore '**.password'`,
  `-ignore 'spec.*.timestamp'`. `*` matches one segment and `**` matches any
  number of segments. Ignoring a path also ignores everything below it.
- **CI-friendly**: `-o json` for machines, `-q` for exit-status-only. The exit
  codes follow `diff(1)`: **0** equal, **1** different, **2** error.
- Colour output with `-color auto|always|never` (honours `NO_COLOR`).

## CS concepts demonstrated

| Concept | Where |
|---|---|
| **Indentation-sensitive parsing**: recursive descent over lines, where indent depth plays the role of brackets | `yamlite.parseBlock / parseMapping / parseSequence` |
| **Recursive-descent parsing** of a small grammar (flow collections) | `yamlite.flowParser` |
| **Lexing details**: context-sensitive comments, quote escaping, CRLF/BOM | `stripComment`, `splitKey`, `parseQuoted` |
| **Type resolution** (YAML 1.2 core schema: why `1.2.3` is a string but `1e3` is a number) | `yamlite.resolve` |
| **Tree diffing**: simultaneous recursive traversal of two trees | `diff.walk` |
| **Normalisation / canonical forms**, so that different syntaxes become equal data | `config.Decode`, `diff.canonical` |
| **Hash-map matching** of list items by identity, in O(n) instead of positional | `diff.walkKeyedList` |
| **Multiset (bag) comparison** with canonical keys | `diff.walkMultiset` |
| **Glob matching with backtracking** (`*` / `**` over path segments) | `diff.matchPrefix` |
| **Floating-point edge cases**: NaN ≠ NaN, ±Inf not encodable in JSON | `diff.Equal`, `report.jsonSafe` |
| **Unix CLI conventions**: exit codes, stdin `-`, `NO_COLOR`, testable `run()` | `cmd/configdiff` |

## Project layout

```
cmd/configdiff/        CLI entry point (flags, exit codes) + end-to-end tests
internal/yamlite/      from-scratch YAML subset parser
internal/config/       format detection, JSON/YAML decoding to a common tree
internal/diff/         semantic tree diff, paths, ignore-pattern matcher
internal/report/       text and JSON renderers
testdata/              sample configs (v1 as YAML and JSON, v2 as YAML)
```

## Build, run, test

Requires Go 1.22+ and no third-party modules.

```bash
make build                      # -> bin/configdiff
make test                       # go test ./...
make cover                      # per-function coverage
make demo                       # diff the bundled sample configs

./bin/configdiff old.yaml new.yaml
./bin/configdiff -o json base.json rendered.yaml
kubectl get deploy web -o json | ./bin/configdiff -key name -ignore metadata,status deploy.yaml -
```

### Flags

| Flag | Default | Meaning |
|---|---|---|
| `-o text\|json` | `text` | Output format |
| `-format auto\|json\|yaml` | `auto` | Force the input format for both files |
| `-key FIELD` | (none) | Match list items that are objects by this field |
| `-ignore-order` | off | Compare lists as unordered multisets |
| `-ignore PATTERN` | (none) | Skip a path; repeatable or comma-separated |
| `-color auto\|always\|never` | `auto` | ANSI colour for text output |
| `-q` | off | No output; only the exit status |

### JSON output

```
$ configdiff -o json -ignore metadata,containers,features testdata/app-v1.yaml testdata/app-v2.yaml
{
  "old": "testdata/app-v1.yaml",
  "new": "testdata/app-v2.yaml",
  "equal": false,
  "summary": { "added": 0, "removed": 1, "changed": 3 },
  "changes": [
    { "op": "changed", "path": "database.pool.max", "old": 10, "new": 20 },
    { "op": "changed", "path": "database.port", "old": 5432, "new": "5432", "type_changed": true },
    { "op": "removed", "path": "service.debug", "old": false },
    { "op": "changed", "path": "service.replicas", "old": 2, "new": 3 }
  ]
}
```
(The real output is indented one field per line. It's compacted here.)

## Design notes

- **Everything becomes one tree shape.** Both decoders produce exactly what
  `encoding/json` gives for `any`: maps, slices, strings, `float64`, bools and
  `nil`. The differ never needs to know which format a value came from.
- **Numbers compare by value**, so YAML `8080` equals JSON `8080.0`. Strings
  never equal numbers. That's deliberate, because it's how the
  `"5432"` bug above gets caught.
- **`-key` degrades gracefully.** If any item lacks the field, or two items
  share an identity, that list falls back to positional comparison rather
  than guessing.
- **Deterministic output**: map keys are visited in sorted order and changes
  are sorted by path, with list indices in numeric order, so `[2]` comes
  before `[10]`.

## Limitations

- The YAML parser covers the config-file subset. It doesn't support
  anchors/aliases (`&`/`*`), tags (`!!str`), multi-document streams,
  complex `?` keys, or flow collections that span several lines.
- Numbers are `float64`, so integers above 2^53 lose precision (the same
  as `encoding/json` by default).
- Positional list diffs don't detect insertions. Use `-key` or
  `-ignore-order` for lists where that matters.

## Possible extensions

- Use LCS/Myers alignment for unkeyed lists, so that an insertion shows as
  one `+` instead of a cascade of `~`.
- Add TOML and `.env` inputs by reusing the INI/TOML parser from project 064.
- Add a `-patch` output that emits an RFC 6902 JSON Patch to turn OLD into
  NEW, and an `apply` subcommand.
- Add per-path list keys (`-key containers=name,ports=containerPort`).
- Add anchors/aliases and multi-document support to `yamlite`, diffing
  documents pairwise.
- Add secret redaction: mask values whose path matches `**.password` instead
  of hiding the change.
