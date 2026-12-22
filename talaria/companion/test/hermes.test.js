'use strict'
const test = require('node:test')
const assert = require('node:assert')
const fs = require('fs')
const os = require('os')
const path = require('path')
const { Brain } = require('../lib/hermes')
const { L } = require('../lib/words')

/** How a brain started this way ends: what onExit gets, and the lines of the trace. */
function ending (command) {
  const lines = []
  return new Promise(resolve => {
    new Brain(command, { onMessage () {}, onExit: reason => resolve({ reason, trace: lines.join('\n') }), log: line => lines.push(line) }).start()
  })
}

test('a brain that Hermes cannot start says why, not only its code', async () => {
  const folder = fs.mkdtempSync(path.join(os.tmpdir(), 'talaria-'))
  const script = path.join(folder, 'brain.js')
  fs.writeFileSync(script, "process.stderr.write('usage: hermes [-h]\\nhermes: error: invalid choice: \\'talaria\\'\\n'); process.exitCode = 2")
  const { reason, trace } = await ending([process.execPath, script])
  assert.match(reason, /invalid choice: 'talaria'/)
  assert.match(trace, /usage: hermes/, 'the trace keeps all of it')
  fs.writeFileSync(script, 'process.exitCode = 3')
  assert.match((await ending([process.execPath, script])).reason, /3/)
  fs.rmSync(folder, { recursive: true })
})

test('Hermes moved or gone: the sentence that says what to do, never « spawn ENOENT »', async () => {
  assert.equal((await ending(['talaria-no-such-command'])).reason, L('noHermes'))
  assert.equal((await ending(path.join(os.tmpdir(), 'no-such-folder', 'hermes.cmd'))).reason, L('noHermes'))
})

test('a brain that cannot start is told once its start is over: whoever asked for it is ready to hear it', () => {
  let told = false
  new Brain(path.join(os.tmpdir(), 'no-such-folder', 'hermes.cmd'), { onMessage () {}, onExit: () => { told = true } }).start()
  assert.equal(told, false)
})
