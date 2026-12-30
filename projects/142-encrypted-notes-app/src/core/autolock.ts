/**
 * Idle timer: calls `onExpire` once no activity has been reported for
 * `timeoutMs`. The app uses it to lock the vault (and drop the key) when the
 * user walks away. The scheduler is injectable so tests need no real timers.
 */

export interface Scheduler {
  setTimeout(fn: () => void, ms: number): unknown;
  clearTimeout(handle: unknown): void;
}

const realScheduler: Scheduler = {
  setTimeout: (fn, ms) => globalThis.setTimeout(fn, ms),
  clearTimeout: (h) => globalThis.clearTimeout(h as ReturnType<typeof setTimeout>),
};

export class IdleTimer {
  #handle: unknown = null;
  #running = false;

  constructor(
    private readonly timeoutMs: number,
    private readonly onExpire: () => void,
    private readonly scheduler: Scheduler = realScheduler,
  ) {
    if (!(timeoutMs > 0)) throw new RangeError("timeoutMs must be positive");
  }

  get running(): boolean {
    return this.#running;
  }

  /** Start (or restart) the countdown. */
  start(): void {
    this.#running = true;
    this.#arm();
  }

  /** Report user activity; restarts the countdown if the timer is running. */
  touch(): void {
    if (this.#running) this.#arm();
  }

  stop(): void {
    this.#running = false;
    if (this.#handle !== null) this.scheduler.clearTimeout(this.#handle);
    this.#handle = null;
  }

  #arm(): void {
    if (this.#handle !== null) this.scheduler.clearTimeout(this.#handle);
    this.#handle = this.scheduler.setTimeout(() => {
      this.#handle = null;
      this.#running = false;
      this.onExpire();
    }, this.timeoutMs);
  }
}
