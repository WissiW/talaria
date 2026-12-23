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

test('a line of the brain cut half way is not quoted in the trace', async () => {
  const { trace } = await ending([process.execPath, '-e', 'console.log(\'{"text": MIRABELLE}\')'])
  assert.match(trace, /brain line: /)
  assert.doesNotMatch(trace, /MIRABELLE/)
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

test('a brain that dies while it is written to is told once, and nothing is thrown', async () => {
  const told = []
  const thrown = []
  const hear = e => thrown.push(e.code)
  process.on('uncaughtException', hear)
  await new Promise(resolve => {
    const brain = new Brain([process.execPath, '-e', 'require("fs").closeSync(0); console.log("{}"); setTimeout(() => {}, 300)'],
      { onMessage: () => { for (let i = 0; i < 5; i++) brain.send({ type: 'snap', image: 'x'.repeat(300000) }) }, onExit: reason => { told.push(reason); resolve() } })
    brain.start()
  })
  await new Promise(resolve => setTimeout(resolve, 700))  // a second word would come within 0.5 s
  process.off('uncaughtException', hear)
  assert.deepEqual(thrown, [], 'the app would open an error window')
  assert.equal(told.length, 1)
})
