'use strict'
// What a user sends with a bug: what was done and when, never what was typed. The Mac's Trace.swift, line for line.

const fs = require('fs')
const path = require('path')

const MOST = 1_000_000
const WITH_ITS_TEXTS = /^\S+ \S+ (?:(?:CERVEAU|GEMINI) .* : (?:\w+ )?\{"|DEMANDE écrite : «|FIN .* : «)/m   // as 0.17 and before wrote them
const ADDRESS = /\b(https?|wss?):\/\/(?:[^\s/?#@"'»]*@)?([^\s/?#"'»]+)[^\s"'»]*/gi
const KEY = /\bBearer\s+\S+|\b(?:sk-[\w-]{12,}|AIza[\w-]{16,}|AQ\.[\w.-]{16,}|eyJ[\w.-]{20,})/g
const WORDS = ['text', 'task', 'request', 'about', 'to', 'value']

/** What is typed, asked or answered: how long it is, never what it says. */
const size = text => `<${String(text ?? '').length} car.>`

/** An action's arguments, without what it types or hands on, for whom, or where it browses in full. */
function described (args) {
  return Object.entries(args || {}).filter(([key]) => !key.startsWith('_')).sort(([a], [b]) => a < b ? -1 : 1).map(([key, value]) => {
    if (WORDS.includes(key) || key === 'label' && args._text) return `${key}=${size(value)}`
    if (key === 'url') return `url=${/^[/\\]*(?:[^/@?#]*@)?([^/\\?#:]+)/.exec(String(value).replace(/^https?:/i, ''))?.[1] || '?'}`
    return `${key}=${typeof value === 'object' ? JSON.stringify(value) : value}`
  }).join(' ')
}

/** Writes one line at a time, an address by its site and no key, in the folder's trace.log, a file of the user's alone; past a megabyte it becomes the previous one. */
function trace (folder) {
  const file = path.join(folder, 'trace.log')
  let known = false
  return line => {
    try {
      fs.mkdirSync(folder, { recursive: true })
      if (!known && fs.existsSync(file)) {   // one left by an older version
        if (WITH_ITS_TEXTS.test(fs.readFileSync(file, 'utf8'))) fs.unlinkSync(file); else fs.chmodSync(file, 0o600)
      }
      known = true
      if (fs.existsSync(file) && fs.statSync(file).size > MOST) fs.renameSync(file, file + '.1')
      const d = new Date()
      const two = n => String(n).padStart(2, '0')
      const stamp = `${d.getFullYear()}-${two(d.getMonth() + 1)}-${two(d.getDate())} ${two(d.getHours())}:${two(d.getMinutes())}:${two(d.getSeconds())}.${String(d.getMilliseconds()).padStart(3, '0')}`
      fs.appendFileSync(file, `${stamp} ${String(line).replace(/\n/g, ' ').replace(ADDRESS, '$1://$2').replace(KEY, '[redacted]')}\n`, { mode: 0o600 })
    } catch (e) {}
  }
}

module.exports = { described, size, trace }
