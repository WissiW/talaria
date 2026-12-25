'use strict'
// Talaria Live for Windows and Linux: the capsule, the shortcut, the voice. The brain (`hermes talaria brain
// --drive`) looks at the screen and acts through Hermes's own computer_use; this app shows what happens.

const { app, BrowserWindow, globalShortcut, ipcMain, screen, desktopCapturer, powerMonitor, session: webSession } = require('electron')
const fs = require('fs')
const path = require('path')

const { Session } = require('./lib/session')
const { Behind } = require('./lib/behind')
const { Turns } = require('./lib/turns')
const { Brain, History, run } = require('./lib/hermes')
const { Link, readOrigin, supportDir } = require('./lib/link')
const { onScreen } = require('./lib/places')
const { unseen } = require('./lib/unseen')
const { useLanguage } = require('./lib/words')
const { covered, described, size, trace } = require('./lib/trace')

const VERSION = require('./package.json').version
const FOLDER = supportDir()
const CONFIG = path.join(FOLDER, 'companion', 'companion.json')
const background = process.argv.includes('--background')
const selftestArg = process.argv.find(a => a.startsWith('--selftest='))
const SELFTEST = selftestArg ? selftestArg.slice('--selftest='.length) : ''
const WAYLAND = process.platform === 'linux' && (process.env.XDG_SESSION_TYPE === 'wayland' || Boolean(process.env.WAYLAND_DISPLAY))

app.commandLine.appendSwitch('enable-features', 'GlobalShortcutsPortal')  // Wayland: the desktop's own shortcut portal
if (SELFTEST) app.commandLine.appendSwitch('use-fake-device-for-media-stream')  // a microphone that beeps
const alone = app.requestSingleInstanceLock()
if (!alone) {
  app.quit()
} else {
  app.on('second-instance', (event, argv) => { if (!argv.includes('--background') && session) session.toggle() })
}

const log = trace(FOLDER)

function config () {
  try { return JSON.parse(fs.readFileSync(CONFIG, 'utf8')) } catch (e) { return {} }
}

/** Keeps a setting of this app. Not over a file that cannot be read: it says where Hermes is. */
function keep (chosen) {
  try {
    const now = fs.existsSync(CONFIG) ? JSON.parse(fs.readFileSync(CONFIG, 'utf8')) : {}
    fs.mkdirSync(path.dirname(CONFIG), { recursive: true })
    fs.writeFileSync(CONFIG + '.tmp', JSON.stringify({ ...now, ...chosen }, null, 2))
    fs.renameSync(CONFIG + '.tmp', CONFIG)
    return true
  } catch (e) { return false }
}

const SHORTCUTS = { 'ctrl+space': 'Control+Space', 'ctrl+alt+space': 'Control+Alt+Space', 'ctrl+shift+space': 'Control+Shift+Space' }
const BEHIND = 'Control+Shift+Space'  // the bubble's, unless others were chosen, or none: ''
const idOf = keys => Object.keys(SHORTCUTS).find(id => SHORTCUTS[id] === keys) || ''   // '' for others, written by hand in the file

let capsule = null
let overlay = null
let top = null
let session = null
let behind = null
let turns = null
let link = null
let escapeOn = false
let asking = false
let quitting = false
let brainGone = false
let topScreen = null   // the bubble's screen

function capsuleBounds () {
  const area = screen.getPrimaryDisplay().workArea
  const width = 480
  const height = 180  // room for the four lines of a countdown
  return { x: Math.round(area.x + (area.width - width) / 2), y: Math.round(area.y + area.height - height - 24), width, height }
}

function topBounds (height) {
  const area = (topScreen || screen.getPrimaryDisplay()).workArea
  const width = 420
  return { x: Math.round(area.x + (area.width - width) / 2), y: area.y + 12, width, height }
}

