'use strict'
// The bubble at the top (lib/behind.js, top.js): a press, the words, a press, the answer in writing. Their window keeps the keyboard.
const test = require('node:test')
const assert = require('node:assert')
const fs = require('fs')
const path = require('path')
const vm = require('vm')
const { Behind } = require('../lib/behind')
const { L, WORDS, useLanguage } = require('../lib/words')

const PLACES = [{ x: 1210, y: 84, w: 96, h: 32, name: 'Exporter' }]

function rig () {
  let now = 5000
  const timers = []
  const r = { sent: [], warmed: [], mic: [], front: [], shown: false, busy: false, locked: false, idle: 9, running: true, starts: 0, state: null, boxes: null, onScreen: true }
  r.behind = new Behind({
    brain: { send: m => { (m.type === 'warm' ? r.warmed : r.sent).push(m); return true }, running: () => r.running, start: () => { r.running = true; r.starts++ } },
    ui: { show: () => { r.shown = true }, hide: () => { r.shown = false }, changed: state => { r.state = state }, listen: id => r.mic.push(id), shut: keep => r.mic.push(keep),
      busy: () => r.busy, locked: () => r.locked, idle: () => r.idle, front: (...asked) => r.front.push(asked),
      mark: (...asked) => { if (r.onScreen) r.boxes = asked; return r.onScreen }, unmark: () => { r.boxes = null } },
    clock: () => now,
    later: (fn, ms) => timers.push([now + ms, fn])
  })
  r.pass = ms => {
    for (const end = now + ms; ; timers.shift()[1]()) {
      timers.sort((a, b) => a[0] - b[0])
      now = timers.length ? Math.min(end, timers[0][0]) : end
      if (!timers.length || timers[0][0] > end) { now = end; return }
    }
  }
  r.press = () => { r.pass(1000); r.behind.press() }
  /** Two presses, and the recording in the brain's hands. */
  r.speak = () => { r.press(); r.press(); r.behind.onAudio(r.mic.findLast(m => typeof m === 'string'), 'GkXf'); return r.sent.at(-1).id }
  r.tell = message => r.behind.onBrain(message)
  r.ask = (words, done) => { const id = r.speak(); r.tell({ type: 'heard', id, text: words }); r.tell({ type: 'done', id, ...done }); return id }
  /** Their words, then the places the brain found. */
  r.show = () => { const id = r.speak(); r.tell({ type: 'heard', id, text: 'Où est le bouton Exporter ?' }); r.tell({ type: 'show', id, places: PLACES, reach: 2496 }); if (r.onScreen) assert.ok(r.boxes); return id }
  return r
}

test('what writes their words down, and the connection to its model, get ready while they speak', () => {
  const r = rig()
  r.press()
  assert.deepEqual([r.warmed, r.sent], [[{ type: 'warm', hears: true }], []])
})

test('a press, the words, a press: they are shown, then the answer', () => {
  const r = rig()
  r.press()
  assert.deepEqual([r.shown, r.state.phase, r.state.text, r.mic], [true, 'listening', L('behindListen'), ['behind-1']])
  r.press()
  assert.deepEqual([r.state.phase, r.state.text, r.mic.at(-1)], ['thinking', L('behindSearch'), true])
  assert.equal(r.sent.length, 0, 'the page has not given the sound yet')
  r.behind.onAudio('behind-1', 'GkXf')
  assert.deepEqual(r.sent, [{ type: 'task', id: 'behind-1', behind: true, audio: 'GkXf', mime: 'audio/webm', opens: false, shows: true }])
  assert.equal(r.tell({ type: 'heard', id: 'behind-1', text: 'Quelle heure est-il à Tokyo ?' }), true)
  assert.deepEqual([r.state.said, r.state.text], ['Quelle heure est-il à Tokyo ?', L('behindSearch')])
  r.tell({ type: 'done', id: 'behind-1', text: 'Il est 21 h 04.' })
  assert.deepEqual([r.state.phase, r.state.said, r.state.text], ['shown', 'Quelle heure est-il à Tokyo ?', 'Il est 21 h 04.'])
  r.pass(600000)
  assert.equal(r.shown, true, 'it stays until it is closed')
  assert.equal(r.tell({ type: 'done', id: 'typed-1', text: 'x' }), false, 'the conversation has its own')
})

