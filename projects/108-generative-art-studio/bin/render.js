#!/usr/bin/env node
// Headless renderer: build a scene in Node and write it as SVG.
//
// Usage:
//   node bin/render.js <generator> [seed] [--palette name] [--size 800] [--key=value ...] [-o out.svg]
// Example:
//   node bin/render.js flow sunset --palette ember --particles=900 -o flow.svg

import { writeFileSync } from 'node:fs';
import { GENERATORS, buildScene } from '../src/scene.js';
import { PALETTE_NAMES } from '../src/palettes.js';
import { sceneToSvg } from '../src/svg.js';

function usage() {
  console.error('Usage: node bin/render.js <generator> [seed] [--palette name] [--size px] [--param=value] [-o file.svg]');
  console.error(`Generators: ${GENERATORS.map((g) => g.id).join(', ')}`);
  console.error(`Palettes:   ${PALETTE_NAMES.join(', ')}`);
  process.exit(1);
}

function parseArgs(argv) {
  const opts = { positional: [], params: {}, palette: null, size: 800, out: null };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === '--palette') opts.palette = argv[++i];
    else if (a === '--size') opts.size = Number(argv[++i]);
    else if (a === '-o' || a === '--out') opts.out = argv[++i];
    else if (a.startsWith('--') && a.includes('=')) {
      const [k, v] = a.slice(2).split('=');
      opts.params[k] = v;
    } else if (a === '-h' || a === '--help') opts.help = true;
    else opts.positional.push(a);
  }
  return opts;
}

const opts = parseArgs(process.argv.slice(2));
if (opts.help || opts.positional.length === 0) usage();

const [generator, seed = 'studio'] = opts.positional;
try {
  const scene = buildScene({
    generator, seed, width: opts.size, height: opts.size, palette: opts.palette, params: opts.params,
  });
  const svg = sceneToSvg(scene);
  if (opts.out) {
    writeFileSync(opts.out, svg);
    console.error(`Wrote ${opts.out}: ${scene.commands.length} shapes, palette "${scene.palette.name}"`);
  } else {
    process.stdout.write(svg + '\n');
  }
} catch (err) {
  console.error(err.message);
  process.exit(1);
}
