/**
 * Browser wiring: form controls → morph / sampler → Animator → SVG attributes.
 * All geometry lives in the pure modules; this file only touches the DOM.
 */

import { Animator } from "./animator.js";
import { EASINGS, parseEasing } from "./easing.js";
import { PathSampler, drawOnStyle } from "./measure.js";
import { type Morph, createMorph } from "./morph.js";
import { toCubics } from "./normalize.js";
import { PRESETS } from "./presets.js";
import { toPathString } from "./serialize.js";

type Mode = "morph" | "draw" | "follow";

const $ = <T extends HTMLElement | SVGElement>(id: string) => {
  const el = document.getElementById(id);
  if (!el) throw new Error(`Missing #${id}`);
  return el as unknown as T;
};

const shape = $<SVGPathElement>("shape");
const ghostFrom = $<SVGPathElement>("ghost-from");
const ghostTo = $<SVGPathElement>("ghost-to");
const follower = $<SVGGElement>("follower");
const fromInput = $<HTMLTextAreaElement>("from-d");
const toInput = $<HTMLTextAreaElement>("to-d");
const fromPreset = $<HTMLSelectElement>("from-preset");
const toPreset = $<HTMLSelectElement>("to-preset");
const easingSelect = $<HTMLSelectElement>("easing");
const durationInput = $<HTMLInputElement>("duration");
const durationLabel = $<HTMLOutputElement>("duration-label");
const loopInput = $<HTMLInputElement>("loop");
const scrub = $<HTMLInputElement>("scrub");
const playBtn = $<HTMLButtonElement>("play");
const status = $<HTMLParagraphElement>("status");
const output = $<HTMLElement>("output-d");

// Populate the selects.
for (const name of Object.keys(PRESETS)) {
  fromPreset.add(new Option(name, name));
  toPreset.add(new Option(name, name));
}
for (const name of Object.keys(EASINGS)) easingSelect.add(new Option(name, name));
fromPreset.value = "circle";
toPreset.value = "star";
easingSelect.value = "easeInOutCubic";
fromInput.value = PRESETS.circle!;
toInput.value = PRESETS.star!;

let mode: Mode = "morph";
let morph: Morph | null = null;
let sampler: PathSampler | null = null;

/** Rebuild geometry from the text areas; reports parse errors instead of throwing. */
function rebuild(): void {
  try {
    morph = createMorph(fromInput.value, toInput.value);
    sampler = new PathSampler(toCubics(fromInput.value));
    ghostFrom.setAttribute("d", toPathString(morph.from));
    ghostTo.setAttribute("d", toPathString(morph.to));
    const segs = morph.from.reduce((n, s) => n + s.segments.length, 0);
    status.textContent =
      `${morph.from.length} subpath(s), ${segs} cubic segments after matching · ` +
      `source length ≈ ${sampler.totalLength.toFixed(1)}`;
    status.classList.remove("error");
  } catch (err) {
    morph = null;
    sampler = null;
    status.textContent = (err as Error).message;
    status.classList.add("error");
  }
  render(parseEasing(easingSelect.value)(Number(scrub.value) / 1000));
}

/** Draw one frame for eased progress p. */
function render(p: number): void {
  if (!morph || !sampler) return;
  const isMorph = mode === "morph";
  ghostTo.style.display = isMorph ? "" : "none";
  follower.style.display = mode === "follow" ? "" : "none";

  if (isMorph) {
    const d = morph.at(p);
    shape.setAttribute("d", d);
    shape.style.strokeDasharray = "";
    shape.style.strokeDashoffset = "";
    shape.classList.add("filled");
    output.textContent = d;
    return;
  }

  // Draw and follow both show the source path as a stroke.
  shape.setAttribute("d", fromInput.value);
  shape.classList.remove("filled");
  if (mode === "draw") {
    const { dasharray, dashoffset } = drawOnStyle(sampler.totalLength, p);
    shape.style.strokeDasharray = dasharray;
    shape.style.strokeDashoffset = String(dashoffset);
  } else {
    shape.style.strokeDasharray = "";
    shape.style.strokeDashoffset = "";
    // Clamp because overshooting easings would push the marker off the path.
    const pt = sampler.pointAt(Math.min(Math.max(p, 0), 1));
    follower.setAttribute("transform", `translate(${pt.x} ${pt.y}) rotate(${pt.angle})`);
  }
  output.textContent = shape.getAttribute("d") ?? "";
}

const animator = new Animator({
  duration: Number(durationInput.value),
  iterations: Infinity,
  direction: "alternate",
  easing: parseEasing(easingSelect.value),
  onUpdate: (eased, state) => {
    render(eased);
    // The scrubber shows linear progress within the first-iteration direction.
    scrub.value = String(Math.round((state.iteration % 2 === 1 ? 1 - state.progress : state.progress) * 1000));
  },
  onComplete: () => (playBtn.textContent = "Play"),
});

function syncLoop(): void {
  animator.configure(
    loopInput.checked
      ? { iterations: Infinity, direction: "alternate" }
      : { iterations: 1, direction: "normal" },
  );
}

// Event handlers.
playBtn.addEventListener("click", () => {
  animator.toggle();
  playBtn.textContent = animator.playing ? "Pause" : "Play";
});
scrub.addEventListener("input", () => {
  animator.pause();
  playBtn.textContent = "Play";
  animator.seek(Number(scrub.value) / 1000);
});
easingSelect.addEventListener("change", () => {
  animator.configure({ easing: parseEasing(easingSelect.value) });
  if (!animator.playing) animator.seek(Number(scrub.value) / 1000);
});
durationInput.addEventListener("input", () => {
  durationLabel.textContent = `${(Number(durationInput.value) / 1000).toFixed(1)} s`;
  animator.configure({ duration: Number(durationInput.value) });
});
loopInput.addEventListener("change", syncLoop);
fromPreset.addEventListener("change", () => {
  fromInput.value = PRESETS[fromPreset.value]!;
  rebuild();
});
toPreset.addEventListener("change", () => {
  toInput.value = PRESETS[toPreset.value]!;
  rebuild();
});
fromInput.addEventListener("input", rebuild);
toInput.addEventListener("input", rebuild);
$<HTMLButtonElement>("swap").addEventListener("click", () => {
  [fromInput.value, toInput.value] = [toInput.value, fromInput.value];
  [fromPreset.value, toPreset.value] = [toPreset.value, fromPreset.value];
  rebuild();
});
for (const radio of document.querySelectorAll<HTMLInputElement>('input[name="mode"]')) {
  radio.addEventListener("change", () => {
    mode = radio.value as Mode;
    rebuild();
  });
}
$<HTMLButtonElement>("copy").addEventListener("click", () => {
  void navigator.clipboard?.writeText(output.textContent ?? "");
});

durationLabel.textContent = `${(Number(durationInput.value) / 1000).toFixed(1)} s`;
rebuild();
// Respect reduced-motion users: show the controls but don't autoplay.
if (!matchMedia("(prefers-reduced-motion: reduce)").matches) {
  animator.play();
  playBtn.textContent = "Pause";
}
