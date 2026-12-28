'use strict'
// Talaria's part of Hermes, from the companion: the brain process and the few one-shot commands.

const { spawn } = require('child_process')
const fs = require('fs')
const path = require('path')
const { L } = require('./words')

function lastJSON (output) {
  const lines = String(output || '').split('\n').reverse()
  for (const line of lines) {
    const text = line.trim()
    if (text.startsWith('{')) {
      try { return JSON.parse(text) } catch (e) {}
    }
  }
  return null
}

function hidden (hermes = '') {
  if (process.platform !== 'win32') return {}
  // A .cmd launcher only runs through the shell; the arguments here are fixed words, never user text.
  return { windowsHide: true, ...(/\.(cmd|bat)$/i.test(hermes) ? { shell: true } : {}) }
}

/** Every `hermes` this app starts: that of the profile it belongs to (link.js, readOrigin), by its name: without one, Hermes follows
 *  the profile last chosen with `hermes profile use`. */
function startHermes (hermes, args, { home, name }, stdio) {
  const named = /^[a-z0-9][a-z0-9_-]{0,63}$/.test(name || '') ? ['-p', name] : []
  return spawn(hermes, [...named, ...args], { stdio, env: home ? { ...process.env, HERMES_HOME: home } : process.env, ...hidden(hermes) })
}

/** `hermes <args>`: its last JSON line, or null. */
function run (hermes, args, { timeout = 40000, input = null, origin = {} } = {}) {
  return new Promise(resolve => {
    let child
    try {
      child = startHermes(hermes, args, origin, ['pipe', 'pipe', 'ignore'])
    } catch (e) { resolve(null); return }
    let out = ''
    const timer = setTimeout(() => { try { child.kill() } catch (e) {} }, timeout)
    child.stdout.on('data', chunk => { out += chunk })
    child.on('error', () => { clearTimeout(timer); resolve(null) })
    child.on('close', () => { clearTimeout(timer); resolve(lastJSON(out)) })
    if (input !== null) child.stdin.end(input)
    else child.stdin.end()
  })
}

/** `hermes talaria brain --drive`, JSON lines both ways. */
class Brain {
  constructor (hermes, { onMessage, onExit, log = () => {}, origin = {} }) {
    this.hermes = hermes
    this.origin = origin
    this.onMessage = onMessage
    this.onExit = onExit
    this.log = log
    this.child = null
    this.buffer = ''
    this.stopping = false
    this.ended = Promise.resolve()   // the brains stopped so far are gone
  }

  running () { return this.child !== null }

  start () {
    if (this.child) return
    this.stopping = false
    // Told once start() is over: whoever asked for the brain is then ready to hear it.
    const refused = reason => setImmediate(() => this.onExit(reason))
    let child
    try {
      const { home, name } = this.origin
      if (home && !fs.existsSync(home)) { refused(L('noProfile', name || home)); return }
      const stdio = ['pipe', 'pipe', 'pipe']
      if (Array.isArray(this.hermes)) {   // the tests' own
        child = spawn(this.hermes[0], this.hermes.slice(1), { stdio, env: { ...process.env, ELECTRON_RUN_AS_NODE: '1' }, ...hidden() })
      } else {
        // A launcher that moved: run by the shell, it would only end with code 1.
        if (/\.(cmd|bat)$/i.test(this.hermes) && path.isAbsolute(this.hermes) && !fs.existsSync(this.hermes)) { refused(L('noHermes')); return }
        child = startHermes(this.hermes, ['talaria', 'brain', '--drive'], this.origin, stdio)
      }
    } catch (e) {
      refused(L('brainError', String(e.message || e)))
      return
    }
    this.child = child
    child.stdin.on('error', () => {})  // it died while being written to: onExit tells it
    let errors = ''
    child.stdout.setEncoding('utf8')
    child.stdout.on('data', chunk => {
      this.buffer += chunk
      let end
      while ((end = this.buffer.indexOf('\n')) >= 0) {
        const line = this.buffer.slice(0, end).trim()
        this.buffer = this.buffer.slice(end + 1)
        if (!line.startsWith('{')) continue
        try { this.onMessage(JSON.parse(line)) } catch (e) {
          this.log('brain line: ' + (e instanceof SyntaxError ? `${line.length} characters, unreadable` : e.message))   // that error quotes them
        }
      }
    })
    child.stderr.setEncoding('utf8')
    child.stderr.on('data', chunk => { errors = (errors + chunk).slice(-2000) })
    const gone = reason => {
      if (this.child !== child) return
      this.child = null
      this.buffer = ''
      if (this.stopping) return
      if (errors.trim()) this.log('brain stderr: ' + errors.trim())
      this.onExit(reason)
    }
    const ended = code => gone(L('brainError', errors.trim().split('\n').pop().slice(0, 200) || (code ? `code ${code}` : L('stopped'))))
    child.on('error', e => gone(e.code === 'ENOENT' ? L('noHermes') : L('brainError', String(e.message || e))))
    child.on('close', ended)  // its last words are read by then
    child.on('exit', code => setTimeout(ended, 500, code))  // unless something it started still holds its output
  }