function makeWindows () {
  capsule = new BrowserWindow({
    ...capsuleBounds(), frame: false, transparent: true, resizable: false, movable: true, show: false,
    alwaysOnTop: true, skipTaskbar: true, focusable: false, hasShadow: false, backgroundColor: '#00000000',
    title: 'Talaria', webPreferences: { preload: path.join(__dirname, 'preload.js'), contextIsolation: true, sandbox: true,
      backgroundThrottling: false, autoplayPolicy: 'no-user-gesture-required' }
  })
  capsule.setAlwaysOnTop(true, 'screen-saver')
  capsule.setContentProtection(true)  // never in Talaria's own screenshots (Windows; Linux ignores it: see `look`)
  capsule.setIgnoreMouseEvents(true, { forward: true })
  capsule.loadFile(path.join(__dirname, 'capsule.html'))
  capsule.webContents.on('did-finish-load', () => {  // called while its page was coming back: it was told nothing yet
    session.changed()
    if (session.voiceTrying || (session.phase === 'live' && !session.quiet && !session.writing && session.engine === 'local' && !session.localReadyAck)) session.startVoice()
  })
  capsule.on('close', event => {  // Alt+F4 in its field: the session ends, the window stays for the next one
    if (quitting) return
    event.preventDefault()
    session.stop()
  })
  capsule.webContents.on('render-process-gone', () => {  // its page crashed, with the voice and the field that was open
    if (quitting) return
    session.typing = false
    session.stop()
    capsule.setFocusable(false)
    capsule.setIgnoreMouseEvents(true, { forward: true })
    setTimeout(() => { if (!capsule.isDestroyed()) capsule.reload() }, 1000)  // a page that crashes each time does not spin
  })

  const area = screen.getPrimaryDisplay().bounds
  overlay = new BrowserWindow({
    x: area.x, y: area.y, width: area.width, height: area.height, frame: false, transparent: true, resizable: false,
    show: false, alwaysOnTop: true, skipTaskbar: true, focusable: false, hasShadow: false, backgroundColor: '#00000000',
    title: 'Talaria overlay', webPreferences: { preload: path.join(__dirname, 'preload.js'), contextIsolation: true, sandbox: true }
  })
  overlay.setAlwaysOnTop(true, 'screen-saver')
  overlay.setContentProtection(true)
  overlay.setIgnoreMouseEvents(true)
  overlay.loadFile(path.join(__dirname, 'overlay.html'))

  top = new BrowserWindow({
    ...topBounds(64), frame: false, transparent: true, resizable: false, show: false, alwaysOnTop: true, skipTaskbar: true, focusable: false,
    hasShadow: false, backgroundColor: '#00000000', title: 'Talaria',
    webPreferences: { preload: path.join(__dirname, 'preload.js'), contextIsolation: true, sandbox: true, backgroundThrottling: false }
  })
  top.setAlwaysOnTop(true, 'screen-saver')
  top.setContentProtection(true)
  top.loadFile(path.join(__dirname, 'top.html'))
  top.webContents.on('did-finish-load', () => behind.close())  // called while its page was coming back: nothing was listening
  top.on('close', event => {
    if (quitting) return
    event.preventDefault()
    behind.close()
  })
  top.webContents.on('render-process-gone', () => {
    if (quitting) return
    behind.close()
    setTimeout(() => { if (!top.isDestroyed()) top.reload() }, 1000)
  })
}

/** Taller while choices are shown (they open above the capsule), back to its size after; its bottom stays put. */
function fitCapsule (height) {
  if (!capsule || capsule.isDestroyed()) return
  const bounds = capsule.getBounds()
  if (bounds.height === height) return
  capsule.setBounds({ x: bounds.x, y: bounds.y + bounds.height - height, width: bounds.width, height })
}

function toCapsule (channel, payload) {
  if (capsule && !capsule.isDestroyed()) capsule.webContents.send(channel, payload)
}

function toTop (channel, payload) {
  if (top && !top.isDestroyed()) top.webContents.send(channel, payload)
}

async function snap () {
  const display = screen.getPrimaryDisplay()
  const { width, height } = display.size
  const { x, y } = display.bounds   // the driver covers what it must in the picture: where the picture starts
  const wide = Math.min(1456, Math.round(width * display.scaleFactor))
  const sources = await desktopCapturer.getSources({ types: ['screen'], thumbnailSize: { width: wide, height: Math.round(wide * height / width) } })
  const source = sources.find(s => String(s.display_id) === String(display.id)) || sources[0]
  if (!source || source.thumbnail.isEmpty()) return {}
  return { image: source.thumbnail.toJPEG(72).toString('base64'), mime: 'image/jpeg', x, y, width, height, scale: display.scaleFactor, idle: powerMonitor.getSystemIdleTime() }
}

/** The screen for the brain, without the plan the capsule shows. */
function look () {
  const plan = process.platform === 'linux' && session && session.snapshot().plan
  return plan && plan.length ? unseen(script => capsule.webContents.executeJavaScript(script), snap) : snap()
}

function setEscape (on) {
  if (on === escapeOn) return
  escapeOn = on
  if (on) globalShortcut.register('Escape', () => { if (behind.phase === 'drawn') behind.close(); else session.pressEscape() })
  else globalShortcut.unregister('Escape')
}

