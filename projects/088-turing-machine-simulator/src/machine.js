import { Tape } from './tape.js';
import { parseMachine, WILDCARD } from './parser.js';

/** Possible machine statuses. */
export const Status = Object.freeze({
  READY: 'ready',       // not yet started
  RUNNING: 'running',   // has taken at least one step and can continue
  ACCEPTED: 'accepted', // entered an accept state
  REJECTED: 'rejected', // entered a reject state, or no rule matched
  LIMIT: 'limit',       // gave up after maxSteps (may not halt at all!)
});

/**
 * A deterministic single-tape Turing machine.
 *
 * The machine is a pure state container: `step()` applies exactly one
 * transition and returns a description of what happened, which makes it
 * easy to drive from a CLI loop, a test, or a browser animation frame.
 */
export class TuringMachine {
  /**
   * @param {string|import('./parser.js').MachineSpec} program  source text or parsed spec
   * @param {string} input  initial tape contents
   */
  constructor(program, input = '') {
    this.spec = typeof program === 'string' ? parseMachine(program) : program;
    this.reset(input);
  }

  reset(input = this.input) {
    this.input = input;
    this.tape = new Tape(input, this.spec.blank);
    this.head = 0;
    this.state = this.spec.start;
    this.steps = 0;
    this.status = Status.READY;
    this.haltReason = null;
    /** @type {{state:string, head:number, read:string, write:string, move:number}[]} */
    this.lastTransition = null;
    // A machine can start in a halting state (e.g. accept immediately).
    this.#checkHaltingState();
    return this;
  }

  get halted() {
    return this.status === Status.ACCEPTED || this.status === Status.REJECTED;
  }

  /** Find the rule for (state, symbol), falling back to a wildcard rule. */
  lookup(state, symbol) {
    const byRead = this.spec.rules.get(state);
    if (!byRead) return null;
    return byRead.get(symbol) ?? byRead.get(WILDCARD) ?? null;
  }

  /**
   * Execute one transition.
   * @returns {{ state:string, read:string, write:string, move:number, next:string, head:number, rule:object }|null}
   *          the transition taken, or null if the machine is (now) halted.
   */
  step() {
    if (this.halted) return null;

    const read = this.tape.read(this.head);
    const rule = this.lookup(this.state, read);
    if (!rule) {
      // No transition defined: implicit halt. Accepting only if the
      // current state is explicitly an accept state (handled earlier).
      this.status = Status.REJECTED;
      this.haltReason = `no rule for (${this.state}, ${read})`;
      return null;
    }

    const write = rule.write === WILDCARD ? read : rule.write;
    const transition = {
      state: this.state, read, write, move: rule.move, next: rule.next, head: this.head, rule,
    };

    this.tape.write(this.head, write);
    this.head += rule.move;
    this.state = rule.next;
    this.steps += 1;
    this.status = Status.RUNNING;
    this.lastTransition = transition;
    this.#checkHaltingState();
    return transition;
  }

  /**
   * Run until halt or until `maxSteps` more steps have been taken.
   * The step limit exists because the halting problem is undecidable:
   * there is no general way to know whether a machine will ever stop.
   */
  run(maxSteps = 100_000, onStep = null) {
    const limit = this.steps + maxSteps;
    while (!this.halted && this.steps < limit) {
      const t = this.step();
      if (t === null) break;
      if (onStep) onStep(t, this);
    }
    if (!this.halted && this.steps >= limit) {
      this.status = Status.LIMIT;
      this.haltReason = `step limit (${maxSteps}) reached`;
    }
    return this.result();
  }

  result() {
    return {
      status: this.status,
      accepted: this.status === Status.ACCEPTED,
      steps: this.steps,
      state: this.state,
      head: this.head,
      output: this.tape.contents(),
      nonBlank: this.tape.countNonBlank(),
      reason: this.haltReason,
    };
  }

  /**
   * Instantaneous description (configuration) in the textbook form
   * "left [state] right", e.g. "10[q1]1". Handy for traces and tests.
   */
  configuration() {
    const b = this.tape.bounds();
    const lo = Math.min(b ? b.min : 0, this.head);
    const hi = Math.max(b ? b.max : 0, this.head);
    const left = this.tape.slice(lo, this.head - 1).join('');
    const right = this.tape.slice(this.head, hi).join('');
    return `${left}[${this.state}]${right}`;
  }

  #checkHaltingState() {
    if (this.spec.accept.has(this.state)) {
      this.status = Status.ACCEPTED;
      this.haltReason = `entered accept state '${this.state}'`;
    } else if (this.spec.reject.has(this.state)) {
      this.status = Status.REJECTED;
      this.haltReason = `entered reject state '${this.state}'`;
    }
  }
}
