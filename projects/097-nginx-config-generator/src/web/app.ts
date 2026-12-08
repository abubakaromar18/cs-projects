/**
 * Browser side of the generator: reads the form, regenerates the config on
 * every change, and shows inline errors next to the offending fields.
 * It imports the same modules the CLI uses, so there is one source of truth.
 */
import { DEFAULTS, type SiteConfig } from "../config.js";
import { formatUpstreams, type RawFields } from "../fields.js";
import { generateFromFields } from "../index.js";
import { PRESETS, findPreset } from "../presets.js";

const form = document.querySelector<HTMLFormElement>("#site-form")!;
const output = document.querySelector<HTMLElement>("#output")!;
const messages = document.querySelector<HTMLUListElement>("#messages")!;
const presetSelect = document.querySelector<HTMLSelectElement>("#preset")!;
const copyButton = document.querySelector<HTMLButtonElement>("#copy")!;
const downloadButton = document.querySelector<HTMLButtonElement>("#download")!;

let latestText = "";
let latestName = "site.conf";

/** Collect every named control. Unchecked checkboxes are sent as false. */
function readForm(): RawFields {
  const fields: RawFields = {};
  for (const el of Array.from(form.elements)) {
    if (!(el instanceof HTMLInputElement || el instanceof HTMLSelectElement || el instanceof HTMLTextAreaElement)) continue;
    if (!el.name) continue;
    fields[el.name] = el instanceof HTMLInputElement && el.type === "checkbox" ? el.checked : el.value;
  }
  return fields;
}

/** Push a full config into the form (used when a preset is chosen). */
function writeForm(config: SiteConfig): void {
  for (const el of Array.from(form.elements)) {
    if (!(el instanceof HTMLInputElement || el instanceof HTMLSelectElement || el instanceof HTMLTextAreaElement)) continue;
    const key = el.name as keyof SiteConfig;
    if (!key || !(key in config)) continue;
    const value = config[key];
    if (el instanceof HTMLInputElement && el.type === "checkbox") el.checked = Boolean(value);
    else if (key === "upstreams") el.value = formatUpstreams(config.upstreams);
    else if (key === "serverNames") el.value = config.serverNames.join(" ");
    else el.value = String(value);
  }
}

/** Show only the fieldsets relevant to the chosen site kind / TLS setting. */
function updateVisibility(fields: RawFields): void {
  const isProxy = fields.kind === "proxy";
  const tls = fields.tls === true;
  document.querySelectorAll<HTMLElement>("[data-show]").forEach((el) => {
    const rule = el.dataset.show;
    el.hidden = (rule === "proxy" && !isProxy) || (rule === "files" && isProxy) || (rule === "tls" && !tls);
  });
}

function update(): void {
  const fields = readForm();
  updateVisibility(fields);
  const result = generateFromFields(fields);

  form.querySelectorAll(".invalid").forEach((el) => el.classList.remove("invalid"));
  messages.replaceChildren();
  for (const [list, cls] of [[result.errors, "error"], [result.warnings, "warning"]] as const) {
    for (const problem of list) {
      const li = document.createElement("li");
      li.className = cls;
      li.textContent = `${problem.field}: ${problem.message}`;
      messages.append(li);
      if (cls === "error") form.querySelector(`[name="${problem.field}"]`)?.classList.add("invalid");
    }
  }

  latestText = result.text;
  latestName = `${result.config.serverNames[0] ?? "site"}.conf`;
  output.textContent = result.ok ? result.text : "# Fix the errors on the left to see the config.";
  copyButton.disabled = downloadButton.disabled = !result.ok;
}

// ---- wiring -----------------------------------------------------------------

for (const preset of PRESETS) {
  presetSelect.append(new Option(`${preset.name} — ${preset.description}`, preset.name));
}

presetSelect.addEventListener("change", () => {
  const preset = findPreset(presetSelect.value);
  writeForm({ ...DEFAULTS, upstreams: [], ...preset?.values } as SiteConfig);
  update();
});

form.addEventListener("input", update);
form.addEventListener("change", update);

copyButton.addEventListener("click", async () => {
  await navigator.clipboard.writeText(latestText);
  copyButton.textContent = "Copied!";
  setTimeout(() => (copyButton.textContent = "Copy"), 1200);
});

downloadButton.addEventListener("click", () => {
  const url = URL.createObjectURL(new Blob([latestText], { type: "text/plain" }));
  const a = Object.assign(document.createElement("a"), { href: url, download: latestName });
  a.click();
  URL.revokeObjectURL(url);
});

presetSelect.value = "reverse-proxy";
presetSelect.dispatchEvent(new Event("change"));
