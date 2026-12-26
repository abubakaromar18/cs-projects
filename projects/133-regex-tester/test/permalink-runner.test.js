import { describe, it, expect, vi } from 'vitest';
import { encodeState, decodeState } from '../src/lib/permalink.js';
import { MatchRunner } from '../src/lib/runner.js';
import { PRESETS } from '../src/lib/presets.js';
import { compile } from '../src/lib/matcher.js';

describe('permalink', () => {
  it('round-trips state including unicode and newlines', () => {
    const state = { pattern: '(?<e>\\p{Emoji})', flags: 'gu', text: 'hé 😀\nnext', replacement: '[$<e>]' };
    const token = encodeState(state);
    expect(token).toMatch(/^[A-Za-z0-9_-]+$/);
    expect(decodeState(token)).toEqual(state);
  });

  it('fills missing keys with empty strings', () => {
    expect(decodeState(encodeState({ pattern: 'a' }))).toEqual({ pattern: 'a', flags: '', text: '', replacement: '' });
  });

  it('rejects malformed tokens', () => {
    expect(decodeState('')).toBeNull();
    expect(decodeState('!!!not-base64')).toBeNull();
    expect(decodeState(encodeState({}).slice(0, 1) + 'x')).toBeNull();
  });
});

describe('presets', () => {
  it('all compile', () => {
    for (const p of PRESETS) expect(compile(p.pattern, p.flags).ok, p.label).toBe(true);
  });
});

/** A fake Worker that replies after `delay` ms (or never). */
function fakeWorkerFactory(delay) {
  const created = [];
  const factory = () => {
    const worker = {
      terminated: false,
      onmessage: null,
      postMessage(data) {
        if (delay === Infinity) return;
        setTimeout(() => {
          if (!worker.terminated) worker.onmessage?.({ data: { id: data.id, result: { matches: [data.text] }, elapsed: delay } });
        }, delay);
      },
      terminate() {
        worker.terminated = true;
      },
    };
    created.push(worker);
    return worker;
  };
  return { factory, created };
}

describe('MatchRunner', () => {
  it('runs inline when no worker is available', async () => {
    const runner = new MatchRunner();
    const out = await runner.run({ pattern: 'a', flags: 'g', text: 'aa' });
    expect(out.status).toBe('done');
    expect(out.result.matches).toHaveLength(2);
  });

  it('resolves with the worker result', async () => {
    vi.useFakeTimers();
    const { factory } = fakeWorkerFactory(10);
    const runner = new MatchRunner({ createWorker: factory, timeoutMs: 100 });
    const p = runner.run({ text: 'hello' });
    await vi.advanceTimersByTimeAsync(10);
    await expect(p).resolves.toMatchObject({ status: 'done', result: { matches: ['hello'] } });
    vi.useRealTimers();
  });

  it('terminates a worker that exceeds the time budget and recovers', async () => {
    vi.useFakeTimers();
    const { factory, created } = fakeWorkerFactory(Infinity);
    const runner = new MatchRunner({ createWorker: factory, timeoutMs: 50 });
    const p = runner.run({ text: 'slow' });
    await vi.advanceTimersByTimeAsync(50);
    await expect(p).resolves.toEqual({ status: 'timeout' });
    expect(created[0].terminated).toBe(true);
    runner.run({ text: 'next' });
    expect(created).toHaveLength(2); // a fresh worker was spawned
    vi.useRealTimers();
  });

  it('supersedes an in-flight job when a new one arrives', async () => {
    vi.useFakeTimers();
    const { factory } = fakeWorkerFactory(30);
    const runner = new MatchRunner({ createWorker: factory, timeoutMs: 100 });
    const first = runner.run({ text: 'old' });
    const second = runner.run({ text: 'new' });
    await expect(first).resolves.toEqual({ status: 'superseded' });
    await vi.advanceTimersByTimeAsync(30);
    await expect(second).resolves.toMatchObject({ status: 'done', result: { matches: ['new'] } });
    vi.useRealTimers();
  });
});
