'use strict'
// What Talaria draws on the screen to show or explain: rings, boxes, arrows, captions. Positions are 0-1000 of
// the screen, as the brain gives them. The window lets every click through.

const NS = 'http://www.w3.org/2000/svg'
const POINT_MS = 15000   // a place pointed at: the time to look, then their screen is theirs again
const ink = document.getElementById('ink')
const notes = document.getElementById('notes')

const X = v => (Number(v) || 0) / 1000 * window.innerWidth
const Y = v => (Number(v) || 0) / 1000 * window.innerHeight

function shape (tag, attributes) {
  const node = document.createElementNS(NS, tag)
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value)
  node.classList.add('mark')
  ink.appendChild(node)
  return node
}

function note (text, x, y) {
  if (!text) return null
  const box = document.createElement('div')
  box.className = 'note'
  box.textContent = String(text).slice(0, 200)
  box.style.left = Math.min(Math.max(x, 120), window.innerWidth - 120) + 'px'
  box.style.top = Math.min(y, window.innerHeight - 60) + 'px'
  notes.appendChild(box)
  return box
}

/** A thin edge around a whole control, as the capsule has, and its name. Its corner and its size are in the page's own
 * pixels. All of it stays on the screen: `wide` and `high`, when the page may not know yet that it is on another one. Nothing for what is
 * on a screen beside. */
function outline ({ x, y, w, h, label }, wide = window.innerWidth, high = window.innerHeight) {
  if (x >= wide || y >= high || x + w <= 0 || y + h <= 0) return []
  const left = Math.max(x - 4, 5)
  const top = Math.max(y - 4, 5)
  const width = Math.max(0, Math.min(x + w + 4, wide - 5) - left)
  const height = Math.max(0, Math.min(y + h + 4, high - 5) - top)
  const edge = document.createElement('div')
  edge.className = 'edge'
  Object.assign(edge.style, { left: left + 'px', top: top + 'px', width: width + 'px', height: height + 'px' })
  edge.appendChild(document.createElement('b'))   // its glow
  notes.appendChild(edge)
  const name = note(label, 0, 0)
  if (!name) return [edge]
  name.classList.add('big')
  const half = name.offsetWidth / 2 + 8
  const tall = name.offsetHeight
  const under = top + height + 10
  name.style.left = Math.max(half, Math.min(x + w / 2, wide - half)) + 'px'
  name.style.top = Math.max(8, under + tall + 8 > high ? top - 10 - tall : under) + 'px'
  return [edge, name]
}

function clear () {
  ink.replaceChildren()
  notes.replaceChildren()
}

function arrowHead (x1, y1, x2, y2) {
  const angle = Math.atan2(y2 - y1, x2 - x1)
  const size = 16
  const points = [[x2, y2], [x2 - size * Math.cos(angle - 0.45), y2 - size * Math.sin(angle - 0.45)],
    [x2 - size * Math.cos(angle + 0.45), y2 - size * Math.sin(angle + 0.45)]]
  shape('polyline', { points: [points[1], points[0], points[2]].map(p => p.join(',')).join(' ') })
}

// Talaria's own cursor: on Windows and Linux the real mouse does not move while Talaria acts, so an arrow carrying
// Talaria's mark glides to each place it clicks, types or drags, with a comet trail in its colour and a double ripple
// on each click — the same mark as on the Mac. It fades out a moment after the last action.
const pointer = document.getElementById('cursor')
const canvas = document.getElementById('trail')
const pen = canvas.getContext('2d')
const still = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches
const TRAIL_MS = 380
const mark = { x: window.innerWidth / 2, y: window.innerHeight * 0.8, from: null, to: null, start: 0, ms: 350,
  trail: [], ripples: [], shown: false, running: false, sky: [107, 176, 255] }
let leave = null

function rgb (hex) {
  const v = /^#?([0-9a-f]{6})$/i.exec(hex || '')
  if (!v) return null
  const n = parseInt(v[1], 16)
  return [n >> 16 & 255, n >> 8 & 255, n & 255]
}

/** Talaria's colour → the sphere's tones (glass: the colour, sky: lighter, ice: almost white). */
function setTones (hex) {
  const base = rgb(hex) || [59, 130, 246]
  const mix = (c, w) => c.map(x => Math.round(x + (255 - x) * w))
  const css = c => `rgb(${c.join(',')})`
  mark.sky = mix(base, 0.35)
  document.documentElement.style.setProperty('--talaria', css(base))
  document.documentElement.style.setProperty('--talaria-glass', css(base))
  document.documentElement.style.setProperty('--talaria-sky', css(mark.sky))
  document.documentElement.style.setProperty('--talaria-ice', css(mix(base, 0.9)))
  document.documentElement.style.setProperty('--talaria-deep', css(base.map(x => Math.round(x * 0.22))))
}
setTones('')

function size () {
  const ratio = window.devicePixelRatio || 1
  canvas.width = window.innerWidth * ratio
  canvas.height = window.innerHeight * ratio
  pen.setTransform(ratio, 0, 0, ratio, 0, 0)
}
size()
window.addEventListener('resize', size)

const ease = t => t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2

