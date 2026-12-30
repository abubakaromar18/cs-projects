/**
 * Browser UI. All cryptography lives in ../core; this file only moves
 * decrypted text between the Vault and the DOM.
 *
 * Security notes for the UI layer:
 * - User text is only ever written with `textContent` / `.value`, never
 *   `innerHTML`, so a note cannot inject markup or script (and the page's CSP
 *   blocks inline script as a second line of defence).
 * - Decrypted notes are held in memory only while unlocked. Locking (button,
 *   idle timeout or tab hidden for a while) drops the key and clears the DOM.
 * - Only the encrypted vault JSON is ever written to localStorage.
 */
import { IdleTimer } from "../core/autolock.js";
import { WebStorageStore, MemoryStore, type VaultStore } from "../core/storage.js";
import { estimateStrength } from "../core/strength.js";
import { type Note, Vault, VaultFormatError, WrongPasswordError, parseVaultFile } from "../core/vault.js";

const IDLE_LOCK_MS = 5 * 60 * 1000;
const MIN_PASSWORD_LENGTH = 8;

// ── Tiny DOM helpers ────────────────────────────────────────────────────────

function $<T extends HTMLElement = HTMLElement>(selector: string, root: ParentNode = document): T {
  const el = root.querySelector<T>(selector);
  if (!el) throw new Error(`Missing element: ${selector}`);
  return el;
}

function mount(templateId: string): void {
  const tpl = $<HTMLTemplateElement>(`#${templateId}`);
  const app = $("#app");
  app.replaceChildren(tpl.content.cloneNode(true));
}

let toastTimer: ReturnType<typeof setTimeout> | undefined;
function toast(message: string): void {
  const el = $("#toast");
  el.textContent = message;
  el.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (el.hidden = true), 2500);
}

function formatTime(ms: number): string {
  return new Date(ms).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}

/** Disable a form's controls while an async (slow, PBKDF2) operation runs. */
async function busy<T>(form: HTMLFormElement, work: () => Promise<T>): Promise<T> {
  const controls = [...form.querySelectorAll<HTMLButtonElement | HTMLInputElement>("button, input")];
  controls.forEach((c) => (c.disabled = true));
  try {
    return await work();
  } finally {
    controls.forEach((c) => (c.disabled = false));
  }
}

// ── Application state ───────────────────────────────────────────────────────

function openStore(): VaultStore {
  try {
    const probe = "__encrypted_notes_probe__";
    localStorage.setItem(probe, "1");
    localStorage.removeItem(probe);
    return new WebStorageStore(localStorage);
  } catch {
    return new MemoryStore(); // storage disabled (e.g. some private modes)
  }
}

const store = openStore();
let vault: Vault | null = null;
let notes: Note[] = [];
let selectedId: string | null = null;
let dirty = false;

const idle = new IdleTimer(IDLE_LOCK_MS, () => lock("Locked after 5 minutes of inactivity"));
for (const evt of ["pointerdown", "keydown", "wheel", "touchstart"]) {
  document.addEventListener(evt, () => idle.touch(), { passive: true });
}
// Lock if the tab stays hidden for a minute.
let hiddenTimer: ReturnType<typeof setTimeout> | undefined;
document.addEventListener("visibilitychange", () => {
  clearTimeout(hiddenTimer);
  if (document.hidden && vault) hiddenTimer = setTimeout(() => lock("Locked while the tab was hidden"), 60_000);
});

function persist(): void {
  if (vault) store.save(vault.serialize());
}

function lock(message?: string): void {
  idle.stop();
  vault?.lock();
  vault = null;
  notes = [];
  selectedId = null;
  dirty = false;
  showUnlock();
  if (message) toast(message);
}

// ── Screens ─────────────────────────────────────────────────────────────────

function route(): void {
  if (vault) showMain();
  else if (store.load()) showUnlock();
  else showSetup();
}