test('a key held down repeats: one press', () => {
  const r = rig()
  r.press()
  for (let i = 0; i < 100; i++) { r.pass(40); r.behind.press() }
  assert.equal(r.state.phase, 'listening')
  r.press()
  assert.equal(r.state.phase, 'thinking')
})

test('a minute is the most it listens', () => {
  const r = rig()
  r.press()
  r.pass(59000)
  assert.equal(r.state.phase, 'listening')
  r.pass(1000)
  assert.deepEqual([r.state.phase, r.mic.at(-1)], ['thinking', true])
  r.behind.onAudio('behind-1', 'GkXf')
  r.pass(1500)
  r.behind.press()
  assert.deepEqual([r.state.phase, r.sent.length], ['thinking', 1], 'that press was to end it: what they said is not lost')
  r.press()
  assert.equal(r.state.phase, 'listening', 'the next one is a new request')
})

test('nothing said, or nothing understood', () => {
  const r = rig()
  r.press(); r.press()
  r.behind.onAudio('behind-1', '')
  assert.deepEqual([r.state.text, r.sent.length], [L('behindNothing'), 0])
  r.tell({ type: 'heard', id: r.speak(), text: '' })
  assert.deepEqual([r.state.phase, r.state.text], ['shown', L('behindNothing')])
  r.press()
  r.pass(10000)
  assert.equal(r.state.phase, 'listening', 'they ask again')
  r.press()
  r.behind.onAudio('behind-3', '')
  r.pass(4000)
  assert.equal(r.shown, true)
  r.pass(1000)
  assert.equal(r.shown, false, 'it goes by itself: there is nothing to read')
  assert.equal(r.sent.filter(m => m.type === 'cancel').length, 0, 'the brain had stopped there')
})

test('their words take long to come (a first time downloads what writes them down): it says so', () => {
  const r = rig()
  const id = r.speak()
  r.pass(7000)
  assert.equal(r.state.text, L('behindSearch'))
  r.pass(1000)
  assert.deepEqual([r.state.phase, r.state.text], ['thinking', L('behindSlow')])
  r.tell({ type: 'heard', id, text: 'Quelle heure est-il ?' })
  r.pass(60000)
  assert.equal(r.state.text, L('behindSearch'), 'it is the answer that takes long now')
})

test('it needs the screen: a yes does it in front, on the window they spoke of', () => {
  const r = rig()
  const window = { app: 'Writer', title: 'Lettre' }
  r.ask('Mets le titre en gras', { text: '', needs: 'screen', window })
  assert.deepEqual([r.state.phase, r.state.text, r.state.yes, r.state.no], ['asking', L('behindFront'), L('yes'), L('no')])
  r.behind.yes()
  assert.equal(r.front.length, 0, 'a click that soon was meant for what was there before')
  r.pass(500)
  r.behind.yes()
  r.behind.yes()
  assert.deepEqual([r.front, r.shown], [[['Mets le titre en gras', window, undefined]], false])
})

test('a yes takes along the question their words were for', () => {
  const r = rig()
  const window = { app: 'Photos', title: 'plage.jpg' }
  r.ask('Ouvre cette photo dans un logiciel de dessin', { text: 'Lequel ?', choices: [{ title: 'Paint' }, { title: 'Krita' }] })
  r.ask('Le deuxième', { text: '', needs: 'screen', window })
  r.pass(500)
  r.behind.yes()
  r.ask('Mets le titre en gras', { text: '', needs: 'screen', window })
  r.pass(500)
  r.behind.yes()
  assert.deepEqual(r.front, [
    ['Le deuxième', window, { said: 'Ouvre cette photo dans un logiciel de dessin', asked: 'Lequel ?\n1. Paint\n2. Krita', personal: false }],
    ['Mets le titre en gras', window, undefined]])
})

