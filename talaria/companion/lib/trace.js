'use strict'
// What a user sends with a bug: what was done and when, never what was typed. The Mac's Trace.swift, line for line.

const fs = require('fs')
const path = require('path')

const MOST = 1_000_000
const WITH_ITS_TEXTS = /^\S+ \S+ (?:(?:CERVEAU|GEMINI) .* : (?:\w+ )?\{"|DEMANDE écrite : «|FIN .* : «)/m   // as 0.17 and before wrote them
const ADDRESS = /\b(https?|wss?):\/\/(?:[^\s/?#@"'»]*@)?([^\s/?#"'»]+)[^\s"'»]*/gi
const WORDS = ['text', 'task', 'request', 'about', 'to', 'value']

/** What is typed, asked or answered: how long it is, never what it says. */
const size = text => `<${String(text ?? '').length} car.>`

// Cards, IBANs, keys and passwords: blunter than safety.cover. A cover too many costs nothing in a log.
const GAP = '[\\s._\\u00b7\\u200b\\u200e\\u2060\\u2010-\\u2015\\u2212-]{0,3}'
const HIDE = [
  new RegExp(`(?:(?<![A-Za-z0-9])|(?<=IBAN))[A-Z]{2}\\d{2}(?:${GAP}[A-Z0-9]){8,}|(?<![A-Za-z0-9])(?:\\d(?:${GAP}\\d){13,}|4\\d{12}(?!\\d))`, 'g'),
  /(?<![A-Za-z0-9])(?=(?:[a-z]*\d){10})[a-z]{2}\d{2}[a-z0-9]{8,}/g,   // an IBAN as it is typed
  /(?<![A-Za-z0-9])(?:(?:sk[-_]|rk_|gh[a-z]_|github_pat_|glpat-|xox|AKIA|ASIA|AIza|ya29|eyJ|hf_|npm_|pypi-|gsk_|GOCSPX|shpat_|whsec_|xkeysib-|SG\.|AQ\.)(?=\S*\d)\S{8,}|\d{8,10}:AA[\w-]{30,})|\bBearer\s+\S+|\b(?:sk-[\w-]{12,}|AIza[\w-]{16,}|AQ\.[\w.-]{16,}|eyJ[\w.-]{20,})/g,
  /(?<=[Bb]earer )[\w\-.=+/]{16,}|(?<=[Bb]asic )(?![A-Z]?[a-z]+(?:\/[A-Z]?[a-z]+)*(?![A-Za-z0-9+/=]))[A-Za-z0-9+/]{12,}={0,2}|(?<=:\/\/)[^/\s:@]+:[^/\s@]+(?=@)|(?<=hooks\.slack\.com\/services\/)[^\s"'«»]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY-----[^]*/g,
  /(?<=(?:secret|token|key(?:_base|_id)?|cl[ée] api|clave api|api-schl[üu]ssel)["'»]?\s*[:=]\s*["'«]?)(?=[^\s"'«»]*\d)[^\s"'«»]{16,}/gi,
  /(?<=(?:mot de passe|\bmdp|pass(?:word|wd|phrase|wort)|(?:\b|_)pass(?=\s*=)|\bpwd|contrase[ñn]a|kennwort)[^:=\n]{0,20}[:=]\s*["'«]?)(?=[^\s"'«»]*[^\p{L}_'’.,…•●*\s"«»-])[^\s"'«»]{4,}/giu
]

/** The text with « [masqué] » in place of each of them: before any cut, which would leave half a number that no rule knows. */
function covered (text) {
  return HIDE.reduce((left, rule) => left.replace(rule, '[masqué]'), String(text))
}

/** An action's arguments, without what it types or hands on, for whom, or where it browses in full. */
function described (args) {
  return covered(Object.entries(args || {}).filter(([key]) => !key.startsWith('_')).sort(([a], [b]) => a < b ? -1 : 1).map(([key, value]) => {
    if (WORDS.includes(key) || key === 'label' && args._text) return `${key}=${size(value)}`
    if (key === 'url') return `url=${/^[/\\]*(?:[^/@?#]*@)?([^/\\?#:]+)/.exec(String(value).replace(/^https?:/i, ''))?.[1] || '?'}`
    return `${key}=${typeof value === 'object' ? JSON.stringify(value) : value}`
  }).join(' '))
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
      fs.appendFileSync(file, `${stamp} ${covered(String(line).replace(ADDRESS, '$1://$2')).replace(/\n/g, ' ')}\n`, { mode: 0o600 })
    } catch (e) {}
  }
}

module.exports = { covered, described, size, trace }
