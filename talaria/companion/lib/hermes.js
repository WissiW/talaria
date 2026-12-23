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

/** `hermes <args>`: its last JSON line, or null. */
function run (hermes, args, { timeout = 40000, input = null } = {}) {
  return new Promise(resolve => {
    let child
    try {
      child = spawn(hermes, args, { stdio: ['pipe', 'pipe', 'ignore'], ...hidden(hermes) })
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
  constructor (hermes, { onMessage, onExit, log = () => {} }) {
    this.hermes = hermes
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
      const [file, ...args] = Array.isArray(this.hermes) ? this.hermes : [this.hermes, 'talaria', 'brain', '--drive']
      // A launcher that moved: run by the shell, it would only end with code 1.
      if (/\.(cmd|bat)$/i.test(file) && path.isAbsolute(file) && !fs.existsSync(file)) { refused(L('noHermes')); return }
      const env = Array.isArray(this.hermes) ? { ...process.env, ELECTRON_RUN_AS_NODE: '1' } : process.env
      child = spawn(file, args, { stdio: ['pipe', 'pipe', 'pipe'], env, ...hidden(file) })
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

/** Sessions kept on this computer, the same files as the Mac app (Talaria/history/<id>.json). */
class History {
  constructor (folder) { this.folder = folder }

  save (session) {
    if (!/^\d{1,20}$/.test(session.id)) return
    fs.mkdirSync(this.folder, { recursive: true })
    const file = path.join(this.folder, session.id + '.json')
    fs.writeFileSync(file + '.tmp', JSON.stringify(session), { mode: 0o600 })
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
        const first = (session.items || []).find(i => i.kind === 'you')
        return { id: session.id, at: session.at, ended_at: session.ended_at, title: first ? first.text.slice(0, 80) : '',
          requests: (session.items || []).filter(i => i.kind === 'you').length }
      } catch (e) { return null }
    }).filter(Boolean)
  }

  read (id) {
    if (!/^\d{1,20}$/.test(String(id))) return null
    try { return JSON.parse(fs.readFileSync(path.join(this.folder, id + '.json'), 'utf8')) } catch (e) { return null }
  }

  /** A session, or 'all', and the trace: it holds what was written, of every session. */
  forget (id) {
    if (id !== 'all' && !/^\d{1,20}$/.test(String(id))) return
    let names = []
    try { names = fs.readdirSync(this.folder).filter(n => /^\d+\./.test(n) && (id === 'all' || n.startsWith(id + '.'))) } catch (e) {}
    for (const file of [...names, '../trace.log', '../trace.log.1']) {
      try { fs.unlinkSync(path.join(this.folder, file)) } catch (e) {}
    }
  }
}

module.exports = { Brain, History, run, lastJSON }
