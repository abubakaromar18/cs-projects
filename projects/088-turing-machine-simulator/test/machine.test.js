import { test } from 'node:test';
import assert from 'node:assert/strict';
import { Tape } from '../src/tape.js';
import { parseMachine, formatMachine, ParseError } from '../src/parser.js';
import { TuringMachine, Status } from '../src/machine.js';
import { EXAMPLES } from '../src/examples.js';
import { runReport, parseArgs } from '../src/cli.js';
import { resolvePath } from '../src/server.js';

const run = (key, input) => new TuringMachine(EXAMPLES[key].source, input).run();

// ---------------- Tape ----------------
test('tape reads blanks everywhere it has not written, including negative positions', () => {
  const t = new Tape('ab');
  assert.equal(t.read(0), 'a');
  assert.equal(t.read(1), 'b');
  assert.equal(t.read(2), '_');
  assert.equal(t.read(-5), '_');
});

test('writing a blank erases the cell and keeps the tape sparse', () => {
  const t = new Tape('101');
  t.write(1, '_');
  assert.equal(t.countNonBlank(), 2);
  assert.equal(t.contents(), '1_1');
  t.write(-2, 'x');
  assert.deepEqual(t.bounds(), { min: -2, max: 2 });
  assert.equal(t.contents(), 'x_1_1');
});

test('clone is independent', () => {
  const a = new Tape('11');
  const b = a.clone();
  b.write(0, '0');
  assert.equal(a.read(0), '1');
});

// ---------------- Parser ----------------
test('parser reads directives, rules and comments', () => {
  const spec = parseMachine(`
    # comment
    start: q0
    accept: yes, done
    reject: no
    q0 1 -> 0 R q1   # trailing comment
    q1 _ -> _ s yes
  `);
  assert.equal(spec.start, 'q0');
  assert.deepEqual([...spec.accept], ['yes', 'done']);
  assert.deepEqual([...spec.reject], ['no']);
  assert.deepEqual(spec.rules.get('q0').get('1'), { write: '0', move: 1, next: 'q1', line: 6 });
  assert.equal(spec.rules.get('q1').get('_').move, 0);
  assert.ok(spec.alphabet.has('_') && spec.alphabet.has('0') && spec.alphabet.has('1'));
});

test('start state defaults to the first rule', () => {
  assert.equal(parseMachine('a 1 -> 1 R b').start, 'a');
});

test('parser rejects malformed input with line numbers', () => {
  assert.throws(() => parseMachine('q0 1 -> 1 X q1'), /line 1: unknown move/);
  assert.throws(() => parseMachine('q0 1 1 R q1'), ParseError);
  assert.throws(() => parseMachine('q0 11 -> 1 R q1'), /one character/);
  assert.throws(() => parseMachine('\nq0 1 -> 1 R a\nq0 1 -> 0 L b'), /line 3: duplicate rule.*line 2/);
  assert.throws(() => parseMachine('# nothing'), /no rules/);
  assert.throws(() => parseMachine('accept: x\nreject: x\nq x -> x R x'), /both accept and reject/);
  assert.throws(() => parseMachine('blank: ab\nq a -> a R q'), /single character/);
});

test('formatMachine round-trips through the parser', () => {
  for (const ex of Object.values(EXAMPLES)) {
    const spec = parseMachine(ex.source);
    const again = parseMachine(formatMachine(spec));
    assert.equal(again.start, spec.start);
    assert.deepEqual([...again.accept], [...spec.accept]);
    assert.equal(again.blank, spec.blank);
    for (const [state, byRead] of spec.rules) {
      for (const [read, r] of byRead) {
        const r2 = again.rules.get(state).get(read);
        assert.deepEqual([r2.write, r2.move, r2.next], [r.write, r.move, r.next]);
      }
    }
  }
});

// ---------------- Machine semantics ----------------
test('step returns the transition and updates head, state and tape', () => {
  const tm = new TuringMachine('q0 a -> b R q1\nq1 _ -> c L q0', 'a');
  assert.equal(tm.status, Status.READY);
  const t = tm.step();
  assert.deepEqual(
    { state: t.state, read: t.read, write: t.write, move: t.move, next: t.next, head: t.head },
    { state: 'q0', read: 'a', write: 'b', move: 1, next: 'q1', head: 0 },
  );
  assert.equal(tm.head, 1);
  assert.equal(tm.state, 'q1');
  assert.equal(tm.status, Status.RUNNING);
  assert.equal(tm.configuration(), 'b[q1]_');
});

test('missing transition halts as a reject', () => {
  const tm = new TuringMachine('q0 a -> a R q0', 'ab');
  const res = tm.run();
  assert.equal(res.status, Status.REJECTED);
  assert.match(res.reason, /no rule for \(q0, b\)/);
  assert.equal(res.steps, 1);
  assert.equal(tm.step(), null, 'halted machines do not step');
});

