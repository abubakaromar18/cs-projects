/**
 * The encrypted vault: a JSON document that is safe to store anywhere.
 *
 * On disk a vault looks like this (all binary values base64):
 *
 *   {
 *     "format": "encrypted-notes", "version": 1,
 *     "kdf":   { "algorithm": "PBKDF2", "hash": "SHA-256", "iterations": 600000, "salt": "…" },
 *     "check": { "iv": "…", "ct": "…" },          ← encrypts a known constant
 *     "notes": [ { "id": "…", "createdAt": 1700000000000, "updatedAt": …, "iv": "…", "ct": "…" } ]
 *   }
 *
 * Only ids and timestamps are visible without the password. The title and body
 * of every note are encrypted together, and the visible metadata is fed in as
 * AAD, so editing a timestamp or moving a ciphertext to another id makes that
 * note fail to decrypt rather than silently changing it.
 *
 * The `check` record lets unlock() tell "wrong password" apart from "a note was
 * damaged", and lets an empty vault still verify the password.
 */
import {
  DEFAULT_ITERATIONS,
  DecryptionError,
  type KdfParams,
  MIN_ITERATIONS,
  type Sealed,
  deriveKey,
  newKdfParams,
  open,
  seal,
} from "./crypto.js";

export const VAULT_FORMAT = "encrypted-notes";
export const VAULT_VERSION = 1;
const CHECK_PLAINTEXT = "encrypted-notes:v1:check";
const CHECK_AAD = "encrypted-notes/v1/check";
export const MAX_TITLE_LENGTH = 200;
export const MAX_BODY_LENGTH = 1_000_000;

/** What the user types. */
export interface NoteContent {
  title: string;
  body: string;
}

/** A decrypted note. */
export interface Note extends NoteContent {
  id: string;
  createdAt: number;
  updatedAt: number;
}

/** A note as stored: clear metadata plus the sealed content. */
export interface StoredNote extends Sealed {
  id: string;
  createdAt: number;
  updatedAt: number;
}

export interface VaultFile {
  format: typeof VAULT_FORMAT;
  version: typeof VAULT_VERSION;
  kdf: KdfParams;
  check: Sealed;
  notes: StoredNote[];
}

export class WrongPasswordError extends Error {
  constructor() {
    super("Wrong password");
    this.name = "WrongPasswordError";
  }
}
export class VaultLockedError extends Error {
  constructor() {
    super("The vault is locked");
    this.name = "VaultLockedError";
  }
}
export class VaultFormatError extends Error {
  constructor(message: string) {
    super(`Invalid vault file: ${message}`);
    this.name = "VaultFormatError";
  }
}
export class NoteNotFoundError extends Error {
  constructor(id: string) {
    super(`No note with id ${id}`);
    this.name = "NoteNotFoundError";
  }
}

export interface VaultOptions {
  /** PBKDF2 iteration count for new keys. */
  iterations?: number;
  /** Clock, injectable for tests. */
  now?: () => number;
  /** Id generator, injectable for tests. */
  newId?: () => string;
}

export interface UnlockOptions extends Omit<VaultOptions, "iterations"> {
  /**
   * Refuse vaults whose stored iteration count is below this. An attacker who
   * can edit the vault file could otherwise lower it and make the next
   * re-encryption (e.g. a password change) far cheaper to brute-force.
   */
  minIterations?: number;
}

function noteAad(meta: { id: string; createdAt: number; updatedAt: number }): string {
  return `encrypted-notes/v1/note/${meta.id}/${meta.createdAt}/${meta.updatedAt}`;
}

function validateContent(content: NoteContent): NoteContent {
  if (typeof content.title !== "string" || typeof content.body !== "string") {
    throw new TypeError("title and body must be strings");
  }
  const title = content.title.trim();
  if (title.length > MAX_TITLE_LENGTH) throw new RangeError(`title is longer than ${MAX_TITLE_LENGTH} characters`);
  if (content.body.length > MAX_BODY_LENGTH) throw new RangeError("note body is too large");
  return { title, body: content.body };
}

// ── Validation of untrusted vault JSON ──────────────────────────────────────

function isRecord(v: unknown): v is Record<string, unknown> {
  return typeof v === "object" && v !== null && !Array.isArray(v);
}
function isSealed(v: unknown): v is Sealed {
  return isRecord(v) && typeof v.iv === "string" && typeof v.ct === "string";
}
function isTimestamp(v: unknown): v is number {
  return typeof v === "number" && Number.isSafeInteger(v) && v >= 0;
}

