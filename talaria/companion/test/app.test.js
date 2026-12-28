'use strict'
// The app left on all day (main.js, orb.js), with stand-ins for Electron, the brain and the control link: a second
// copy, a locked computer, a capsule lost, a screen unplugged, a sphere nobody sees.
const test = require('node:test')
const assert = require('node:assert')
const { EventEmitter } = require('events')
const fs = require('fs')
const Module = require('module')
const os = require('os')
const path = require('path')
const vm = require('vm')
const { History } = require('../lib/hermes')

const MAIN = path.join(__dirname, '..', 'main.js')
const settled = () => new Promise(resolve => setImmediate(resolve))
const BEHIND = 'Control+Shift+Space'

/** main.js started on a false desktop; `platform` as if on that system. The clock is the test's own. */
async function launch (t, { alone = true, platform = process.platform, config = null, taken = () => false } = {}) {
  t.mock.timers.enable({ apis: ['setTimeout', 'Date'] })
  const here = Object.getOwnPropertyDescriptor(process, 'platform')
  const folder = fs.mkdtempSync(path.join(os.tmpdir(), 'talaria-'))
  t.after(() => { Object.defineProperty(process, 'platform', here); fs.rmSync(folder, { recursive: true }) })
  Object.defineProperty(process, 'platform', { ...here, value: platform })
  const file = path.join(folder, 'companion', 'companion.json')
  fs.mkdirSync(path.dirname(file))
  if (config) fs.writeFileSync(file, JSON.stringify(config))

  const windows = []
  class BrowserWindow extends EventEmitter {
    constructor ({ x, y, width, height, focusable }) {
      super()
      Object.assign(this, { focusable, bounds: { x, y, width, height }, destroyed: false, visible: false, reloads: 0, sent: [] })
      this.webContents = Object.assign(new EventEmitter(), { send: (...message) => this.sent.push(message), reload: () => { this.reloads++ } })
      windows.push(this)
    }

    alive () { if (this.destroyed) throw new TypeError('Object has been destroyed') }
    isDestroyed () { return this.destroyed }
    getBounds () { this.alive(); return { ...this.bounds } }
    setBounds (bounds) { this.alive(); this.bounds = { ...bounds } }
    showInactive () { this.alive(); this.visible = true }
    hide () { this.alive(); this.visible = false }
    reload () { this.webContents.reload() }
    close () {
      let kept = false
      this.emit('close', { preventDefault: () => { kept = true } })
      this.destroyed = !kept
    }
  }
  for (const name of ['setAlwaysOnTop', 'loadFile', 'setFocusable', 'focus']) BrowserWindow.prototype[name] = () => {}
  BrowserWindow.prototype.setIgnoreMouseEvents = function (ignored) { this.ignored = ignored }
  BrowserWindow.prototype.setContentProtection = function (on) { this.secret = on }

  const app = Object.assign(new EventEmitter(), {
    commandLine: { appendSwitch () {} }, getLocale: () => 'fr', whenReady: () => Promise.resolve(),
    requestSingleInstanceLock: () => alone,
    quit () { let kept = false; app.emit('before-quit', { preventDefault: () => { kept = true } }); if (kept) return; windows.forEach(w => w.close()); if (windows.every(w => w.destroyed)) app.emit('will-quit') }
  })
  const desk = { width: 1600, height: 900 }
  const mouse = { x: 0, y: 0 }
  const beside = { x: 5000, y: 100, width: 1000, height: 800 }   // another screen
  const whole = ({ x, y, width, height }) => { if (![x, y, width, height].every(Number.isInteger)) throw new TypeError('Error processing argument'); return { x, y, width, height } }   // as Electron does
  const screen = Object.assign(new EventEmitter(), {
    getPrimaryDisplay: () => ({ id: 1, scaleFactor: 1, size: { ...desk }, bounds: { x: 0, y: 0, ...desk }, workArea: { x: 0, y: 0, ...desk } }),
    getAllDisplays: () => [screen.getPrimaryDisplay(), screen.getDisplayNearestPoint(beside)],
    getCursorScreenPoint: () => ({ ...mouse }), getDisplayNearestPoint: ({ x }) => x < beside.x ? screen.getPrimaryDisplay() : { id: 2, bounds: { ...beside }, workArea: { ...beside } },
    getDisplayMatching: rect => screen.getDisplayNearestPoint(whole(rect)),
    screenToDipRect: (window, rect) => Object.fromEntries(Object.entries(whole(rect)).map(([side, v]) => [side, v / 2])) })   // Windows at 200 %
  const idle = { state: 'active', seconds: 0 }
  const held = {}   // the keys this program has
  const electron = { app, BrowserWindow, screen, ipcMain: new EventEmitter(),
    // Electron refuses keys this program already has.
    globalShortcut: { register: (keys, press) => !taken(keys) && !held[keys] && Boolean(held[keys] = press), unregister: keys => { delete held[keys] }, unregisterAll () {} },
    desktopCapturer: { getSources: async () => [] },
    powerMonitor: Object.assign(new EventEmitter(), { getSystemIdleState: () => idle.state, getSystemIdleTime: () => idle.seconds }),
    session: { defaultSession: { setPermissionRequestHandler () {}, setPermissionCheckHandler () {} } } }
  const link = { started: 0, stopped: 0 }
  const brain = { sent: [], gone: null }   // gone: said when the brain has ended
  const parts = {
    electron,
    './lib/hermes': {
      Brain: class { constructor (command, told) { brain.tell = told.onMessage } start () {} stop () { return new Promise(resolve => { brain.gone = resolve }) } running () { return true } send (m) { brain.sent.push(m) } },
      History: class extends History { constructor () { super(path.join(folder, 'history')) } }, run: async () => null },
    './lib/link': { supportDir: () => folder, readOrigin: () => ({}),
      Link: class { constructor (handle) { link.ask = handle } start () { link.started++ } stop () { link.stopped++ } publish () {} } }
  }
  const load = Module._load
  Module._load = function (request, ...rest) { return parts[request] || load.call(this, request, ...rest) }
  process.argv.push('--background')
  try { delete require.cache[MAIN]; require(MAIN) } finally { Module._load = load; process.argv.pop() }
  await settled()
  const state = async () => (await link.ask('state', {})).state
  return { folder, held, kept: () => JSON.parse(fs.readFileSync(file, 'utf8')), file, windows, capsule: windows[0], overlay: windows[1], top: windows[2], electron, desk, mouse, idle, link, brain, state,
    pass: seconds => { for (; seconds > 0; seconds--) t.mock.timers.tick(1000) },
    errand: () => link.ask('errand', { text: 'Ouvre Notes' }),
    /** The bubble's keys, once and once more; its page then gives the sound. */
    speak () {
      this.pass(1); held[BEHIND](); this.pass(1); held[BEHIND]()
      const id = this.top.sent.findLast(([channel]) => channel === 'top:listen')[1]
      electron.ipcMain.emit('top:audio', {}, { id, audio: 'GkXf' })
      return id
    },
    bubble () { return this.top.sent.findLast(([channel]) => channel === 'top:state')?.[1] },
    async talk () {  // a session with its voice
      brain.tell({ type: 'ready', model: 'm', color: '', behind: true })
      await link.ask('start', {})
      electron.ipcMain.emit('voice:event', {}, { type: 'session.started' })
      assert.equal((await state()).phase, 'live')
    } }
}