function frame (now) {
  if (mark.to) {
    const t = still() ? 1 : Math.min(1, (now - mark.start) / mark.ms)
    const e = ease(t)
    mark.x = mark.from.x + (mark.to.x - mark.from.x) * e
    mark.y = mark.from.y + (mark.to.y - mark.from.y) * e
    mark.trail.push({ x: mark.x, y: mark.y, at: now })
    if (t >= 1) mark.to = null
  }
  pointer.style.transform = `translate(${mark.x}px, ${mark.y}px)`
  mark.trail = mark.trail.filter(p => now - p.at < TRAIL_MS)
  mark.ripples = mark.ripples.filter(r => now - r.at < 600)
  const [r, g, b] = mark.sky
  pen.clearRect(0, 0, window.innerWidth, window.innerHeight)
  for (let i = 1; i < mark.trail.length; i++) {  // the comet, thicker and brighter near the tip
    const left = 1 - (now - mark.trail[i].at) / TRAIL_MS
    pen.strokeStyle = `rgba(${r},${g},${b},${0.6 * left})`
    pen.lineWidth = 2 + 10 * left * left
    pen.beginPath()
    pen.moveTo(mark.trail[i - 1].x, mark.trail[i - 1].y)
    pen.lineTo(mark.trail[i].x, mark.trail[i].y)
    pen.stroke()
  }
  if (mark.shown) {  // a soft glow around the tip
    const glow = pen.createRadialGradient(mark.x, mark.y, 0, mark.x, mark.y, 30)
    glow.addColorStop(0, `rgba(${r},${g},${b},.42)`)
    glow.addColorStop(0.45, `rgba(${r},${g},${b},.14)`)
    glow.addColorStop(1, `rgba(${r},${g},${b},0)`)
    pen.fillStyle = glow
    pen.fillRect(mark.x - 30, mark.y - 30, 60, 60)
  }
  for (const ripple of mark.ripples) {  // two ripples, the second a beat behind
    for (const delay of [0, 120]) {
      const t = Math.max(0, Math.min(1, (now - ripple.at - delay) / 450))
      if (t <= 0 || t >= 1) continue
      pen.strokeStyle = `rgba(${r},${g},${b},${0.9 * (1 - t)})`
      pen.lineWidth = 3 * (1 - t) + 1
      pen.beginPath()
      pen.arc(ripple.x, ripple.y, 8 + 30 * (1 - (1 - t) * (1 - t)), 0, Math.PI * 2)
      pen.stroke()
    }
  }
  if (mark.to || mark.trail.length || mark.ripples.length || mark.shown) requestAnimationFrame(frame)
  else mark.running = false
}

function run () {
  if (!mark.running) { mark.running = true; requestAnimationFrame(frame) }
}

function glide (x, y, ms) {
  clearTimeout(leave)
  if (!mark.shown) { pointer.hidden = false; pointer.classList.remove('leaving'); mark.shown = true }
  mark.from = { x: mark.x, y: mark.y }
  mark.to = { x, y }
  mark.start = performance.now()
  mark.ms = Math.max(80, Math.min(Number(ms) || 350, 1500))
  run()
  leave = setTimeout(() => {
    pointer.classList.add('leaving')
    setTimeout(() => { pointer.hidden = true; mark.shown = false }, 360)
  }, 1800)
}

function press () {
  mark.ripples.push({ x: mark.x, y: mark.y, at: performance.now() })
  run()
}

window.talaria.on('overlay', ({ name, args = {} }) => {
  const x = X(args.x)
  const y = Y(args.y)
  switch (name) {
    case 'mark':
      clear()
      args.places.forEach(place => outline(place, args.width, args.height))
      break
    case 'point': {
      const w = X(args.w)
      const h = Y(args.h)
      let drawn
      if (w > 0 && h > 0) drawn = outline({ x: x - w / 2, y: y - h / 2, w, h, label: args.label })
      else {
        drawn = [shape('circle', { cx: x, cy: y, r: 26 }), note(args.label, x, y + 34)]
        drawn[0].classList.add('ring')
      }
      setTimeout(() => drawn.forEach(node => node && node.remove()), POINT_MS)
      break
    }
    case 'draw': {
      const toX = args.to_x !== undefined ? X(args.to_x) : x + 120
      const toY = args.to_y !== undefined ? Y(args.to_y) : y + 60
      if (args.shape === 'circle') shape('ellipse', { cx: x, cy: y, rx: Math.max(30, Math.abs(toX - x) || 40), ry: Math.max(24, Math.abs(toY - y) || 30) })
      else if (args.shape === 'box') shape('rect', { x: Math.min(x, toX), y: Math.min(y, toY), width: Math.abs(toX - x), height: Math.abs(toY - y), rx: 6 })
      else if (args.shape === 'arrow') { shape('line', { x1: x, y1: y, x2: toX, y2: toY }); arrowHead(x, y, toX, toY) }
      else if (args.shape === 'underline') shape('line', { x1: x, y1: y, x2: toX, y2: y })
      note(args.label, args.shape === 'arrow' ? x : (x + toX) / 2, Math.max(y, toY) + 14)
      break
    }
    case 'show_text': {
      notes.querySelectorAll('.caption').forEach(n => n.remove())
      const box = document.createElement('div')
      box.className = 'caption'
      box.textContent = String(args.text || '').slice(0, 400)
      notes.appendChild(box)
      break
    }
    case 'cursor':
      glide(x, y, args.ms)
      break
    case 'cursor_click':
      press()
      break
    case 'color':
      setTones(args.value)
      break
    case 'clear_drawings':
      clear()
      break
    default:
      break
  }
})
