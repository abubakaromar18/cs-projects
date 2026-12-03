#!/usr/bin/env node
/**
 * Command-line runner.
 *
 *   node src/cli.js --list
 *   node src/cli.js binary-increment 1011 --trace
 *   node src/cli.js path/to/machine.tm "input" --max 5000
 */
import { readFileSync, existsSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { TuringMachine } from './machine.js';
import { EXAMPLES } from './examples.js';

const USAGE = `usage: turing <example-name | file.tm> [input] [--trace] [--max N]
       turing --list`;

export function parseArgs(argv) {
  const opts = { trace: false, max: 100_000, list: false, positional: [] };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === '--trace' || a === '-t') opts.trace = true;
    else if (a === '--list' || a === '-l') opts.list = true;
    else if (a === '--max') {
      opts.max = Number(argv[++i]);
      if (!Number.isInteger(opts.max) || opts.max <= 0) throw new Error('--max needs a positive integer');
    } else opts.positional.push(a);
  }
  return opts;
}

/** Run a machine and return the printable report lines (pure, so it's testable). */
export function runReport(source, input, { trace = false, max = 100_000 } = {}) {
  const tm = new TuringMachine(source, input);
  const lines = [];
  if (trace) lines.push(`${String(0).padStart(5)}  ${tm.configuration()}`);
  const res = tm.run(max, trace ? () => lines.push(`${String(tm.steps).padStart(5)}  ${tm.configuration()}`) : null);
  lines.push(`status: ${res.status}${res.reason ? ` (${res.reason})` : ''}`);
  lines.push(`steps:  ${res.steps}`);
  lines.push(`tape:   ${res.output || '(blank)'}`);
  return { lines, result: res };
}

function main() {
  let opts;
  try {
    opts = parseArgs(process.argv.slice(2));
  } catch (e) {
    console.error(e.message);
    process.exit(2);
  }

  if (opts.list) {
    for (const [name, ex] of Object.entries(EXAMPLES)) {
      console.log(`${name.padEnd(18)} ${ex.description}`);
    }
    return;
  }

  const [target, inputArg] = opts.positional;
  if (!target) {
    console.error(USAGE);
    process.exit(2);
  }

  let source;
  let input = inputArg;
  if (EXAMPLES[target]) {
    source = EXAMPLES[target].source;
    input ??= EXAMPLES[target].input;
  } else if (existsSync(target)) {
    source = readFileSync(target, 'utf8');
  } else {
    console.error(`unknown example or file: ${target}\n${USAGE}`);
    process.exit(2);
  }

  try {
    const { lines, result } = runReport(source, input ?? '', opts);
    console.log(lines.join('\n'));
    process.exit(result.status === 'rejected' ? 1 : result.status === 'limit' ? 3 : 0);
  } catch (e) {
    console.error(`error: ${e.message}`);
    process.exit(2);
  }
}

if (process.argv[1] === fileURLToPath(import.meta.url)) main();