test('only something to open, done by the brain: no question, it says so and goes', () => {
  const r = rig()
  r.ask('Ouvre Notes', { text: '', quiet: true })
  assert.deepEqual([r.state.phase, r.state.said, r.state.text], ['shown', 'Ouvre Notes', L('done')])
  r.pass(4900)
  assert.equal(r.shown, true, 'the time to read it')
  r.pass(200)
  assert.deepEqual([r.shown, r.front.length, r.sent.length], [false, 0, 1])
  r.ask('Ouvre Coffre-fort', { text: 'Coffre-fort est protégé.' })
  r.pass(600000)
  assert.equal(r.shown, true, 'a refusal stays to be read')
})

test('something to open waits until their hands rest; if they do not, or too late, it is the question', () => {
  const r = rig()
  const asked = () => { const id = r.speak(); r.tell({ type: 'heard', id, text: 'Ouvre Notes' }); r.tell({ type: 'open', id }); return id }
  const told = () => r.sent.filter(m => m.type === 'results')
  let id = asked()
  assert.deepEqual(told(), [{ type: 'results', id, opened: true }], 'at once when nothing is touched')
  r.tell({ type: 'done', id, text: '', quiet: true })
  r.idle = 0
  id = asked()
  r.pass(3000)
  assert.deepEqual([told().length, r.state.phase], [1, 'thinking'], 'they type: a key would go to what opens')
  r.idle = 1
  r.pass(300)
  assert.deepEqual(told().at(-1), { type: 'results', id, opened: true })
  r.tell({ type: 'done', id, text: '', quiet: true })
  r.idle = 0
  id = asked()
  r.pass(6000)
  assert.deepEqual([told().length, told().at(-1)], [3, { type: 'results', id, opened: false }], 'they go on typing')
  r.tell({ type: 'done', id, text: '' })
  r.idle = 9
  id = r.speak()
  r.pass(31000)
  r.tell({ type: 'open', id })
  assert.deepEqual(told().at(-1), { type: 'results', id, opened: false }, 'half a minute after their words (the brain was starting, or slow to hear), they are at something else')
  r.tell({ type: 'done', id, text: '' })
  r.idle = 0
  asked()
  r.behind.close()
  r.idle = 9
  r.pass(1000)
  assert.deepEqual([told().length, r.sent.at(-1).type], [4, 'cancel'], 'closed: nothing opens')
})

test('locked since: nothing opens behind the lock', () => {
  const r = rig()
  const id = r.speak()
  r.locked = true
  r.tell({ type: 'open', id })
  r.pass(1000)
  assert.deepEqual([r.shown, r.sent.map(m => m.type)], [false, ['task', 'cancel']])
})

test('something to show: the boxes alone, the brain is told nothing, and they go when it says so', () => {
  const r = rig()
  const id = r.show()
  assert.deepEqual([r.boxes, r.shown, r.state.phase, r.sent.length], [[PLACES, 2496], false, 'drawn', 1], 'the bubble is not in the way')
  r.pass(14000)
  assert.ok(r.boxes)
  r.tell({ type: 'done', id, text: '', quiet: true })
  assert.deepEqual([r.boxes, r.shown, r.state.phase, r.sent.length], [null, false, 'idle', 1], 'not a word, and nothing to cancel')
})

test('a press or a close takes the boxes away, and the brain stops looking', () => {
  const r = rig()
  let id = r.show()
  r.press()
  assert.deepEqual([r.boxes, r.shown, r.state.phase, r.sent.at(-1)], [null, true, 'listening', { type: 'cancel', id }])
  id = r.show()
  r.behind.close()
  assert.deepEqual([r.boxes, r.shown, r.state.phase, r.sent.at(-1)], [null, false, 'idle', { type: 'cancel', id }])
  r.tell({ type: 'show', id, places: PLACES, reach: 2496 })
  assert.deepEqual([r.boxes, r.state.phase], [null, 'idle'], 'closed since')
})

