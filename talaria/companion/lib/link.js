'use strict'
// The control link the plugin uses (its page in Hermes, talaria_do): one JSON line in, one JSON line out; "watch"
// keeps the connection and gets the state each time it changes. Same protocol as the Mac app.
// Linux, macOS: a Unix socket only this user can open. Windows: 127.0.0.1 on a free port, with a random token
// written in a file of the user's own folder (see talaria/link.py).

const crypto = require('crypto')
const fs = require('fs')
const net = require('net')
const os = require('os')
const path = require('path')

/** Git Bash's "/c/Users/a" is "C:\\Users\\a" for Windows, which reads it as is as "C:\\c\\Users\\a". */
function windowsPath (value) {
  const match = /^\/(?:cygdrive\/)?([a-zA-Z])(?:\/(.*))?$/.exec(value || '')
  return match ? `${match[1].toUpperCase()}:\\${(match[2] || '').replace(/\//g, '\\')}` : value
}

function supportDir (platform = process.platform, env = process.env) {
  if (env.TALARIA_HOME) return env.TALARIA_HOME  // tests: never the folder of the app in use
  if (platform === 'darwin') return path.join(os.homedir(), 'Library', 'Application Support', 'Talaria')
  if (platform === 'win32') return path.win32.join(windowsPath(env.APPDATA) || path.win32.join(os.homedir(), 'AppData', 'Roaming'), 'Talaria')
  return path.join(env.XDG_DATA_HOME || path.join(os.homedir(), '.local', 'share'), 'Talaria')
}

/** The profile of Hermes this app belongs to, noted by the install ({ home, key, name, first }, see talaria/link.py). Read once, as
 *  the app starts: it stays with the profile of its brain. */
function readOrigin (folder = supportDir()) {
  try { return JSON.parse(fs.readFileSync(path.join(folder, 'origin.json'), 'utf8')) } catch (e) { return {} }
}

class Link {
  constructor (handle, { folder = path.join(supportDir(), 'link'), platform = process.platform, log = () => {}, origin = {} } = {}) {
    this.handle = handle      // (command, request) -> answer (object, or a Promise of one)
    this.folder = folder
    this.platform = platform
    this.log = log
    this.origin = origin
    this.watchers = new Set()
    this.last = ''
    this.server = null
    this.token = ''
  }

  start (state) {
    this.state = state        // () -> snapshot
    fs.mkdirSync(this.folder, { recursive: true, mode: 0o700 })
    try { fs.chmodSync(this.folder, 0o700) } catch (e) {}
    this.server = net.createServer(socket => this.serve(socket))
    this.server.on('error', e => this.log('link: ' + e.message))
    if (this.platform === 'win32') {
      this.token = crypto.randomBytes(24).toString('hex')
      this.server.listen(0, '127.0.0.1', () => {
        const file = path.join(this.folder, 'control.json')
        fs.writeFileSync(file, JSON.stringify({ port: this.server.address().port, token: this.token, pid: process.pid }), { mode: 0o600 })
      })
    } else {
      const file = path.join(this.folder, 'control.sock')
      try { fs.unlinkSync(file) } catch (e) {}
      // The folder is the user's alone (0700): no process-wide umask, which would touch every other file made meanwhile.
      this.server.listen(file, () => { try { fs.chmodSync(file, 0o600) } catch (e) {} })
    }
  }

  stop () {
    if (!this.server) return
    this.server.close()
    const file = path.join(this.folder, this.platform === 'win32' ? 'control.json' : 'control.sock')
    try { fs.unlinkSync(file) } catch (e) {}
  }

  serve (socket) {
    let buffer = ''
    socket.setEncoding('utf8')
    socket.on('error', () => this.watchers.delete(socket))
    socket.on('close', () => this.watchers.delete(socket))
    socket.on('data', async chunk => {
      buffer += chunk
      if (buffer.length > 65536) { socket.destroy(); return }
      let end
      while ((end = buffer.indexOf('\n')) >= 0) {
        const line = buffer.slice(0, end)
        buffer = buffer.slice(end + 1)
        let request
        try { request = JSON.parse(line) } catch (e) { socket.destroy(); return }
        if (!request || typeof request.cmd !== 'string') { socket.destroy(); return }
        if (this.platform === 'win32' && !safeEqual(String(request.token || ''), this.token)) { socket.destroy(); return }
        if (this.origin.key && request.profile !== this.origin.key && request.cmd !== 'quit') {
          // Another profile of Hermes: it may only know whether the app is in use, and close it, to attach it to itself.
          if (request.cmd === 'watch') { socket.destroy(); return }
          const { phase, busy } = this.state()
          socket.write(JSON.stringify({ ok: false, error: 'other_profile', busy: phase !== 'idle' || Boolean(busy) }) + '\n')
          continue
        }
        if (request.cmd === 'watch') {
          this.watchers.add(socket)
          socket.write(JSON.stringify(this.state()) + '\n')
          continue
        }
        let answer
        try { answer = await this.handle(request.cmd, request) } catch (e) { answer = { ok: false, error: String(e.message || e) } }
        if (!socket.destroyed) socket.write(JSON.stringify(answer || { ok: false }) + '\n')
      }
    })
  }

  publish () {
    const state = JSON.stringify(this.state())
    if (state === this.last) return
    this.last = state
    for (const socket of this.watchers) {
      if (!socket.write(state + '\n')) { /* slow reader: dropped below if it closes */ }
    }
  }
}

function safeEqual (a, b) {
  const x = Buffer.from(a)
  const y = Buffer.from(b)
  return x.length === y.length && x.length > 0 && crypto.timingSafeEqual(x, y)
}

module.exports = { Link, readOrigin, supportDir, windowsPath }