test('a second copy never starts: the first one keeps its link', async t => {
  const second = await launch(t, { alone: false })
  assert.equal(second.link.started, 0, 'it would take the first one\'s link over')
  assert.equal(second.windows.length, 0)
  second.electron.app.emit('will-quit')
})

test('asleep or locked: the session ends, a request under way with it', async t => {
  const r = await launch(t, { platform: 'win32' })
  for (const event of ['suspend', 'lock-screen']) {
    await r.errand()
    assert.equal((await r.state()).busy, true)
    r.electron.powerMonitor.emit(event)
    assert.equal((await r.state()).phase, 'idle', event)
    assert.equal(r.brain.sent.at(-1).type, 'cancel')
  }
})

test('Linux says nothing when it locks: Talaria looks', async t => {
  const r = await launch(t, { platform: 'linux' })
  await r.errand()
  r.pass(10)
  assert.equal((await r.state()).phase, 'live')
  r.idle.state = 'locked'
  r.pass(5)
  assert.equal((await r.state()).phase, 'idle')
})

test('Linux locked while a send waits for its yes: it does not go', async t => {
  const r = await launch(t, { platform: 'linux' })
  await r.errand()
  r.pass(5)
  r.idle.state = 'locked'
  r.brain.tell({ type: 'countdown', id: 'hermes-1', text: 'J’envoie à Paul ?', kind: 'send', ask: 1, seconds: 60 })
  r.pass(1)
  assert.equal((await r.state()).phase, 'idle')
  assert.equal(r.brain.sent.at(-1).type, 'cancel')
})

test('the capsule closed (Alt+F4) ends the session, and opens again; quitting really quits', async t => {
  const r = await launch(t)
  await r.errand()
  r.capsule.close()
  assert.equal(r.capsule.destroyed, false)
  assert.equal((await r.state()).phase, 'idle')
  assert.equal((await r.errand()).ok, true)
  assert.equal(r.capsule.visible, true)
  r.electron.app.quit()  // with its session still live
  assert.equal((await r.state()).phase, 'idle')
  r.brain.gone()
  await settled()
  assert.ok(r.windows.every(w => w.destroyed))
  assert.equal(r.link.stopped, 1)
})

for (const [name, voice, seconds, ends] of [
  ['quitting waits for the brain to close the voice, billed until then', true, 20, r => r.brain.gone()],
  ['quitting does not wait for ever for a voice that will not close', true, 20, r => r.pass(5)],
  ['quitting with no voice open hardly waits', false, 1, r => r.pass(1)]
]) {
  test(name, async t => {
    const r = await launch(t)
    await r.talk()
    if (voice) r.electron.ipcMain.emit('voice:offer', {}, 'v=0')
    r.electron.app.quit()
    r.electron.app.quit()   // twice: still waiting
    r.pass(seconds)
    await settled()
    assert.ok(r.brain.gone && r.windows.every(w => !w.destroyed), 'Windows ends the brain with the app')
    assert.equal(r.link.stopped, 0)
    ends(r)
    await settled()
    assert.ok(r.windows.every(w => w.destroyed))
    assert.equal(r.link.stopped, 1)
  })
}

test('the capsule\'s page crashed: the session ends and the page is loaded again', async t => {
  const r = await launch(t)
  await r.talk()
  r.electron.ipcMain.emit('ui:keyboard', {}, true)
  r.capsule.webContents.emit('render-process-gone', {}, { reason: 'crashed' })
  assert.equal((await r.state()).phase, 'idle')
  r.pass(2)
  assert.equal(r.capsule.reloads, 1)
  await r.talk()
  r.pass(130)
  assert.equal((await r.state()).phase, 'idle', 'the field that was open went with the page')
})

test('called again before the crashed page is back: it gets the state and the voice once it is loaded', async t => {
  const r = await launch(t)
  await r.talk()
  r.capsule.webContents.emit('render-process-gone', {}, { reason: 'crashed' })
  await r.link.ask('start', {})
  r.pass(1)
  assert.equal(r.capsule.reloads, 1)
  r.capsule.sent.length = 0  // what went to the page that was gone is lost
  r.capsule.webContents.emit('did-finish-load')
  assert.equal(r.capsule.sent.findLast(([channel]) => channel === 'state')?.[1].phase, 'connecting')
  assert.equal(r.capsule.sent.filter(([channel]) => channel === 'voice:start').length, 1)
  r.electron.ipcMain.emit('voice:event', {}, { type: 'session.started' })
  r.capsule.sent.length = 0
  r.capsule.webContents.emit('did-finish-load')
  assert.equal(r.capsule.sent.filter(([channel]) => channel === 'voice:start').length, 0, 'the voice is there already')
})