test('locked before the boxes, or while they are there: nothing stays on the screen', () => {
  const r = rig()
  let id = r.speak()
  r.locked = true
  r.tell({ type: 'show', id, places: PLACES, reach: 2496 })
  assert.deepEqual([r.boxes, r.shown, r.sent.at(-1)], [null, false, { type: 'cancel', id }])
  r.locked = false
  id = r.show()
  r.pass(3000)
  assert.ok(r.boxes)
  r.locked = true
  r.pass(1000)
  assert.deepEqual([r.boxes, r.state.phase, r.sent.at(-1)], [null, 'idle', { type: 'cancel', id }])
})

test('words or an error after the boxes, or no brain any more: they go, and the bubble is back to say it', () => {
  const r = rig()
  const says = () => [r.boxes, r.shown, r.state.phase, r.state.text]
  r.tell({ type: 'done', id: r.show(), text: 'Je ne vois pas ça dans cette fenêtre.' })
  assert.deepEqual(says(), [null, true, 'shown', 'Je ne vois pas ça dans cette fenêtre.'])
  r.tell({ type: 'error', id: r.show(), error: 'pas de réseau.' })
  assert.deepEqual(says(), [null, true, 'shown', L('failed', 'pas de réseau')])
  r.show()
  r.behind.onBrainExit('code 1')
  assert.deepEqual(says(), [null, true, 'shown', 'code 1'])
  assert.equal(r.sent.filter(m => m.type === 'cancel').length, 0)
})

test('nothing of it is on a screen: it says so, and the brain stops looking', () => {
  const r = rig()
  r.onScreen = false
  const id = r.show()
  assert.deepEqual([r.boxes, r.shown, r.state.phase, r.state.text, r.sent.at(-1)], [null, true, 'shown', L('behindNowhere'), { type: 'cancel', id }])
})

test('places that come long after the words are not drawn: they are at something else', () => {
  const r = rig()
  const id = r.speak()
  r.pass(31000)
  r.tell({ type: 'show', id, places: PLACES, reach: 2496 })
  assert.deepEqual([r.boxes, r.shown, r.state.phase, r.state.text, r.sent.at(-1)], [null, true, 'shown', L('behindScreen'), { type: 'cancel', id }])
})

test('nobody knows which window they spoke of: no question, a yes could do nothing', () => {
  const r = rig()
  r.ask('Ouvre Notes', { text: '', needs: 'screen' })
  assert.deepEqual([r.state.phase, r.state.text], ['shown', L('behindScreen')])
  const id = r.speak()
  r.tell({ type: 'ready', model: 'm' })   // the brain was still starting: the window is the one of now, not of then
  r.tell({ type: 'done', id, text: '', needs: 'screen', window: { app: 'Slack', title: '#equipe' } })
  assert.deepEqual([r.state.phase, r.state.text], ['shown', L('behindScreen')])
  r.pass(1000)
  r.behind.yes()
  assert.deepEqual(r.front, [])
  r.ask('Ouvre Notes', { text: '', needs: 'screen', window: { app: 'Slack', title: '#equipe' } })
  assert.equal(r.state.phase, 'asking', 'the next one is as usual')
})

