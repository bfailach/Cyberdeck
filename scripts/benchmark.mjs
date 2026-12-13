// Measures puzzle generation (including solver verification) for every level.
// Usage: node scripts/benchmark.mjs [samples] > docs/figures/benchmark.json
import { performance } from 'node:perf_hooks';
import { generatePuzzle } from '../src/engine/generator.js';
import { solve } from '../src/engine/solver.js';
import { levelConfig, MAX_LEVEL } from '../src/engine/levels.js';

const samples = Number(process.argv[2] ?? 300);
const quantile = (xs, q) => xs[Math.min(xs.length - 1, Math.floor(q * xs.length))];
const levels = [];

for (let level = 1; level <= MAX_LEVEL; level++) {
  const times = [];
  const optimal = [];
  for (let i = 0; i < samples; i++) {
    const seed = (level * 7919 + i * 104729) >>> 0;
    const t0 = performance.now();
    const puzzle = generatePuzzle(level, seed);
    times.push(performance.now() - t0);
    optimal.push(solve(puzzle).path.length);
  }
  times.sort((a, b) => a - b);
  const cfg = levelConfig(level);
  levels.push({
    level,
    size: cfg.size,
    bufferSize: cfg.bufferSize,
    planted: cfg.planted,
    time: cfg.time,
    daemons: cfg.daemons.length,
    meanMs: times.reduce((s, t) => s + t, 0) / samples,
    medianMs: quantile(times, 0.5),
    p95Ms: quantile(times, 0.95),
    meanOptimal: optimal.reduce((s, x) => s + x, 0) / samples,
  });
}

console.log(JSON.stringify({ node: process.version, samples, levels }, null, 2));