function showSetup(): void {
  mount("tpl-setup");
  const form = $<HTMLFormElement>("#setup-form");
  const pw = $<HTMLInputElement>('input[name="password"]', form);
  const bar = $("#meter-bar");
  const colors = ["#ff6b6b", "#ff9f43", "#feca57", "#4cd18a", "#2ecc71"];
  pw.addEventListener("input", () => {
    const s = estimateStrength(pw.value);
    bar.style.width = `${pw.value ? (s.score + 1) * 20 : 0}%`;
    bar.style.background = colors[s.score]!;
    $("#strength").textContent = pw.value ? `${s.label} · ~${s.bits} bits${s.warnings.length ? " · " + s.warnings[0] : ""}` : "";
  });
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const data = new FormData(form);
    const password = String(data.get("password"));
    const error = $("#setup-error");
    if (password !== String(data.get("confirm"))) return void (error.textContent = "Passwords do not match");
    if (password.length < MIN_PASSWORD_LENGTH) {
      return void (error.textContent = `Use at least ${MIN_PASSWORD_LENGTH} characters`);
    }
    error.textContent = "Deriving key…";
    vault = await busy(form, () => Vault.create(password));
    persist();
    notes = [];
    showMain();
    toast("Vault created");
  });
  $("#setup-import").addEventListener("click", () => $<HTMLInputElement>("#import-file").click());
  pw.focus();
}

function showUnlock(): void {
  mount("tpl-unlock");
  try {
    const file = parseVaultFile(store.load() ?? "");
    $("#unlock-info").textContent = `${file.notes.length} encrypted note${file.notes.length === 1 ? "" : "s"} · PBKDF2 × ${file.kdf.iterations.toLocaleString()}`;
  } catch {
    $("#unlock-info").textContent = "The stored vault looks damaged.";
  }
  const form = $<HTMLFormElement>("#unlock-form");
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const password = String(new FormData(form).get("password"));
    const error = $("#unlock-error");
    error.textContent = "Deriving key…";
    try {
      vault = await busy(form, () => Vault.unlock(store.load() ?? "", password));
      notes = await vault.list();
      showMain();
    } catch (err) {
      vault = null;
      error.textContent =
        err instanceof WrongPasswordError ? "Wrong password" : err instanceof Error ? err.message : "Could not unlock";
      $<HTMLInputElement>('input[name="password"]', form).select();
    }
  });
  $("#unlock-import").addEventListener("click", () => $<HTMLInputElement>("#import-file").click());
  $("#unlock-reset").addEventListener("click", () => {
    if (confirm("Erase the stored vault? Every note in it will be lost unless you exported it.")) {
      store.clear();
      route();
    }
  });
  $<HTMLInputElement>('input[name="password"]', form).focus();
}

function showMain(): void {
  mount("tpl-main");
  idle.start();
  $("#btn-new").addEventListener("click", () => void newNote());
  $("#btn-lock").addEventListener("click", () => {
    if (!dirty || confirm("Discard unsaved changes and lock?")) lock();
  });
  $("#btn-export").addEventListener("click", exportVault);
  $("#btn-import").addEventListener("click", () => $<HTMLInputElement>("#import-file").click());
  $("#btn-password").addEventListener("click", openPasswordDialog);
  $("#search").addEventListener("input", renderList);

  const form = $<HTMLFormElement>("#editor-form");
  form.addEventListener("input", () => {
    dirty = true;
    $("#note-status").textContent = "Unsaved changes";
  });
  form.addEventListener("submit", (e) => {
    e.preventDefault();
    void saveNote();
  });
  form.addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") {
      e.preventDefault();
      void saveNote();
    }
  });
  $("#btn-delete").addEventListener("click", () => void deleteNote());
  renderList();
  renderEditor();
}

// ── Workspace rendering ─────────────────────────────────────────────────────

function renderList(): void {
  const list = $("#note-list");
  const query = $<HTMLInputElement>("#search").value.trim().toLowerCase();
  const shown = query
    ? notes.filter((n) => n.title.toLowerCase().includes(query) || n.body.toLowerCase().includes(query))
    : notes;
  list.replaceChildren(
    ...shown.map((n) => {
      const li = document.createElement("li");
      const btn = document.createElement("button");
      btn.type = "button";
      btn.setAttribute("aria-current", String(n.id === selectedId));
      const title = document.createElement("span");
      title.className = "title";
      title.textContent = n.title || "Untitled";
      const preview = document.createElement("span");
      preview.className = "preview";
      preview.textContent = n.body.slice(0, 80) || formatTime(n.updatedAt);
      btn.append(title, preview);
      btn.addEventListener("click", () => select(n.id));
      li.append(btn);
      return li;
    }),
  );
  $("#list-footer").textContent = query
    ? `${shown.length} of ${notes.length} notes`
    : `${notes.length} note${notes.length === 1 ? "" : "s"} · encrypted at rest`;
}