test('another screen: the overlay and the capsule follow it, at once and at the next session', async t => {
  const r = await launch(t)
  const fits = () => {
    assert.deepEqual(r.overlay.bounds, { x: 0, y: 0, ...r.desk })
    assert.equal(r.capsule.bounds.x + r.capsule.bounds.width / 2, r.desk.width / 2)
  }
  Object.assign(r.desk, { width: 900, height: 600 })
  await r.errand()
  fits()
  Object.assign(r.desk, { width: 3440, height: 1440 })
  r.electron.screen.emit('display-metrics-changed')
  fits()
  Object.assign(r.desk, { width: 1200, height: 800 })
  r.electron.screen.emit('display-removed')
  fits()
})

test('you are writing in the capsule: the session waits for you', async t => {
  const r = await launch(t)
  await r.talk()
  r.electron.ipcMain.emit('ui:keyboard', {}, true)
  r.pass(600)
  assert.equal((await r.state()).phase, 'live')
  r.electron.ipcMain.emit('ui:keyboard', {}, false)
  r.pass(130)
  assert.equal((await r.state()).phase, 'idle')
})

/** orb.js with a false graphics card: `frames` are the pictures it asks for, `drawn` how many it made. */
function sphere () {
  const frames = []
  const on = {}
  const count = { drawn: 0, setUps: 0 }
  const card = new Proxy({}, { get: (_, name) => name === 'drawArrays' ? () => { count.drawn++ } : name === 'createProgram' ? () => { count.setUps++; return {} }
    : /^[A-Z_0-9]+$/.test(String(name)) ? 1 : () => 1 })
  const canvas = { width: 160, height: 160, getContext: () => card, addEventListener: (name, fn) => { on[name] = fn } }
  let shown = false
  const window = {}
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '..', 'orb.js'), 'utf8'), {
    window, matchMedia: () => ({ matches: false }), requestAnimationFrame: fn => frames.push(fn), Path2D: class {}, Float32Array,
    document: { body: { hasAttribute: () => shown }, createElement: () => ({ getContext: () => new Proxy({}, { get: () => () => {}, set: () => true }) }) } })
  let time = 0
  return { canvas, on, count, frames, show: yes => { shown = yes }, wake: window.TalariaOrb.animate(canvas, () => ({ mode: 'listening', tone: '' })),
    next: () => frames.splice(0).forEach(fn => fn(time += 16)) }
}

test('the sphere draws nothing while the capsule is hidden, and moves again once it is shown', () => {
  const orb = sphere()
  orb.next()
  orb.next()
  assert.equal(orb.frames.length, 0, 'hidden: no more pictures')
  orb.show(true)
  orb.wake()
  orb.wake()
  assert.equal(orb.frames.length, 1, 'one loop, not two')
  const before = orb.count.drawn
  for (let i = 0; i < 5; i++) orb.next()
  assert.equal(orb.count.drawn, before + 5)
  orb.show(false)
  orb.next()
  assert.equal(orb.frames.length, 0)
})

test('the graphics card lost, then back: the sphere is set up again', () => {
  const orb = sphere()
  let kept = false
  assert.ok(orb.on.webglcontextlost, 'nobody listens: the sphere never comes back')
  orb.on.webglcontextlost({ preventDefault: () => { kept = true } })
  assert.ok(kept, 'else the card never gives the canvas back')
  orb.on.webglcontextrestored()
  assert.equal(orb.count.setUps, 2)
})

// ── What the page sets, kept by this app ────────────────────────────────────

test('another shortcut: the new one is taken before the old one goes, and it is still there after a restart', async t => {
  const app = await launch(t, { platform: 'win32', config: { hermes: 'C:\\hermes.exe' } })
  let state = await app.state()
  assert.deepEqual([state.keys, state.shortcuts], ['ctrl+space', ['ctrl+space', 'ctrl+alt+space', 'ctrl+shift+space']])
  const done = await app.link.ask('shortcut', { which: 'ctrl+alt+space' })
  assert.deepEqual([done.ok, done.state.keys, done.state.shortcut], [true, 'ctrl+alt+space', 'Control+Alt+Space'])
  assert.deepEqual(Object.keys(app.held), [BEHIND, 'Control+Alt+Space'])
  assert.deepEqual(app.kept(), { hermes: 'C:\\hermes.exe', hotkey: 'Control+Alt+Space' })
  for (const which of ['', 'a', 'Control+Space', 'option+space']) assert.equal((await app.link.ask('shortcut', { which })).ok, false)
  state = await app.state()
  assert.equal(state.keys, 'ctrl+alt+space')
})

test('keys written by hand in the file still call it, and are none of those the page offers', async t => {
  const app = await launch(t, { platform: 'win32', config: { hermes: 'h', hotkey: 'Super+T' } })
  const state = await app.state()
  assert.deepEqual([state.keys, state.shortcut, Object.keys(app.held)], ['', 'Super+T', ['Super+T', BEHIND]])
})

test('keys that another app has are refused, and the old ones stay', async t => {
  const app = await launch(t, { platform: 'win32', config: { hermes: 'h' }, taken: keys => keys === 'Control+Shift+Space' })
  const done = await app.link.ask('shortcut', { which: 'ctrl+shift+space' })
  assert.deepEqual([done.ok, done.error, done.state.keys, done.state.shortcut], [false, 'taken', 'ctrl+space', 'Control+Space'])
  assert.deepEqual([Object.keys(app.held), app.kept()], [['Control+Space'], { hermes: 'h' }])
})