test('machine that starts in an accept state halts immediately', () => {
  const tm = new TuringMachine('start: ok\naccept: ok\nq x -> x R q', 'x');
  assert.equal(tm.status, Status.ACCEPTED);
  assert.equal(tm.run().steps, 0);
});

test('wildcard read matches any symbol; wildcard write preserves it', () => {
  const tm = new TuringMachine('accept: end\nq * -> * R q\nq _ -> ! S end', 'xyz');
  const res = tm.run();
  assert.equal(res.status, Status.ACCEPTED);
  assert.equal(res.output, 'xyz!');
});

test('the head can move left past position 0', () => {
  const tm = new TuringMachine('accept: h\nq _ -> 1 L r\nr _ -> 1 L h', '');
  const res = tm.run();
  assert.equal(res.output, '11');
  assert.equal(res.head, -2);
  assert.deepEqual(tm.tape.bounds(), { min: -1, max: 0 });
});

test('step limit stops non-halting machines', () => {
  const tm = new TuringMachine('loop _ -> _ R loop', '');
  const res = tm.run(500);
  assert.equal(res.status, Status.LIMIT);
  assert.equal(res.steps, 500);
});

test('reset restores the initial configuration', () => {
  const tm = new TuringMachine(EXAMPLES['binary-increment'].source, '11');
  tm.run();
  assert.equal(tm.tape.contents(), '100');
  tm.reset();
  assert.equal(tm.tape.contents(), '11');
  assert.equal(tm.steps, 0);
  assert.equal(tm.status, Status.READY);
  tm.reset('0');
  assert.equal(tm.run().output, '1');
});

// ---------------- Example machines ----------------
test('binary increment matches n + 1 for 0..64', () => {
  for (let n = 0; n <= 64; n++) {
    const res = run('binary-increment', n.toString(2));
    assert.equal(res.status, Status.ACCEPTED);
    assert.equal(res.output, (n + 1).toString(2), `increment of ${n}`);
  }
});

test('unary addition', () => {
  for (const [m, n] of [[0, 0], [1, 0], [0, 2], [3, 2], [7, 5]]) {
    const res = run('unary-addition', '1'.repeat(m) + '+' + '1'.repeat(n));
    assert.equal(res.status, Status.ACCEPTED);
    assert.equal(res.output, '1'.repeat(m + n), `${m}+${n}`);
  }
});

/** All strings over `alphabet` up to `maxLen` characters. */
function* strings(alphabet, maxLen) {
  yield '';
  let layer = [''];
  for (let len = 1; len <= maxLen; len++) {
    layer = layer.flatMap((s) => [...alphabet].map((c) => s + c));
    yield* layer;
  }
}

test('palindrome decider agrees with a reference implementation on all strings up to length 8', () => {
  for (const s of strings('ab', 8)) {
    const expected = s === [...s].reverse().join('');
    assert.equal(run('palindrome', s).accepted, expected, `"${s}"`);
  }
});

test('aⁿbⁿ recognizer agrees with a reference implementation on all strings up to length 8', () => {
  for (const s of strings('ab', 8)) {
    const n = s.length / 2;
    const expected = Number.isInteger(n) && s === 'a'.repeat(n) + 'b'.repeat(n);
    const res = run('a-n-b-n', s);
    assert.equal(res.accepted, expected, `"${s}"`);
    assert.notEqual(res.status, Status.LIMIT);
  }
});

test('3-state busy beaver writes 6 ones in 14 steps', () => {
  const res = run('busy-beaver-3', '');
  assert.equal(res.status, Status.ACCEPTED);
  assert.equal(res.steps, 14);
  assert.equal(res.nonBlank, 6);
  assert.equal(res.output, '111111');
});

// ---------------- CLI & server ----------------
test('CLI report includes a trace and summary', () => {
  const { lines, result } = runReport(EXAMPLES['binary-increment'].source, '1', { trace: true });
  assert.equal(lines[0].trim(), '0  [right]1');
  assert.ok(lines.includes('status: accepted (entered accept state \'done\')'));
  assert.ok(lines.includes('tape:   10'));
  assert.equal(result.steps, 4);
});

test('CLI argument parsing', () => {
  assert.deepEqual(parseArgs(['palindrome', 'aba', '--trace', '--max', '50']),
    { trace: true, max: 50, list: false, positional: ['palindrome', 'aba'] });
  assert.throws(() => parseArgs(['--max', 'x']), /positive integer/);
});

test('static server refuses paths outside public/ and src/', () => {
  assert.match(resolvePath('/'), /public[\\/]index\.html$/);
  assert.match(resolvePath('/src/machine.js'), /src[\\/]machine\.js$/);
  assert.equal(resolvePath('/../package.json'), null);
  assert.equal(resolvePath('/public/../package.json'), null);
  assert.equal(resolvePath('/%2e%2e/%2e%2e/etc/passwd'), null);
});