test('no app has that name: the one that sounds like it is asked for by its name, and a yes opens it', () => {
  const r = rig()
  const window = { app: 'Writer', title: 'Lettre' }, near = { text: '', needs: 'app', app: 'Hermes', window }
  r.ask('Tu peux ouvrir Metz ?', near)
  assert.deepEqual([r.state.phase, r.state.text], ['asking', L('behindApp', 'Hermes')])
  assert.ok(r.state.text.includes('Hermes'))
  r.pass(40000)
  r.behind.yes()
  const { id } = r.sent.at(-1)
  assert.deepEqual(r.sent.at(-1), { type: 'task', id: 'behind-2', behind: true, text: 'Tu peux ouvrir Metz ?', opens: false, app: 'Hermes' })
  r.tell({ type: 'open', id })
  assert.deepEqual([r.sent.at(-1), r.front, r.shown], [{ type: 'results', id, opened: true }, [], true], 'they have just said yes: it is not late')
  r.tell({ type: 'done', id, text: '', quiet: true })
  assert.equal(r.state.text, L('done'))
  r.ask('Tu peux ouvrir Metz ?', near)
  r.behind.no()
  assert.deepEqual([r.state.phase, r.state.text], ['asking', L('behindFront')], 'not that app: it may be done in front')
  r.behind.no()
  assert.deepEqual([r.state.phase, r.shown, r.front], ['idle', false, []])
  r.ask('Tu peux ouvrir Metz ?', near)
  r.ask('Ouvre Notes', { text: '', quiet: true })
  r.pass(600000)
  assert.deepEqual([r.state.phase, r.sent.filter(m => m.app).length], ['idle', 1], 'what they ask next takes its place, and it does not come back')
})

test('that question goes after a minute, or with a no, and does nothing then', () => {
  const r = rig()
  const screen = { text: '', needs: 'screen', window: { app: 'Writer', title: 'Lettre' } }
  r.ask('Ouvre Notes', screen)
  r.pass(60000)
  assert.equal(r.shown, false)
  r.behind.yes()
  r.ask('Ouvre Notes', screen)
  r.pass(1000)
  r.behind.close()
  r.behind.yes()
  assert.deepEqual([r.shown, r.front, r.sent.filter(m => m.type !== 'task')], [false, [], []])
})

test('for their agent: it says where to ask, and nothing leaves', () => {
  const r = rig()
  r.ask('Écris à Paul', { text: '', needs: 'agent', order: 'Écris à Paul' })
  assert.deepEqual([r.state.phase, r.state.text, r.sent.length], ['shown', L('behindAgent'), 1])
})

test('a personal answer waits for a click', () => {
  const r = rig()
  r.ask('C’est quoi mon adresse ?', { text: '12 rue des Lilas', personal: true })
  assert.equal(r.state.text, L('behindRead'))
  assert.doesNotMatch(JSON.stringify(r.state), /Lilas/)
  r.behind.read()
  assert.equal(r.state.text, '12 rue des Lilas')
  r.tell({ type: 'error', id: r.speak(), error: 'trop long', personal: true })
  assert.equal(r.state.text, L('behindRead'), 'a failure on the way to one too')
  r.behind.read()
  assert.equal(r.state.text, L('failed', 'trop long'))
})

test('this computer has lost its network: it says so, as long as it lasts', () => {
  const r = rig()
  const id = r.speak()
  r.tell({ type: 'heard', id, text: 'Quelle heure est-il ?' })
  r.tell({ type: 'wait', id, text: 'Plus de réseau.' })
  assert.deepEqual([r.state.phase, r.state.said, r.state.text], ['thinking', 'Quelle heure est-il ?', 'Plus de réseau.'])
  r.tell({ type: 'wait', id, text: '' })
  assert.equal(r.state.text, L('behindSearch'))
})

test('several to choose from: they are written under the question', () => {
  const r = rig()
  r.ask('La météo à Paris', { text: 'Lequel ?', choices: [{ title: 'Paris', detail: 'France' }, { title: 'Paris, Texas' }] })
  assert.equal(r.state.text, 'Lequel ?\n1. Paris — France\n2. Paris, Texas')
})

