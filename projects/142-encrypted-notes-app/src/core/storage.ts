/**
 * Where the encrypted vault lives. The vault is already ciphertext, so the
 * store needs no security of its own — it only needs to keep a string.
 */

export interface VaultStore {
  load(): string | null;
  save(data: string): void;
  clear(): void;
}

/** Keeps the vault in memory. Used by tests and as a fallback. */
export class MemoryStore implements VaultStore {
  #data: string | null = null;
  load(): string | null {
    return this.#data;
  }
  save(data: string): void {
    this.#data = data;
  }
  clear(): void {
    this.#data = null;
  }
}

/** The subset of the Web Storage API we need (lets tests pass a fake). */
export interface StorageLike {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
  removeItem(key: string): void;
}

/** Persists the vault in `localStorage` under a single key. */
export class WebStorageStore implements VaultStore {
  constructor(
    private readonly storage: StorageLike,
    private readonly key = "encrypted-notes.vault.v1",
  ) {}
  load(): string | null {
    return this.storage.getItem(this.key);
  }
  save(data: string): void {
    this.storage.setItem(this.key, data);
  }
  clear(): void {
    this.storage.removeItem(this.key);
  }
}
