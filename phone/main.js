// SPDX-License-Identifier: GPL-3.0-or-later
import { h, fill, icon, phone, keep, home, go, back, screen, tabs, sheet, toast, show, ib, button, card, head, row, toggle,
  segment, field, input, stepper, picker, slider, empty, choose } from './kit/kit.js'

const TILE = 256, MIN = -3, MAX = 9
const DIMS = [[0, 'Overworld'], [-1, 'Nether'], [1, 'The End']]
let info
const world = { seed: '0', version: 0, dim: 0, large: false, y: 63, ...keep.get('world', {}) }
const view = { x: 0, z: 0, level: 2, spot: null }
const shown = { spawn: true, strongholds: true, slime: false, ids: null, ...keep.get('shown', {}) }
const num = n => Math.round(n).toLocaleString('en')
const mc = () => info.versions[world.version][1]
const asked = () => ({ seed: world.seed, mc: mc(), dim: world.dim, large: world.large, y: info.versions[world.version][2] && world.dim === 0 ? world.y : 0 })
const bottom = now => tabs([['Map', 'map', map], ['Find seeds', 'search', finder]], now)
const saveWorld = () => keep.set('world', world)

// ---------------------------------------------------------------- the map

let redraw = () => {}
const cache = { tiles: new Map(), structs: new Map(), slime: new Map(), special: null, key: '' }

