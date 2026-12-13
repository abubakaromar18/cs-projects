// Flow field: particles trace streamlines through an angle field derived
// from fractal noise. Demonstrates vector fields and Euler integration.

export default {
  id: 'flow',
  name: 'Flow Field',
  description: 'Particles drift along a noise-driven vector field.',
  params: [
    { key: 'particles', label: 'Particles', min: 50, max: 1500, step: 10, default: 600 },
    { key: 'steps', label: 'Steps per particle', min: 10, max: 300, step: 5, default: 120 },
    { key: 'scale', label: 'Noise scale', min: 0.5, max: 8, step: 0.1, default: 2.5 },
    { key: 'curl', label: 'Turbulence', min: 0.5, max: 4, step: 0.1, default: 1.5 },
    { key: 'weight', label: 'Line weight', min: 0.25, max: 4, step: 0.25, default: 1 },
  ],

  generate({ width, height, rng, noise, palette, params }) {
    const { particles, steps, scale, curl, weight } = params;
    const stepLen = Math.min(width, height) / 300;
    const unit = 1 / Math.min(width, height);
    const commands = [];

    // Angle at a point: noise in [-1, 1] mapped to a multiple of a full turn.
    const angleAt = (x, y) => noise.fbm(x * unit * scale, y * unit * scale, 3) * Math.PI * 2 * curl;

    for (let i = 0; i < particles; i++) {
      let x = rng.range(0, width);
      let y = rng.range(0, height);
      const points = [[x, y]];
      for (let s = 0; s < steps; s++) {
        const a = angleAt(x, y);
        // Explicit Euler step along the field direction.
        x += Math.cos(a) * stepLen;
        y += Math.sin(a) * stepLen;
        if (x < 0 || x > width || y < 0 || y > height) break;
        points.push([x, y]);
      }
      if (points.length < 2) continue;
      commands.push({
        type: 'polyline',
        points,
        stroke: rng.pick(palette.colors),
        weight: weight * rng.range(0.6, 1.4),
        alpha: rng.range(0.45, 0.9),
      });
    }
    return commands;
  },
};
