/**
 * A small timeline engine: turns wall-clock time into eased progress and
 * calls `onUpdate` once per frame.
 *
 * The clock is injected through a `Scheduler`, so the browser uses
 * `requestAnimationFrame` while tests drive time by hand, deterministically.
 */

import { type Easing, linear } from "./easing.js";

export interface Scheduler {
  now(): number;
  request(cb: (time: number) => void): number;
  cancel(id: number): void;
}

export type Direction = "normal" | "reverse" | "alternate";

export interface TimelineOptions {
  /** Length of one iteration in milliseconds. */
  duration: number;
  /** Number of iterations; Infinity loops forever. */
  iterations?: number;
  direction?: Direction;
}

export interface TimelineState {
  /** Linear progress within the current iteration, after direction is applied (0..1). */
  progress: number;
  /** Zero-based iteration index. */
  iteration: number;
  done: boolean;
}

/**
 * Pure function: where is a timeline after `elapsed` ms?
 * Kept separate from the Animator so it can be tested exhaustively.
 */
export function timelineState(elapsed: number, opts: TimelineOptions): TimelineState {
  const { duration } = opts;
  const iterations = opts.iterations ?? 1;
  const direction = opts.direction ?? "normal";
  if (duration <= 0) throw new RangeError("duration must be positive");

  const total = iterations * duration;
  const done = elapsed >= total;
  const clamped = Math.max(0, Math.min(elapsed, total));

  let iteration = Math.floor(clamped / duration);
  let local = (clamped - iteration * duration) / duration;
  // A finished timeline rests at the end of its last iteration, not the start of a new one.
  if (done) {
    iteration = iterations - 1;
    local = 1;
  }

  let progress = local;
  if (direction === "reverse") progress = 1 - local;
  else if (direction === "alternate" && iteration % 2 === 1) progress = 1 - local;
  return { progress, iteration, done };
}

export interface AnimatorOptions extends TimelineOptions {
  easing?: Easing;
  /** Called every frame with eased progress (may leave [0,1] for back/elastic easings). */
  onUpdate: (eased: number, state: TimelineState) => void;
  onComplete?: () => void;
  scheduler?: Scheduler;
}

export const rafScheduler: Scheduler = {
  now: () => performance.now(),
  request: (cb) => requestAnimationFrame(cb),
  cancel: (id) => cancelAnimationFrame(id),
};

export class Animator {
  private elapsed = 0; // ms of animation time already played before the current run
  private runStart = 0; // scheduler time when play() last resumed
  private frame: number | null = null;
  private opts: AnimatorOptions;
  private readonly scheduler: Scheduler;

  constructor(options: AnimatorOptions) {
    this.opts = options;
    this.scheduler = options.scheduler ?? rafScheduler;
  }

  get playing(): boolean {
    return this.frame !== null;
  }

  /** Change duration/easing/etc. while keeping the current relative position. */
  configure(patch: Partial<AnimatorOptions>): void {
    const ratio = this.currentElapsed() / this.opts.duration;
    this.opts = { ...this.opts, ...patch };
    this.elapsed = ratio * this.opts.duration;
    if (this.playing) this.runStart = this.scheduler.now();
  }

  play(): void {
    if (this.playing) return;
    // Restart from the beginning if we had already finished.
    if (timelineState(this.elapsed, this.opts).done) this.elapsed = 0;
    this.runStart = this.scheduler.now();
    this.frame = this.scheduler.request(this.tick);
  }

  pause(): void {
    if (!this.playing) return;
    this.elapsed = this.currentElapsed();
    this.scheduler.cancel(this.frame!);
    this.frame = null;
  }

  toggle(): void {
    if (this.playing) this.pause();
    else this.play();
  }

  /** Jump to a fraction (0..1) of the first iteration and render it immediately. */
  seek(fraction: number): void {
    this.elapsed = Math.min(Math.max(fraction, 0), 1) * this.opts.duration;
    if (this.playing) this.runStart = this.scheduler.now();
    this.render(this.elapsed);
  }

  private currentElapsed(): number {
    return this.playing ? this.elapsed + (this.scheduler.now() - this.runStart) : this.elapsed;
  }

  private render(elapsed: number): TimelineState {
    const state = timelineState(elapsed, this.opts);
    const ease = this.opts.easing ?? linear;
    this.opts.onUpdate(ease(state.progress), state);
    return state;
  }

  // Arrow function so it can be passed to the scheduler without bind().
  private tick = (): void => {
    const state = this.render(this.currentElapsed());
    if (state.done) {
      this.elapsed = this.opts.duration * (this.opts.iterations ?? 1);
      this.frame = null;
      this.opts.onComplete?.();
    } else {
      this.frame = this.scheduler.request(this.tick);
    }
  };
}