/** Parse and structurally validate a vault. Accepts a JSON string or an object. */
export function parseVaultFile(input: string | unknown): VaultFile {
  let data: unknown = input;
  if (typeof input === "string") {
    try {
      data = JSON.parse(input);
    } catch {
      throw new VaultFormatError("not valid JSON");
    }
  }
  if (!isRecord(data)) throw new VaultFormatError("expected an object");
  if (data.format !== VAULT_FORMAT) throw new VaultFormatError("not an encrypted-notes vault");
  if (data.version !== VAULT_VERSION) throw new VaultFormatError(`unsupported version ${String(data.version)}`);
  const kdf = data.kdf;
  if (
    !isRecord(kdf) ||
    kdf.algorithm !== "PBKDF2" ||
    kdf.hash !== "SHA-256" ||
    !Number.isSafeInteger(kdf.iterations) ||
    (kdf.iterations as number) < 1 ||
    typeof kdf.salt !== "string"
  ) {
    throw new VaultFormatError("bad kdf parameters");
  }
  if (!isSealed(data.check)) throw new VaultFormatError("missing password check");
  if (!Array.isArray(data.notes)) throw new VaultFormatError("notes must be an array");
  const seen = new Set<string>();
  const notes: StoredNote[] = data.notes.map((n, i) => {
    if (!isRecord(n) || typeof n.id !== "string" || n.id === "" || !isSealed(n)) {
      throw new VaultFormatError(`note ${i} is malformed`);
    }
    if (!isTimestamp(n.createdAt) || !isTimestamp(n.updatedAt)) {
      throw new VaultFormatError(`note ${i} has bad timestamps`);
    }
    if (seen.has(n.id)) throw new VaultFormatError(`duplicate note id ${n.id}`);
    seen.add(n.id);
    return { id: n.id, createdAt: n.createdAt, updatedAt: n.updatedAt, iv: n.iv, ct: n.ct };
  });
  return {
    format: VAULT_FORMAT,
    version: VAULT_VERSION,
    kdf: { algorithm: "PBKDF2", hash: "SHA-256", iterations: kdf.iterations as number, salt: kdf.salt },
    check: { iv: data.check.iv, ct: data.check.ct },
    notes,
  };
}

// ── The vault itself ────────────────────────────────────────────────────────

export class Vault {
  #file: VaultFile;
  #key: CryptoKey | null;
  readonly #now: () => number;
  readonly #newId: () => string;

  private constructor(file: VaultFile, key: CryptoKey, opts: VaultOptions) {
    this.#file = file;
    this.#key = key;
    this.#now = opts.now ?? (() => Date.now());
    this.#newId = opts.newId ?? (() => globalThis.crypto.randomUUID());
  }

  /** Create a new, empty vault protected by `password`. */
  static async create(password: string, opts: VaultOptions = {}): Promise<Vault> {
    if (password.length === 0) throw new RangeError("password must not be empty");
    const kdf = newKdfParams(opts.iterations ?? DEFAULT_ITERATIONS);
    const key = await deriveKey(password, kdf);
    const check = await seal(key, CHECK_PLAINTEXT, CHECK_AAD);
    return new Vault({ format: VAULT_FORMAT, version: VAULT_VERSION, kdf, check, notes: [] }, key, opts);
  }

  /** Open an existing vault. Throws {@link WrongPasswordError} for a bad password. */
  static async unlock(input: string | VaultFile, password: string, opts: UnlockOptions = {}): Promise<Vault> {
    const file = parseVaultFile(input);
    const min = opts.minIterations ?? MIN_ITERATIONS;
    if (file.kdf.iterations < min) {
      throw new VaultFormatError(`iteration count ${file.kdf.iterations} is below the minimum of ${min}`);
    }
    const key = await deriveKey(password, file.kdf);
    let check: string;
    try {
      check = await open(key, file.check, CHECK_AAD);
    } catch (e) {
      if (e instanceof DecryptionError) throw new WrongPasswordError();
      throw e;
    }
    if (check !== CHECK_PLAINTEXT) throw new WrongPasswordError();
    return new Vault(file, key, opts);
  }

  get isLocked(): boolean {
    return this.#key === null;
  }

  get size(): number {
    return this.#file.notes.length;
  }

  get iterations(): number {
    return this.#file.kdf.iterations;
  }

  /** Forget the key. The object can still be serialized, but not read or changed. */
  lock(): void {
    this.#key = null;
  }