test('when the first ones are taken, the page knows which they are and another choice works', async t => {
  const app = await launch(t, { platform: 'linux', config: { hermes: 'h' }, taken: keys => keys === 'Control+Space' })
  let state = await app.state()
  assert.deepEqual([state.keys, state.shortcut], ['ctrl+space', null])
  state = (await app.link.ask('shortcut', { which: 'ctrl+alt+space' })).state
  assert.deepEqual([state.keys, state.shortcut, Object.keys(app.held)], ['ctrl+alt+space', 'Control+Alt+Space', [BEHIND, 'Control+Alt+Space']])
})

test('a choice this computer cannot keep is not said to be kept', async t => {
  const app = await launch(t, { platform: 'win32' })
  fs.writeFileSync(app.file, '{"hermes": "h"')   // cut short: writing over it would lose where Hermes is
  const keys = await app.link.ask('shortcut', { which: 'ctrl+alt+space' })
  assert.deepEqual([keys.ok, keys.error, keys.state.keys, Object.keys(app.held)], [false, 'not_kept', 'ctrl+space', ['Control+Space', BEHIND]])
  const hello = await app.link.ask('hello', { which: 'off' })
  assert.deepEqual([hello.ok, hello.error, hello.state.hello], [false, 'not_kept', true])
})

test('a choice is answered at once, and the state says what became of it: Hermes may take longer than the page waits', async t => {
  const app = await launch(t, { platform: 'win32', config: { hermes: 'h' } })
  app.brain.tell({ type: 'ready', model: 'm', color: '', protected: [] })
  let done = null
  app.link.ask('choose', { which: 'protect', text: 'Notes' }).then(answer => { done = answer })
  await settled(); await settled()
  assert.ok(done && done.ok && done.state.choosing, 'not after the work')
  assert.equal((await app.link.ask('choose', { which: 'effort', text: 'low' })).error, 'busy')
  const { ref } = app.brain.sent.find(m => m.type === 'choose')
  app.brain.tell({ type: 'chosen', ref, ok: true, protected: [{ kind: 'app', name: 'Notes' }] })
  await settled()
  const { choosing, brain } = await app.state()
  assert.deepEqual([choosing, brain.protected.length], [false, 1])
  assert.equal((await app.link.ask('choose', { which: 'nothing', text: 'x' })).error, 'unknown_choice')
})

test('under Wayland no shortcut is offered: the desktop decides there', async t => {
  const before = process.env.XDG_SESSION_TYPE
  process.env.XDG_SESSION_TYPE = 'wayland'
  t.after(() => { if (before === undefined) delete process.env.XDG_SESSION_TYPE; else process.env.XDG_SESSION_TYPE = before })
  const app = await launch(t, { platform: 'linux', config: { hermes: 'h' } })
  assert.deepEqual((await app.state()).shortcuts, [])
  assert.equal((await app.link.ask('shortcut', { which: 'ctrl+alt+space' })).ok, false)
})

test('« Quand tu l’appelles » is kept, and counts at the next call', async t => {
  const app = await launch(t, { config: { hermes: 'h' } })
  const done = await app.link.ask('hello', { which: 'off' })
  assert.deepEqual([done.ok, done.state.hello, app.kept()], [true, false, { hermes: 'h', hello: false }])
  await app.link.ask('start', {})
  assert.equal(app.capsule.sent.some(([channel]) => channel === 'chime'), false)
  await app.link.ask('stop', {})
  assert.equal((await app.link.ask('hello', { which: 'perhaps' })).ok, false)
  assert.equal((await app.link.ask('hello', { which: 'on' })).state.hello, true)
})

test('kept silent, it opens silent', async t => {
  const app = await launch(t, { config: { hermes: 'h', hello: false, hotkey: 'Control+Shift+Space' } })
  const state = await app.state()
  assert.deepEqual([state.hello, state.keys, Object.keys(app.held)], [false, 'ctrl+shift+space', ['Control+Shift+Space']])
})

test('erasing takes the words everywhere on this computer, and not during a session', async t => {
  const app = await launch(t, { config: { hermes: 'h' } })
  const history = path.join(app.folder, 'history')
  const all = () => [...fs.readdirSync(history).sort(), ...fs.readdirSync(app.folder).filter(n => n.startsWith('trace')).sort()]
  const fill = () => {
    fs.mkdirSync(history, { recursive: true })
    for (const id of ['1001', '1002']) {
      fs.writeFileSync(path.join(history, id + '.json'), JSON.stringify({ id, at: 1, items: [{ kind: 'you', text: 'Ouvre Notes' }] }))
      fs.writeFileSync(path.join(history, id + '.journal'), '{}')
    }
    for (const name of ['trace.log', 'trace.log.1']) fs.writeFileSync(path.join(app.folder, name), 'DEMANDE écrite : « Ouvre Notes »')
  }
  fill()
  await app.errand()
  assert.equal((await app.link.ask('forget', { which: 'all' })).error, 'in_session')
  assert.equal(fs.existsSync(path.join(history, '1001.json')), true)
  await app.link.ask('stop', {})
  fill()
  let done = await app.link.ask('forget', { which: '1001' })
  assert.deepEqual(done.sessions.filter(s => ['1001', '1002'].includes(s.id)).map(s => s.id), ['1002'])
  assert.equal(all().some(name => name.startsWith('1001') || name.startsWith('trace')), false, all().join(' '))
  fill()
  done = await app.link.ask('forget', { which: 'all' })
  assert.deepEqual([done.ok, done.sessions, all(), (await app.state()).items], [true, [], [], []])
})

