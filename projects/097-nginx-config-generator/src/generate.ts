/**
 * Builds the nginx AST for a validated SiteConfig and renders it to text.
 *
 * The output is meant to be dropped into `/etc/nginx/conf.d/` or
 * `sites-available/`, i.e. it is included *inside* the main `http {}` block.
 * That is why it can declare `upstream`, `map` and `limit_req_zone`.
 */
import { block, blank, comment, d, render, type Node } from "./ast.js";
import { compareVersions, siteId, type SiteConfig } from "./config.js";
import { validate, type FieldError } from "./validate.js";

export interface GenerateResult {
  ok: boolean;
  /** The rendered config (empty when there are errors). */
  text: string;
  errors: FieldError[];
  warnings: FieldError[];
}

const GZIP_TYPES = [
  "text/plain", "text/css", "text/xml", "application/json", "application/javascript",
  "application/xml", "application/rss+xml", "image/svg+xml", "font/woff2",
];

const STATIC_ASSET_RE = "\\.(?:css|js|mjs|png|jpe?g|gif|webp|avif|svg|ico|woff2?|ttf)$";

/** `listen` directives for one port, optionally on IPv6 too. */
function listen(config: SiteConfig, port: number, params: string[] = []): Node[] {
  const nodes: Node[] = [d("listen", port, ...params)];
  if (config.ipv6) nodes.push(d("listen", `[::]:${port}`, ...params));
  return nodes;
}

/** Unique server names in input order (nginx warns on duplicates). */
function serverNames(config: SiteConfig): string[] {
  const seen = new Set<string>();
  return config.serverNames.filter((n) => !seen.has(n.toLowerCase()) && seen.add(n.toLowerCase()));
}

/** Directives that belong at `http {}` level, before any server block. */
function httpLevel(config: SiteConfig, id: string): Node[] {
  const nodes: Node[] = [];

  if (config.rateLimit > 0) {
    nodes.push(
      comment(`Rate limit: ${config.rateLimit} req/s per client IP (10 MB of state ≈ 160k IPs)`),
      d("limit_req_zone", "$binary_remote_addr", `zone=${id}_limit:10m`, `rate=${config.rateLimit}r/s`),
      blank(),
    );
  }

  if (config.kind === "proxy") {
    const primary = config.upstreams.filter((u) => !u.backup).length;
    nodes.push(
      comment(`${primary} primary backend(s), ${config.lbMethod.replace("_", " ")} balancing`),
      block("upstream", [`${id}_backend`], [
        config.lbMethod !== "round_robin" && d(config.lbMethod),
        ...config.upstreams.map((u) => {
          const params: string[] = [];
          if (u.weight !== 1) params.push(`weight=${u.weight}`);
          if (u.backup) params.push("backup");
          return d("server", u.address, ...params);
        }),
        config.keepalive > 0 && d("keepalive", config.keepalive),
      ]),
      blank(),
    );

    if (config.websocket) {
      // Send `Connection: upgrade` only when the client asked to upgrade;
      // otherwise send an empty Connection header so keep-alive still works.
      nodes.push(
        comment("WebSocket: forward the upgrade handshake only when requested"),
        block("map", ["$http_upgrade", `$${id}_connection_upgrade`], [d("default", "upgrade"), d("''", "close")]),
        blank(),
      );
    }
  }
  return nodes;
}

function tlsDirectives(config: SiteConfig): Node[] {
  return [
    d("ssl_certificate", config.certificate),
    d("ssl_certificate_key", config.certificateKey),
    d("ssl_protocols", "TLSv1.2", "TLSv1.3"),
    d("ssl_prefer_server_ciphers", "off"),
    d("ssl_session_cache", "shared:SSL:10m"),
    d("ssl_session_timeout", "1d"),
    d("ssl_session_tickets", "off"),
  ];
}

/**
 * Response headers. nginx only inherits `add_header` from the enclosing level
 * if the inner level defines none, so all headers live at server level and no
 * location below uses add_header (caching uses `expires` instead).
 */
function headerDirectives(config: SiteConfig): Node[] {
  const nodes: Node[] = [];
  if (config.tls && config.hsts) {
    nodes.push(d("add_header", "Strict-Transport-Security", "max-age=63072000; includeSubDomains", "always"));
  }
  if (config.securityHeaders) {
    nodes.push(
      d("add_header", "X-Content-Type-Options", "nosniff", "always"),
      d("add_header", "X-Frame-Options", "SAMEORIGIN", "always"),
      d("add_header", "Referrer-Policy", "strict-origin-when-cross-origin", "always"),
    );
  }
  return nodes;
}

function gzipDirectives(): Node[] {
  return [
    d("gzip", "on"),
    d("gzip_vary", "on"),
    d("gzip_proxied", "any"),
    d("gzip_comp_level", 5),
    d("gzip_min_length", 1024),
    d("gzip_types", ...GZIP_TYPES),
  ];
}

function limitReq(config: SiteConfig, id: string): Node | false {
  return config.rateLimit > 0 && d("limit_req", `zone=${id}_limit`, `burst=${config.rateBurst}`, "nodelay");
}

