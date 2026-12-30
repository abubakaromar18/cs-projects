import { test } from "node:test";
import assert from "node:assert/strict";
import {
  NoteNotFoundError,
  Vault,
  VaultFormatError,
  VaultLockedError,
  WrongPasswordError,
  parseVaultFile,
} from "../src/core/vault.js";
import { MemoryStore, WebStorageStore } from "../src/core/storage.js";
import { fromBase64, toBase64 } from "../src/core/encoding.js";

const FAST = { iterations: 1_000 };
const UNLOCK = { minIterations: 1_000 };

function clock(start = 1_700_000_000_000) {
  let t = start;
  return () => (t += 1000);
}

test("create, add, list, then unlock from serialized JSON", async () => {
  const v = await Vault.create("hunter2!!", { ...FAST, now: clock() });
  const a = await v.add({ title: "Groceries", body: "eggs, milk" });
  const b = await v.add({ title: "  Diary  ", body: "Dear diary…" });
  assert.equal(b.title, "Diary", "titles are trimmed");
  assert.equal(v.size, 2);

  const json = v.serialize();
  assert.ok(!json.includes("Groceries") && !json.includes("eggs") && !json.includes("diary"), "no plaintext on disk");

  const reopened = await Vault.unlock(json, "hunter2!!", UNLOCK);
  const notes = await reopened.list();
  assert.deepEqual(notes.map((n) => n.id), [b.id, a.id], "newest first");
  assert.equal(notes[1]!.body, "eggs, milk");
});

test("wrong password is reported as WrongPasswordError", async () => {
  const v = await Vault.create("right password", FAST);
  await assert.rejects(Vault.unlock(v.serialize(), "wrong password", UNLOCK), WrongPasswordError);
});

test("empty vaults still verify the password", async () => {
  const v = await Vault.create("pw-empty", FAST);
  assert.equal(v.size, 0);
  await assert.rejects(Vault.unlock(v.toJSON(), "nope", UNLOCK), WrongPasswordError);
  assert.equal((await Vault.unlock(v.toJSON(), "pw-empty", UNLOCK)).size, 0);
});

test("update re-encrypts with a fresh IV and keeps timestamps monotonic", async () => {
  let t = 5_000;
  const v = await Vault.create("pw", { ...FAST, now: () => t });
  const n = await v.add({ title: "t", body: "one" });
  const ivBefore = v.toJSON().notes[0]!.iv;
  t = 1_000; // clock moves backwards
  const u = await v.update(n.id, { title: "t", body: "two" });
  assert.equal(u.createdAt, 5_000);
  assert.ok(u.updatedAt > n.updatedAt);
  assert.notEqual(v.toJSON().notes[0]!.iv, ivBefore);
  assert.equal((await v.get(n.id)).body, "two");
});

test("remove deletes and unknown ids throw", async () => {
  const v = await Vault.create("pw", FAST);
  const n = await v.add({ title: "x", body: "" });
  v.remove(n.id);
  assert.equal(v.size, 0);
  assert.throws(() => v.remove(n.id), NoteNotFoundError);
  await assert.rejects(v.get("missing"), NoteNotFoundError);
  await assert.rejects(v.update("missing", { title: "", body: "" }), NoteNotFoundError);
});

test("lock drops the key", async () => {
  const v = await Vault.create("pw", FAST);
  await v.add({ title: "x", body: "y" });
  v.lock();
  assert.ok(v.isLocked);
  await assert.rejects(v.list(), VaultLockedError);
  await assert.rejects(v.add({ title: "a", body: "b" }), VaultLockedError);
  assert.throws(() => v.remove("x"), VaultLockedError);
  // Still serializable after locking, e.g. for a final save.
  assert.equal(parseVaultFile(v.serialize()).notes.length, 1);
});

test("tampering with a note's ciphertext is detected", async () => {
  const v = await Vault.create("pw", FAST);
  await v.add({ title: "x", body: "y" });
  const file = v.toJSON();
  const ct = fromBase64(file.notes[0]!.ct);
  ct[3]! ^= 0xff;
  file.notes[0]!.ct = toBase64(ct);
  const reopened = await Vault.unlock(file, "pw", UNLOCK);
  await assert.rejects(reopened.list(), /Decryption failed/);
});

test("metadata is authenticated: editing a timestamp breaks the note", async () => {
  const v = await Vault.create("pw", FAST);
  await v.add({ title: "x", body: "y" });
  const file = v.toJSON();
  file.notes[0]!.updatedAt += 1;
  await assert.rejects((await Vault.unlock(file, "pw", UNLOCK)).list(), /Decryption failed/);
});