test('the trace says that something was asked, typed and answered, never in which words', async t => {
  const app = await launch(t, { config: { hermes: 'h' } })
  await app.talk()
  const { ipcMain } = app.electron
  ipcMain.emit('ui:ask', {}, { text: 'Écris à Léa : MIRABELLE' })
  ipcMain.emit('voice:event', {}, { type: 'gemini.call', id: 'g1', name: 'do', args: { request: 'Écris MIRABELLE' } })
  const id = app.brain.sent.findLast(m => m.type === 'task').id
  app.brain.tell({ type: 'action', id, call: { call_id: 'a', name: 'type_text', args: { text: 'MIRABELLE', about: 'MIRABELLE', to: 'MIRABELLE', label: 'Message' } } })
  app.brain.tell({ type: 'done', id, text: 'J’ai écrit « MIRABELLE ».' })
  app.brain.tell({ type: 'announce', task: 'Range MIRABELLE', text: 'x', failed: true, detail: 'MIRABELLE' })
  app.brain.tell({ type: 'error', id: 'other', error: 'x', detail: 'HTTP 400 at https://lea:pw@service.example/v1/MIRABELLE?key=MIRABELLE' })
  ipcMain.emit('voice:error', {}, 'refused: Bearer abc.MIRABELLE and sk-MIRABELLE-0000000000 and AIzaMIRABELLE0000000000')
  const trace = fs.readFileSync(path.join(app.folder, 'trace.log'), 'utf8')
  assert.doesNotMatch(trace, /MIRABELLE|lea:pw/)
  for (const line of [/DEMANDE écrite : <23 car\.>/, /GEMINI do g1 : request=<15 car\.>/, /type_text .*label=Message .*text=<9 car\.>/, /FIN \S+ : <25 car\.>/, /AGENT <15 car\.> → <9 car\.>/,
    /ERREUR error other : HTTP 400 at https:\/\/service\.example$/m, /VOIX erreur : refused/]) assert.match(trace, line)
})

test('in turns: their words go to the conversation, its sound to the capsule, and neither to the trace nor to the live voices', async t => {
  const r = await launch(t, { platform: 'win32' })
  const { ipcMain } = r.electron
  const to = channel => r.capsule.sent.filter(([name]) => name === channel).map(([, payload]) => payload)
  r.brain.tell({ type: 'ready', model: 'm', engine: 'turns', tickets: true, behind: true })
  await r.link.ask('start', {})
  r.brain.tell({ type: 'token', id: r.brain.sent.at(-1).id, ticket: { ok: true, engine: 'turns' } })
  await settled()
  r.pass(1)
  assert.deepEqual(to('turns:listen'), ['hear-1'])
  for (const level of [0.01, 0.01, ...Array(5).fill(0.2), ...Array(13).fill(0.01)]) { t.mock.timers.tick(100); ipcMain.emit('turns:level', {}, level) }
  assert.deepEqual(to('turns:shut'), [true])
  ipcMain.emit('turns:audio', {}, { id: 'hear-1', audio: 'GkXf' })
  assert.equal(r.brain.sent.at(-1).type, 'hear')
  r.brain.tell({ type: 'heard', id: 'hear-1', text: 'Cherche MIRABELLE' })
  r.pass(1)
  const task = r.brain.sent.findLast(m => m.type === 'task')
  assert.deepEqual([task.text, r.top.visible], ['Cherche MIRABELLE', false])
  r.brain.tell({ type: 'done', id: task.id, text: 'MIRABELLE est une prune.' })
  const { id } = r.brain.sent.findLast(m => m.type === 'say')
  r.brain.tell({ type: 'sound', id, rate: 24000, pcm: 'AAA=' })
  r.brain.tell({ type: 'said', id, ok: true })
  assert.deepEqual([to('turns:sound').length, to('turns:end')], [1, [id]])
  ipcMain.emit('turns:played', {}, { id, ok: true })
  r.pass(1)
  assert.deepEqual(to('turns:listen'), ['hear-1', 'hear-3'])
  ipcMain.emit('turns:error', {}, 'hear-3')
  assert.equal((await r.state()).writing, true)
  assert.ok(!r.capsule.sent.some(([channel]) => /^(voice|gemini):(start|speak|note|mute)$/.test(channel)))
  const trace = fs.readFileSync(path.join(r.folder, 'trace.log'), 'utf8')
  assert.doesNotMatch(trace, /MIRABELLE|GkXf|DERRIÈRE hear/)
  assert.match(trace, /ENTENDU hear-1 : <17 car\.>/)
})

test('in turns, on Linux: the capsule takes the clicks when its microphone rests or choices are there; Escape cuts its voice', async t => {
  const r = await launch(t, { platform: 'linux' })
  r.brain.tell({ type: 'ready', model: 'm', engine: 'turns', tickets: true })
  await r.link.ask('start', {})
  r.brain.tell({ type: 'token', id: r.brain.sent.at(-1).id, ticket: { ok: true, engine: 'turns' } })
  await settled()
  r.pass(5)
  assert.equal(r.capsule.ignored, true)
  r.pass(7)
  assert.deepEqual([(await r.state()).mic, r.capsule.ignored], [false, false])
  r.electron.ipcMain.emit('ui:mic')
  r.pass(1)
  assert.deepEqual([(await r.state()).mic, r.capsule.ignored], [true, true])
  await r.link.ask('say', { text: 'Ouvre le mont' })
  r.brain.tell({ type: 'done', id: 'typed-1', text: 'Lequel ?', choices: [{ title: 'Mont Blanc' }, { title: 'Brasparts' }] })
  assert.equal(r.capsule.ignored, false)
  r.held.Escape()
  assert.deepEqual([r.brain.sent.at(-1).type, (await r.state()).choices.length], ['hush', 2])
})

// ── The bubble at the top ───────────────────────────────────────────────────

test('the bubble: at the top, never with the keyboard, and as tall as what it says', async t => {
  const r = await launch(t, { platform: 'win32' })
  assert.equal(r.top.focusable, false)
  r.held[BEHIND]()
  assert.deepEqual([r.top.visible, r.capsule.visible, r.bubble().phase, r.top.sent.at(-1)], [true, false, 'listening', ['top:listen', 'behind-1']])
  r.electron.ipcMain.emit('top:size', {}, 120)
  const { x, y, width, height } = r.top.bounds
  assert.deepEqual([x + width / 2, y < 40, height], [r.desk.width / 2, true, 120])
  Object.assign(r.desk, { width: 900, height: 600 })
  r.electron.screen.emit('display-metrics-changed')
  assert.deepEqual([r.top.bounds.x + width / 2, r.top.bounds.height], [450, 120])
  r.electron.ipcMain.emit('top:close', {})
  assert.deepEqual([r.top.visible, r.top.sent.find(([channel]) => channel === 'top:shut')], [false, ['top:shut', false]])
})

