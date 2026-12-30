# 142 · Encrypted Notes App

A private notes app that runs entirely in the browser and encrypts every note before it reaches storage. Keys are derived from your password with **PBKDF2-HMAC-SHA256** (600,000 iterations) and notes are sealed with **AES-256-GCM**, using only the built-in **WebCrypto API**. There are no runtime dependencies and no server. The password is never stored, and the page's Content-Security-Policy forbids network requests, so plaintext never leaves the tab.

**Level:** Intermediate · **Area:** Security

## Features

- Create a password-protected vault, with a live password-strength meter.
- Add, edit, search and delete notes. Ctrl/⌘+S saves.
- **Only ciphertext is persisted**, in `localStorage`. The tests check that no plaintext appears in the stored JSON.
- **Auto-lock** after 5 minutes idle, or after the tab has been hidden for a minute. Locking drops the key and clears the DOM.
- **Change password**: every note is re-encrypted under a new key with a new salt. The change is all-or-nothing.
- **Export/import** the encrypted vault as JSON. Backups stay encrypted.
- Tampering is detected. Changing a single bit of a note, its timestamps or its id makes it fail to decrypt.

## CS & security concepts demonstrated

| Concept | Where |
|---|---|
| **Password-based key derivation (PBKDF2).** A slow, salted KDF turns a low-entropy password into a 256-bit key. The iteration count makes every brute-force guess cost 600k HMACs, and the random 16-byte salt per vault defeats rainbow tables. | `src/core/crypto.ts` → `deriveKey` |
| **Authenticated encryption (AES-GCM).** It gives confidentiality and integrity in one primitive: a 128-bit tag is checked before any plaintext is released. | `seal` / `open` |
| **Nonce discipline.** A fresh random 96-bit IV is used for every encryption, including re-saves, because reusing an IV under GCM leaks the XOR of plaintexts and lets an attacker forge tags. | `seal`, test "same plaintext encrypts differently" |
| **Associated data (AAD).** Each note's id and timestamps are authenticated but not encrypted, so ciphertexts can't be swapped between notes and metadata can't be edited unnoticed. | `noteAad` in `src/core/vault.ts` |
| **Non-extractable keys.** The `CryptoKey` can encrypt and decrypt, but JavaScript can never read its bytes. | `deriveKey(..., false, ...)` |
| **Password verifier.** A known constant encrypted under the key tells "wrong password" apart from "corrupted note", and works on an empty vault. | `check` record |
| **Downgrade protection.** Unlock refuses a vault whose stored iteration count was lowered below a minimum. | `UnlockOptions.minIterations` |
| **Validating untrusted input.** Imported JSON is checked field by field, and unknown fields are dropped. | `parseVaultFile` |
| **Unicode normalisation.** Passwords are NFC-normalised, so `é` typed two different ways derives the same key. | `deriveKey` |
| **Entropy estimation.** Pool-size entropy, with penalties for common passwords, runs and repeats. | `src/core/strength.ts` |
| **Defence in depth in the UI.** Text is set only with `textContent`/`.value` (no `innerHTML`), behind a strict CSP and an idle auto-lock. | `src/ui/app.ts`, `index.html` |
| **Dependency injection for testability.** The clock, id generator, storage backend and timer scheduler are all injectable. | `VaultOptions`, `VaultStore`, `Scheduler` |

### Vault format

```json
{
  "format": "encrypted-notes", "version": 1,
  "kdf":   { "algorithm": "PBKDF2", "hash": "SHA-256", "iterations": 600000, "salt": "base64…" },
  "check": { "iv": "base64…", "ct": "base64…" },
  "notes": [
    { "id": "6f1c…", "createdAt": 1767105960000, "updatedAt": 1767106020000,
      "iv": "base64(12 bytes)", "ct": "base64(AES-GCM(JSON{title,body}) ‖ 16-byte tag)" }
  ]
}
```

### Threat model & limitations

- **Protects against:** someone who obtains the stored or exported vault (a stolen laptop, a synced backup). They see the number of notes, their ids and their timestamps, and nothing else. Guessing the password costs a full PBKDF2 run per guess.
- **Does not protect against:** malware or a malicious extension running in the page, or a weak password. PBKDF2 is not memory-hard, so GPUs speed up guessing. Argon2id would be stronger, but WebCrypto doesn't offer it.
- **Rollback and deletion aren't detected.** Each note is authenticated on its own, so an attacker with write access could delete a note or restore an older copy of the whole vault. A MAC over the full note list with a version counter would close this. See the extensions below.
- Note lengths are visible, roughly, from ciphertext sizes.

## Project layout

```
src/core/encoding.ts   UTF-8 / base64 helpers, constant-time compare
src/core/crypto.ts     PBKDF2 key derivation, AES-GCM seal/open
src/core/vault.ts      Vault model: create/unlock/add/update/remove/changePassword, file validation
src/core/storage.ts    VaultStore interface + memory and localStorage backends
src/core/strength.ts   Password strength estimate
src/core/autolock.ts   Idle timer with injectable scheduler
src/ui/app.ts          DOM UI (setup, unlock, workspace, dialogs)
index.html, styles.css Static page with strict CSP
test/*.test.ts         node:test suites (32 tests)
```

## Build, run, test

Requires Node 20+. Node provides the same `globalThis.crypto.subtle` as browsers, so the crypto code is tested unchanged.

```bash
npm install
npm test          # compile and run 32 tests with node:test
npm run build     # compile src/ → dist/
npm start         # build, then serve at http://localhost:5173
```

WebCrypto is only available in **secure contexts**, so open the app over `https://` or from `http://localhost`. Opening `index.html` as a `file://` URL doesn't work, because browsers block ES module imports there. Any static server works, for example `python3 -m http.server 5173`.

### Example test output

```
ok 8 - seal/open round-trip
ok 10 - wrong key, wrong AAD, flipped bit and bad IV all fail authentication
ok 26 - ciphertexts cannot be swapped between notes (AAD binds the id)
ok 27 - changePassword re-keys everything and rejects a wrong current password
ok 28 - unlock refuses vaults with a downgraded iteration count
# tests 32
# pass 32
# fail 0
```

### Using the core API directly

```ts
import { Vault } from "./dist/core/vault.js";

const vault = await Vault.create("correct horse battery staple");
await vault.add({ title: "Wi-Fi", body: "guest network password is on the fridge" });
const json = vault.serialize();             // safe to store anywhere

const again = await Vault.unlock(json, "correct horse battery staple");
console.log(await again.list());            // [{ id, title: "Wi-Fi", body: "…", createdAt, updatedAt }]
await Vault.unlock(json, "wrong");          // throws WrongPasswordError
```

## Possible extensions

- **Rollback protection:** authenticate the whole note list with a monotonically increasing version number.
- **Argon2id via WebAssembly**, for memory-hard key derivation.
- **Envelope encryption:** encrypt notes under a random data key that is wrapped by the password key (`wrapKey`), so a password change re-wraps one key instead of re-encrypting every note.
- **Padding** note plaintexts to fixed buckets, to hide their lengths.
- Store the vault in **IndexedDB**, which has larger quotas, and add attachments as encrypted blobs.
- **Sync** through an untrusted server that only ever sees ciphertext, with conflict resolution using per-note version vectors.
- Unlock with **WebAuthn PRF** (a passkey) as a second factor.
