// Vector export: turn a scene's drawing commands into a standalone SVG.
// Used by the studio's "Export SVG" button and by the headless CLI.

const fmt = (n) => (Math.round(n * 100) / 100).toString();

function paint({ fill, stroke, weight, alpha }) {
  const attrs = [`fill="${fill || 'none'}"`];
  if (stroke) {
    attrs.push(`stroke="${stroke}"`, `stroke-width="${fmt(weight ?? 1)}"`);
    attrs.push('stroke-linecap="round"', 'stroke-linejoin="round"');
  }
  if (alpha !== undefined && alpha < 1) attrs.push(`opacity="${fmt(alpha)}"`);
  return attrs.join(' ');
}

/** SVG path for a circular arc from angle `start` to `stop` (radians, clockwise in screen space). */
export function arcPath(cx, cy, r, start, stop) {
  const x1 = cx + r * Math.cos(start);
  const y1 = cy + r * Math.sin(start);
  const x2 = cx + r * Math.cos(stop);
  const y2 = cy + r * Math.sin(stop);
  const largeArc = stop - start > Math.PI ? 1 : 0;
  return `M${fmt(x1)} ${fmt(y1)} A${fmt(r)} ${fmt(r)} 0 ${largeArc} 1 ${fmt(x2)} ${fmt(y2)}`;
}

export function commandToSvg(c) {
  switch (c.type) {
    case 'polyline':
      return `<polyline points="${c.points.map(([x, y]) => `${fmt(x)},${fmt(y)}`).join(' ')}" ${paint(c)}/>`;
    case 'circle':
      return `<circle cx="${fmt(c.x)}" cy="${fmt(c.y)}" r="${fmt(c.r)}" ${paint(c)}/>`;
    case 'rect':
      return `<rect x="${fmt(c.x)}" y="${fmt(c.y)}" width="${fmt(c.w)}" height="${fmt(c.h)}" ${paint(c)}/>`;
    case 'arc':
      return `<path d="${arcPath(c.x, c.y, c.r, c.start, c.stop)}" ${paint(c)}/>`;
    default:
      throw new Error(`Unknown command type: ${c.type}`);
  }
}

/** Render an entire scene (from buildScene) to an SVG document string. */
export function sceneToSvg(scene) {
  const { width, height, palette, commands } = scene;
  const body = commands.map(commandToSvg).join('\n  ');
  return [
    `<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}" viewBox="0 0 ${width} ${height}">`,
    `  <title>${scene.generator} · seed ${escapeXml(scene.seed)}</title>`,
    `  <rect width="100%" height="100%" fill="${palette.background}"/>`,
    `  <g>`,
    `  ${body}`,
    `  </g>`,
    `</svg>`,
  ].join('\n');
}

function escapeXml(s) {
  return String(s).replace(/[<>&"']/g, (ch) => ({ '<': '&lt;', '>': '&gt;', '&': '&amp;', '"': '&quot;', "'": '&apos;' })[ch]);
}