test('the bubble: on the screen where the mouse is when it is called, until it closes', async t => {
  const r = await launch(t, { platform: 'win32' })
  const middle = () => r.top.bounds.x + r.top.bounds.width / 2
  r.mouse.x = 5500
  r.held[BEHIND]()
  assert.deepEqual([middle(), r.top.bounds.y], [5500, 112])
  r.mouse.x = 0
  r.electron.ipcMain.emit('top:size', {}, 120)
  assert.deepEqual([middle(), r.top.bounds.height], [5500, 120])
  r.electron.screen.emit('display-removed')
  assert.equal(middle(), r.desk.width / 2, 'that screen may be gone')
  r.electron.ipcMain.emit('top:close', {})
  r.pass(1)
  r.held[BEHIND]()
  assert.equal(middle(), r.desk.width / 2)
})

test('the bubble: its answers stay out of the conversation, and a yes opens the capsule without a voice', async t => {
  const r = await launch(t, { platform: 'linux' })
  const id = r.speak()
  assert.deepEqual(r.brain.sent.filter(m => m.type !== 'warm'), [{ type: 'task', id, behind: true, audio: 'GkXf', mime: 'audio/webm', opens: false, shows: true }])
  r.brain.tell({ type: 'heard', id, text: 'Ouvre la météo' })
  r.brain.tell({ type: 'done', id, text: '', needs: 'screen', window: { app: 'Writer', title: 'Lettre' } })
  assert.deepEqual([r.bubble().phase, (await r.state()).items], ['asking', []])
  r.pass(1)
  r.electron.ipcMain.emit('top:yes', {})
  const task = r.brain.sent.at(-1)
  assert.deepEqual([task.text, task.window, r.top.visible, r.capsule.visible, (await r.state()).phase], ['Ouvre la météo', { app: 'Writer', title: 'Lettre' }, false, true, 'live'])
  assert.equal(r.capsule.sent.some(([channel]) => channel === 'voice:start'), false)
  r.pass(2)
  r.brain.tell({ type: 'done', id: task.id, text: 'Laquelle ?', choices: [{ title: 'Paris' }, { title: 'Lyon' }] })
  assert.equal(r.capsule.ignored, false, 'Linux: the capsule takes the clicks, there is no voice to answer with')
  r.electron.ipcMain.emit('ui:choice', {}, 1)
  assert.equal(r.capsule.ignored, true)
})

test('the bubble: a no to the app it named is not the cross', async t => {
  const r = await launch(t, { platform: 'win32' })
  const id = r.speak()
  r.brain.tell({ type: 'heard', id, text: 'Ouvre Metz' })
  r.brain.tell({ type: 'done', id, text: '', needs: 'app', app: 'Hermes', window: { app: 'Writer', title: 'Lettre' } })
  const asked = r.bubble().text
  r.electron.ipcMain.emit('top:no', {})
  assert.deepEqual([asked.includes('Hermes'), r.bubble().phase, r.bubble().text === asked], [true, 'asking', false])
  r.electron.ipcMain.emit('top:close', {})
  assert.equal(r.top.visible, false)
})

test('the bubble: something to open waits for the time the system gives since the last key', async t => {
  const r = await launch(t, { platform: 'win32' })
  const id = r.speak(), told = r.brain.sent.length
  r.brain.tell({ type: 'open', id })
  assert.equal(r.brain.sent.length, told)
  r.idle.seconds = 2
  r.pass(1)
  assert.deepEqual(r.brain.sent.at(-1), { type: 'results', id, opened: true })
})

/** The bubble asked to show these places. */
function shows (r, ...places) {
  const id = r.speak()
  r.brain.tell({ type: 'heard', id, text: 'Où est le bouton Exporter ?' })
  r.brain.tell({ type: 'show', id, places, reach: 0 })
  return id
}
const drawn = r => r.overlay.sent.at(-1)[1]

test('the bubble: what it shows is framed on the screen it is on, seen by those they share it with, until Escape', async t => {
  const r = await launch(t, { platform: 'win32' })
  assert.equal(r.overlay.secret, true)
  const id = shows(r, { x: 10200.4, y: 300, w: 192, h: 64, name: 'Exporter' })
  assert.deepEqual(r.overlay.bounds, { x: 5000, y: 100, width: 1000, height: 800 })
  assert.deepEqual(drawn(r), { name: 'mark', args: { places: [{ x: 100, y: 50, w: 96, h: 32, label: 'Exporter' }], width: 1000, height: 800 } })
  assert.deepEqual([r.overlay.visible, r.overlay.secret, r.top.visible], [true, false, false])
  const sent = r.brain.sent.length
  r.held.Escape()
  assert.deepEqual(r.brain.sent.slice(sent), [{ type: 'cancel', id }], 'their agent goes on')
  assert.deepEqual([drawn(r).name, r.overlay.visible, r.overlay.secret, r.overlay.bounds, 'Escape' in r.held], ['clear_drawings', false, true, { x: 0, y: 0, ...r.desk }, false])
})