function map() {
  const canvas = h('canvas.map'), ctx = canvas.getContext('2d')
  const label = h('div.mid'), about = h('div.about')
  const pill = h('button.pill', { onclick: worldSheet, 'aria-label': 'World' }, icon('public'), label, icon('keyboard_arrow_down'))
  const s = screen({ title: '', flush: true, tabs: bottom('Map'), left: () => { observer.disconnect(); redraw = () => {} } },
    canvas, pill, h('div.fabs', ib('layers', 'What to show', layersSheet), ib('my_location', 'Go to a place', placeSheet)), about)
  s.classList.add('mapscreen')
  let w = 0, hgt = 0, marks = [], queued = false, picked = null
  redraw = () => { if (!queued) { queued = true; requestAnimationFrame(draw) } }
  const observer = new ResizeObserver(() => {
    const r = canvas.parentNode.getBoundingClientRect(), d = window.devicePixelRatio || 1
    w = r.width; hgt = r.height
    canvas.width = w * d; canvas.height = hgt * d
    ctx.setTransform(d, 0, 0, d, 0, 0)
    redraw()
  })
  const bpp = () => 2 ** view.level
  const sx = x => (x - view.x) / bpp() + w / 2, sz = z => (z - view.z) / bpp() + hgt / 2
  const bx = px => view.x + (px - w / 2) * bpp(), bz = py => view.z + (py - hgt / 2) * bpp()
  redraw.told = () => fill(label, h('div.name', 'Seed ' + world.seed), h('div.dim', `${DIMS.find(d => d[0] === world.dim)[1]}, ${info.versions[world.version][0]}`))

  // ---- tiles: a few asked for at a time, nearest first
  let loading = 0
  function tile(level, x, z) {
    const key = level + '/' + x + '/' + z
    let t = cache.tiles.get(key)
    if (t) { cache.tiles.delete(key); cache.tiles.set(key, t) }       // (used last = kept longest)
    return t
  }
  function load(want) {
    const a = asked(), of = cache.key
    for (const [level, x, z] of want) {
      if (loading >= 6) return
      const key = level + '/' + x + '/' + z, img = new Image()
      cache.tiles.set(key, img)
      loading++
      const end = ok => { loading--; if (of !== cache.key) return redraw(); img.ok = ok; redraw() }
      img.onload = () => end(true); img.onerror = () => end(false)
      img.src = `/~/tile?seed=${a.seed}&mc=${a.mc}&dim=${a.dim}&large=${a.large ? 1 : 0}&y=${a.y}&level=${level}&x=${x}&z=${z}`
      if (cache.tiles.size > 500) cache.tiles.delete(cache.tiles.keys().next().value)
    }
  }
  let asking = false
  async function ask(cells) {
    if (asking || !cells.length) return
    asking = true
    const of = cache.key, some = cells.slice(0, 12)
    try {
      const got = await phone.call('structures', { world: asked(), cells: some })
      if (of === cache.key) some.forEach((c, i) => cache.structs.set(c.join('/'), got[i]))
      if (cache.structs.size > 3000) cache.structs.clear()
    } finally { asking = false; redraw() }
  }

  function draw() {
    queued = false
    if (!w || !s.isConnected) return
    const now = JSON.stringify(asked())
    if (now !== cache.key) {
      Object.assign(cache, { key: now, special: null }); cache.tiles.clear(); cache.structs.clear(); cache.slime.clear()
      phone.call('special', { world: asked() }).then(v => { if (cache.key === now) { cache.special = v; redraw() } })
      picked = null; fill(about)
      redraw.told()
    }
    ctx.imageSmoothingEnabled = false
    ctx.fillStyle = '#1b1b1b'; ctx.fillRect(0, 0, w, hgt)
    const b = bpp(), level = Math.max(MIN, Math.min(MAX, Math.round(view.level))), blocks = TILE * 2 ** level, size = blocks / b
    const x0 = Math.floor(bx(0) / blocks), x1 = Math.floor(bx(w) / blocks), z0 = Math.floor(bz(0) / blocks), z1 = Math.floor(bz(hgt) / blocks)
    const want = []
    for (let z = z0; z <= z1; z++) for (let x = x0; x <= x1; x++) {
      const t = tile(level, x, z), l = Math.round(sx(x * blocks)), to = Math.round(sz(z * blocks)), r = Math.round(sx((x + 1) * blocks)), bo = Math.round(sz((z + 1) * blocks))
      if (t && t.ok) { ctx.drawImage(t, l, to, r - l, bo - to); continue }
      if (!t) want.push([level, x, z])
      for (let up = 1; up < 5; up++) {        // a coarser one until it's there
        const f = 2 ** up, px = Math.floor(x / f), pz = Math.floor(z / f), p = cache.tiles.get((level + up) + '/' + px + '/' + pz)
        if (p && p.ok) { const n = p.naturalWidth / f; ctx.drawImage(p, (x - px * f) * n, (z - pz * f) * n, n, n, l, to, r - l, bo - to); break }
      }
    }
    want.sort((a, c) => Math.hypot((a[1] + .5) * blocks - view.x, (a[2] + .5) * blocks - view.z) - Math.hypot((c[1] + .5) * blocks - view.x, (c[2] + .5) * blocks - view.z))
    load(want)
    if (shown.slime && world.dim === 0 && b <= 4) slime(b)
    marks = []
    const cells = []
    for (const t of info.structures) {
      if (t.dim !== world.dim || !shown.ids.includes(t.id) || b > t.zoom || !t.in.includes(mc())) continue
      const s = 512 * t.zoom
      for (let z = Math.floor(bz(0) / s); z <= Math.floor(bz(hgt) / s); z++) for (let x = Math.floor(bx(0) / s); x <= Math.floor(bx(w) / s); x++) {
        const c = [t.id, s, x, z], got = cache.structs.get(c.join('/'))
        if (!got) cells.push(c)
        else for (const [mx, mz] of got) if (mx > bx(-20) && mx < bx(w + 20) && mz > bz(-20) && mz < bz(hgt + 20)) marks.push({ x: mx, z: mz, name: t.name, short: t.short, color: t.color })
      }
    }
    ask(cells)
    const sp = cache.special
    if (sp && shown.strongholds) for (const [x, z] of sp.strongholds) marks.push({ x, z, name: 'Stronghold', short: 'SH', color: '#5a5a5a', shape: 'square' })
    if (sp && sp.spawn && shown.spawn) marks.push({ x: sp.spawn[0], z: sp.spawn[1], name: 'World spawn', short: 'S', color: '#ffffff', shape: 'diamond' })
    if (view.spot) marks.push({ x: view.spot[0], z: view.spot[1], name: 'Your spot', short: '!', color: '#ff3b3b', shape: 'diamond' })
    for (const m of marks) mark(m)
    if (picked) { const px = sx(picked[0]), py = sz(picked[1]); ctx.lineWidth = 3; ctx.strokeStyle = '#000'; ring(px, py, 17); ctx.lineWidth = 1.5; ctx.strokeStyle = '#fff'; ring(px, py, 17) }
    scale(b)
  }
  const ring = (x, y, r) => { ctx.beginPath(); ctx.arc(x, y, r, 0, 7); ctx.stroke() }
  function mark(m) {
    const off = m.shape === 'diamond' ? 0 : 8, x = sx(m.x + off), y = sz(m.z + off), r = bpp() <= 16 ? 12 : 9
    if (x < -20 || y < -20 || x > w + 20 || y > hgt + 20) return
    ctx.beginPath()
    if (m.shape === 'square') ctx.rect(x - r, y - r, 2 * r, 2 * r)
    else if (m.shape === 'diamond') { ctx.moveTo(x, y - r - 4); ctx.lineTo(x + r + 4, y); ctx.lineTo(x, y + r + 4); ctx.lineTo(x - r - 4, y); ctx.closePath() }
    else ctx.arc(x, y, r, 0, 7)
    ctx.fillStyle = m.color; ctx.fill(); ctx.lineWidth = 1.5; ctx.strokeStyle = 'rgba(0,0,0,.8)'; ctx.stroke()
    const c = parseInt(m.color.slice(1), 16), light = (c >> 16) * .3 + (c >> 8 & 255) * .59 + (c & 255) * .11 > 140
    ctx.fillStyle = light ? '#000' : '#fff'; ctx.font = `bold ${r === 12 ? 11 : 8}px Roboto, sans-serif`; ctx.textAlign = 'center'; ctx.textBaseline = 'middle'
    ctx.fillText(m.short, x, y + .5)
  }
  function slime(b) {
    const size = 32, s = size * 16
    ctx.fillStyle = 'rgba(60,230,60,.5)'
    for (let z = Math.floor(bz(0) / s); z <= Math.floor(bz(hgt) / s); z++) for (let x = Math.floor(bx(0) / s); x <= Math.floor(bx(w) / s); x++) {
      const key = x + '/' + z, got = cache.slime.get(key), of = cache.key
      if (!got) { cache.slime.set(key, []); phone.call('slime', { world: asked(), x: x * size, z: z * size, w: size, h: size }).then(v => { if (of === cache.key) { cache.slime.set(key, v); redraw() } }) }
      else for (const i of got) ctx.fillRect(sx(x * s + i % size * 16), sz(z * s + Math.floor(i / size) * 16), 16 / b, 16 / b)
    }
  }
  function scale(b) {
    const n = [1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 10000, 20000, 50000].find(n => n / b >= 60) || 50000, x = 16, y = hgt - 16 - (about.offsetHeight ? about.offsetHeight + 12 : 0)
    for (const [c, l] of [['rgba(0,0,0,.7)', 5], ['#fff', 2]]) { ctx.strokeStyle = c; ctx.lineWidth = l; ctx.beginPath(); ctx.moveTo(x, y - 5); ctx.lineTo(x, y); ctx.lineTo(x + n / b, y); ctx.lineTo(x + n / b, y - 5); ctx.stroke() }
    ctx.font = '500 12px Roboto, sans-serif'; ctx.textAlign = 'left'; ctx.textBaseline = 'alphabetic'
    ctx.lineWidth = 3; ctx.strokeStyle = 'rgba(0,0,0,.7)'; ctx.strokeText(num(n) + ' blocks', x + 4, y - 8); ctx.fillStyle = '#fff'; ctx.fillText(num(n) + ' blocks', x + 4, y - 8)
  }

  // ---- fingers
  const fingers = new Map()
  let moved = 0, speed = [0, 0], at = 0, lastTap = 0
  const middle = () => { const f = [...fingers.values()]; return [f.reduce((s, p) => s + p[0], 0) / f.length, f.reduce((s, p) => s + p[1], 0) / f.length, f.length > 1 ? Math.hypot(f[0][0] - f[1][0], f[0][1] - f[1][1]) : 0] }
  const zoomTo = (level, px, py) => { const x = bx(px), z = bz(py); view.level = Math.max(MIN, Math.min(MAX, level)); view.x = x - (px - w / 2) * bpp(); view.z = z - (py - hgt / 2) * bpp(); redraw() }
  const spotOf = e => { const r = canvas.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top] }
  canvas.onpointerdown = e => { canvas.setPointerCapture(e.pointerId); if (!fingers.size) moved = 0; fingers.set(e.pointerId, spotOf(e)); speed = [0, 0]; at = e.timeStamp }
  canvas.onpointermove = e => {
    if (!fingers.has(e.pointerId)) return
    const a = middle(); fingers.set(e.pointerId, spotOf(e)); const b = middle(), dx = b[0] - a[0], dy = b[1] - a[1]
    moved += Math.abs(dx) + Math.abs(dy) + Math.abs(b[2] - a[2])
    view.x -= dx * bpp(); view.z -= dy * bpp()
    if (a[2] && b[2]) zoomTo(view.level - Math.log2(b[2] / a[2]), b[0], b[1])
    const dt = Math.max(1, e.timeStamp - at); at = e.timeStamp
    speed = [speed[0] * .7 + dx / dt * .3, speed[1] * .7 + dy / dt * .3]
    redraw()
  }
  canvas.onpointercancel = canvas.onpointerup = e => {
    const p = fingers.get(e.pointerId); if (!p) return
    fingers.delete(e.pointerId)
    if (fingers.size) return
    if (moved < 9 && e.type === 'pointerup') {
      if (e.timeStamp - lastTap < 300) { zoomTo(Math.round(view.level) - 1, p[0], p[1]); lastTap = 0 } else { lastTap = e.timeStamp; tap(p) }
    } else if (e.timeStamp - at < 60 && Math.hypot(...speed) > .25) {
      let t = performance.now()
      const glide = n => { if (fingers.size) return; const dt = Math.min(40, n - t); t = n; view.x -= speed[0] * dt * bpp(); view.z -= speed[1] * dt * bpp(); const k = Math.exp(-dt / 220); speed = [speed[0] * k, speed[1] * k]; redraw(); if (Math.hypot(...speed) > .02) requestAnimationFrame(glide) }
      requestAnimationFrame(glide)
    }
  }
  canvas.onwheel = e => { const p = spotOf(e); zoomTo(view.level + Math.sign(e.deltaY) * .5, p[0], p[1]) }
  async function tap(p) {
    let best = null, near = 26
    for (const m of marks) { const o = m.shape === 'diamond' ? 0 : 8, d = Math.hypot(sx(m.x + o) - p[0], sz(m.z + o) - p[1]); if (d < near) { near = d; best = m } }
    const x = best ? best.x : Math.floor(bx(p[0])), z = best ? best.z : Math.floor(bz(p[1]))
    picked = best && best.shape !== 'diamond' ? [x + 8, z + 8] : [x, z]
    redraw()
    const there = await phone.call('look', { world: asked(), x, z })
    const close = () => { picked = null; fill(about); redraw() }
    fill(about, h('div.card.place', h('div.top', h('div.mid', h('div.title', best ? best.name : there.biome),
      h('div.dim', `X ${x}, Z ${z}` + (best ? ' · ' + there.biome : '') + (there.slime ? ' · Slime chunk' : ''))), ib('close', 'Close', close)),
      h('div.buttons', button('Copy', () => phone.copy(`${x} ${z}`), { kind: 'tonal small', icon: 'content_copy' }), button('Teleport command', () => phone.copy(`/tp @s ${x} ~ ${z}`, 'Copied. Paste it into the chat.'), { kind: 'tonal small' }))))
    redraw()
  }
  home(s)
  observer.observe(canvas.parentNode)
  redraw.told()
}

