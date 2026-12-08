/**
 * Validation for a resolved SiteConfig.
 *
 * Every user-supplied string ends up inside an nginx config file, so the
 * rules here are deliberately strict allow-lists. A server name like
 * `example.com; include /etc/shadow` must be rejected, not escaped and hoped
 * for the best: this is the config-file equivalent of SQL injection.
 * (The renderer also quotes risky tokens, as defence in depth.)
 */
import { compareVersions, type SiteConfig } from "./config.js";

export interface FieldError {
  field: string;
  message: string;
}

export interface ValidationResult {
  errors: FieldError[];
  /** Settings that are legal but have no effect in this combination. */
  warnings: FieldError[];
}

const LABEL = "[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?";
const HOSTNAME_RE = new RegExp(`^(?:\\*\\.)?(?:${LABEL}\\.)*${LABEL}$`, "i");
/** Absolute path made only of safe characters, no `..` segments. */
const SAFE_PATH_RE = /^\/[A-Za-z0-9._\-/]*$/;
const SIZE_RE = /^\d+[kKmMgG]?$/;
const VERSION_RE = /^\d+\.\d+(?:\.\d+)?$/;

export function isValidServerName(name: string): boolean {
  if (name === "_") return true; // nginx's conventional catch-all name
  return name.length <= 253 && HOSTNAME_RE.test(name);
}

export function isSafePath(path: string): boolean {
  return SAFE_PATH_RE.test(path) && !path.split("/").includes("..");
}

export function isValidPort(port: number): boolean {
  return Number.isInteger(port) && port >= 1 && port <= 65535;
}

/**
 * Validate an upstream address: `host:port`, `[ipv6]:port` or `unix:/path`.
 * Returns an error message, or null when valid.
 */
export function checkUpstreamAddress(address: string): string | null {
  if (address.startsWith("unix:")) {
    return isSafePath(address.slice(5)) ? null : `unix socket path in "${address}" must be an absolute, safe path`;
  }
  const m = /^(\[[0-9a-fA-F:.]+\]|[^:\s]+):(\d+)$/.exec(address);
  if (!m) return `"${address}" must look like host:port, [ipv6]:port or unix:/path`;
  const [, host, port] = m as unknown as [string, string, string];
  if (!host.startsWith("[") && !HOSTNAME_RE.test(host)) return `invalid host "${host}"`;
  if (!isValidPort(Number(port))) return `invalid port ${port}`;
  return null;
}

export function validate(config: SiteConfig): ValidationResult {
  const errors: FieldError[] = [];
  const warnings: FieldError[] = [];
  const err = (field: string, message: string) => errors.push({ field, message });
  const warn = (field: string, message: string) => warnings.push({ field, message });

  // ---- names and ports ----------------------------------------------------
  if (config.serverNames.length === 0) err("serverNames", "at least one server name is required");
  for (const name of config.serverNames) {
    if (!isValidServerName(name)) err("serverNames", `"${name}" is not a valid host name`);
  }
  if (new Set(config.serverNames.map((n) => n.toLowerCase())).size !== config.serverNames.length) {
    warn("serverNames", "duplicate server names will be listed once");
  }
  if (!isValidPort(config.listenPort)) err("listenPort", "must be between 1 and 65535");

  // ---- content source -----------------------------------------------------
  if (config.kind === "static" || config.kind === "spa") {
    if (!isSafePath(config.root)) err("root", "must be an absolute path using only letters, digits, . _ - /");
    if (!/^[A-Za-z0-9._-]+$/.test(config.index)) err("index", "must be a plain file name such as index.html");
    if (config.websocket) warn("websocket", "only applies to proxy sites; ignored");
  } else {
    if (config.upstreams.length === 0) err("upstreams", "a proxy needs at least one upstream server");
    config.upstreams.forEach((u, i) => {
      const problem = checkUpstreamAddress(u.address);
      if (problem) err("upstreams", `server ${i + 1}: ${problem}`);
      if (!Number.isInteger(u.weight) || u.weight < 1 || u.weight > 1000) {
        err("upstreams", `server ${i + 1}: weight must be 1–1000`);
      }
    });
    if (config.upstreams.length > 0 && config.upstreams.every((u) => u.backup)) {
      err("upstreams", "at least one upstream must not be a backup");
    }
    // nginx refuses to start: "balancing method does not support backup".
    if (config.lbMethod === "ip_hash" && config.upstreams.some((u) => u.backup)) {
      err("lbMethod", "ip_hash cannot be combined with backup servers");
    }
    if (!Number.isInteger(config.keepalive) || config.keepalive < 0 || config.keepalive > 1024) {
      err("keepalive", "must be 0–1024");
    }
  }

  // ---- TLS ----------------------------------------------------------------
  if (config.tls) {
    if (!isValidPort(config.httpsPort)) err("httpsPort", "must be between 1 and 65535");
    if (config.httpsPort === config.listenPort) err("httpsPort", "must differ from the HTTP listen port");
    if (!isSafePath(config.certificate)) err("certificate", "must be an absolute, safe path");
    if (!isSafePath(config.certificateKey)) err("certificateKey", "must be an absolute, safe path");
  } else {
    // http2 defaults to on and is simply unused without TLS, so it is not flagged.
    if (config.hsts) warn("hsts", "HSTS needs TLS; ignored");
  }

  // ---- limits & logging ---------------------------------------------------
  if (config.clientMaxBodySize && !SIZE_RE.test(config.clientMaxBodySize)) {
    err("clientMaxBodySize", 'must be a number with optional k/m/g suffix, e.g. "10m"');
  }
  if (!Number.isInteger(config.rateLimit) || config.rateLimit < 0 || config.rateLimit > 100000) {
    err("rateLimit", "must be 0 (off) to 100000 requests/second");
  }
  if (!Number.isInteger(config.rateBurst) || config.rateBurst < 0 || config.rateBurst > 100000) {
    err("rateBurst", "must be 0–100000");
  }
  if (config.accessLog && config.accessLog !== "off" && !isSafePath(config.accessLog)) {
    err("accessLog", 'must be "off" or an absolute, safe path');
  }
  if (!VERSION_RE.test(config.targetVersion)) err("targetVersion", 'must look like "1.25.1"');
  else if (compareVersions(config.targetVersion, "1.18") < 0) {
    warn("targetVersion", "versions before 1.18 are end-of-life; output may use newer syntax");
  }

  return { errors, warnings };
}