function start () {
  useLanguage(app.getLocale())
  // Hermes and Talaria's brain, started from here, speak the same language when the model gives them nothing to say.
  if (!process.env.TALARIA_LANG) process.env.TALARIA_LANG = app.getLocale()
  makeWindows()
  const hermes = config().hermes || 'hermes'
  const brainCommand = SELFTEST ? [process.execPath, path.join(__dirname, 'test', 'fake_brain.js')] : hermes
  const origin = readOrigin()
  const history = new History(path.join(FOLDER, 'history'), origin)
  let brain = null
  let engine = 'voice'  // the capsule's channels of the voice in use: voice (GPT-Live), gemini, turns (lib/turns.js), or local
  const voice = {
    use: name => { engine = ['gemini', 'turns', 'local'].includes(name) ? name : 'voice' },
    start: mic => engine === 'turns' ? turns.start(mic) : toCapsule('voice:start', { mic }),
    gemini: (ticket, mic) => toCapsule('gemini:start', { ticket, mic }),
    localStart: opts => toCapsule('local:start', opts || {}),
    localRecord: on => toCapsule('local:record', Boolean(on)),
    localPlay: audio => toCapsule('local:play', audio),
    localReady: () => toCapsule('local:ready'),
    localDiscard: epoch => toCapsule('local:discard', epoch),
    respond: (id, name, text) => toCapsule('gemini:respond', { id, name, text }),
    answer: sdp => toCapsule('voice:answer', sdp),
    instruct: parts => toCapsule('voice:instruct', parts),
    close: () => { toCapsule('voice:close'); toCapsule('gemini:close'); toCapsule('local:close'); turns.close() },
    speak: (text, delegation, exact, ref) => {
      if (engine === 'local') { if (brain) brain.send({ type: 'speak', ref: ref || `sp-${Date.now()}`, text }); return }
      if (engine === 'turns') { turns.speak(text); return }
      toCapsule(`${engine}:speak`, { text, delegation, exact })
    },
    note: (text, delegation) => { if (engine !== 'turns' && engine !== 'local') toCapsule(`${engine}:note`, { text, delegation }) },
    mute: muted => engine === 'turns' ? turns.mute(muted) : toCapsule(`${engine}:mute`, muted),
    cut: () => turns.cut(),
    listen: () => turns.listen()
  }
  /** The capsule, the overlay and the bubble on the screen as it is now. */
  const place = () => {
    capsule.setBounds(capsuleBounds())
    overlay.setBounds(screen.getPrimaryDisplay().bounds)
    top.setBounds(topBounds(top.getBounds().height))
  }
  const ui = {
    changed: () => {
      const state = session.snapshot()
      const listed = (state.choices && state.choices.length) || (state.plan && state.plan.length && !state.countdown)  // a countdown hides the plan
      fitCapsule(listed || (state.countdown && state.countdown.long) ? 480 : capsuleBounds().height)
      toCapsule('state', state)
      // On Linux the capsule is not told where the mouse is: it takes the clicks while asking, resting, or using local push-to-talk.
      const asks = Boolean((state.countdown && state.countdown.ask) || state.choices.length > 0 || session.rests || session.waitsHere() || (state.phase === 'live' && state.engine === 'local' && state.local_push_to_talk))
      if (process.platform === 'linux' && asks !== asking) { asking = asks; capsule.setIgnoreMouseEvents(!asks, { forward: true }) }
      if (link) link.publish()
    },
    chime: () => toCapsule('chime'),
    idle: () => powerMonitor.getSystemIdleTime(),
    show: () => { behind.close(); place(); capsule.showInactive(); overlay.showInactive() },  // one request at a time, one microphone
    hide: () => { capsule.hide(); overlay.hide() },
    overlay: (name, args) => { if (overlay && !overlay.isDestroyed()) overlay.webContents.send('overlay', { name, args }) },
    locked: () => process.platform === 'linux' && powerMonitor.getSystemIdleState(60) === 'locked',  // no 'lock-screen' there
    escape: setEscape,
    snap: look
  }
  for (const change of ['display-metrics-changed', 'display-added', 'display-removed']) {
    screen.on(change, () => {
      topScreen = null
      if (quitting) return
      if (behind.phase === 'drawn') behind.close()
      place()
      ui.changed()
    })
  }
  const tools = {
    choose: (args, input) => run(hermes, ['talaria', 'choose', ...args], { input, origin }),
    journal: id => { run(hermes, ['talaria', 'journal', id], { timeout: 60000, origin }).then(out => log(`JOURNAL ${id} ${JSON.stringify(out)}`)) },
    token: handle => run(hermes, ['talaria', 'token', '--hands', 'brain', ...(handle ? ['--resume', handle] : [])], { timeout: 30000, origin })
  }
  const theBrain = { send: m => brain.send(m), start: () => { if (!quitting) brain.start() }, stop: () => { behind.close(); return brain.stop() }, running: () => brain.running() }
  session = new Session({ brain: theBrain, voice, ui, hermes: tools, history, version: VERSION })
  turns = new Turns({ brain: theBrain, page: toCapsule, session })
  behind = new Behind({ brain: theBrain, ui: {
    changed: state => toTop('top:state', state),
    show: () => { topScreen = screen.getDisplayNearestPoint(screen.getCursorScreenPoint()); place(); top.showInactive() },
    hide: () => top.hide(),
    listen: id => toTop('top:listen', id),
    shut: keep => toTop('top:shut', keep),
    busy: () => session.phase !== 'idle' || Boolean(session.brainInfo && !session.brainInfo.behind),
    locked: ui.locked,
    idle: ui.idle,
    front: (words, window, before) => session.front(words, window, before),
    /** Boxes around these places, on the screen the first one is on. False: none of them is on it. */
    mark: (places, reach) => {
      const edge = Math.max(...screen.getAllDisplays().map(({ bounds }) => bounds.x + bounds.width))
      const found = onScreen(places, reach, { platform: process.platform, wayland: WAYLAND, edge, toDip: rect => screen.screenToDipRect(null, rect), display: screen.getPrimaryDisplay() })
      if (!found.length) return false
      const [{ x, y, w, h }] = found
      const { bounds } = screen.getDisplayMatching({ x, y, width: w, height: h })
      const here = found.map(p => ({ ...p, x: p.x - bounds.x, y: p.y - bounds.y })).filter(p => p.x < bounds.width && p.y < bounds.height && p.x + p.w > 0 && p.y + p.h > 0)
      if (!here.length) return false
      overlay.setContentProtection(false)   // those they share their screen with are to see it
      overlay.setBounds(bounds)
      overlay.showInactive()
      overlay.setBounds(bounds)   // again: Windows resizes a window that comes to a screen of another scale
      ui.overlay('mark', { places: here.map(({ name, ...box }) => here.length > 1 ? box : { ...box, label: name }), width: bounds.width, height: bounds.height })
      setEscape(true)
      return true
    },
    unmark: () => {
      ui.overlay('clear_drawings', {})
      overlay.setContentProtection(true)
      setEscape(false)
      if (session.phase !== 'idle') return   // a conversation opens: the overlay is its own now
      overlay.hide()
      overlay.setBounds(screen.getPrimaryDisplay().bounds)
    }
  } })
  brain = new Brain(brainCommand, {
    onMessage: message => {
      if (message.type === 'action') log(`CERVEAU ${message.id} : ${message.call && message.call.name} ${described((message.call || {}).args).slice(0, 300)}`)
      if (message.type === 'announce') log(`AGENT ${size(message.task)} → ${size(message.detail || message.text)}`)
      else if (message.detail) log(`ERREUR ${message.type} ${message.id || ''} : ${covered(message.detail).slice(0, 300)}`)
      if (message.type === 'done') log(`FIN ${message.id} : ${size(message.text)}`)
      if (message.type === 'heard') log(`${/^hear-/.test(message.id) ? 'ENTENDU' : 'DERRIÈRE'} ${message.id} : ${size(message.text)}`)
      if (!turns.onBrain(message) && !behind.onBrain(message)) session.onBrain(message)
    },
    onExit: reason => { log(`CERVEAU arrêté : ${reason}`); behind.onBrainExit(reason); session.onBrainExit(reason) },
    log,
    origin
  })
  brain.start()  // ready ahead of time: the first request does not wait for Hermes to start

  ipcMain.on('voice:offer', (event, sdp) => session.onOffer(sdp))
  ipcMain.on('voice:event', (event, data) => {
    switch (data.type) {
      case 'session.started': session.onVoiceReady(); break
      case 'session.input_transcript.delta': session.onUserText(data.delta || ''); break
      case 'session.output_transcript.delta': session.onVoiceText(data.delta || ''); break
      case 'session.delegation.created':
        if (data.delegation && data.delegation.id) { log(`DÉLÉGATION ${data.delegation.id}`); session.onDelegation(data.delegation.id) }
        break
      case 'gemini.call':
        log(`GEMINI ${data.name} ${data.id} : ${described(data.args).slice(0, 300)}`)
        session.onGeminiCall(String(data.id || ''), String(data.name || ''), data.args || {})
        break
      case 'gemini.renew': log('GEMINI nouvelle session (reprise)'); session.onGeminiRenew(String(data.handle || '')); break
      case 'session.closed': session.onVoiceClosed(data.reason ? `GPT-Live (${data.reason})` : ''); break
      default: break
    }
  })
  ipcMain.on('voice:error', (event, message) => { log(`VOIX erreur : ${message}`); session.onVoiceError(String(message)) })
  ipcMain.on('voice:closed', (event, message) => session.onVoiceClosed(String(message || '')))
  ipcMain.on('voice:reconnecting', (event, on) => session.onVoiceReconnecting(on === true))
  ipcMain.on('turns:level', (event, level) => turns.onLevel(level))
  ipcMain.on('turns:audio', (event, said) => turns.onAudio(said))
  ipcMain.on('turns:error', (event, id) => turns.onMicError(id))
  ipcMain.on('turns:played', (event, played) => turns.onPlayed(played))
  ipcMain.on('local:audio', (event, payload) => session.onLocalAudio(payload || {}))
  ipcMain.on('local:state', (event, payload) => session.onLocalState(payload || {}))
  ipcMain.on('local:error', (event, payload) => {
    const msg = String((payload && payload.error) || payload || 'erreur')
    log(`LOCAL erreur : ${msg}`)
    session.onLocalError(msg, payload && payload.gen)
  })
  ipcMain.on('ui:ask', (event, { text, ask }) => { log(`DEMANDE écrite : ${size(text)}`); session.ask(text, { mine: true, ask }) })
  ipcMain.on('ui:mic', () => session.toggleMic())
  ipcMain.on('ui:stop', () => session.pressStop())  // the task first, then the session; closes an error
  ipcMain.on('ui:cancel', () => session.cancelCurrent())
  ipcMain.on('ui:yes', (event, ask) => session.yes(ask))
  ipcMain.on('ui:choice', (event, number) => { log(`CHOIX cliqué : ${Number(number)}`); session.takeChoice(Number(number)) })
  ipcMain.on('ui:keyboard', (event, on) => {
    session.typing = Boolean(on)
    capsule.setFocusable(Boolean(on))
    if (on) capsule.focus()
  })
  ipcMain.on('top:audio', (event, { id, audio }) => behind.onAudio(id, audio))
  ipcMain.on('top:error', (event, id) => behind.onMicError(id))
  ipcMain.on('top:size', (event, height) => top.setBounds(topBounds(height)))
  ipcMain.on('top:read', () => behind.read())
  ipcMain.on('top:yes', () => behind.yes())
  ipcMain.on('top:no', () => behind.no())
  ipcMain.on('top:close', () => behind.close())
  ipcMain.on('ui:hover', (event, inside) => capsule.setIgnoreMouseEvents(!inside && !asking, { forward: true }))

  let second = config().behind ?? BEHIND
  /** The bubble's keys, unless they call Talaria or another program has them: no others are taken for it. */
  const takeBehind = () => {
    if (second && !session.behindShortcut) session.behindShortcut = globalShortcut.register(second, () => behind.press()) ? second : null
  }

  /** The new keys are taken before the old ones go: refused, nothing changes. '' takes none. */
  const swap = (which, keys, press, chosen) => {
    if (keys && !globalShortcut.register(keys, press)) return 'taken'
    if (!keep(chosen)) { if (keys) globalShortcut.unregister(keys); return 'not_kept' }
    if (session[which]) globalShortcut.unregister(session[which])
    session[which] = keys
    return ''
  }
  const takeShortcut = id => {
    const keys = SHORTCUTS[id]
    if (!session.shortcuts.includes(id)) return 'unknown_choice'
    if (session.shortcut === keys) return ''
    if (session.behindShortcut === keys) { globalShortcut.unregister(keys); session.behindShortcut = null }
    const refused = swap('shortcut', keys, () => session.toggle(), { hotkey: keys })
    if (!refused) session.keys = id
    takeBehind()   // back if refused, or if the old ones were these
    return refused
  }
  const chooseBehind = id => {
    const keys = id === 'off' ? '' : SHORTCUTS[id]
    if (id !== 'off' && !session.shortcuts.includes(id)) return 'unknown_choice'
    if (id === session.keys) return 'taken'   // they call Talaria
    if (session.behindShortcut === keys) return ''
    const refused = swap('behindShortcut', keys, () => behind.press(), { behind: keys })
    if (refused) return refused
    second = keys
    session.behindKeys = id
    if (!keys) behind.close()   // nothing is left to say « that is all » to its microphone
    return ''
  }

  link = new Link(async (command, request) => {
    switch (command) {
      case 'state': break
      case 'start': if (session.phase === 'idle') session.toggle(); break
      case 'stop': if (session.phase !== 'idle') session.stop(); break
      case 'mic': session.toggleMic(); break
      case 'cancel': session.cancelCurrent(); break
      case 'say': {
        const text = String(request.text || '').trim()
        if (session.phase !== 'live') return { ok: false, error: 'not_live' }
        if (!text || text.length > 4000) return { ok: false, error: 'bad_text' }
        session.ask(text)
        break
      }
      case 'choose': {
        // A refusal is known at once. The rest may take longer than the page waits: the state says what became of it.
        const refused = await Promise.race([session.choose(String(request.which || ''), String(request.text || '')), new Promise(resolve => setImmediate(resolve))])
        if (refused) return { ok: false, error: refused, state: session.snapshot() }
        break
      }
      case 'hello': {
        const which = String(request.which || '')
        if (!['on', 'off'].includes(which)) return { ok: false, error: 'unknown_choice' }
        if (!keep({ hello: which === 'on' })) return { ok: false, error: 'not_kept', state: session.snapshot() }
        session.hello = which === 'on'
        session.changed()
        break
      }
      case 'shortcut': {
        const refused = takeShortcut(String(request.which || ''))
        if (refused) return { ok: false, error: refused, state: session.snapshot() }
        session.changed()
        break
      }
      case 'behind_shortcut': {
        const refused = chooseBehind(String(request.which || ''))
        if (refused) return { ok: false, error: refused, state: session.snapshot() }
        session.changed()
        break
      }
      case 'history': return { ok: true, sessions: history.list() }
      case 'conversation': {
        const found = history.read(String(request.which || ''))
        return found ? { ok: true, session: found } : { ok: false, error: 'not_found' }
      }
      case 'forget': {
        const which = String(request.which || '')
        if (session.phase !== 'idle') return { ok: false, error: 'in_session', state: session.snapshot() }
        history.forget(which)
        if (which === 'all' || which === String(session.sessionId)) { session.items = []; session.changed() }
        return { ok: true, sessions: history.list() }
      }
      case 'errand': return session.errand(String(request.text || ''))
      case 'errand_result': return session.errandResult(String(request.which || ''))
      case 'errand_cancel': session.cancelErrand(String(request.which || '')); return { ok: true }
      case 'quit': setTimeout(() => app.quit(), 100); return { ok: true }
      default: return { ok: false, error: 'unknown_command' }
    }
    return { ok: true, state: session.snapshot() }
  }, { log, origin })
  session.hello = config().hello !== false
  // Under Wayland the desktop asks the person itself which keys it gives.
  session.shortcuts = WAYLAND ? [] : Object.keys(SHORTCUTS)
  session.keys = idOf(config().hotkey || 'Control+Space')
  session.behindKeys = second ? idOf(second) : 'off'
  link.start(() => session.snapshot())

  const shortcut = SELFTEST ? '' : config().hotkey || 'Control+Space'
  session.shortcut = shortcut
  if (shortcut && !globalShortcut.register(shortcut, () => session.toggle())) {
    log('RACCOURCI indisponible (déjà pris)')
    session.shortcut = null
    link.publish()  // the page says so
  }
  if (!SELFTEST) takeBehind()
  log(`DÉMARRAGE Talaria Live ${VERSION} (${process.platform}, Electron ${process.versions.electron}), raccourci ${session.shortcut ? 'en place' : 'aucun'}, derrière ${session.behindShortcut ? 'en place' : 'aucun'}`)
  if (SELFTEST) selftest(SELFTEST).then(code => app.exit(code), e => { log('AUTO-TEST ' + e.stack); app.exit(2) })
  else if (!background) setTimeout(() => session.toggle(), 600)
}