function versionPicker(w, change) {
  return picker('Minecraft version', info.versions.map((v, i) => [i, v[0]]), w.version, v => { w.version = v; change() }, { search: false })
}

function worldSheet() {
  const seed = input(world.seed, null, { placeholder: 'Number or text', 'aria-label': 'Seed', enterKeyHint: 'go' })
  const use = async text => { const s = await phone.call('seed', { text }); seed.value = s; if (s !== world.seed) { world.seed = s; view.x = view.z = 0; view.spot = null }; saveWorld(); redraw() }
  seed.onchange = () => use(seed.value)
  const height = h('div')
  const change = () => { saveWorld(); redraw(); showHeight() }
  const showHeight = () => { const has = world.dim === 0 && info.versions[world.version][2]; const n = h('b', String(world.y)); fill(height, has && h('label.field', h('span', 'Height (Y) ', n, ', since caves are biomes too'), slider(world.y, y => { world.y = y; n.textContent = y; clearTimeout(showHeight.t); showHeight.t = setTimeout(change2, 250) }, { min: -64, max: 320 }))) }
  const change2 = () => { saveWorld(); redraw() }
  showHeight()
  sheet('World', field('Seed', seed),
    h('div.buttons', button('Paste', async () => use((await phone.paste()).trim() || world.seed), { kind: 'tonal', icon: 'content_paste' }), button('Random', () => use(''), { kind: 'tonal', icon: 'casino' })),
    segment(DIMS, world.dim, d => { if (d === -1) { view.x /= 8; view.z /= 8 } else if (world.dim === -1) { view.x *= 8; view.z *= 8 } world.dim = d; change() }),
    field('Minecraft version', versionPicker(world, change)),
    h('div.flat', toggle('Large biomes', world.large, on => { world.large = on; change() })), height)
}