function renderEditor(): void {
  const note = notes.find((n) => n.id === selectedId);
  $("#editor-empty").hidden = Boolean(note);
  $("#editor-form").hidden = !note;
  if (!note) return;
  $<HTMLInputElement>("#note-title").value = note.title;
  $<HTMLTextAreaElement>("#note-body").value = note.body;
  $("#note-status").textContent = `Saved ${formatTime(note.updatedAt)}`;
  dirty = false;
}

function select(id: string): void {
  if (id === selectedId) return;
  if (dirty && !confirm("Discard unsaved changes?")) return;
  selectedId = id;
  renderList();
  renderEditor();
}

// ── Actions ─────────────────────────────────────────────────────────────────

async function newNote(): Promise<void> {
  if (!vault) return;
  if (dirty && !confirm("Discard unsaved changes?")) return;
  const note = await vault.add({ title: "", body: "" });
  persist();
  notes.unshift(note);
  selectedId = note.id;
  renderList();
  renderEditor();
  $<HTMLInputElement>("#note-title").focus();
}

async function saveNote(): Promise<void> {
  if (!vault || !selectedId) return;
  const title = $<HTMLInputElement>("#note-title").value;
  const body = $<HTMLTextAreaElement>("#note-body").value;
  const updated = await vault.update(selectedId, { title, body });
  persist();
  notes = [updated, ...notes.filter((n) => n.id !== updated.id)];
  dirty = false;
  renderList();
  $("#note-status").textContent = `Saved ${formatTime(updated.updatedAt)}`;
}

async function deleteNote(): Promise<void> {
  if (!vault || !selectedId) return;
  const note = notes.find((n) => n.id === selectedId);
  if (!confirm(`Delete “${note?.title || "Untitled"}”? This cannot be undone.`)) return;
  vault.remove(selectedId);
  persist();
  notes = notes.filter((n) => n.id !== selectedId);
  selectedId = null;
  dirty = false;
  renderList();
  renderEditor();
}

function exportVault(): void {
  if (!vault) return;
  // The export is the encrypted vault, so it is safe to back up anywhere.
  const blob = new Blob([JSON.stringify(vault.toJSON(), null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `encrypted-notes-${new Date().toISOString().slice(0, 10)}.json`;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 0);
  toast("Encrypted vault exported");
}

$<HTMLInputElement>("#import-file").addEventListener("change", async (e) => {
  const input = e.target as HTMLInputElement;
  const file = input.files?.[0];
  input.value = "";
  if (!file) return;
  try {
    const text = await file.text();
    parseVaultFile(text); // validate before touching the stored vault
    if (store.load() && !confirm("Replace the current vault with the imported one?")) return;
    store.save(text);
    lock();
    toast("Vault imported — unlock it with its password");
  } catch (err) {
    toast(err instanceof VaultFormatError ? err.message : "Could not read that file");
  }
});

function openPasswordDialog(): void {
  const dialog = $<HTMLDialogElement>("#pw-dialog");
  const form = $<HTMLFormElement>("#pw-form");
  form.reset();
  $("#pw-error").textContent = "";
  dialog.showModal();
}

$("#pw-cancel").addEventListener("click", () => $<HTMLDialogElement>("#pw-dialog").close());
$<HTMLFormElement>("#pw-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  if (!vault) return;
  const form = e.currentTarget as HTMLFormElement;
  const data = new FormData(form);
  const next = String(data.get("next"));
  const error = $("#pw-error");
  if (next !== String(data.get("confirm"))) return void (error.textContent = "New passwords do not match");
  if (next.length < MIN_PASSWORD_LENGTH) return void (error.textContent = `Use at least ${MIN_PASSWORD_LENGTH} characters`);
  error.textContent = "Re-encrypting…";
  try {
    await busy(form, () => vault!.changePassword(String(data.get("current")), next));
    persist();
    $<HTMLDialogElement>("#pw-dialog").close();
    toast("Password changed");
  } catch (err) {
    error.textContent = err instanceof WrongPasswordError ? "Current password is wrong" : String(err);
  }
});

window.addEventListener("beforeunload", (e) => {
  if (dirty) e.preventDefault();
});

if (!globalThis.crypto?.subtle) {
  $("#app").textContent = "WebCrypto is unavailable. Open this page over https:// or from http://localhost.";
} else {
  route();
}
