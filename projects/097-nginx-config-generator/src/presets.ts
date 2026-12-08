/**
 * Ready-made starting points. Each preset is a partial config layered over
 * DEFAULTS, so it only lists what differs from them.
 */
import type { SiteConfig } from "./config.js";

export interface Preset {
  name: string;
  description: string;
  values: Partial<SiteConfig>;
}

export const PRESETS: readonly Preset[] = [
  {
    name: "static",
    description: "Plain static website served from disk",
    values: { kind: "static", serverNames: ["example.com", "www.example.com"] },
  },
  {
    name: "spa",
    description: "React/Vue/Svelte app with client-side routing and HTTPS",
    values: {
      kind: "spa",
      serverNames: ["app.example.com"],
      root: "/var/www/app/dist",
      tls: true,
      hsts: true,
    },
  },
  {
    name: "reverse-proxy",
    description: "HTTPS in front of a single local app server (Node, Django, Go...)",
    values: {
      kind: "proxy",
      serverNames: ["api.example.com"],
      upstreams: [{ address: "127.0.0.1:3000", weight: 1, backup: false }],
      tls: true,
      hsts: true,
      clientMaxBodySize: "10m",
      rateLimit: 10,
    },
  },
  {
    name: "load-balancer",
    description: "Spread traffic over several backends with a hot spare",
    values: {
      kind: "proxy",
      serverNames: ["shop.example.com"],
      upstreams: [
        { address: "10.0.0.11:8080", weight: 2, backup: false },
        { address: "10.0.0.12:8080", weight: 1, backup: false },
        { address: "10.0.0.13:8080", weight: 1, backup: true },
      ],
      lbMethod: "least_conn",
      tls: true,
      hsts: true,
      rateLimit: 50,
      rateBurst: 100,
    },
  },
  {
    name: "websocket",
    description: "Real-time app that needs WebSocket upgrades",
    values: {
      kind: "proxy",
      serverNames: ["chat.example.com"],
      upstreams: [{ address: "127.0.0.1:4000", weight: 1, backup: false }],
      websocket: true,
      tls: true,
    },
  },
  {
    name: "local-dev",
    description: "Plain HTTP proxy on localhost:8080 for local development",
    values: {
      kind: "proxy",
      serverNames: ["localhost"],
      listenPort: 8080,
      ipv6: false,
      upstreams: [{ address: "127.0.0.1:5173", weight: 1, backup: false }],
      websocket: true,
      http2: false,
      securityHeaders: false,
    },
  },
];

export function findPreset(name: string): Preset | undefined {
  return PRESETS.find((p) => p.name === name);
}
