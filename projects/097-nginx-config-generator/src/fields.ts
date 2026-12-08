/**
 * Turns loosely-typed input (HTML form values, CLI flags, JSON) into a typed
 * `Partial<SiteConfig>`. This is the single "edge" where strings become data;
 * everything downstream works with real numbers, booleans and arrays.
 */
import type { LbMethod, SiteConfig, SiteKind, UpstreamServer } from "./config.js";
import type { FieldError } from "./validate.js";

export type RawValue = string | boolean | number | string[] | undefined;
export type RawFields = Record<string, RawValue>;

/** Every field name the parser understands, grouped by type. */
const BOOLEAN_FIELDS = [
  "ipv6", "staticCaching", "websocket", "tls", "redirectHttp",
  "hsts", "http2", "gzip", "securityHeaders",
] as const;
const INTEGER_FIELDS = ["listenPort", "keepalive", "httpsPort", "rateLimit", "rateBurst"] as const;
const STRING_FIELDS = [
  "root", "index", "certificate", "certificateKey",
  "clientMaxBodySize", "accessLog", "targetVersion",
] as const;

export const KNOWN_FIELDS: ReadonlySet<string> = new Set<string>([
  ...BOOLEAN_FIELDS, ...INTEGER_FIELDS, ...STRING_FIELDS,
  "kind", "serverNames", "upstreams", "lbMethod",
]);
export const BOOLEAN_FIELD_SET: ReadonlySet<string> = new Set<string>(BOOLEAN_FIELDS);

const KINDS: readonly SiteKind[] = ["static", "spa", "proxy"];
const LB_METHODS: readonly LbMethod[] = ["round_robin", "least_conn", "ip_hash"];

export interface ParseResult {
  values: Partial<SiteConfig>;
  errors: FieldError[];
}

/** Interpret checkbox-ish values: true/"on"/"yes"/"1" → true. */
export function parseBoolean(value: RawValue): boolean | undefined {
  if (value === undefined || value === "") return undefined;
  if (typeof value === "boolean") return value;
  const s = String(value).trim().toLowerCase();
  if (["true", "on", "yes", "1"].includes(s)) return true;
  if (["false", "off", "no", "0"].includes(s)) return false;
  return undefined;
}

/** Split "a.com, b.com  c.com" or a string[] into a clean list. */
export function parseList(value: RawValue): string[] {
  if (value === undefined) return [];
  const items = Array.isArray(value) ? value : String(value).split(/[\s,]+/);
  return items.map((s) => s.trim()).filter(Boolean);
}

/**
 * Parse one upstream line, using nginx's own syntax so users can paste from
 * an existing config:  `10.0.0.5:8080 weight=3 backup`
 */
export function parseUpstreamLine(line: string): UpstreamServer | string {
  const [address, ...params] = line.trim().split(/\s+/);
  if (!address) return "empty upstream line";
  const server: UpstreamServer = { address, weight: 1, backup: false };
  for (const param of params) {
    if (param === "backup") server.backup = true;
    else if (/^weight=\d+$/.test(param)) server.weight = Number(param.slice(7));
    else return `unknown upstream parameter "${param}" (supported: weight=N, backup)`;
  }
  return server;
}

/** Upstreams may arrive as newline/comma-separated text or as JSON objects. */
function parseUpstreams(value: unknown, errors: FieldError[]): UpstreamServer[] {
  if (Array.isArray(value) && value.every((v) => typeof v === "object" && v !== null)) {
    return (value as Partial<UpstreamServer>[]).map((u) => ({
      address: String(u.address ?? ""),
      weight: u.weight ?? 1,
      backup: u.backup ?? false,
    }));
  }
  const lines = Array.isArray(value) ? value.map(String) : String(value).split(/[\n,;]+/);
  const servers: UpstreamServer[] = [];
  for (const line of lines) {
    if (!line.trim()) continue;
    const parsed = parseUpstreamLine(line);
    if (typeof parsed === "string") errors.push({ field: "upstreams", message: parsed });
    else servers.push(parsed);
  }
  return servers;
}

/**
 * Convert raw fields to typed config values. Unknown field names and values
 * that cannot be converted are reported rather than silently ignored.
 */
export function parseFields(raw: RawFields | Record<string, unknown>): ParseResult {
  const values: Partial<SiteConfig> = {};
  const errors: FieldError[] = [];
  const out = values as Record<string, unknown>;

  for (const [field, value] of Object.entries(raw)) {
    if (value === undefined) continue;
    if (!KNOWN_FIELDS.has(field)) {
      errors.push({ field, message: "unknown field" });
      continue;
    }

    if (BOOLEAN_FIELD_SET.has(field)) {
      const b = parseBoolean(value as RawValue);
      if (b === undefined) errors.push({ field, message: `expected true/false, got "${String(value)}"` });
      else out[field] = b;
    } else if ((INTEGER_FIELDS as readonly string[]).includes(field)) {
      if (value === "") continue; // empty number input = "use default"
      const n = typeof value === "number" ? value : Number(String(value).trim());
      if (!Number.isInteger(n)) errors.push({ field, message: `expected a whole number, got "${String(value)}"` });
      else out[field] = n;
    } else if ((STRING_FIELDS as readonly string[]).includes(field)) {
      out[field] = String(value).trim();
    } else if (field === "serverNames") {
      out.serverNames = parseList(value as RawValue);
    } else if (field === "upstreams") {
      out.upstreams = parseUpstreams(value, errors);
    } else if (field === "kind") {
      const kind = String(value) as SiteKind;
      if (KINDS.includes(kind)) out.kind = kind;
      else errors.push({ field, message: `must be one of ${KINDS.join(", ")}` });
    } else if (field === "lbMethod") {
      const method = String(value) as LbMethod;
      if (LB_METHODS.includes(method)) out.lbMethod = method;
      else errors.push({ field, message: `must be one of ${LB_METHODS.join(", ")}` });
    }
  }
  return { values, errors };
}

/** Render upstreams back to the textarea format (used by the web form). */
export function formatUpstreams(upstreams: UpstreamServer[]): string {
  return upstreams
    .map((u) => [u.address, u.weight !== 1 ? `weight=${u.weight}` : "", u.backup ? "backup" : ""].filter(Boolean).join(" "))
    .join("\n");
}
