// Encodes the tester's state into a URL-safe string so a pattern, its flags
// and the sample text can be shared as a link (stored in location.hash).
//
// JSON → UTF-8 bytes → base64url. Going through TextEncoder keeps emoji and
// other non-Latin-1 text intact, which plain btoa() cannot handle.

const KEYS = ['pattern', 'flags', 'text', 'replacement'];

function toBase64Url(bytes) {
  let binary = '';
  for (const b of bytes) binary += String.fromCharCode(b);
  return btoa(binary).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}

function fromBase64Url(str) {
  const b64 = str.replace(/-/g, '+').replace(/_/g, '/');
  const binary = atob(b64 + '='.repeat((4 - (b64.length % 4)) % 4));
  return Uint8Array.from(binary, (ch) => ch.charCodeAt(0));
}

/** Serialise state (only the known keys) into a compact token. */
export function encodeState(state) {
  const picked = {};
  for (const key of KEYS) if (state[key]) picked[key] = state[key];
  return toBase64Url(new TextEncoder().encode(JSON.stringify(picked)));
}

/** Inverse of encodeState; returns null for anything malformed. */
export function decodeState(token) {
  if (!token) return null;
  try {
    const parsed = JSON.parse(new TextDecoder().decode(fromBase64Url(token)));
    if (typeof parsed !== 'object' || parsed === null) return null;
    const state = {};
    for (const key of KEYS) state[key] = typeof parsed[key] === 'string' ? parsed[key] : '';
    return state;
  } catch {
    return null;
  }
}