test('what they say to a question of its own goes with that question, for two minutes', () => {
  const r = rig()
  const before = () => { r.speak(); return r.sent.at(-1).before }
  const choices = [{ title: 'Paris', detail: 'France' }, { title: 'Paris, Texas' }]
  r.ask('La météo à Paris', { text: 'Voilà.', choices })
  const asked = { said: 'La météo à Paris', asked: 'Voilà.\n1. Paris — France\n2. Paris, Texas', personal: false }
  assert.deepEqual(before(), asked)
  r.tell({ type: 'heard', id: r.sent.at(-1).id, text: '' })
  assert.deepEqual(before(), asked, 'nothing was heard: it still waits for them')
  r.tell({ type: 'heard', id: r.sent.at(-1).id, text: 'La deuxième' })
  r.tell({ type: 'done', id: r.sent.at(-1).id, text: 'Il fait 30 degrés.' })
  assert.equal(before(), undefined, 'answered')
  r.ask('Écris à Paul', { text: 'Quel Paul ?', personal: true })
  assert.deepEqual(before(), { said: 'Écris à Paul', asked: 'Quel Paul ?', personal: true })
  r.ask('Écris à Paul', { text: 'Quel Paul ?' })
  r.pass(120000)
  assert.equal(before(), undefined, 'too long ago')
  r.ask('Écris à Paul', { text: 'Quel Paul ?' })
  r.behind.close()
  assert.equal(before(), undefined, 'closed: they let it go')
})

test('closed on the way: the microphone, the request, and what still comes of it', () => {
  const r = rig()
  r.press()
  r.behind.close()
  assert.deepEqual([r.shown, r.mic.at(-1)], [false, false])
  r.behind.onAudio('behind-1', 'GkXf')
  assert.equal(r.sent.length, 0)
  r.press(); r.press()
  r.behind.close()   // its sound is still being written
  r.behind.onAudio('behind-2', 'GkXf')
  assert.equal(r.sent.length, 0)
  const id = r.speak()
  r.behind.close()
  assert.deepEqual(r.sent.at(-1), { type: 'cancel', id })
  assert.equal(r.tell({ type: 'done', id, text: 'x' }), true)
  assert.deepEqual([r.shown, r.state.phase], [false, 'idle'])
})

test('a press on an answer, or before it, is a new request', () => {
  const r = rig()
  r.ask('Quelle heure est-il ?', { text: 'Midi.' })
  r.press()
  assert.deepEqual([r.state.phase, r.state.said, r.mic.at(-1)], ['listening', '', 'behind-2'])
  assert.equal(r.sent.filter(m => m.type === 'cancel').length, 0)
  r.press()
  r.behind.onAudio('behind-2', 'GkXf')
  r.press()
  assert.deepEqual([r.sent.at(-1), r.state.phase, r.shown], [{ type: 'cancel', id: 'behind-2' }, 'listening', true])
})

test('a conversation is open: the press does nothing', () => {
  const r = rig()
  r.busy = true
  r.press()
  assert.deepEqual([r.shown, r.mic, r.starts], [false, [], 0])
})

test('locked while it listens (Linux says nothing): the microphone closes', () => {
  const r = rig()
  r.press()
  r.locked = true
  r.pass(1000)
  assert.deepEqual([r.shown, r.mic.at(-1)], [false, false])
})

test('no microphone, no brain, an error: it says so', () => {
  const r = rig()
  r.running = false
  r.press()
  assert.equal(r.starts, 1)
  r.behind.onMicError('behind-1')
  assert.deepEqual([r.state.phase, r.state.text], ['shown', L('noMic')])
  r.press()
  r.behind.onBrainExit('Hermes est introuvable.')
  assert.deepEqual([r.state.phase, r.state.text, r.mic.at(-1)], ['shown', 'Hermes est introuvable.', false])
  r.speak()
  r.tell({ type: 'fatal', error: 'pas de modèle' })
  assert.equal(r.state.text, L('brainError', 'pas de modèle'))
  r.behind.onBrainExit('code 1')
  assert.equal(r.state.text, L('brainError', 'pas de modèle'), 'the reason stays')
  r.tell({ type: 'error', id: r.speak(), error: 'pas de réseau.' })
  assert.equal(r.state.text, L('failed', 'pas de réseau'))
})

