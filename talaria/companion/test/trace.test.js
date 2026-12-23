'use strict'
const test = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const os = require('node:os')
const path = require('node:path')
const { described, trace } = require('../lib/trace.js')

const folder = () => path.join(fs.mkdtempSync(path.join(os.tmpdir(), 'talaria-')), 'live')

test('the trace says what was done, never what was typed nor a whole address', () => {
  assert.equal(described({ label: 'Message', text: 'Je suis malade demain', submit: true }), 'label=Message submit=true text=<21 car.>')
  assert.equal(described({ url: 'https://verif.example/?code=KX-4821&mail=lea' }), 'url=verif.example')
  assert.equal(described({ url: 'verif.example/?code=KX-4821' }), 'url=verif.example')
  assert.equal(described({ url: 'https://' }), 'url=?')
  assert.equal(described({ task: 'Envoie le contrat à Paul' }), 'task=<24 car.>')
  assert.equal(described({ element: 3, label: 'Je suis malade demain', _text: true }), 'element=3 label=<21 car.>')
  assert.equal(described({ keys: 'ctrl+l', _mark: { show: 'verif.example/?code=KX-4821' } }), 'keys=ctrl+l')
  assert.doesNotMatch(fs.readFileSync(path.join(__dirname, '..', 'main.js'), 'utf8'), /log\(.*JSON\.stringify\([^)]*args/)
})

test('the trace is the user’s alone, and does not grow for ever', () => {
  const at = folder()
  const file = path.join(at, 'trace.log')
  const write = trace(at)
  write('une ligne')
  if (process.platform !== 'win32') assert.equal(fs.statSync(file).mode & 0o777, 0o600)
  fs.writeFileSync(file, 'x'.repeat(1_000_001))
  write('la suivante')
  write('encore une')
  assert.match(fs.readFileSync(file, 'utf8'), /^\S+ \S+ la suivante\n\S+ \S+ encore une\n$/)
  assert.equal(fs.statSync(file + '.1').size, 1_000_001)
})

test('a trace left by an older version, with the texts it typed, goes; any other stays', () => {
  const at = folder()
  const file = path.join(at, 'trace.log')
  fs.mkdirSync(at)
  fs.writeFileSync(file, '2026-12-20 10:00:00.000 CERVEAU t1 : type_text {"label":"Message","text":"Je suis malade"}\n', { mode: 0o644 })
  trace(at)('DÉMARRAGE')
  assert.match(fs.readFileSync(file, 'utf8'), /^\S+ \S+ DÉMARRAGE\n$/)
  if (process.platform !== 'win32') assert.equal(fs.statSync(file).mode & 0o777, 0o600)
  trace(at)('DÉMARRAGE')
  assert.equal(fs.readFileSync(file, 'utf8').split('\n').length, 3)
  for (const line of ['DEMANDE écrite : « Écris à Léa »', 'FIN typed-1 : « C’est écrit. »']) {
    fs.writeFileSync(file, `2026-12-22 10:00:00.000 ${line}\n`)
    trace(at)('DÉMARRAGE')
    assert.match(fs.readFileSync(file, 'utf8'), /^\S+ \S+ DÉMARRAGE\n$/, line)
  }
})
