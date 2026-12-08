#!/usr/bin/env node
/**
 * Command-line front end. `run()` takes argv plus injected I/O so tests can
 * drive it without touching the real filesystem or process streams.
 */
import { readFileSync, realpathSync, writeFileSync } from "node:fs";
import { pathToFileURL } from "node:url";
import { BOOLEAN_FIELD_SET, KNOWN_FIELDS, parseFields, type RawFields } from "./fields.js";
import { generateFromFields, PRESETS, type SiteConfig } from "./index.js";

export interface CliIO {
  readFile(path: string): string;
  writeFile(path: string, data: string): void;
}

export interface CliResult {
  code: number;
  stdout: string;
  stderr: string;
}

const HELP = `nginx-gen — generate an nginx server config

Usage:
  nginx-gen [--preset NAME] [--config FILE.json] [options] [-o FILE]

Presets:
${PRESETS.map((p) => `  ${p.name.padEnd(14)} ${p.description}`).join("\n")}

Options (every web-form field is available as a flag):
  --kind static|spa|proxy       What the site does
  --server-name NAME            Repeatable; or --server-names "a.com b.com"
  --listen-port N               HTTP port (default 80)
  --root PATH --index FILE      Document root for static/spa sites
  --upstream "HOST:PORT [weight=N] [backup]"   Repeatable backend for proxies
  --lb-method round_robin|least_conn|ip_hash
  --websocket                   Forward WebSocket upgrades
  --tls [--certificate PATH --certificate-key PATH] [--https-port N]
  --hsts  --no-redirect-http  --no-http2  --no-gzip  --no-security-headers
  --client-max-body-size 10m    --rate-limit 10 --rate-burst 20
  --access-log PATH|off         --target-version 1.24.0
  -o, --out FILE                Write to FILE instead of stdout
  --print-config                Print the resolved settings as JSON
  --list-presets                List presets and exit
  -h, --help                    Show this help
`;

/** `--client-max-body-size` → `clientMaxBodySize` */
const camel = (flag: string) => flag.replace(/-([a-z])/g, (_, c: string) => c.toUpperCase());

interface ParsedArgs {
  fields: RawFields;
  preset?: string;
  configFile?: string;
  out?: string;
  printConfig: boolean;
  listPresets: boolean;
  help: boolean;
  errors: string[];
}

export function parseArgs(argv: string[]): ParsedArgs {
  const args: ParsedArgs = { fields: {}, printConfig: false, listPresets: false, help: false, errors: [] };
  const names: string[] = [];
  const upstreams: string[] = [];

  for (let i = 0; i < argv.length; i++) {
    const token = argv[i]!;
    if (token === "-h" || token === "--help") { args.help = true; continue; }
    if (token === "--list-presets") { args.listPresets = true; continue; }
    if (token === "--print-config") { args.printConfig = true; continue; }
    if (!token.startsWith("-")) { args.errors.push(`unexpected argument "${token}"`); continue; }

    // Support both `--flag value` and `--flag=value`.
    let [flag, inline] = token.replace(/^--?/, "").split(/=(.*)/s) as [string, string | undefined];
    if (flag === "o") flag = "out";
    const takeValue = (): string | undefined => {
      if (inline !== undefined) return inline;
      const next = argv[i + 1];
      if (next === undefined || next.startsWith("--")) { args.errors.push(`--${flag} needs a value`); return undefined; }
      i++;
      return next;
    };

    const field = camel(flag);
    if (flag.startsWith("no-") && BOOLEAN_FIELD_SET.has(camel(flag.slice(3)))) {
      args.fields[camel(flag.slice(3))] = false;
    } else if (BOOLEAN_FIELD_SET.has(field)) {
      args.fields[field] = inline ?? true; // bare `--tls` means true
    } else if (field === "serverName") {
      const v = takeValue(); if (v) names.push(v);
    } else if (field === "upstream") {
      const v = takeValue(); if (v) upstreams.push(v);
    } else if (field === "preset") {
      args.preset = takeValue();
    } else if (field === "config") {
      args.configFile = takeValue();
    } else if (field === "out") {
      args.out = takeValue();
    } else if (KNOWN_FIELDS.has(field)) {
      args.fields[field] = takeValue();
    } else {
      args.errors.push(`unknown option --${flag}`);
    }
  }
  if (names.length) args.fields.serverNames = names;
  if (upstreams.length) args.fields.upstreams = upstreams;
  return args;
}

export function run(argv: string[], io: CliIO): CliResult {
  const args = parseArgs(argv);
  if (args.help) return { code: 0, stdout: HELP, stderr: "" };
  if (args.listPresets) {
    return { code: 0, stdout: PRESETS.map((p) => `${p.name.padEnd(14)} ${p.description}`).join("\n") + "\n", stderr: "" };
  }
  if (args.errors.length) {
    return { code: 2, stdout: "", stderr: args.errors.map((e) => `error: ${e}`).join("\n") + "\nTry --help\n" };
  }

  // A JSON file is just another layer; it may name its own preset.
  const layers: Partial<SiteConfig>[] = [];
  let preset = args.preset;
  if (args.configFile) {
    let json: Record<string, unknown>;
    try {
      json = JSON.parse(io.readFile(args.configFile)) as Record<string, unknown>;
    } catch (e) {
      return { code: 2, stdout: "", stderr: `error: cannot read ${args.configFile}: ${(e as Error).message}\n` };
    }
    if (typeof json.preset === "string") preset ??= json.preset;
    delete json.preset;
    const parsed = parseFields(json);
    if (parsed.errors.length) {
      return { code: 1, stdout: "", stderr: parsed.errors.map((e) => `error: ${args.configFile}: ${e.field}: ${e.message}`).join("\n") + "\n" };
    }
    layers.push(parsed.values);
  }

  const result = generateFromFields(args.fields, { preset, layers });
  const warnings = result.warnings.map((w) => `warning: ${w.field}: ${w.message}`);
  if (!result.ok) {
    const errors = result.errors.map((e) => `error: ${e.field}: ${e.message}`);
    return { code: 1, stdout: "", stderr: [...errors, ...warnings].join("\n") + "\n" };
  }

  const output = args.printConfig ? JSON.stringify(result.config, null, 2) + "\n" : result.text;
  let stdout = output;
  if (args.out) {
    io.writeFile(args.out, output);
    stdout = `wrote ${args.out}\n`;
  }
  return { code: 0, stdout, stderr: warnings.length ? warnings.join("\n") + "\n" : "" };
}

// Run only when executed directly (or via an `npm link` symlink), not when imported by tests.
if (process.argv[1] && import.meta.url === pathToFileURL(realpathSync(process.argv[1])).href) {
  const result = run(process.argv.slice(2), {
    readFile: (p) => readFileSync(p, "utf8"),
    writeFile: (p, data) => writeFileSync(p, data),
  });
  process.stdout.write(result.stdout);
  process.stderr.write(result.stderr);
  process.exitCode = result.code;
}