test('its sentences exist in the four languages', () => {
  const mine = Object.keys(WORDS.fr).filter(key => key.startsWith('behind'))
  assert.ok(mine.length > 5)
  for (const code of ['en', 'es', 'de']) {
    useLanguage(code)
    for (const key of [...mine, 'close']) assert.ok(WORDS[code][key] && WORDS[code][key] !== WORDS.fr[key], `${code} ${key}`)
  }
  useLanguage('fr')
})

// ── Its page, with a false microphone ───────────────────────────────────────

const settled = () => new Promise(resolve => setImmediate(resolve))

function page () {
  const p = { sent: [], tracks: 0, open: null, refuse: null }
  const on = {}
  const element = () => ({ dataset: {}, listeners: {}, offsetHeight: 64, toggleAttribute () {}, setAttribute () {}, addEventListener (name, fn) { this.listeners[name] = fn } })
  p.parts = Object.fromEntries(['bubble', 'said', 'text', 'yes', 'no', 'close'].map(id => [id, element()]))
  class MediaRecorder {
    constructor (stream) { this.state = 'inactive'; p.recorder = this }
    start () { this.state = 'recording' }
    stop () { this.state = 'inactive'; this.ondataavailable({ data: 'sound' }); this.onstop() }
  }
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '..', 'top.js'), 'utf8'), {
    window: { talaria: { on: (channel, fn) => { on[channel] = fn }, send: (...message) => p.sent.push(message) } },
    document: { getElementById: id => p.parts[id] }, MediaRecorder,
    Blob: class { constructor (parts) { this.parts = parts } },
    FileReader: class { readAsDataURL (blob) { this.result = 'data:x;base64,' + blob.parts.join(''); setImmediate(() => this.onload()) } },
    navigator: { mediaDevices: { getUserMedia: () => new Promise((resolve, reject) => {
      p.open = () => { p.tracks++; resolve({ getTracks: () => [{ stop: () => { p.tracks-- } }] }) }
      p.refuse = () => reject(new Error('NotAllowedError'))
    }) } }
  })
  p.told = (channel, payload) => on[channel](payload)
  p.said = channel => p.sent.filter(([name]) => name === channel).map(([, payload]) => ({ ...payload }))
  return p
}

test('the page records between the two presses, gives the sound once, and lets the microphone go', async () => {
  const p = page()
  p.told('top:listen', 'behind-1')
  p.open()
  await settled()
  assert.deepEqual([p.recorder.state, p.tracks], ['recording', 1])
  p.told('top:shut', true)
  assert.equal(p.tracks, 0)
  await settled(); await settled()
  assert.deepEqual(p.said('top:audio'), [{ id: 'behind-1', audio: 'sound' }])
})

test('the page: closed, nothing of it leaves, even a microphone that opens late', async () => {
  const p = page()
  p.told('top:listen', 'behind-1')
  p.open()
  await settled()
  p.told('top:shut', false)
  await settled(); await settled()
  p.told('top:listen', 'behind-2')
  p.told('top:shut', false)
  p.open()
  await settled()
  assert.deepEqual([p.tracks, p.said('top:audio')], [0, []])
  p.told('top:listen', 'behind-3')
  p.told('top:shut', true)   // the second press came before the microphone
  p.open()
  await settled()
  assert.deepEqual([p.tracks, p.said('top:audio')], [0, [{ id: 'behind-3', audio: '' }]])
})

test('the page: no microphone', async () => {
  const p = page()
  p.told('top:listen', 'behind-1')
  p.refuse()
  await settled()
  assert.deepEqual(p.sent, [['top:error', 'behind-1']])
})

test('the page: yes takes a real click', () => {
  const p = page()
  p.parts.yes.listeners.click({ detail: 0 })
  assert.deepEqual(p.sent, [])
  p.parts.yes.listeners.click({ detail: 1 })
  assert.deepEqual(p.sent[0][0], 'top:yes')
  p.parts.no.listeners.click({ detail: 1 })
  assert.deepEqual(p.sent[1][0], 'top:no')
})