function layersSheet() {
  const save = () => { keep.set('shown', shown); redraw() }
  const dot = (c, s) => h('span.dot', { style: { background: c } }, s)
  const line = (color, short, name, on, set, about) => { const t = toggle(name, on, v => { set(v); save() }, about); t.prepend(dot(color, short)); return t }
  const here = info.structures.filter(t => t.dim === world.dim && t.in.includes(mc()))
  const s = sheet('What to show', h('div.flat',
    world.dim === 0 && [line('#ffffff', 'S', 'World spawn', shown.spawn, v => shown.spawn = v), line('#5a5a5a', 'SH', 'Strongholds', shown.strongholds, v => shown.strongholds = v),
      line('#3ce63c', '', 'Slime chunks', shown.slime, v => shown.slime = v, 'Zoom in to see them')],
    here.map(t => line(t.color, t.short, t.name, shown.ids.includes(t.id), v => shown.ids = shown.ids.filter(i => i !== t.id).concat(v ? [t.id] : []), t.zoom <= 8 ? 'Zoom in to see them' : null))))
  return s
}

function placeSheet() {
  let text = ''
  const move = ([x, z]) => { view.x = x; view.z = z; view.level = Math.min(view.level, 2); s.close(); redraw() }
  const s = sheet('Go to a place', field('Coordinates', input('', t => text = t, { placeholder: '120 -340', inputMode: 'text', enterKeyHint: 'go' })),
    button('Go there', async () => { try { move(await phone.call('place', { text })) } catch (e) { toast(e.message) } }, { kind: 'wide' }),
    h('div.buttons', button('0, 0', () => move([0, 0]), { kind: 'tonal' }), world.dim === 0 && cache.special && button('World spawn', () => move(cache.special.spawn), { kind: 'tonal' })))
}