  #requireKey(): CryptoKey {
    if (!this.#key) throw new VaultLockedError();
    return this.#key;
  }

  async #decrypt(key: CryptoKey, stored: StoredNote): Promise<Note> {
    const json = await open(key, stored, noteAad(stored));
    const content = JSON.parse(json) as NoteContent;
    return { id: stored.id, createdAt: stored.createdAt, updatedAt: stored.updatedAt, title: content.title, body: content.body };
  }

  async #encrypt(key: CryptoKey, note: Note): Promise<StoredNote> {
    const sealed = await seal(key, JSON.stringify({ title: note.title, body: note.body }), noteAad(note));
    return { id: note.id, createdAt: note.createdAt, updatedAt: note.updatedAt, ...sealed };
  }

  /** Decrypt every note, newest first. A tampered note rejects the whole call. */
  async list(): Promise<Note[]> {
    const key = this.#requireKey();
    const notes = await Promise.all(this.#file.notes.map((n) => this.#decrypt(key, n)));
    return notes.sort((a, b) => b.updatedAt - a.updatedAt || a.id.localeCompare(b.id));
  }

  async get(id: string): Promise<Note> {
    const key = this.#requireKey();
    const stored = this.#file.notes.find((n) => n.id === id);
    if (!stored) throw new NoteNotFoundError(id);
    return this.#decrypt(key, stored);
  }

  async add(content: NoteContent): Promise<Note> {
    const key = this.#requireKey();
    const { title, body } = validateContent(content);
    const t = this.#now();
    const note: Note = { id: this.#newId(), createdAt: t, updatedAt: t, title, body };
    if (this.#file.notes.some((n) => n.id === note.id)) throw new Error("id collision");
    this.#file.notes.push(await this.#encrypt(key, note));
    return note;
  }

  async update(id: string, content: NoteContent): Promise<Note> {
    const key = this.#requireKey();
    const index = this.#file.notes.findIndex((n) => n.id === id);
    if (index < 0) throw new NoteNotFoundError(id);
    const { title, body } = validateContent(content);
    const existing = this.#file.notes[index]!;
    // Keep timestamps strictly increasing even if the clock goes backwards.
    const updatedAt = Math.max(this.#now(), existing.updatedAt + 1);
    const note: Note = { id, createdAt: existing.createdAt, updatedAt, title, body };
    // A fresh IV is drawn inside seal(), so re-encrypting never reuses one.
    this.#file.notes[index] = await this.#encrypt(key, note);
    return note;
  }

  remove(id: string): void {
    this.#requireKey();
    const index = this.#file.notes.findIndex((n) => n.id === id);
    if (index < 0) throw new NoteNotFoundError(id);
    this.#file.notes.splice(index, 1);
  }

  /**
   * Re-encrypt everything under a key derived from `newPassword` with a fresh
   * salt. The current password is re-checked first. The vault is only replaced
   * once every note has been re-encrypted, so a failure leaves it unchanged.
   */
  async changePassword(currentPassword: string, newPassword: string, opts: { iterations?: number } = {}): Promise<void> {
    const oldKey = this.#requireKey();
    if (newPassword.length === 0) throw new RangeError("password must not be empty");
    const verifyKey = await deriveKey(currentPassword, this.#file.kdf);
    try {
      await open(verifyKey, this.#file.check, CHECK_AAD);
    } catch {
      throw new WrongPasswordError();
    }
    const notes = await Promise.all(this.#file.notes.map((n) => this.#decrypt(oldKey, n)));
    const kdf = newKdfParams(opts.iterations ?? Math.max(this.#file.kdf.iterations, DEFAULT_ITERATIONS));
    const newKey = await deriveKey(newPassword, kdf);
    const check = await seal(newKey, CHECK_PLAINTEXT, CHECK_AAD);
    const stored = await Promise.all(notes.map((n) => this.#encrypt(newKey, n)));
    // Preserve the original storage order.
    const order = new Map(this.#file.notes.map((n, i) => [n.id, i]));
    stored.sort((a, b) => order.get(a.id)! - order.get(b.id)!);
    this.#file = { format: VAULT_FORMAT, version: VAULT_VERSION, kdf, check, notes: stored };
    this.#key = newKey;
  }

  /** A deep copy of the encrypted vault, safe to persist or export. */
  toJSON(): VaultFile {
    return structuredClone(this.#file);
  }

  serialize(): string {
    return JSON.stringify(this.#file);
  }
}