test('the bubble: several of that name are framed without a name, and those on another screen are left', async t => {
  const r = await launch(t, { platform: 'linux' })
  const [one, two, far] = [{ x: 10, y: 20, w: 96, h: 32, name: 'OK' }, { x: 10, y: 400, w: 96, h: 32, name: 'OK' }, { x: 5100, y: 200, w: 96, h: 32, name: 'OK' }]
  shows(r, one, far, two)
  assert.deepEqual(drawn(r).args.places, [{ x: 10, y: 20, w: 96, h: 32 }, { x: 10, y: 400, w: 96, h: 32 }])
  shows(r, one, far)
  assert.deepEqual(drawn(r).args.places, [{ x: 10, y: 20, w: 96, h: 32, label: 'OK' }])
  shows(r, { ...one, x: 3000 })
  assert.deepEqual([r.overlay.visible, r.top.visible, r.bubble().phase], [false, true, 'shown'], 'none is on a screen')
})

test('the bubble: a screen that changes takes the boxes away', async t => {
  const r = await launch(t, { platform: 'win32' })
  const id = shows(r, { x: 10200, y: 300, w: 192, h: 64, name: 'Exporter' })
  r.electron.screen.emit('display-removed')
  assert.deepEqual([r.overlay.visible, r.overlay.secret, r.overlay.bounds, r.brain.sent.at(-1)], [false, true, { x: 0, y: 0, ...r.desk }, { type: 'cancel', id }])
})

test('a conversation that opens takes the boxes away, and has its own drawings and its Escape', async t => {
  const r = await launch(t, { platform: 'win32' })
  const id = shows(r, { x: 10200, y: 300, w: 192, h: 64, name: 'Exporter' })
  assert.equal(r.overlay.bounds.x, 5000)
  await r.talk()
  assert.ok(r.brain.sent.some(m => m.type === 'cancel' && m.id === id))
  assert.deepEqual([r.overlay.visible, r.overlay.secret, r.overlay.bounds, 'Escape' in r.held], [true, true, { x: 0, y: 0, ...r.desk }, false])
  await r.link.ask('say', { text: 'Ouvre Notes' })
  const task = r.brain.sent.findLast(m => m.type === 'task').id
  r.brain.tell({ type: 'action', id: task, call: { call_id: 'c1', name: 'open_app', args: { name: 'Notes' } } })
  r.held.Escape()
  assert.ok(r.brain.sent.some(m => m.type === 'cancel' && m.id === task) && r.brain.sent.at(-1).type === 'stop_agent')
})

test('the bubble: after a yes, the question their words were for goes with them', async t => {
  const r = await launch(t, { platform: 'linux' })
  const ask = (text, done) => { const id = r.speak(); r.brain.tell({ type: 'heard', id, text }); r.brain.tell({ type: 'done', id, ...done }) }
  ask('Le site du musée', { text: 'musee.fr. Tu veux que je l’ouvre ?' })
  ask('Oui', { text: '', needs: 'screen', window: { app: 'Writer', title: 'Lettre' } })
  r.pass(1)
  r.electron.ipcMain.emit('top:yes', {})
  const { text, before } = r.brain.sent.at(-1)
  assert.deepEqual([text, before], ['Oui', { said: 'Le site du musée', asked: 'musee.fr. Tu veux que je l’ouvre ?', personal: false }])
})

test('a conversation that opens closes the bubble and its microphone; the keys do nothing during it', async t => {
  const r = await launch(t, { platform: 'win32' })
  r.held[BEHIND]()
  await r.talk()
  assert.deepEqual([r.top.visible, r.top.sent.filter(([channel]) => channel === 'top:shut')], [false, [['top:shut', false]]])
  r.pass(2)
  r.held[BEHIND]()
  assert.equal(r.top.visible, false)
  await r.link.ask('stop', {})
  const id = r.speak()
  await r.link.ask('start', {})
  assert.ok(r.brain.sent.some(m => m.type === 'cancel' && m.id === id), 'one request at a time')
})

test('asleep, locked, quitting, its page gone or its brain replaced: the bubble closes', async t => {
  const r = await launch(t, { platform: 'win32' })
  const closes = (name, event) => {
    r.pass(1)
    r.held[BEHIND]()
    assert.equal(r.top.visible, true, name)
    r.top.sent.length = 0
    event()
    assert.deepEqual([r.top.visible, r.top.sent.some(([channel, keep]) => channel === 'top:shut' && !keep)], [false, true], name)
  }
  closes('suspend', () => r.electron.powerMonitor.emit('suspend'))
  closes('lock-screen', () => r.electron.powerMonitor.emit('lock-screen'))
  closes('Alt+F4', () => r.top.close())
  closes('crashed', () => r.top.webContents.emit('render-process-gone', {}, { reason: 'crashed' }))
  r.held[BEHIND]()   // a key still down
  r.pass(1)
  assert.equal(r.top.reloads, 1)
  closes('its page back', () => r.top.webContents.emit('did-finish-load'))
  r.pass(1)
  r.brain.tell({ type: 'ready', model: 'm', behind: true })
  r.held[BEHIND]()
  r.link.ask('choose', { which: 'voice', text: 'gemini' })
  await settled()
  r.brain.tell({ type: 'chosen', ref: r.brain.sent.findLast(m => m.type === 'choose').ref, ok: true })
  await settled()
  assert.equal(r.top.visible, false, 'another brain starts')
  closes('quit', () => r.electron.app.quit())
})

test('Linux says nothing when it locks: the bubble looks while it listens', async t => {
  const r = await launch(t, { platform: 'linux' })
  r.held[BEHIND]()
  r.idle.state = 'locked'
  r.pass(1)
  assert.equal(r.top.visible, false)
})

test('a brain that cannot think behind: the keys do nothing', async t => {
  const r = await launch(t, { platform: 'win32' })
  r.brain.tell({ type: 'ready', model: 'm' })
  r.held[BEHIND]()
  assert.equal(r.top.visible, false)
  r.brain.tell({ type: 'ready', model: 'm', behind: true })
  r.pass(1)
  r.held[BEHIND]()
  assert.equal(r.top.visible, true)
})

