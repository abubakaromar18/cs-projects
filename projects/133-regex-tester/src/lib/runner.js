// Schedules match jobs on a Web Worker with a time budget.
//
// Only the newest job matters (the user is typing), so a new request
// supersedes any in-flight one. If a job exceeds the budget we terminate the
// worker — the only way to stop a runaway backtracking regex in JavaScript —
// and lazily spawn a fresh one for the next job.

import { runJob } from './matcher.js';

export const DEFAULT_TIMEOUT_MS = 750;

export class MatchRunner {
  /**
   * @param {object} [opts]
   * @param {() => Worker | null} [opts.createWorker] factory; return null to run inline
   * @param {number} [opts.timeoutMs]
   */
  constructor({ createWorker = () => null, timeoutMs = DEFAULT_TIMEOUT_MS } = {}) {
    this.createWorker = createWorker;
    this.timeoutMs = timeoutMs;
    this.worker = null;
    this.nextId = 1;
    this.pending = null; // { id, resolve, timer }
  }

  /** @returns {Promise<{status:'done', result, elapsed} | {status:'timeout'} | {status:'superseded'}>} */
  run(job) {
    this.cancelPending('superseded');
    if (!this.worker) this.worker = this.createWorker();

    // No worker available (tests, very old browsers): run synchronously.
    if (!this.worker) {
      const started = Date.now();
      const result = runJob(job);
      return Promise.resolve({ status: 'done', result, elapsed: Date.now() - started });
    }

    const id = this.nextId++;
    return new Promise((resolve) => {
      const timer = setTimeout(() => {
        if (this.pending?.id !== id) return;
        this.pending = null;
        this.terminate();
        resolve({ status: 'timeout' });
      }, this.timeoutMs);
      this.pending = { id, resolve, timer };
      this.worker.onmessage = ({ data }) => {
        if (this.pending?.id !== data.id) return; // stale reply
        clearTimeout(timer);
        this.pending = null;
        resolve({ status: 'done', result: data.result, elapsed: data.elapsed });
      };
      this.worker.postMessage({ id, ...job });
    });
  }

  cancelPending(status) {
    if (!this.pending) return;
    clearTimeout(this.pending.timer);
    this.pending.resolve({ status });
    this.pending = null;
    // The old job may still be grinding away; a fresh worker guarantees the
    // new job doesn't queue behind it.
    this.terminate();
  }

  terminate() {
    this.worker?.terminate();
    this.worker = null;
  }
}