  send (message) {
    if (!this.child) return false
    try { this.child.stdin.write(JSON.stringify(message) + '\n'); return true } catch (e) { return false }
  }

  /** Resolved once it is gone. It may first have a voice to close, billed until then: Hermes gives up on that by itself. */
  stop () {
    if (!this.child) return this.ended
    this.stopping = true
    this.send({ type: 'quit' })
    const child = this.child
    this.child = null
    const late = setTimeout(() => { try { child.kill() } catch (e) {} }, 45000)
    const over = new Promise(resolve => { for (const event of ['exit', 'error']) child.once(event, resolve) })
    this.ended = Promise.all([this.ended, over.then(() => clearTimeout(late))])
    return this.ended
  }
}

/** Sessions kept on this computer, the same files as the Mac app (Talaria/history/<id>.json): those of the app's profile only. */
class History {
  constructor (folder, origin = {}) { this.folder = folder; this.origin = origin }

  /** This session is the app's profile's. One that names none is from before they did: the first profile's. */
  owns (session) {
    const { key, first } = this.origin
    return !key || (session.profile || first || key) === key
  }

  save (session) {
    if (!/^\d{1,20}$/.test(session.id)) return
    fs.mkdirSync(this.folder, { recursive: true })
    const file = path.join(this.folder, session.id + '.json')
    fs.writeFileSync(file + '.tmp', JSON.stringify({ ...session, profile: this.origin.key }), { mode: 0o600 })
    fs.renameSync(file + '.tmp', file)
    const names = fs.readdirSync(this.folder).filter(n => /^\d+\.json$/.test(n)).sort()
    for (const name of names.slice(0, Math.max(0, names.length - 200))) {
      try { fs.unlinkSync(path.join(this.folder, name)) } catch (e) {}
    }
  }

  list () {
    let names = []
    try { names = fs.readdirSync(this.folder).filter(n => /^\d+\.json$/.test(n)).sort().reverse() } catch (e) {}
    return names.slice(0, 200).map(name => {
      try {
        const session = JSON.parse(fs.readFileSync(path.join(this.folder, name), 'utf8'))
        if (!this.owns(session)) return null
        const first = (session.items || []).find(i => i.kind === 'you')
        return { id: session.id, at: session.at, ended_at: session.ended_at, title: first ? first.text.slice(0, 80) : '',
          requests: (session.items || []).filter(i => i.kind === 'you').length }
      } catch (e) { return null }
    }).filter(Boolean)
  }

  read (id) {
    if (!/^\d{1,20}$/.test(String(id))) return null
    try {
      const session = JSON.parse(fs.readFileSync(path.join(this.folder, id + '.json'), 'utf8'))
      return this.owns(session) ? session : null
    } catch (e) { return null }
  }

  /** A session, or 'all', and the trace: it holds what was written, of every session. */
  forget (id) {
    if (id !== 'all' && !/^\d{1,20}$/.test(String(id))) return
    const mine = name => {
      try { return this.owns(JSON.parse(fs.readFileSync(path.join(this.folder, name.split('.')[0] + '.json'), 'utf8'))) } catch (e) { return true }
    }
    let names = []
    try { names = fs.readdirSync(this.folder).filter(n => /^\d+\./.test(n) && (id === 'all' || n.startsWith(id + '.')) && mine(n)) } catch (e) {}
    for (const file of [...names, '../trace.log', '../trace.log.1']) {
      try { fs.unlinkSync(path.join(this.folder, file)) } catch (e) {}
    }
  }
}

module.exports = { Brain, History, run, lastJSON }