test("ciphertexts cannot be swapped between notes (AAD binds the id)", async () => {
  const v = await Vault.create("pw", { ...FAST, now: () => 42 });
  await v.add({ title: "a", body: "alpha" });
  await v.add({ title: "b", body: "beta" });
  const file = v.toJSON();
  const [n0, n1] = file.notes as [typeof file.notes[0], typeof file.notes[0]];
  [n0.iv, n1.iv, n0.ct, n1.ct] = [n1.iv, n0.iv, n1.ct, n0.ct];
  const reopened = await Vault.unlock(file, "pw", UNLOCK);
  await assert.rejects(reopened.get(n0.id), /Decryption failed/);
});

test("changePassword re-keys everything and rejects a wrong current password", async () => {
  const v = await Vault.create("old-pass", FAST);
  const n = await v.add({ title: "keep", body: "me" });
  const oldSalt = v.toJSON().kdf.salt;
  const oldCt = v.toJSON().notes[0]!.ct;

  await assert.rejects(v.changePassword("not-it", "new-pass", FAST), WrongPasswordError);
  assert.equal(v.toJSON().kdf.salt, oldSalt, "failed change leaves the vault untouched");

  await v.changePassword("old-pass", "new-pass", FAST);
  const file = v.toJSON();
  assert.notEqual(file.kdf.salt, oldSalt);
  assert.notEqual(file.notes[0]!.ct, oldCt);
  assert.equal((await v.get(n.id)).body, "me", "still usable in memory");

  await assert.rejects(Vault.unlock(file, "old-pass", UNLOCK), WrongPasswordError);
  const reopened = await Vault.unlock(file, "new-pass", UNLOCK);
  assert.deepEqual(await reopened.get(n.id), await v.get(n.id));
});

test("unlock refuses vaults with a downgraded iteration count", async () => {
  const v = await Vault.create("pw", FAST);
  await assert.rejects(Vault.unlock(v.serialize(), "pw"), VaultFormatError, "default minimum is 100k");
  await assert.rejects(Vault.unlock(v.serialize(), "pw", { minIterations: 5_000 }), /below the minimum/);
});

test("default parameters use 600k PBKDF2 iterations", async () => {
  const v = await Vault.create("slow but safe");
  assert.equal(v.iterations, 600_000);
  assert.equal((await Vault.unlock(v.serialize(), "slow but safe")).size, 0);
});

test("parseVaultFile rejects malformed input", async () => {
  const good = (await Vault.create("pw", FAST)).toJSON();
  const cases: unknown[] = [
    "not json",
    "[]",
    { ...good, format: "other" },
    { ...good, version: 2 },
    { ...good, kdf: { ...good.kdf, hash: "MD5" } },
    { ...good, kdf: { ...good.kdf, iterations: -1 } },
    { ...good, check: null },
    { ...good, notes: {} },
    { ...good, notes: [{ id: "a", createdAt: 1, updatedAt: 1, iv: "x" }] },
    { ...good, notes: [{ id: "a", createdAt: "yesterday", updatedAt: 1, iv: "x", ct: "y" }] },
    {
      ...good,
      notes: [
        { id: "a", createdAt: 1, updatedAt: 1, iv: "x", ct: "y" },
        { id: "a", createdAt: 1, updatedAt: 1, iv: "x", ct: "y" },
      ],
    },
  ];
  for (const c of cases) assert.throws(() => parseVaultFile(c), VaultFormatError, JSON.stringify(c));
  // Unknown extra fields are dropped, not carried along.
  const extra = parseVaultFile({ ...good, evil: true }) as unknown as Record<string, unknown>;
  assert.equal(extra.evil, undefined);
});

test("content validation", async () => {
  const v = await Vault.create("pw", FAST);
  await assert.rejects(v.add({ title: "x".repeat(201), body: "" }), RangeError);
  await assert.rejects(v.add({ title: 1 as unknown as string, body: "" }), TypeError);
  await assert.rejects(Vault.create("", FAST), RangeError);
});

test("stores persist the serialized vault", async () => {
  const mem = new MemoryStore();
  assert.equal(mem.load(), null);
  const v = await Vault.create("pw", FAST);
  await v.add({ title: "persist", body: "me" });
  mem.save(v.serialize());
  assert.equal((await (await Vault.unlock(mem.load()!, "pw", UNLOCK)).list())[0]!.title, "persist");
  mem.clear();
  assert.equal(mem.load(), null);

  const backing = new Map<string, string>();
  const web = new WebStorageStore({
    getItem: (k) => backing.get(k) ?? null,
    setItem: (k, val) => void backing.set(k, val),
    removeItem: (k) => void backing.delete(k),
  });
  web.save("data");
  assert.equal(backing.get("encrypted-notes.vault.v1"), "data");
  assert.equal(web.load(), "data");
  web.clear();
  assert.equal(web.load(), null);
});
