/**
 * Thin, opinionated wrapper around the WebCrypto API.
 *
 *   password ──PBKDF2-HMAC-SHA256(salt, N iterations)──▶ 256-bit AES key
 *   plaintext ──AES-256-GCM(key, random 96-bit IV, AAD)──▶ ciphertext‖tag
 *
 * Design choices:
 * - The derived key is created as *non-extractable*: JavaScript can use it to
 *   encrypt/decrypt but can never read its bytes back out.
 * - Every encryption draws a fresh random 12-byte IV. GCM is catastrophically
 *   broken if an (key, IV) pair is ever reused, and random 96-bit IVs keep the
 *   collision probability negligible for far more notes than anyone writes.
 * - Additional authenticated data (AAD) binds each ciphertext to its context
 *   (e.g. the note id), so ciphertexts cannot be swapped between records.
 */
import { type Bytes, fromBase64, toBase64, utf8Decode, utf8Encode } from "./encoding.js";

/** OWASP (2023) recommendation for PBKDF2-HMAC-SHA256. */
export const DEFAULT_ITERATIONS = 600_000;
/** Refuse to unlock vaults weaker than this unless the caller opts in. */
export const MIN_ITERATIONS = 100_000;
export const SALT_BYTES = 16;
export const IV_BYTES = 12;
export const KEY_BITS = 256;

/** Everything needed to re-derive the key from the password. Stored in clear. */
export interface KdfParams {
  algorithm: "PBKDF2";
  hash: "SHA-256";
  iterations: number;
  /** base64 */
  salt: string;
}

/** An AES-GCM ciphertext together with the IV used to produce it. */
export interface Sealed {
  /** base64, 12 bytes */
  iv: string;
  /** base64, ciphertext with the 16-byte GCM tag appended */
  ct: string;
}

/** Raised when a ciphertext fails authentication (wrong key, tampering, wrong AAD). */
export class DecryptionError extends Error {
  constructor(message = "Decryption failed: wrong password or data was modified") {
    super(message);
    this.name = "DecryptionError";
  }
}

function subtle(): SubtleCrypto {
  const s = globalThis.crypto?.subtle;
  if (!s) {
    throw new Error("WebCrypto is unavailable (a secure context — https or localhost — is required)");
  }
  return s;
}

/** Cryptographically secure random bytes. */
export function randomBytes(length: number): Bytes {
  const out = new Uint8Array(length);
  globalThis.crypto.getRandomValues(out);
  return out;
}

/** Fresh KDF parameters with a new random salt. */
export function newKdfParams(iterations = DEFAULT_ITERATIONS): KdfParams {
  if (!Number.isInteger(iterations) || iterations < 1) {
    throw new RangeError("iterations must be a positive integer");
  }
  return { algorithm: "PBKDF2", hash: "SHA-256", iterations, salt: toBase64(randomBytes(SALT_BYTES)) };
}

/**
 * Stretch a password into an AES-256-GCM key.
 *
 * PBKDF2 is deliberately slow: each guess an attacker makes against a stolen
 * vault costs them `iterations` HMAC computations, and the per-vault salt
 * stops them from precomputing a table that works against every vault.
 */
export async function deriveKey(password: string, params: KdfParams): Promise<CryptoKey> {
  if (params.algorithm !== "PBKDF2" || params.hash !== "SHA-256") {
    throw new Error(`Unsupported KDF: ${params.algorithm}/${params.hash}`);
  }
  const baseKey = await subtle().importKey("raw", utf8Encode(password.normalize("NFC")), "PBKDF2", false, [
    "deriveKey",
  ]);
  return subtle().deriveKey(
    { name: "PBKDF2", hash: "SHA-256", salt: fromBase64(params.salt), iterations: params.iterations },
    baseKey,
    { name: "AES-GCM", length: KEY_BITS },
    false, // non-extractable
    ["encrypt", "decrypt"],
  );
}

/** Encrypt a UTF-8 string, authenticating `aad` alongside it. */
export async function seal(key: CryptoKey, plaintext: string, aad: string): Promise<Sealed> {
  const iv = randomBytes(IV_BYTES);
  const ct = await subtle().encrypt(
    { name: "AES-GCM", iv, additionalData: utf8Encode(aad), tagLength: 128 },
    key,
    utf8Encode(plaintext),
  );
  return { iv: toBase64(iv), ct: toBase64(new Uint8Array(ct)) };
}

/** Decrypt and verify. Throws {@link DecryptionError} if anything does not match. */
export async function open(key: CryptoKey, sealed: Sealed, aad: string): Promise<string> {
  let iv: Bytes;
  let ct: Bytes;
  try {
    iv = fromBase64(sealed.iv);
    ct = fromBase64(sealed.ct);
  } catch {
    throw new DecryptionError("Malformed ciphertext encoding");
  }
  if (iv.length !== IV_BYTES) throw new DecryptionError("Malformed IV");
  let plain: ArrayBuffer;
  try {
    plain = await subtle().decrypt({ name: "AES-GCM", iv, additionalData: utf8Encode(aad), tagLength: 128 }, key, ct);
  } catch {
    // WebCrypto reports a bad tag as a generic OperationError; normalise it.
    throw new DecryptionError();
  }
  return utf8Decode(new Uint8Array(plain));
}
