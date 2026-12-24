import { encode } from 'uqr'
import { outline } from './outline.js'

// Shape of a 3D-printed QR label: a light plate with a dark code and text. The
// code is either level with the plate's surface or raised on it, and is its own
// part so each can have its own filament. All sizes in mm.

export const OPTIONS = {
  surface: { flat: 'Flat', raised: 'Raised' },
  layout: { portrait: 'Portrait', landscape: 'Landscape' },
  text: {
    name: 'Name',
    path: 'Path above it',
    full: 'Full path',
    both: 'Name + path',
    none: 'No text',
  },
  // Size of one QR square. Below 1 mm a 0.4 mm nozzle can't print them cleanly.
  size: { small: 'Small', medium: 'Medium', large: 'Large' },
  textSize: { small: 'Small', medium: 'Medium', large: 'Large' },
  // Whole label, code included. Written 1.0, not 1: JS moves whole-number keys to the front.
  height: {
    '0.8': '0.8 mm',
    '1.0': '1 mm',
    '1.2': '1.2 mm',
    '1.4': '1.4 mm',
    '1.6': '1.6 mm',
    '2.0': '2 mm',
    '2.4': '2.4 mm',
    '3.0': '3 mm',
    '4.0': '4 mm',
  },
  hole: { none: 'None', top: '5 mm, at top' },
}
export const DEFAULTS = {
  surface: 'flat',
  layout: 'portrait',
  text: 'name',
  size: 'medium',
  textSize: 'medium',
  height: '1.0',
  hole: 'none',
}

const LAYER = 0.2
const SQUARE = { small: 1, medium: 1.2, large: 1.6 }
const FONT = { small: 4.5, medium: 6, large: 8 }
const SMALL_FONT = 4 // thinner strokes than this don't print with a 0.4 mm nozzle
const HOLE = 5
const BORDER = 4 // blank squares around the code; scanners need them
const PX = 0.05 // text is drawn at this resolution, then traced

// Lines of text for a label. chain: folder names from the top one down to this one.
function textBlocks(chain, { text, textSize }) {
  const size = FONT[textSize]
  const name = chain.at(-1)
  const path = chain.slice(0, -1).join(' / ')
  if (text === 'none') return []
  if (text === 'full') return [{ text: chain.join(' / '), size }]
  if (text === 'path') return [{ text: path || name, size }] // a top folder has no path
  if (text === 'both' && path) return [{ text: name, size }, { text: path, size: SMALL_FONT }]
  return [{ text: name, size }]
}

// Splits text into lines no wider than maxWidth.
function wrap(ctx, text, maxWidth) {
  const fits = (s) => ctx.measureText(s).width <= maxWidth
  const lines = []
  let line = ''
  for (const word of text.split(/\s+/).filter(Boolean)) {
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

// Text as polygons, bottom left corner at 0, 0, wrapped to maxWidth.
function drawText(blocks, maxWidth, align) {
  const canvas = document.createElement('canvas')
  const ctx = canvas.getContext('2d', { willReadFrequently: true })
  const pad = 0.5 / PX // some letters stick out past their measured width
  let bottom = 0
  let widest = 0
  const lines = blocks.flatMap(({ text, size }) => {
    const font = `bold ${size / PX}px Arial, Helvetica, sans-serif`
    const lineHeight = Math.round((size * 1.2) / PX)
    ctx.font = font
    return wrap(ctx, text, maxWidth / PX - 2 * pad).map((line) => {
      widest = Math.max(widest, ctx.measureText(line).width)
      bottom += lineHeight
      return { line, font, middle: bottom - lineHeight / 2 }
    })
  })
  if (!lines.length) return { regions: [], width: 0, height: 0 }

  canvas.width = Math.ceil(widest + 2 * pad)
  canvas.height = bottom
  ctx.textAlign = align
  ctx.textBaseline = 'middle'
  for (const { line, font, middle } of lines) {
    ctx.font = font
    ctx.fillText(line, align === 'center' ? canvas.width / 2 : pad, middle)
  }

  const { width: w, height: h } = canvas
  const { data } = ctx.getImageData(0, 0, w, h)
  const on = new Uint8Array(w * h)
  for (let i = 0; i < on.length; i++) on[i] = data[i * 4 + 3] > 127 ? 1 : 0
  joinCorners(on, w, h)
  const regions = outline((x, y) => on[(h - 1 - y) * w + x] === 1, w, h, { tolerance: 0.8, minArea: 20 })
  return { regions, width: w * PX, height: h * PX }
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

// Clockwise, as holes are.
function circle(cx, cy, r) {
  return Array.from({ length: 32 }, (_, i) => {
    const a = (-i * Math.PI) / 16
    return [cx + r * Math.cos(a), cy + r * Math.sin(a)]
  })
}

export function labelShape(url, chain, options) {
  const square = SQUARE[options.size]
  const qr = encode(url, { ecc: 'M', border: BORDER })
  const n = qr.size
  const side = n * square // the code with its blank border
  const margin = 2 * square
  const blocks = textBlocks(chain, options)
  const band = options.hole === 'top' ? HOLE + 4 : 0

  let width = side
  let height = side
  let codeY = 0
  let text
  let textAt = [0, 0]
  if (options.layout === 'landscape') {
    text = drawText(blocks, side * 1.5, 'left')
    if (text.width) width += text.width + margin // the code's border is the gap on the left
    height = Math.max(side, text.height + 2 * margin)
    codeY = (height - side) / 2
    textAt = [side, (height - text.height) / 2]
  } else {
    text = drawText(blocks, side - 2 * margin, 'center')
    if (text.height) codeY = text.height + margin // likewise above the text
    height = side + codeY
    textAt = [(side - text.width) / 2, margin]
  }
  const code = outline((x, y) => qr.data[n - 1 - y][x], n, n)
  // The hole goes above everything, so it never comes near the code.
  const holes = band ? [circle(width / 2, height + band / 2 - 1, HOLE / 2)] : []
  height += band
  return {
    width,
    height,
    plate: [{ outer: roundedPlate(width, height, 2), holes }],
    code: [...place(code, square, 0, codeY), ...place(text.regions, PX, ...textAt)],
  }
}

// The code is three layers thick, or two on thin labels, so that at least as
// much plate is left behind it.
export function heights({ surface, height }) {
  const total = Number(height)
  const layers = Math.min(3, Math.floor(total / 2 / LAYER + 1e-6))
  const codeFrom = total - layers * LAYER
  return { total, codeFrom, plate: surface === 'flat' ? total : codeFrom }
}

export function labelParts(shape, options) {
  const { plate, codeFrom, total } = heights(options)
  const cut = options.surface === 'flat' ? { floor: codeFrom, pockets: shape.code } : {}
  return [
    { name: 'Plate', color: [1, 1, 1], z0: 0, z1: plate, regions: shape.plate, ...cut },
    { name: 'Code', color: [0.05, 0.05, 0.05], z0: codeFrom, z1: total, regions: shape.code },
  ]
}

// Seen from above, as an SVG path (y points down there).
export function svgPath(regions, height) {
  const loop = (l) => `M${l.map(([x, y]) => `${x.toFixed(2)} ${(height - y).toFixed(2)}`).join('L')}Z`
  return regions.flatMap((r) => [r.outer, ...r.holes]).map(loop).join('')
}