/** `--selftest=<folder>`: an errand through the control link, a sentence in turns, then a request to the bubble, with a stand-in brain; pictures of the
 * capsule and of the bubble, and a report, in that folder. Run with TALARIA_HOME set to a scratch folder. */
async function selftest (folder) {
  const net = require('net')
  const report = { platform: process.platform, electron: process.versions.electron, checks: {} }
  const check = (name, ok, detail = '') => { report.checks[name] = { ok: Boolean(ok), detail }; log(`AUTO-TEST ${ok ? 'OK ' : 'ÉCHEC'} ${name} ${detail}`) }
  const wait = ms => new Promise(resolve => setTimeout(resolve, ms))
  const talk = request => new Promise((resolve, reject) => {
    const where = process.platform === 'win32'
      ? (() => { const c = JSON.parse(fs.readFileSync(path.join(FOLDER, 'link', 'control.json'), 'utf8')); return { port: c.port, host: '127.0.0.1', token: c.token } })()
      : { path: path.join(FOLDER, 'link', 'control.sock') }
    const socket = net.createConnection(where.path ? { path: where.path } : { port: where.port, host: where.host })
    let data = ''
    socket.setEncoding('utf8')
    socket.on('data', chunk => { data += chunk; if (data.includes('\n')) { socket.end(); resolve(JSON.parse(data)) } })
    socket.on('error', reject)
    socket.write(JSON.stringify({ ...request, ...(where.token ? { token: where.token } : {}) }) + '\n')
  })
  fs.mkdirSync(folder, { recursive: true })
  await wait(1500)
  const state = await talk({ cmd: 'state' })
  check('link', state.ok && state.state.running, `mode=${state.state && state.state.mode}`)
  check('brain ready', session.about.model === 'fake', JSON.stringify(session.about))
  const started = await talk({ cmd: 'errand', text: 'Ouvre Notes' })
  check('errand taken', started.ok, JSON.stringify(started))
  let result = { done: false }
  for (let i = 0; i < 60 && !result.done; i++) { await wait(250); result = await talk({ cmd: 'errand_result', which: started.id }) }
  check('errand done', result.done && /^Vu /.test(result.text || ''), JSON.stringify(result))
  check('steps', (result.steps || []).length === 1, JSON.stringify(result.steps))
  await wait(400)
  try {
    const picture = await capsule.webContents.capturePage()
    fs.writeFileSync(path.join(folder, 'capsule.png'), picture.toPNG())
    check('capsule drawn', !picture.isEmpty(), `${picture.getSize().width}x${picture.getSize().height}`)
  } catch (e) {
    check('capsule picture', true, 'skipped: ' + e.message)  // no GPU on some test machines; the text below still counts
  }
  const shown = await capsule.webContents.executeJavaScript('document.getElementById("line").textContent')
  check('capsule shows the answer', /^Vu /.test(shown), shown)
  const ink = await overlay.webContents.executeJavaScript('document.querySelectorAll(".mark").length')
  check('overlay drawing', ink > 0, String(ink))
  const shot = await look()
  check('screenshot', Boolean(shot.image), shot.image ? `${shot.width}x${shot.height}` : 'none (no screen access here)')
  // Left on all day: whatever happens to its windows, the session ends and Talaria can be called again.
  const inside = code => Promise.race([capsule.webContents.executeJavaScript(code).catch(() => null), wait(1000)])
  const until = async (test, ms = 8000) => { for (const end = Date.now() + ms; Date.now() < end; await wait(200)) if (await test()) return true; return false }
  const again = async () => { session.stop(); await talk({ cmd: 'errand', text: 'Ouvre Notes' }) }
  const ends = async (name, event) => {  // live just before, over soon after: on its own, a session opened for an errand lasts 6 s
    await again()
    const before = session.phase
    event()
    check(name, before === 'live' && await until(() => session.phase === 'idle', 5000), `${before} → ${session.phase}`)
  }
  const whole = () => JSON.stringify(overlay.getBounds()) === JSON.stringify(screen.getPrimaryDisplay().bounds)
  overlay.setBounds({ x: 0, y: 0, width: 640, height: 480 })
  check('overlay out of place', await until(() => !whole()), JSON.stringify(overlay.getBounds()))
  await again()
  check('overlay follows the screen', await until(whole), JSON.stringify(overlay.getBounds()))
  await ends('locked', () => powerMonitor.emit('lock-screen'))
  check('edge at rest when hidden', await until(() => inside("document.getAnimations().every(a => a.animationName !== 'turn' || a.playState === 'paused')")))
  await again()
  check('edge turns when shown', await until(() => inside("matchMedia('(prefers-reduced-motion: reduce)').matches || document.getAnimations().some(a => a.animationName === 'turn' && a.playState === 'running')")))
  await ends('capsule closed', () => capsule.close())
  check('capsule still there', !capsule.isDestroyed())
  // The sphere: dots of colour in its canvas, copied right after a picture. No graphics card on some test machines.
  const lit = `new Promise(resolve => requestAnimationFrame(() => { const copy = Object.assign(document.createElement('canvas'), { width: 160, height: 160 }).getContext('2d')
    copy.drawImage(document.getElementById('orb'), 0, 0); resolve(copy.getImageData(0, 0, 160, 160).data.some(v => v > 40)) }))`
  if (await inside("Boolean(document.getElementById('orb').getContext('webgl'))")) {
    await again()
    check('sphere drawn', await until(() => inside(lit)))
    await inside("window.card = document.getElementById('orb').getContext('webgl').getExtension('WEBGL_lose_context'); card.loseContext()")
    check('sphere lost', await until(async () => await inside(lit) === false))
    await inside('card.restoreContext()')
    check('sphere back', await until(() => inside(lit)))
  }
  await inside('window.old = true')
  await ends('page crashed', () => capsule.webContents.forcefullyCrashRenderer())
  await again()  // at once: the page is not back yet
  check('page back', await until(async () => await inside("document.readyState === 'complete' && !window.old") === true))
  check('page alive', await until(async () => /^Vu /.test(await inside('document.getElementById("line").textContent') || ''), 2000))
  session.stop()

  // In turns: a real recording, written down by the stand-in, and its answer played by the capsule's page.
  session.about.engine = 'turns'
  session.toggle()
  check('turns: the microphone opens', await until(() => turns.doing === 'listening'), session.status)
  await wait(1500)
  if (turns.doing === 'listening') turns.write()   // as when they stop speaking
  check('turns: the sentence is recorded', await until(() => session.items.some(item => item.kind === 'you' && item.text === 'Ouvre Notes')), turns.doing)
  check('turns: the answer is said, and the microphone opens again', await until(() => turns.count >= 3 && turns.doing === 'listening'), `${turns.doing} ${turns.id}`)
  session.stop()

  // The bubble, over a window of theirs: two presses, a real recording between them, the answer in writing, the keyboard left where it is.
  const bubble = code => Promise.race([top.webContents.executeJavaScript(code).catch(() => null), wait(1000)])
  const theirs = new BrowserWindow({ width: 400, height: 300 })
  const focused = await until(() => theirs.isFocused(), 3000)  // not on a screen without a window manager
  behind.press()
  check('bubble listens', await until(() => bubble("Boolean(recorder) && recorder.state === 'recording'")), behind.text)
  await wait(1500)
  behind.press()
  const read = () => bubble('document.getElementById("text").textContent')
  await until(() => behind.phase === 'shown')
  const answer = await read()
  check('bubble answers what it recorded', Number((/^Entendu, (\d+) octets/.exec(answer) || [])[1]) > 400, answer)
  check('bubble alone on the screen', top.isVisible() && !capsule.isVisible(), JSON.stringify(top.getBounds()))
  check('bubble leaves the keyboard', !top.isFocused() && (theirs.isFocused() || !focused), `theirs: ${focused} → ${theirs.isFocused()}`)
  check('bubble closes its microphone', await bubble('recorder === null'))
  try { fs.writeFileSync(path.join(folder, 'bubble.png'), (await top.webContents.capturePage()).toPNG()) } catch (e) {}
  behind.close()
  check('bubble closed', !top.isVisible())
  theirs.destroy()

  // A second copy, started and gone: the first one still answers.
  const second = require('child_process').spawn(process.execPath, [...process.argv.slice(1).filter(a => !a.startsWith('--selftest=')), '--background'], { stdio: 'ignore' })
  const left = await Promise.race([new Promise(resolve => second.on('exit', () => resolve(true))), wait(20000)])
  if (!left) second.kill()
  const alive = await talk({ cmd: 'state' }).catch(e => ({ error: e.message }))
  check('second copy', left && alive.ok, left ? alive.error : 'still there after 20 s')
  report.ok = Object.entries(report.checks).every(([name, c]) => c.ok || name === 'screenshot')
  fs.writeFileSync(path.join(folder, 'report.json'), JSON.stringify(report, null, 1))
  return report.ok ? 0 : 1
}

// A second copy may still get this far before it quits: it must not take over the first one's link and shortcut.
if (alone) app.whenReady().then(() => {
  webSession.defaultSession.setPermissionRequestHandler((contents, permission, callback) => callback(permission === 'media'))
  webSession.defaultSession.setPermissionCheckHandler((contents, permission) => permission === 'media')
  start()
  // Asleep or locked, nobody is listening: the session ends (the voice is paid by the second, and the screen is gone).
  for (const event of ['suspend', 'lock-screen']) powerMonitor.on(event, () => { session.stop(); behind.close() })
})

app.on('window-all-closed', () => {})  // lives in the background, like the Mac app
app.on('before-quit', event => {  // while its windows are still there
  if (!session || brainGone) { quitting = true; return }
  event.preventDefault()
  if (quitting) return
  quitting = true
  session.stop()
  // Windows ends the brain with this app, and a voice nobody closed stays billed: it goes first.
  const late = new Promise(resolve => setTimeout(resolve, session.call ? 25000 : 1500))
  Promise.race([session.brain.stop(), late]).then(() => { brainGone = true; app.quit() })
})
app.on('will-quit', () => {
  globalShortcut.unregisterAll()
  if (link) link.stop()
})
