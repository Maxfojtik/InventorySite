import { area, inside } from './outline.js'

// Minimal STEP (AP214) writer for flat shapes given a thickness. That covers
// 3D-printed labels without shipping a CAD kernel to the browser.

const xy = (n) => String(Math.round(n * 1e4) / 1e4).replace(/^(-?\d+)$/, '$1.')
const real = (n) => {
  const s = String(Math.round(n * 1e9) / 1e9)
  if (s.includes('e')) return s.replace('e', 'E').replace(/^(-?\d+)E/, '$1.E')
  return s.includes('.') ? s : `${s}.`
}

// STEP strings are ASCII; anything else goes in as UTF-16 hex.
function text(s) {
  const ascii = s.replace(/\\/g, '\\\\').replace(/'/g, "''")
  const out = ascii.replace(/[^\x20-\x7e]+/g, (run) => {
    const hex = Array.from({ length: run.length }, (_, i) => run.charCodeAt(i).toString(16).padStart(4, '0'))
    return `\\X2\\${hex.join('').toUpperCase()}\\X0\\`
  })
  return `'${out}'`
}

// name: the label. parts: [{ name, color: [r, g, b] 0-1, z0, z1, regions }], and
// optionally floor + pockets: regions cut into the top, down to z = floor.
// region: { outer, holes }, loops of [x, y] in mm with the material on the left
// (outer counter-clockwise, holes clockwise).
// Each part becomes one body, so a slicer can give it its own filament.
export function toStep(name, parts) {
  const lines = []
  const add = (s) => lines.push(`#${lines.length + 1}=${s};`) && `#${lines.length}`
  const memo = new Map()
  const once = (s) => {
    if (!memo.has(s)) memo.set(s, add(s))
    return memo.get(s)
  }
  const point = (x, y, z) => once(`CARTESIAN_POINT('',(${xy(x)},${xy(y)},${xy(z)}))`)
  const dir = (x, y, z) => once(`DIRECTION('',(${real(x)},${real(y)},${real(z)}))`)
  const axes = (p, normal, ref) => add(`AXIS2_PLACEMENT_3D('',${p},${normal},${ref})`)
  const list = (refs) => `(${refs.join(',')})`

  function edge(a, b, d) {
    const line = add(`LINE('',${a.p},${once(`VECTOR('',${d},1.)`)})`)
    return add(`EDGE_CURVE('',${a.v},${b.v},${line},.T.)`)
  }
  const loop = (edges) =>
    add(`EDGE_LOOP('',${list(edges.map(([e, fwd]) => add(`ORIENTED_EDGE('',*,*,${e},${fwd ? '.T.' : '.F.'})`)))})`)
  const face = (loops, plane) => {
    const bounds = loops.map((l, i) => add(`${i ? 'FACE_BOUND' : 'FACE_OUTER_BOUND'}('',${l},.T.)`))
    return add(`ADVANCED_FACE('',${list(bounds)},${add(`PLANE('',${plane})`)},.T.)`)
  }

  // Upright walls along a loop, with the material on its left.
  function walls(pts, z0, z1) {
    const n = pts.length
    const vertex = ([x, y], z) => {
      const p = point(x, y, z)
      return { p, v: add(`VERTEX_POINT('',${p})`) }
    }
    const low = pts.map((p) => vertex(p, z0))
    const high = pts.map((p) => vertex(p, z1))
    const along = pts.map(([x, y], i) => {
      const [x2, y2] = pts[(i + 1) % n]
      const len = Math.hypot(x2 - x, y2 - y)
      return [(x2 - x) / len, (y2 - y) / len]
    })
    const lowEdges = pts.map((_, i) => edge(low[i], low[(i + 1) % n], dir(...along[i], 0)))
    const highEdges = pts.map((_, i) => edge(high[i], high[(i + 1) % n], dir(...along[i], 0)))
    const posts = pts.map((_, i) => edge(low[i], high[i], dir(0, 0, 1)))
    const faces = pts.map((_, i) => {
      const j = (i + 1) % n
      const [dx, dy] = along[i]
      return face(
        [loop([[lowEdges[i], true], [posts[j], true], [highEdges[i], false], [posts[i], false]])],
        axes(low[i].p, dir(dy, -dx, 0), dir(dx, dy, 0)),
      )
    })
    return {
      faces,
      top: () => loop(highEdges.map((e) => [e, true])),
      bottom: () => loop(lowEdges.map((e) => [e, false]).reverse()),
    }
  }
  const flat = (loops, z, up) => face(loops, axes(point(0, 0, z), dir(0, 0, up), dir(1, 0, 0)))
  const shell = (faces) => add(`MANIFOLD_SOLID_BREP('',${add(`CLOSED_SHELL('',${list(faces)})`)})`)

  // The region from z0 to z1, less `pockets`: regions sunk into the top down to z = floor.
  function solid({ outer, holes }, { z0, z1, floor, pockets = [] }) {
    const sides = [outer, ...holes].map((l) => walls(l, z0, z1))
    const faces = sides.flatMap((s) => s.faces)
    faces.push(flat(sides.map((s) => s.bottom()), z0, -1))

    // What is left of the top: the plate around the pockets, and an island
    // inside each hole of a pocket. A pocket inside an island is a hole in it.
    const plateTop = sides.map((s) => s.top())
    const islands = pockets.flatMap((p) => p.holes.map((h) => ({ loop: h, size: -area(h), tops: [] })))
    islands.sort((a, b) => a.size - b.size)
    for (const p of pockets) {
      // Reversed, so the remaining material is on the left.
      const [rim, ...inner] = [p.outer, ...p.holes].map((l) => ({ l, w: walls([...l].reverse(), floor, z1) }))
      faces.push(...[rim, ...inner].flatMap(({ w }) => w.faces))
      faces.push(flat([rim, ...inner].map(({ w }) => w.bottom()), floor, 1))
      const size = area(p.outer)
      const around = islands.find((i) => i.size > size && inside(p.outer[0], i.loop))
      ;(around?.tops ?? plateTop).push(rim.w.top())
      for (const { l, w } of inner) islands.find((i) => i.loop === l).tops.unshift(w.top())
    }
    faces.push(flat(plateTop, z1, 1), ...islands.map((i) => flat(i.tops, z1, 1)))
    return shell(faces)
  }

  const app = add("APPLICATION_CONTEXT('core data for automotive mechanical design processes')")
  add(`APPLICATION_PROTOCOL_DEFINITION('international standard','automotive_design',2000,${app})`)
  const productContext = add(`PRODUCT_CONTEXT('',${app},'mechanical')`)
  const definitionContext = add(`PRODUCT_DEFINITION_CONTEXT('part definition',${app},'design')`)
  const mm = add('(LENGTH_UNIT()NAMED_UNIT(*)SI_UNIT(.MILLI.,.METRE.))')
  const rad = add('(NAMED_UNIT(*)PLANE_ANGLE_UNIT()SI_UNIT($,.RADIAN.))')
  const sr = add('(NAMED_UNIT(*)SI_UNIT($,.STERADIAN.)SOLID_ANGLE_UNIT())')
  const fuzz = add(`UNCERTAINTY_MEASURE_WITH_UNIT(LENGTH_MEASURE(1.E-4),${mm},'distance_accuracy_value','')`)
  const geometry = add(
    `(GEOMETRIC_REPRESENTATION_CONTEXT(3)GLOBAL_UNCERTAINTY_ASSIGNED_CONTEXT((${fuzz}))` +
      `GLOBAL_UNIT_ASSIGNED_CONTEXT((${mm},${rad},${sr}))REPRESENTATION_CONTEXT('',''))`,
  )
  const origin = () => axes(point(0, 0, 0), dir(0, 0, 1), dir(1, 0, 0))

  function product(label, type, items) {
    const p = add(`PRODUCT(${text(label)},${text(label)},'',(${productContext}))`)
    add(`PRODUCT_RELATED_PRODUCT_CATEGORY('part','',(${p}))`)
    const formation = add(`PRODUCT_DEFINITION_FORMATION('','',${p})`)
    const definition = add(`PRODUCT_DEFINITION('design','',${formation},${definitionContext})`)
    const shape = add(`${type}('',${list(items)},${geometry})`)
    add(`SHAPE_DEFINITION_REPRESENTATION(${add(`PRODUCT_DEFINITION_SHAPE('','',${definition})`)},${shape})`)
    return { definition, shape }
  }

  const styled = []
  const built = parts.map((part) => {
    const solids = part.regions.map((r) => solid(r, part))
    const color = add(`COLOUR_RGB('',${part.color.map(real).join(',')})`)
    const fill = add(`FILL_AREA_STYLE('',(${add(`FILL_AREA_STYLE_COLOUR('',${color})`)}))`)
    const side = add(`SURFACE_SIDE_STYLE('',(${add(`SURFACE_STYLE_FILL_AREA(${fill})`)}))`)
    const style = add(`PRESENTATION_STYLE_ASSIGNMENT((${add(`SURFACE_STYLE_USAGE(.BOTH.,${side})`)}))`)
    styled.push(...solids.map((s) => add(`STYLED_ITEM('',(${style}),${s})`)))
    const own = origin()
    return { name: part.name, own, ...product(part.name, 'ADVANCED_BREP_SHAPE_REPRESENTATION', [own, ...solids]) }
  })
  add(`MECHANICAL_DESIGN_GEOMETRIC_PRESENTATION_REPRESENTATION('',${list(styled)},${geometry})`)

  // One assembly holding the parts, so they open as a single aligned object.
  const spots = built.map(origin)
  const whole = product(name, 'SHAPE_REPRESENTATION', [origin(), ...spots])
  built.forEach((part, i) => {
    const use = add(
      `NEXT_ASSEMBLY_USAGE_OCCURRENCE('${i + 1}',${text(part.name)},'',${whole.definition},${part.definition},$)`,
    )
    const move = add(`ITEM_DEFINED_TRANSFORMATION('','',${part.own},${spots[i]})`)
    const relation = add(
      `(REPRESENTATION_RELATIONSHIP('','',${part.shape},${whole.shape})` +
        `REPRESENTATION_RELATIONSHIP_WITH_TRANSFORMATION(${move})SHAPE_REPRESENTATION_RELATIONSHIP())`,
    )
    add(`CONTEXT_DEPENDENT_SHAPE_REPRESENTATION(${relation},${add(`PRODUCT_DEFINITION_SHAPE('','',${use})`)})`)
  })

  return [
    'ISO-10303-21;',
    'HEADER;',
    "FILE_DESCRIPTION(('QR label'),'2;1');",
    `FILE_NAME(${text(`${name}.step`)},'${new Date().toISOString().slice(0, 19)}',(''),(''),'','InventorySite','');`,
    "FILE_SCHEMA(('AUTOMOTIVE_DESIGN { 1 0 10303 214 1 1 1 1 }'));",
    'ENDSEC;',
    'DATA;',
    ...lines,
    'ENDSEC;',
    'END-ISO-10303-21;',
    '',
  ].join('\n')
}
