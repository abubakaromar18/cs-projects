import { test } from "node:test";
import assert from "node:assert/strict";
import { DecryptionError, IV_BYTES, deriveKey, newKdfParams, open, seal } from "../src/core/crypto.js";
import { constantTimeEqual, fromBase64, toBase64, utf8Decode, utf8Encode } from "../src/core/encoding.js";

const FAST = 1_000; // low iteration count keeps tests quick

test("base64 round-trips arbitrary bytes", () => {
  const bytes = new Uint8Array(300).map((_, i) => (i * 37) % 256);
  assert.deepEqual(fromBase64(toBase64(bytes)), bytes);
  assert.equal(toBase64(utf8Encode("hi")), "aGk=");
});

test("fromBase64 rejects non-canonical input", () => {
  for (const bad of ["abc", "a===", "@@@@", "aGk"]) assert.throws(() => fromBase64(bad), TypeError);
});

test("utf8 handles non-ASCII text and rejects invalid sequences", () => {
  const s = "naïve café — 日本語 🔐";
  assert.equal(utf8Decode(utf8Encode(s)), s);
  assert.throws(() => utf8Decode(new Uint8Array([0xff, 0xfe])));
});

test("constantTimeEqual", () => {
  assert.ok(constantTimeEqual(new Uint8Array([1, 2, 3]), new Uint8Array([1, 2, 3])));
  assert.ok(!constantTimeEqual(new Uint8Array([1, 2, 3]), new Uint8Array([1, 2, 4])));
  assert.ok(!constantTimeEqual(new Uint8Array([1, 2]), new Uint8Array([1, 2, 3])));
});

test("newKdfParams uses a fresh 16-byte salt each time", () => {
  const a = newKdfParams(FAST);
  const b = newKdfParams(FAST);
  assert.equal(fromBase64(a.salt).length, 16);
  assert.notEqual(a.salt, b.salt);
  assert.throws(() => newKdfParams(0), RangeError);
});

test("PBKDF2-HMAC-SHA256 matches a published test vector", async () => {
  // Known PBKDF2-HMAC-SHA256 vector: P="password", S="salt", c=1, dkLen=32
  const base = await crypto.subtle.importKey("raw", utf8Encode("password"), "PBKDF2", false, ["deriveBits"]);
  const bits = await crypto.subtle.deriveBits({ name: "PBKDF2", hash: "SHA-256", salt: utf8Encode("salt"), iterations: 1 }, base, 256);
  const hex = Buffer.from(bits).toString("hex");
  assert.equal(hex, "120fb6cffcf8b32c43e7225256c4f837a86548c92ccc35480805987cb70be17b");
});

test("derived keys are AES-GCM-256 and non-extractable", async () => {
  const key = await deriveKey("pw", newKdfParams(FAST));
  assert.equal(key.extractable, false);
  assert.deepEqual(key.algorithm, { name: "AES-GCM", length: 256 });
  await assert.rejects(crypto.subtle.exportKey("raw", key));
});

test("seal/open round-trip", async () => {
  const key = await deriveKey("correct horse", newKdfParams(FAST));
  const sealed = await seal(key, "secret 🤫", "ctx");
  assert.equal(fromBase64(sealed.iv).length, IV_BYTES);
  // ciphertext = plaintext bytes + 16-byte tag
  assert.equal(fromBase64(sealed.ct).length, utf8Encode("secret 🤫").length + 16);
  assert.equal(await open(key, sealed, "ctx"), "secret 🤫");
});

test("same plaintext encrypts differently every time (random IV)", async () => {
  const key = await deriveKey("pw", newKdfParams(FAST));
  const ivs = new Set<string>();
  const cts = new Set<string>();
  for (let i = 0; i < 50; i++) {
    const s = await seal(key, "same", "a");
    ivs.add(s.iv);
    cts.add(s.ct);
  }
  assert.equal(ivs.size, 50);
  assert.equal(cts.size, 50);
});

test("wrong key, wrong AAD, flipped bit and bad IV all fail authentication", async () => {
  const params = newKdfParams(FAST);
  const key = await deriveKey("right", params);
  const wrong = await deriveKey("wrong", params);
  const sealed = await seal(key, "attack at dawn", "note-1");

  await assert.rejects(open(wrong, sealed, "note-1"), DecryptionError);
  await assert.rejects(open(key, sealed, "note-2"), DecryptionError);

  const ct = fromBase64(sealed.ct);
  ct[0]! ^= 0x01;
  await assert.rejects(open(key, { iv: sealed.iv, ct: toBase64(ct) }, "note-1"), DecryptionError);

  const tag = fromBase64(sealed.ct);
  tag[tag.length - 1]! ^= 0x80;
  await assert.rejects(open(key, { iv: sealed.iv, ct: toBase64(tag) }, "note-1"), DecryptionError);

  await assert.rejects(open(key, { iv: toBase64(new Uint8Array(8)), ct: sealed.ct }, "note-1"), DecryptionError);
  await assert.rejects(open(key, { iv: "not base64!", ct: sealed.ct }, "note-1"), DecryptionError);
});

test("same password with a different salt gives a different key", async () => {
  const k1 = await deriveKey("pw", newKdfParams(FAST));
  const k2 = await deriveKey("pw", newKdfParams(FAST));
  const sealed = await seal(k1, "x", "");
  await assert.rejects(open(k2, sealed, ""), DecryptionError);
});

test("passwords are Unicode-normalised (NFC) before key derivation", async () => {
  const params = newKdfParams(FAST);
  const composed = await deriveKey("caf\u00e9", params);
  const decomposed = await deriveKey("cafe\u0301", params);
  assert.equal(await open(decomposed, await seal(composed, "ok", ""), ""), "ok");
});
