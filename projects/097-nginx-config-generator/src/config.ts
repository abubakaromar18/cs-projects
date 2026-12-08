/**
 * The site model: one flat record that mirrors the web form field-for-field.
 *
 * Keeping the model flat (rather than deeply nested) means the browser form,
 * the CLI flags and JSON files can all be mapped onto it with one parser,
 * and a preset is simply a `Partial<SiteConfig>` layered over the defaults.
 */

/** What the server block does with requests. */
export type SiteKind = "static" | "spa" | "proxy";

/** nginx upstream load-balancing strategies. Round robin is nginx's implicit default. */
export type LbMethod = "round_robin" | "least_conn" | "ip_hash";

export interface UpstreamServer {
  /** `host:port`, `[v6]:port` or `unix:/path/to.sock`. */
  address: string;
  /** Relative share of traffic (nginx default 1). */
  weight: number;
  /** Only used when every primary server is down. */
  backup: boolean;
}

export interface SiteConfig {
  kind: SiteKind;
  /** Values for `server_name`, e.g. ["example.com", "www.example.com"]. */
  serverNames: string[];
  listenPort: number;
  /** Also listen on IPv6 (`[::]:port`). */
  ipv6: boolean;

  // ---- static / spa -------------------------------------------------------
  root: string;
  index: string;
  /** Long-lived `expires` headers for css/js/images/fonts. */
  staticCaching: boolean;

  // ---- proxy --------------------------------------------------------------
  upstreams: UpstreamServer[];
  lbMethod: LbMethod;
  /** Idle keep-alive connections cached per worker (0 disables). */
  keepalive: number;
  /** Pass `Upgrade`/`Connection` headers through for WebSockets. */
  websocket: boolean;

  // ---- TLS ----------------------------------------------------------------
  tls: boolean;
  certificate: string;
  certificateKey: string;
  httpsPort: number;
  /** Add a plain-HTTP server that 301-redirects to HTTPS. */
  redirectHttp: boolean;
  hsts: boolean;
  http2: boolean;

  // ---- hardening & performance --------------------------------------------
  gzip: boolean;
  securityHeaders: boolean;
  /** e.g. "10m"; empty string leaves nginx's default (1m). */
  clientMaxBodySize: string;
  /** Requests per second per client IP; 0 disables rate limiting. */
  rateLimit: number;
  rateBurst: number;
  /** Path for access_log; "" keeps the global default, "off" disables it. */
  accessLog: string;
  /**
   * The nginx version the config targets. Some syntax depends on it:
   * `http2 on;` replaced `listen ... http2` in 1.25.1.
   */
  targetVersion: string;
}

export const DEFAULTS: Readonly<SiteConfig> = Object.freeze({
  kind: "static",
  serverNames: ["example.com"],
  listenPort: 80,
  ipv6: true,
  root: "/var/www/example.com/public",
  index: "index.html",
  staticCaching: true,
  upstreams: [],
  lbMethod: "round_robin",
  keepalive: 32,
  websocket: false,
  tls: false,
  certificate: "",
  certificateKey: "",
  httpsPort: 443,
  redirectHttp: true,
  hsts: false,
  http2: true,
  gzip: true,
  securityHeaders: true,
  clientMaxBodySize: "",
  rateLimit: 0,
  rateBurst: 20,
  accessLog: "",
  targetVersion: "1.25.1",
} satisfies SiteConfig);

/**
 * Merge layers left to right (defaults ← preset ← file ← flags). Later layers
 * win; `undefined` values are skipped so a partial layer never erases data.
 */
export function resolveConfig(...layers: Partial<SiteConfig>[]): SiteConfig {
  const out: SiteConfig = { ...DEFAULTS, serverNames: [...DEFAULTS.serverNames], upstreams: [] };
  for (const layer of layers) {
    for (const [key, value] of Object.entries(layer)) {
      if (value !== undefined) (out as unknown as Record<string, unknown>)[key] = value;
    }
  }
  // Sensible derived defaults: if TLS is on but no paths were given, point at
  // the conventional Let's Encrypt location for the first server name.
  const primary = out.serverNames[0] ?? "example.com";
  if (out.tls && !out.certificate) out.certificate = `/etc/letsencrypt/live/${primary}/fullchain.pem`;
  if (out.tls && !out.certificateKey) out.certificateKey = `/etc/letsencrypt/live/${primary}/privkey.pem`;
  return out;
}

/** Compare dotted versions numerically: "1.25.1" vs "1.24.0". */
export function compareVersions(a: string, b: string): number {
  const pa = a.split(".").map(Number);
  const pb = b.split(".").map(Number);
  for (let i = 0; i < Math.max(pa.length, pb.length); i++) {
    const diff = (pa[i] ?? 0) - (pb[i] ?? 0);
    if (diff !== 0) return Math.sign(diff);
  }
  return 0;
}

/**
 * A stable identifier derived from the primary server name, used to give
 * upstreams, rate-limit zones and map variables names that will not collide
 * when several generated sites are included into the same `http {}` block.
 */
export function siteId(config: SiteConfig): string {
  const base = (config.serverNames.find((n) => n !== "_") ?? "default").replace(/^\*\./, "wildcard.");
  const id = base.toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "");
  return id || "site";
}
