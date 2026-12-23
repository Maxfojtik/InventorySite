import { encode } from 'uqr'
import { outline } from './outline.js'

// Shape of a 3D-printed QR label: a light plate with the code and the folder's
// name raised on it in a dark filament. All sizes in mm.

export const PLATE = 1.6 // both are whole numbers of 0.2 mm layers
export const RAISED = 0.8
// Size of one QR square. Below 1 mm a 0.4 mm nozzle can't print them cleanly.
export const SIZES_3D = { small: 1, medium: 1.2, large: 1.6 }

const BORDER = 4 // blank squares around the code; scanners need them
const PX = 0.05 // the name is drawn at this resolution, then traced

// Splits the name into lines no wider than maxWidth.
function wrap(ctx, name, maxWidth) {
  const fits = (s) => ctx.measureText(s).width <= maxWidth
  const lines = []
  let line = ''
  for (const word of name.split(/\s+/).filter(Boolean)) {
    if (fits(line ? `${line} ${word}` : word)) {
      line = line ? `${line} ${word}` : word
      continue
    }
    if (line) lines.push(line)
    line = ''
    for (const ch of word) {
      if (line && !fits(line + ch)) {
        lines.push(line)
        line = ''
      }
      line += ch
    }
  }
  if (line) lines.push(line)
  return lines
}

// Where two pixels touch only at a corner, fill one more so the outline never
// crosses itself.
function joinCorners(on, w, h) {
  let changed = true
  while (changed) {
    changed = false
    for (let y = 0; y < h - 1; y++) {
      for (let x = 0; x < w - 1; x++) {
        const i = y * w + x
        const [a, b, c, d] = [on[i], on[i + 1], on[i + w], on[i + w + 1]]
        if (a === d && b === c && a !== b) {
          on[a ? i + 1 : i] = 1
          changed = true
        }
      }
    }
  }
}

// The name as polygons, centred in `width`, with its bottom edge at y = 0.
function nameRegions(name, width, fontSize) {
  const canvas = document.createElement('canvas')
  const ctx = canvas.getContext('2d', { willReadFrequently: true })
  const font = `bold ${fontSize / PX}px Arial, Helvetica, sans-serif`
  const lineHeight = Math.round((fontSize * 1.2) / PX)
  ctx.font = font
  const lines = wrap(ctx, name, width / PX)
  canvas.width = Math.ceil(width / PX)
  canvas.height = lines.length * lineHeight
  ctx.font = font // resizing the canvas resets it
  ctx.textAlign = 'center'
  ctx.textBaseline = 'middle'
  lines.forEach((l, i) => ctx.fillText(l, canvas.width / 2, (i + 0.5) * lineHeight))

  const { width: w, height: h } = canvas
  const { data } = ctx.getImageData(0, 0, w, h)
  const on = new Uint8Array(w * h)
  for (let i = 0; i < on.length; i++) on[i] = data[i * 4 + 3] > 127 ? 1 : 0
  joinCorners(on, w, h)
  const regions = outline((x, y) => on[(h - 1 - y) * w + x] === 1, w, h, { tolerance: 0.8, minArea: 20 })
  return { regions, height: h * PX, scale: PX }
}

const place = (regions, scale, dx, dy) => {
  const loop = (l) => l.map(([x, y]) => [x * scale + dx, y * scale + dy])
  return regions.map((r) => ({ outer: loop(r.outer), holes: r.holes.map(loop) }))
}

function roundedPlate(w, h, r) {
  const corners = [[w - r, r, -90], [w - r, h - r, 0], [r, h - r, 90], [r, r, 180]]
  return corners.flatMap(([cx, cy, start]) =>
    Array.from({ length: 7 }, (_, i) => {
      const a = ((start + i * 15) * Math.PI) / 180
      return [cx + r * Math.cos(a), cy + r * Math.sin(a)]
    }),
  )
}

export function labelShape(url, name, size) {
  const square = SIZES_3D[size]
  const qr = encode(url, { ecc: 'M', border: BORDER })
  const n = qr.size
  const width = n * square
  const margin = 2 * square
  const text = nameRegions(name, width - 2 * margin, Math.min(8, Math.max(5, width * 0.13)))
  const textBand = margin + text.height
  const height = width + textBand
  const code = outline((x, y) => qr.data[n - 1 - y][x], n, n)
  return {
    width,
    height,
    plate: [{ outer: roundedPlate(width, height, 2), holes: [] }],
    raised: [...place(code, square, 0, textBand), ...place(text.regions, text.scale, margin, margin)],
  }
}

export function labelParts(shape) {
  return [
    { name: 'Plate', color: [1, 1, 1], z0: 0, z1: PLATE, regions: shape.plate },
    { name: 'Code', color: [0.05, 0.05, 0.05], z0: PLATE, z1: PLATE + RAISED, regions: shape.raised },
  ]
}

// Seen from above, as an SVG path (y points down there).
export function svgPath(regions, height) {
  const loop = (l) => `M${l.map(([x, y]) => `${x.toFixed(2)} ${(height - y).toFixed(2)}`).join('L')}Z`
  return regions.flatMap((r) => [r.outer, ...r.holes]).map(loop).join('')
}