/** The locations that actually serve content. */
function contentLocations(config: SiteConfig, id: string): Node[] {
  if (config.kind === "proxy") {
    return [
      block("location", ["/"], [
        limitReq(config, id),
        d("proxy_pass", `http://${id}_backend`),
        d("proxy_http_version", "1.1"),
        d("proxy_set_header", "Host", "$host"),
        d("proxy_set_header", "X-Real-IP", "$remote_addr"),
        d("proxy_set_header", "X-Forwarded-For", "$proxy_add_x_forwarded_for"),
        d("proxy_set_header", "X-Forwarded-Proto", "$scheme"),
        config.websocket
          ? d("proxy_set_header", "Upgrade", "$http_upgrade")
          : false,
        // An empty Connection header lets upstream keep-alive work.
        d("proxy_set_header", "Connection", config.websocket ? `$${id}_connection_upgrade` : ""),
        d("proxy_connect_timeout", "5s"),
        d("proxy_read_timeout", config.websocket ? "1h" : "60s"),
        d("proxy_next_upstream", "error", "timeout", "http_502", "http_503"),
      ]),
    ];
  }

  // static / spa: an SPA falls back to index.html so client-side routes work.
  const fallback = config.kind === "spa" ? `/${config.index}` : "=404";
  const nodes: Node[] = [
    block("location", ["/"], [limitReq(config, id), d("try_files", "$uri", "$uri/", fallback)]),
  ];
  if (config.kind === "spa") {
    nodes.push(
      blank(),
      comment("Never cache the app shell, so new deploys are picked up immediately"),
      block("location", ["=", `/${config.index}`], [d("expires", "-1")]),
    );
  }
  if (config.staticCaching) {
    nodes.push(
      blank(),
      comment("Fingerprinted assets can be cached for a long time"),
      block("location", ["~*", STATIC_ASSET_RE], [
        d("expires", "30d"),
        d("access_log", "off"),
        d("try_files", "$uri", "=404"),
      ]),
    );
  }
  nodes.push(
    blank(),
    comment("Hide dotfiles such as .git and .env (but allow ACME challenges)"),
    block("location", ["~", "/\\.(?!well-known)"], [d("deny", "all")]),
  );
  return nodes;
}

/** The server block that serves the site (HTTPS when TLS is on). */
function mainServer(config: SiteConfig, id: string): Node {
  const modernHttp2 = compareVersions(config.targetVersion, "1.25.1") >= 0;
  const listenNodes = config.tls
    ? listen(config, config.httpsPort, config.http2 && !modernHttp2 ? ["ssl", "http2"] : ["ssl"])
    : listen(config, config.listenPort);

  const sections: Node[][] = [
    [...listenNodes, ...(config.tls && config.http2 && modernHttp2 ? [d("http2", "on")] : []), d("server_name", ...serverNames(config))],
  ];
  if (config.kind !== "proxy") sections.push([d("root", config.root), d("index", config.index)]);
  if (config.tls) sections.push(tlsDirectives(config));
  const headers = headerDirectives(config);
  if (headers.length) sections.push(headers);

  const misc: Node[] = [d("server_tokens", "off")];
  if (config.clientMaxBodySize) misc.push(d("client_max_body_size", config.clientMaxBodySize));
  if (config.accessLog) misc.push(d("access_log", config.accessLog));
  sections.push(misc);
  if (config.gzip) sections.push(gzipDirectives());
  sections.push(contentLocations(config, id));

  // Join sections with blank lines for readability.
  const children = sections.flatMap((s, i) => (i === 0 ? s : [blank(), ...s]));
  return block("server", [], children);
}

/** Plain-HTTP server whose only job is redirecting to HTTPS. */
function redirectServer(config: SiteConfig): Node {
  const httpsSuffix = config.httpsPort === 443 ? "" : `:${config.httpsPort}`;
  return block("server", [], [
    ...listen(config, config.listenPort),
    d("server_name", ...serverNames(config)),
    d("server_tokens", "off"),
    blank(),
    comment("Let certbot renew certificates over plain HTTP"),
    block("location", ["^~", "/.well-known/acme-challenge/"], [d("root", "/var/www/letsencrypt")]),
    blank(),
    block("location", ["/"], [d("return", 301, `https://$host${httpsSuffix}$request_uri`)]),
  ]);
}

/** Build the full AST (exported for tests and for tooling that edits the tree). */
export function buildAst(config: SiteConfig): Node[] {
  const id = siteId(config);
  const kindLabel = { static: "static site", spa: "single-page app", proxy: "reverse proxy" }[config.kind];
  const nodes: Node[] = [
    comment(`${serverNames(config).join(" ")} — ${kindLabel}${config.tls ? " (HTTPS)" : ""}`),
    comment(`Generated by nginx-config-generator for nginx >= ${config.targetVersion}. Test with: nginx -t`),
    blank(),
    ...httpLevel(config, id),
  ];
  if (config.tls && config.redirectHttp) nodes.push(redirectServer(config), blank());
  nodes.push(mainServer(config, id));
  return nodes;
}

/** Validate and render. Never returns a config that failed validation. */
export function generate(config: SiteConfig): GenerateResult {
  const { errors, warnings } = validate(config);
  if (errors.length) return { ok: false, text: "", errors, warnings };
  return { ok: true, text: render(buildAst(config)) + "\n", errors, warnings };
}
