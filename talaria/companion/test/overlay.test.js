'use strict'
// What is drawn on the screen to show something (overlay.js), on a false page of 1600 × 900.
const test = require('node:test')
const assert = require('node:assert')
const fs = require('fs')
const path = require('path')
const vm = require('vm')

function page () {
  const timers = []
  let now = 0
  const node = tag => {
    const names = new Set()
    const it = { tag, at: {}, style: { setProperty () {} }, children: [], offsetWidth: 200, offsetHeight: 40, getContext: () => ({ setTransform () {} }),
      setAttribute (name, value) { it.at[name] = value }, appendChild (child) { it.children.push(child); child.parent = it }, replaceChildren () { it.children = [] },
      remove () { if (it.parent) it.parent.children = it.parent.children.filter(other => other !== it) }, querySelectorAll: () => [],
      classList: { add: name => names.add(name) } }
    return Object.defineProperty(it, 'className', { get: () => [...names].join(' '), set: value => { names.clear(); value.split(' ').forEach(name => names.add(name)) } })
  }
  const parts = Object.fromEntries(['ink', 'notes', 'cursor', 'trail'].map(id => [id, node(id)]))
  let told
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '..', 'overlay.js'), 'utf8'), {
    window: { innerWidth: 1600, innerHeight: 900, addEventListener () {}, talaria: { on: (channel, fn) => { told = fn } } },
    document: { getElementById: id => parts[id], createElement: node, createElementNS: (space, tag) => node(tag), documentElement: node('html') },
    setTimeout: (fn, ms) => { timers.push([now + ms, fn]) }, clearTimeout () {}
  })
  return { ink: parts.ink, notes: parts.notes,
    draw: (name, args) => told({ name, args }),
    boxes: () => parts.notes.children.filter(n => n.className === 'edge').map(({ style }) => ['left', 'top', 'width', 'height'].map(side => parseFloat(style[side]))),
    legends: () => parts.notes.children.filter(n => n.className !== 'edge').map(n => [n.textContent, n.className, parseFloat(n.style.left), parseFloat(n.style.top)]),
    pass: ms => { now += ms; for (const due of timers.filter(([at]) => at <= now)) { timers.splice(timers.indexOf(due), 1); due[1]() } } }
}
const at = (x, y, label) => ({ x, y, w: 96, h: 32, ...(label ? { label } : {}) })
const screen = { width: 1600, height: 900 }

test('one place: a thin edge around all of it, and its name under it', () => {
  const p = page()
  p.draw('mark', { places: [at(700, 100, 'Exporter')], ...screen })
  assert.deepEqual([p.notes.children.map(n => [n.tag, n.className]), p.ink.children], [[['div', 'edge'], ['div', 'note big']], []])
  assert.deepEqual(p.boxes(), [[696, 96, 104, 40]])
  const [[name, look, x, y]] = p.legends()
  assert.deepEqual([name, look, x, y > 136 && y < 160], ['Exporter', 'note big', 748, true])
})

test('the edge has the colours of the capsule, turns as it does, and stays still for those who asked for no motion', () => {
  const [capsule, overlay] = ['capsule.css', 'overlay.css'].map(name => fs.readFileSync(path.join(__dirname, '..', name), 'utf8'))
  const colours = /conic-gradient\([^;]*\)/.exec(capsule)[0]
  assert.ok(overlay.includes(colours) && overlay.includes('animation: turn 12s linear infinite'))
  assert.match(overlay, /prefers-reduced-motion: reduce\) \{[^@]*\.edge/)
})

test('at the edges of the screen, the box and its name stay on it', () => {
  const p = page()
  p.draw('mark', { places: [at(1504, 868, 'Exporter')], ...screen })
  const [[x, y, w, h]] = p.boxes(), [[, , middle, top]] = p.legends()
  assert.ok(x === 1500 && x + w < 1600 && y === 864 && y + h < 900, 'all four sides are seen')
  assert.ok(middle + 100 < 1600 && top + 40 < y, 'the name above, when there is no room under it')
  p.draw('mark', { places: [{ x: 0, y: 0, w: 1600, h: 900, label: 'Page' }], ...screen })
  assert.ok(p.legends()[0][3] > 0)
  p.draw('mark', { places: [at(2000, 100, 'Exporter')], width: 2560, height: 1440 })
  assert.equal(p.legends()[0][2], 2048, 'a larger screen, before the page knows it is there')
})

test('a place on another screen than the page: neither a box nor a name', () => {
  const p = page()
  for (const place of [at(2080, 100, 'Exporter'), at(-200, 100, 'Exporter'), at(100, 950, 'Exporter')]) p.draw('mark', { places: [place], ...screen })
  p.draw('point', { element: 3, x: 1300, y: 500, w: 60, h: 40, label: 'Exporter' })
  assert.deepEqual([p.boxes(), p.legends()], [[], []])
  p.pass(15000)
})

test('several places: boxes without a name, instead of those before', () => {
  const p = page()
  p.draw('mark', { places: [at(700, 100, 'Exporter')], ...screen })
  p.draw('mark', { places: [at(10, 100), at(10, 200), at(10, 300)], ...screen })
  assert.deepEqual([p.boxes().length, p.notes.children.length], [3, 3])
  p.draw('clear_drawings')
  assert.equal(p.notes.children.length, 0)
})

test('a place pointed at in a conversation: a box when its size is known, else a ring, for fifteen seconds', () => {
  const p = page()
  p.draw('point', { element: 3, x: 500, y: 500, w: 60, h: 40, label: 'Envoyer' })
  assert.deepEqual([p.boxes(), p.legends().map(([name, look]) => [name, look])], [[[748, 428, 104, 44]], [['Envoyer', 'note big']]])
  p.pass(5000)
  p.draw('point', { x: 100, y: 100, label: 'Ici' })
  assert.deepEqual([p.ink.children.at(-1).tag, p.boxes().length, p.legends().at(-1).slice(0, 2)], ['circle', 1, ['Ici', 'note']])
  p.draw('draw', { shape: 'arrow', x: 1, y: 1, label: 'Par là' })
  p.pass(9999)
  assert.equal(p.boxes().length, 1)
  p.pass(1)
  assert.deepEqual([p.boxes().length, p.ink.children[0].tag], [0, 'circle'], 'each has its own time')
  p.pass(5000)
  assert.deepEqual([p.ink.children.map(n => n.tag), p.legends().map(([name]) => name)], [['line', 'polyline'], ['Par là']], 'the rest stays')
})
