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

const MAIN = path.join(__dirname, '..', 'main.js')
const settled = () => new Promise(resolve => setImmediate(resolve))

/** main.js started on a false desktop; `platform` as if on that system. The clock is the test's own. */
async function launch (t, { alone = true, platform = process.platform } = {}) {
  t.mock.timers.enable({ apis: ['setTimeout', 'Date'] })
  const here = Object.getOwnPropertyDescriptor(process, 'platform')
  const folder = fs.mkdtempSync(path.join(os.tmpdir(), 'talaria-'))
  t.after(() => { Object.defineProperty(process, 'platform', here); fs.rmSync(folder, { recursive: true }) })
  Object.defineProperty(process, 'platform', { ...here, value: platform })

  const windows = []
  class BrowserWindow extends EventEmitter {
    constructor ({ x, y, width, height }) {
      super()
      Object.assign(this, { bounds: { x, y, width, height }, destroyed: false, visible: false, reloads: 0, sent: [] })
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
  for (const name of ['setAlwaysOnTop', 'setContentProtection', 'setIgnoreMouseEvents', 'loadFile', 'setFocusable', 'focus']) BrowserWindow.prototype[name] = () => {}

  const app = Object.assign(new EventEmitter(), {
    commandLine: { appendSwitch () {} }, getLocale: () => 'fr', whenReady: () => Promise.resolve(),
    requestSingleInstanceLock: () => alone,
    quit () { app.emit('before-quit'); windows.forEach(w => w.close()); if (windows.every(w => w.destroyed)) app.emit('will-quit') }
  })
  const desk = { width: 1600, height: 900 }
  const screen = Object.assign(new EventEmitter(), {
    getPrimaryDisplay: () => ({ id: 1, scaleFactor: 1, size: { ...desk }, bounds: { x: 0, y: 0, ...desk }, workArea: { x: 0, y: 0, ...desk } }) })
  const idle = { state: 'active' }
  const electron = { app, BrowserWindow, screen, ipcMain: new EventEmitter(),
    globalShortcut: { register: () => true, unregister () {}, unregisterAll () {} },
    desktopCapturer: { getSources: async () => [] },
    powerMonitor: Object.assign(new EventEmitter(), { getSystemIdleState: () => idle.state, getSystemIdleTime: () => 0 }),
    session: { defaultSession: { setPermissionRequestHandler () {}, setPermissionCheckHandler () {} } } }
  const link = { started: 0, stopped: 0 }
  const brain = { sent: [] }
  const parts = {
    electron,
    './lib/hermes': {
      Brain: class { constructor (command, told) { brain.tell = told.onMessage } start () {} stop () {} running () { return true } send (m) { brain.sent.push(m) } },
      History: class { save () {} list () { return [] } }, run: async () => null },
    './lib/link': { supportDir: () => folder,
      Link: class { constructor (handle) { link.ask = handle } start () { link.started++ } stop () { link.stopped++ } publish () {} } }
  }
  const load = Module._load
  Module._load = function (request, ...rest) { return parts[request] || load.call(this, request, ...rest) }
  process.argv.push('--background')
  try { delete require.cache[MAIN]; require(MAIN) } finally { Module._load = load; process.argv.pop() }
  await settled()
  const state = async () => (await link.ask('state', {})).state
  return { windows, capsule: windows[0], overlay: windows[1], electron, desk, idle, link, brain, state,
    pass: seconds => { for (; seconds > 0; seconds--) t.mock.timers.tick(1000) },
    errand: () => link.ask('errand', { text: 'Ouvre Notes' }),
    async talk () {  // a session with its voice
      brain.tell({ type: 'ready', model: 'm', color: '' })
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

test('Linux locked during a countdown: the send does not go', async t => {
  const r = await launch(t, { platform: 'linux' })
  await r.errand()
  r.pass(5)
  r.idle.state = 'locked'
  r.brain.tell({ type: 'countdown', id: 'hermes-1', text: 'Envoyer', seconds: 3 })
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
  assert.ok(r.windows.every(w => w.destroyed))
  assert.equal(r.link.stopped, 1)
})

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
