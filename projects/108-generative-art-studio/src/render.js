// p5.js renderer: draws scene commands onto a p5 instance.
// Kept separate from the generators so the art logic never depends on p5.

/** Apply fill/stroke state for one command. */
function applyPaint(p, c) {
  const alpha = c.alpha ?? 1;
  if (c.fill) {
    const col = p.color(c.fill);
    col.setAlpha(255 * alpha);
    p.fill(col);
  } else {
    p.noFill();
  }
  if (c.stroke && (c.weight ?? 1) > 0) {
    const col = p.color(c.stroke);
    col.setAlpha(255 * alpha);
    p.stroke(col);
    p.strokeWeight(c.weight ?? 1);
  } else {
    p.noStroke();
  }
}

export function drawCommand(p, c) {
  applyPaint(p, c);
  switch (c.type) {
    case 'polyline':
      p.beginShape();
      for (const [x, y] of c.points) p.vertex(x, y);
      p.endShape();
      break;
    case 'circle':
      p.circle(c.x, c.y, c.r * 2);
      break;
    case 'rect':
      p.rect(c.x, c.y, c.w, c.h);
      break;
    case 'arc':
      p.arc(c.x, c.y, c.r * 2, c.r * 2, c.start, c.stop, p.OPEN);
      break;
    default:
      throw new Error(`Unknown command type: ${c.type}`);
  }
}

/**
 * Draw commands in batches across frames so big scenes (thousands of flow
 * lines) render progressively instead of freezing the tab.
 * Returns a function that draws the next batch and reports completion.
 */
export function progressiveRenderer(p, scene, batchSize = 400) {
  let index = 0;
  p.background(scene.palette.background);
  p.strokeCap(p.ROUND);
  p.strokeJoin(p.ROUND);
  return function step() {
    const end = Math.min(index + batchSize, scene.commands.length);
    for (; index < end; index++) drawCommand(p, scene.commands[index]);
    return { done: index >= scene.commands.length, progress: scene.commands.length ? index / scene.commands.length : 1 };
  };
}
