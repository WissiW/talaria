'use strict'
// What a user sends with a bug: what was done and when, never what was typed. The Mac's Trace.swift, line for line.

const fs = require('fs')
const path = require('path')

const MOST = 1_000_000
const WITH_ITS_TEXTS = /^\S+ \S+ (?:CERVEAU|GEMINI) .* : (?:\w+ )?\{"/m   // the arguments whole, as 0.17 and before wrote them

/** An action's arguments, without what it types or hands on, or where it browses in full. */
function described (args) {
  return Object.entries(args || {}).filter(([key]) => !key.startsWith('_')).sort(([a], [b]) => a < b ? -1 : 1).map(([key, value]) => {
    if (key === 'text' || key === 'task') return `${key}=<${String(value).length} car.>`
    if (key === 'url') return `url=${/^[/\\]*(?:[^/@?#]*@)?([^/\\?#:]+)/.exec(String(value).replace(/^https?:/i, ''))?.[1] || '?'}`
    return `${key}=${typeof value === 'object' ? JSON.stringify(value) : value}`
  }).join(' ')
}

/** Writes one line at a time in the folder's trace.log, a file of the user's alone; past a megabyte it becomes the previous one. */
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
      fs.appendFileSync(file, `${stamp} ${String(line).replace(/\n/g, ' ')}\n`, { mode: 0o600 })
    } catch (e) {}
  }
}

module.exports = { described, trace }
