// Turns a grid of on/off cells into polygons. at(x, y) says whether a cell is
// filled; y points up. Returns regions { outer, holes } in cell units, with the
// filled side on the left of every loop.

const CUT = 0.08 // corner cut where two cells touch only at a corner

function traceLoops(at, w, h) {
  // Edges along every filled/empty border, by start point.
  const from = new Map()
  const key = (x, y) => y * (w + 1) + x
  const add = (x, y, dx, dy) => {
    const k = key(x, y)
    if (!from.has(k)) from.set(k, [])
    from.get(k).push({ x, y, dx, dy, used: false })
  }
  const on = (x, y) => x >= 0 && y >= 0 && x < w && y < h && at(x, y)
  for (let y = 0; y < h; y++) {
    for (let x = 0; x < w; x++) {
      if (!on(x, y)) continue
      if (!on(x, y - 1)) add(x, y, 1, 0)
      if (!on(x + 1, y)) add(x + 1, y, 0, 1)
      if (!on(x, y + 1)) add(x + 1, y + 1, -1, 0)
      if (!on(x - 1, y)) add(x, y + 1, 0, -1)
    }
  }

  const loops = []
  for (const starts of from.values()) {
    for (const start of starts) {
      if (start.used) continue
      const loop = []
      let e = start
      do {
        e.used = true
        const x = e.x + e.dx
        const y = e.y + e.dy
        const nexts = from.get(key(x, y))
        // Two ways on means two cells meet at just this corner. Turn left to
        // stay with our own cell, and cut the corner so the shapes don't touch.
        const left = nexts.find((n) => n.dx === -e.dy && n.dy === e.dx)
        const next = nexts.length > 1 ? left : nexts[0]
        if (nexts.length > 1) {
          loop.push([x - e.dx * CUT, y - e.dy * CUT], [x + next.dx * CUT, y + next.dy * CUT])
        } else if (next.dx !== e.dx || next.dy !== e.dy) loop.push([x, y])
        e = next
      } while (e !== start)
      loops.push(loop)
    }
  }
  return loops
}

export function area(loop) {
  let sum = 0
  for (let i = 0; i < loop.length; i++) {
    const [x1, y1] = loop[i]
    const [x2, y2] = loop[(i + 1) % loop.length]
    sum += x1 * y2 - x2 * y1
  }
  return sum / 2
}

export function inside([px, py], loop) {
  let hit = false
  for (let i = 0, j = loop.length - 1; i < loop.length; j = i++) {
    const [x1, y1] = loop[i]
    const [x2, y2] = loop[j]
    if (y1 > py !== y2 > py && px < ((x2 - x1) * (py - y1)) / (y2 - y1) + x1) hit = !hit
  }
  return hit
}

// Drops points that are within `tolerance` of a straight line (Douglas-Peucker).
function simplify(loop, tolerance) {
  const far = ([ax, ay]) =>
    loop.reduce((best, [x, y], i) => {
      const d = Math.hypot(x - ax, y - ay)
      return d > best.d ? { i, d } : best
    }, { i: 0, d: -1 }).i
  const a = far(loop[0])
  const turned = [...loop.slice(a), ...loop.slice(0, a), loop[a]]
  const keep = new Set([0, turned.length - 1])
  const split = turned.reduce((best, [x, y], i) => {
    const d = Math.hypot(x - turned[0][0], y - turned[0][1])
    return d > best.d ? { i, d } : best
  }, { i: 0, d: -1 }).i
  keep.add(split)
  const stack = [[0, split], [split, turned.length - 1]]
  while (stack.length) {
    const [i, j] = stack.pop()
    const [x1, y1] = turned[i]
    const [x2, y2] = turned[j]
    const len = Math.hypot(x2 - x1, y2 - y1)
    let worst = tolerance
    let at = -1
    for (let k = i + 1; k < j; k++) {
      const d = Math.abs((x2 - x1) * (y1 - turned[k][1]) - (x1 - turned[k][0]) * (y2 - y1)) / len
      if (d > worst) {
        worst = d
        at = k
      }
    }
    if (at > 0) {
      keep.add(at)
      stack.push([i, at], [at, j])
    }
  }
  return turned.slice(0, -1).filter((_, i) => keep.has(i))
}

export function outline(at, w, h, { tolerance = 0, minArea = 0 } = {}) {
  let loops = traceLoops(at, w, h)
  if (tolerance) loops = loops.map((l) => simplify(l, tolerance))
  loops = loops.filter((l) => l.length > 2 && Math.abs(area(l)) > minArea)
  const regions = loops.filter((l) => area(l) > 0).map((outer) => ({ outer, holes: [], size: area(outer) }))
  regions.sort((a, b) => a.size - b.size) // smallest first, so a hole finds its closest outline
  for (const hole of loops.filter((l) => area(l) < 0)) {
    regions.find((r) => r.size > -area(hole) && inside(hole[0], r.outer))?.holes.push(hole)
  }
  return regions.map(({ outer, holes }) => ({ outer, holes }))
}