test('the bubble\'s keys: none when they call Talaria or another app has them, and back when they are free', async t => {
  const r = await launch(t, { platform: 'win32', config: { hermes: 'h' } })
  assert.equal((await r.state()).behind_shortcut, BEHIND)
  let { state } = await r.link.ask('shortcut', { which: 'ctrl+shift+space' })
  assert.deepEqual([state.shortcut, state.behind_shortcut, Object.keys(r.held)], [BEHIND, null, [BEHIND]])
  r.held[BEHIND]()
  assert.equal((await r.state()).phase, 'connecting', 'they call Talaria')
  await r.link.ask('stop', {})
  state = (await r.link.ask('shortcut', { which: 'ctrl+space' })).state
  assert.deepEqual([state.shortcut, state.behind_shortcut, Object.keys(r.held).sort()], ['Control+Space', BEHIND, [BEHIND, 'Control+Space'].sort()])
  fs.writeFileSync(r.file, '{"hermes": "h"')
  state = (await r.link.ask('shortcut', { which: 'ctrl+shift+space' })).state
  assert.deepEqual([state.shortcut, state.behind_shortcut], ['Control+Space', BEHIND], 'refused: nothing changes')
})

test('the bubble\'s keys held by another app: no others are taken', async t => {
  const r = await launch(t, { platform: 'win32', taken: keys => keys === BEHIND })
  assert.deepEqual([(await r.state()).behind_shortcut, Object.keys(r.held)], [null, ['Control+Space']])
})

test('other keys for the bubble: taken before the old ones go, refused when they call Talaria or another app has them, and still there after a restart', async t => {
  const other = 'Control+Alt+Space', full = []
  const r = await launch(t, { platform: 'win32', config: { hermes: 'h' }, taken: keys => full.includes(keys) })
  const ask = async which => { const { ok, error, state } = await r.link.ask('behind_shortcut', { which }); return [ok, error, state.behind_keys, state.behind_shortcut] }
  assert.equal((await r.state()).behind_keys, 'ctrl+shift+space')
  for (const which of ['', 'a', BEHIND, 'option+space']) assert.equal((await ask(which))[1], 'unknown_choice', which)
  assert.deepEqual(await ask('ctrl+space'), [false, 'taken', 'ctrl+shift+space', BEHIND], 'it calls Talaria')
  full.push(other)
  assert.deepEqual(await ask('ctrl+alt+space'), [false, 'taken', 'ctrl+shift+space', BEHIND])
  assert.deepEqual([Object.keys(r.held), r.kept()], [['Control+Space', BEHIND], { hermes: 'h' }], 'nothing has changed')
  full.pop()
  assert.deepEqual(await ask('ctrl+alt+space'), [true, undefined, 'ctrl+alt+space', other])
  assert.deepEqual([Object.keys(r.held), r.kept()], [['Control+Space', other], { hermes: 'h', behind: other }])
  r.brain.tell({ type: 'ready', model: 'm', behind: true })
  r.held[other]()
  assert.equal(r.top.visible, true)
  // Talaria comes first: called with these, the bubble has none, and has them back afterwards.
  const { state } = await r.link.ask('shortcut', { which: 'ctrl+alt+space' })
  assert.deepEqual([state.shortcut, state.behind_keys, state.behind_shortcut], [other, 'ctrl+alt+space', null])
  assert.equal((await r.link.ask('shortcut', { which: 'ctrl+space' })).state.behind_shortcut, other)
  fs.writeFileSync(r.file, '{"hermes": "h"')
  for (const which of ['ctrl+shift+space', 'off']) assert.deepEqual(await ask(which), [false, 'not_kept', 'ctrl+alt+space', other], which)
  assert.deepEqual(Object.keys(r.held).sort(), [other, 'Control+Space'])
  t.mock.timers.reset()
  const again = await launch(t, { platform: 'win32', config: { hermes: 'h', behind: other } })
  assert.deepEqual([(await again.state()).behind_keys, Object.keys(again.held)], ['ctrl+alt+space', ['Control+Space', other]])
})

test('the bubble off: its keys go back to the other apps, its microphone closes, and it stays off', async t => {
  const r = await launch(t, { platform: 'win32', config: { hermes: 'h' } })
  r.brain.tell({ type: 'ready', model: 'm', behind: true })
  r.held[BEHIND]()
  let { ok, state } = await r.link.ask('behind_shortcut', { which: 'off' })
  assert.deepEqual([ok, state.behind_keys, state.behind_shortcut, state.shortcut, r.top.visible], [true, 'off', '', 'Control+Space', false])
  assert.deepEqual([Object.keys(r.held), r.kept()], [['Control+Space'], { hermes: 'h', behind: '' }])
  await r.link.ask('shortcut', { which: 'ctrl+shift+space' })
  state = (await r.link.ask('shortcut', { which: 'ctrl+space' })).state
  assert.deepEqual([state.behind_keys, state.behind_shortcut, Object.keys(r.held)], ['off', '', ['Control+Space']], 'free again, and not taken')
  t.mock.timers.reset()
  const again = await launch(t, { platform: 'win32', config: { hermes: 'h', behind: '' } })
  assert.deepEqual([(await again.state()).behind_keys, Object.keys(again.held)], ['off', ['Control+Space']])
  assert.equal((await again.link.ask('behind_shortcut', { which: 'ctrl+shift+space' })).state.behind_shortcut, BEHIND)
  assert.deepEqual(Object.keys(again.held), ['Control+Space', BEHIND])
})

test('what is said to the bubble is never in the trace', async t => {
  const r = await launch(t, { platform: 'win32' })
  const id = r.speak()
  r.brain.tell({ type: 'heard', id, text: 'Cherche MIRABELLE' })
  r.brain.tell({ type: 'done', id, text: 'MIRABELLE est une prune.' })
  const trace = fs.readFileSync(path.join(r.folder, 'trace.log'), 'utf8')
  assert.doesNotMatch(trace, /MIRABELLE|GkXf/)
  assert.match(trace, /DERRIÈRE behind-1 : <17 car\.>/)
})