// ---------------------------------------------------------------- the finder

const BIOME = 1, STRUCTURE = 2, SPAWN = 3, SLIME = 4
const want = { version: 0, large: false, dim: 0, area: 3000, mode: 'random', from: '', limit: 20, conds: null, ...keep.get('finder', {}) }
const run = { on: false, tried: 0, found: [], message: '', began: 0, of: null }
let names = {}, refresh = () => {}

async function loadNames() {
  const c = await phone.call('choices', { mc: info.versions[want.version][1], dim: want.dim })
  names = { [BIOME]: c.biomes, [STRUCTURE]: c.structures }
}
const thing = c => c[0] === SPAWN ? 'World spawn' : c[0] === SLIME ? 'Slime chunk' : (names[c[0]].find(n => n[0] === c[1]) || [0, 'Not in this version'])[1]
const where = c => c[2] ? `Within ${num(c[2])} blocks` : c[0] === STRUCTURE ? 'Right below' : 'Right there'
const ICON = { [BIOME]: 'forest', [STRUCTURE]: 'home', [SPAWN]: 'flag', [SLIME]: 'grid_view' }

async function finder() {
  await loadNames()
  const conds = h('div'), warn = h('div'), results = h('div.gap'), foot = h('div.gap')
  const changed = async () => {
    keep.set('finder', want)
    fill(conds, card(want.conds.map((c, i) => row({ icon: ICON[c[0]], name: (c[3] > 1 ? c[3] + ' × ' : '') + thing(c), about: where(c), onclick: () => edit(i) })),
      row({ icon: 'add', name: 'Add something', end: null, onclick: () => edit(-1) })))
    const p = await phone.call('problems', { mc: info.versions[want.version][1], dim: want.dim, conds: want.conds })
    fill(warn, p.messages.map(m => h('div.card.pad', { class: 'warn' }, m)))
    start.disabled = p.hopeless
  }
  function edit(i) {
    const c = i < 0 ? [BIOME, names[BIOME][0][0], 300, 1] : want.conds[i].slice()
    const box = h('div.gap')
    const draw = () => fill(box, (c[0] === BIOME || c[0] === STRUCTURE) && field(c[0] === BIOME ? 'Biome' : 'Structure', picker(c[0] === BIOME ? 'Biome' : 'Structure', names[c[0]], c[1], v => c[1] = v)),
      c[0] === STRUCTURE && field('How many, at least', stepper(c[3], v => c[3] = v, { min: 1, max: 20 })),
      field('How far away, in blocks', stepper(c[2], v => c[2] = v, { min: 0, max: 30000, step: 100, none: c[0] === STRUCTURE ? 'Right below' : 'Right there' })))
    draw()
    const s = sheet(i < 0 ? 'The spot should have' : 'Change it', segment([[BIOME, 'Biome'], [STRUCTURE, 'Structure'], [SPAWN, 'Spawn'], [SLIME, 'Slime']], c[0], k => { c[0] = k; c[1] = names[k] ? names[k][0][0] : 0; c[3] = 1; draw() }), box,
      h('div.buttons', i >= 0 && button('Remove', () => { want.conds.splice(i, 1); s.close(); changed() }, { kind: 'danger' }),
        button(i < 0 ? 'Add' : 'Done', () => { c[2] = Math.round(c[2]); if (i < 0) want.conds.push(c); else want.conds[i] = c; s.close(); changed() })))
  }
  const start = button('Find seeds', () => {
    if (run.on) { phone.call('stop'); return }
    Object.assign(run, { on: true, tried: 0, found: [], message: '', began: Date.now(), of: { version: want.version, large: want.large, dim: want.dim } })
    refresh()
    results.scrollIntoView({ behavior: 'smooth' })
    phone.call('find', { mc: info.versions[want.version][1], large: want.large, dim: want.dim, conds: want.conds, area: want.area, mode: want.mode, start: want.from, limit: want.limit })
      .catch(e => { run.on = false; refresh(); show(e) })
  }, { kind: 'wide', icon: 'search' })
  refresh = () => {
    fill(start, icon(run.on ? 'stop' : 'search'), run.on ? 'Stop' : 'Find seeds')
    const state = run.on || run.message
    fill(results, state && head('Seeds'), state && h('div.dim', { style: { padding: '0 4px' } }, run.on ? `${num(run.tried)} seeds tried, ${run.found.length} found` : `${run.message} ${num(run.tried)} tried, ${run.found.length} found.`),
      run.found.length > 0 && card(run.found.map(f => h('div.row', h('button.mid', { onclick: () => open(f) }, h('div.name.seed', f.seed), h('div.dim', `Spot at X ${f.x}, Z ${f.z}`)), ib('content_copy', 'Copy the seed', () => phone.copy(f.seed)), ib('map', 'Show on the map', () => open(f))))))
  }
  const open = f => { Object.assign(world, run.of, { seed: f.seed }); saveWorld(); Object.assign(view, { x: f.x, z: f.z, level: 1, spot: [f.x, f.z] }); map() }
  const from = h('div')
  const showFrom = () => fill(from, want.mode !== 'random' && field(want.mode === 'one' ? 'The seed' : 'Starting at', input(want.from, t => { want.from = t; keep.set('finder', want) }, { placeholder: 'Number or text' })))
  showFrom()
  const again = async () => { await loadNames(); want.conds = want.conds.filter(c => !names[c[0]] || names[c[0]].some(n => n[0] === c[1])); changed() }
  await changed()
  refresh()
  home(screen({ title: 'Find seeds', big: true, tabs: bottom('Find seeds'), left: () => refresh = () => {} },
    h('div.dim', { style: { padding: '0 4px 4px' } }, 'Describe one spot in the world. Seed Map looks for seeds that have it.'),
    head('The spot'), conds, warn, start, results,
    head('Where to look'), h('div.card.pad.gap',
      segment(DIMS, want.dim, d => { want.dim = d; again() }),
      field('Minecraft version', versionPicker(want, again)),
      field('How far from 0, 0 the spot may be', stepper(want.area, v => { want.area = Math.round(v); keep.set('finder', want) }, { min: 100, max: 30000, step: 500 })),
      field('Which seeds', segment([['random', 'Random'], ['count', 'In order'], ['one', 'Just one']], want.mode, m => { want.mode = m; showFrom(); keep.set('finder', want) })), from,
      field('Stop after finding', stepper(want.limit, v => { want.limit = Math.round(v); keep.set('finder', want) }, { min: 1, max: 1000 })),
      h('div.flat', toggle('Large biomes', want.large, on => { want.large = on; keep.set('finder', want) })))))
}
phone.on('found', f => { run.found.push(f); refresh() })
phone.on('tried', n => { run.tried = n; refresh() })
phone.on('done', d => { Object.assign(run, { on: false, tried: d.tried, message: d.message }); refresh() })

export const started = phone.call('start').then(async i => {
  info = i
  if (!info.versions[world.version]) world.version = 0
  if (!info.versions[want.version]) want.version = 0
  shown.ids = shown.ids || info.structures.map(s => s.id)
  want.conds = want.conds || info.example
  if (!keep.get('world')) world.seed = await phone.call('seed', { text: '' })
  saveWorld()
  map()
})
