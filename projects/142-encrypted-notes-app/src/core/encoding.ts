/**
 * Byte/string conversions used by the crypto layer.
 *
 * WebCrypto works on raw bytes, but the vault is stored as JSON, so every
 * binary value (salts, IVs, ciphertexts) is carried as standard base64.
 */

/** A Uint8Array backed by a plain ArrayBuffer, which is what WebCrypto accepts. */
export type Bytes = Uint8Array<ArrayBuffer>;

const encoder = new TextEncoder();
// fatal: true makes invalid UTF-8 throw instead of silently becoming U+FFFD.
const decoder = new TextDecoder("utf-8", { fatal: true });

export function utf8Encode(text: string): Bytes {
  return encoder.encode(text) as Bytes;
}

export function utf8Decode(bytes: Uint8Array): string {
  return decoder.decode(bytes);
}

export function toBase64(bytes: Uint8Array): string {
  // Build the binary string in chunks so very large notes don't blow the
  // argument limit of String.fromCharCode.
  let binary = "";
  const CHUNK = 0x8000;
  for (let i = 0; i < bytes.length; i += CHUNK) {
    binary += String.fromCharCode(...bytes.subarray(i, i + CHUNK));
  }
  return btoa(binary);
}

const BASE64_RE = /^(?:[A-Za-z0-9+/]{4})*(?:[A-Za-z0-9+/]{2}==|[A-Za-z0-9+/]{3}=)?$/;

/** Decode standard base64. Throws on anything that is not canonical base64. */
export function fromBase64(text: string): Bytes {
  if (!BASE64_RE.test(text)) {
    throw new TypeError("Invalid base64 string");
  }
  const binary = atob(text);
  const out = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i++) out[i] = binary.charCodeAt(i);
  return out;
}

/**
 * Compare two byte arrays in time that depends only on their length, not on
 * where the first difference is. Useful whenever secrets are compared.
 */
export function constantTimeEqual(a: Uint8Array, b: Uint8Array): boolean {
  if (a.length !== b.length) return false;
  let diff = 0;
  for (let i = 0; i < a.length; i++) diff |= a[i]! ^ b[i]!;
  return diff === 0;
}
