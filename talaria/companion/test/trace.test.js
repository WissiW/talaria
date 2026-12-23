'use strict'
const test = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const os = require('node:os')
const path = require('node:path')
const { covered, described, trace } = require('../lib/trace.js')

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

const SECRETS = JSON.parse(fs.readFileSync(path.join(__dirname, '..', '..', '..', 'tests', 'secrets.json'), 'utf8'))
const whole = text => [].concat(text).join('')   // some are in pieces: see tests/test_safety.py

test('no card, IBAN, key or password in the trace: the rule is blunter than the other two', () => {
  for (const [name, text] of SECRETS.cover) {
    if (name.startsWith('AWS secret') || name.startsWith('a card') && name.includes('shortened')) continue   // known only by its look; four figures short of a card
    const left = covered(whole(text))
    assert.match(left, /\[masqué\]/, name)
    assert.doesNotMatch(left, /4242|3000|7890|0044|Exemple|Invente|ExempleInvente/, name)
  }
  for (const line of ['JOURNAL 1766500000000 {"ok":true,"written":1}', 'MODÈLE t1 : 1er mot 1234 ms, fin 2345 ms (12345 jetons)', 'DÉLÉGATION dlg_01J8ZK3V5T9Q2W', 'CERVEAU t1 : click element=12 x=512 y=300',
    'DÉMARRAGE Talaria Live 0.17.1 (win32, Electron 39.2.0), raccourci Control+Space', 'DEMANDE écrite : « appelle le 06 12 34 56 78 avant 14:35 le 22/12/2026 »', 'JOURNAL talaria_1766500000000',
    'Mot de passe : obligatoire', 'CERVEAU t1 : click label=Basic Authentication', 'Ton rendez-vous est le 22 décembre à 14 h 30, au 12 rue de l’Exemple, 75000 Paris.']) assert.equal(covered(line), line)
})

test('a line is covered before it is cut, and again as it is written', () => {
  assert.equal(described({ label: 'x'.repeat(280) + ' 4242 4242 4242 4242' }).slice(0, 300), `label=${'x'.repeat(280)} [masqué]`)
  const at = folder()
  const log = trace(at)
  log('ERREUR « le compte FR76 3000 6000 0112 3456 7890 189 est refusé »')
  log('ERREUR « fr7630006000011234567890189 »')
  assert.match(fs.readFileSync(path.join(at, 'trace.log'), 'utf8'), /ERREUR « le compte \[masqué\] est refusé »[^]*ERREUR « \[masqué\] »/)
  // Where main.js cuts a text itself, it covers it first.
  for (const cut of fs.readFileSync(path.join(__dirname, '..', 'main.js'), 'utf8').matchAll(/log\(.*?\.slice\(0, [23]00\)/g)) assert.match(cut[0], /covered\(|described\(/)
})
