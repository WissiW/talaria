'use strict'
// What Talaria draws on the screen to show or explain: rings, boxes, arrows, captions. Positions are 0-1000 of
// the screen, as the brain gives them. The window lets every click through.

const NS = 'http://www.w3.org/2000/svg'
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
  if (!text) return
  const box = document.createElement('div')
  box.className = 'note'
  box.textContent = String(text).slice(0, 200)
  box.style.left = Math.min(Math.max(x, 120), window.innerWidth - 120) + 'px'
  box.style.top = Math.min(y, window.innerHeight - 60) + 'px'
  notes.appendChild(box)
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

// Talaria's own cursor: on Windows and Linux the real mouse does not move while Talaria acts, so this one glides
// to each place it clicks, types or drags, and leaves when the task ends.
const pointer = document.getElementById('cursor')
const at = { x: window.innerWidth / 2, y: window.innerHeight * 0.8, shown: false }
let leave = null
function glide (x, y, ms) {
  clearTimeout(leave)
  const still = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  if (!at.shown) { pointer.hidden = false; pointer.style.transition = 'none'; pointer.style.transform = `translate(${at.x}px, ${at.y}px)`; pointer.getBoundingClientRect(); at.shown = true }
  pointer.style.transition = still ? 'none' : `transform ${Math.max(80, Math.min(Number(ms) || 350, 1500))}ms cubic-bezier(.45, 0, .2, 1)`
  pointer.style.transform = `translate(${x}px, ${y}px)`
  at.x = x
  at.y = y
  leave = setTimeout(() => { pointer.hidden = true; at.shown = false }, 6000)
}
function press () {
  pointer.classList.remove('press')
  pointer.getBoundingClientRect()
  pointer.classList.add('press')
}

window.talaria.on('overlay', ({ name, args = {} }) => {
  const x = X(args.x)
  const y = Y(args.y)
  switch (name) {
    case 'point':
      shape('circle', { cx: x, cy: y, r: 26 }).classList.add('ring')
      note(args.label, x, y + 34)
      break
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
      document.documentElement.style.setProperty('--talaria', /^#[0-9a-f]{6}$/i.test(args.value) ? args.value : '#3b82f6')
      break
    case 'clear_drawings':
      clear()
      break
    default:
      break
  }
})
