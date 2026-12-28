'use strict'
const test = require('node:test')
const assert = require('node:assert')
const fs = require('fs')
const os = require('os')
const path = require('path')
const net = require('net')
const { Brain, History, run } = require('../lib/hermes')
const { Link, readOrigin } = require('../lib/link')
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

test('stopped, the brain has the time to close the voice; the app knows when it is gone', async t => {
  const folder = fs.mkdtempSync(path.join(os.tmpdir(), 'talaria-'))
  t.after(() => fs.rmSync(folder, { recursive: true }))
  const mark = path.join(folder, 'closed')
  const slow = `require('readline').createInterface({ input: process.stdin }).on('line', line => { if (JSON.parse(line).type === 'quit') setTimeout(() => { require('fs').writeFileSync(${JSON.stringify(mark)}, ''); process.exit(0) }, 1900) })
    console.log('{}')`
  const told = []
  const brain = new Brain([process.execPath, '-e', slow], { onMessage () {}, onExit: reason => told.push(reason) })
  await new Promise(resolve => { brain.onMessage = resolve; brain.start() })
  await brain.stop()
  assert.ok(fs.existsSync(mark), 'killed before it had closed the voice, which stays billed')
  assert.equal(brain.running(), false)
  await brain.stop()   // nothing left to stop: at once
  assert.deepEqual(told, [], 'stopped on purpose: nothing to say')
})

/** A folder of its own, with a `hermes` that only says how it was started. */
function profiles (t) {
  const folder = fs.mkdtempSync(path.join(os.tmpdir(), 'talaria-'))
  t.after(() => fs.rmSync(folder, { recursive: true }))
  const script = path.join(folder, 'hermes.js'), windows = process.platform === 'win32'
  const hermes = path.join(folder, windows ? 'hermes.cmd' : 'hermes')
  fs.writeFileSync(script, 'console.log(JSON.stringify({ said: process.argv.slice(2), home: process.env.HERMES_HOME }))')
  fs.writeFileSync(hermes, windows ? `@"${process.execPath}" "${script}" %*` : `#!/bin/sh\nexec "${process.execPath}" "${script}" "$@"`, { mode: 0o755 })
  return { folder, hermes, origin: { home: folder, key: 'A', name: 'work', first: 'A' } }
}

test('whatever the app asks of Hermes, it asks of its own profile', async t => {
  const { folder, hermes, origin } = profiles(t)
  assert.deepEqual(await run(hermes, ['talaria', 'token'], { origin }), { said: ['-p', 'work', 'talaria', 'token'], home: folder })
  const brain = await new Promise(resolve => new Brain(hermes, { onMessage: resolve, onExit () {}, origin }).start())
  assert.deepEqual(brain, { said: ['-p', 'work', 'talaria', 'brain', '--drive'], home: folder })
  for (const name of ['--yolo', 'a b', 'x\n', '', undefined]) {   // none of Hermes's: its folder says it all the same
    assert.deepEqual(await run(hermes, ['talaria'], { origin: { ...origin, name } }), { said: ['talaria'], home: folder })
  }
  assert.deepEqual((await run(hermes, ['talaria'])).said, ['talaria'], 'nobody noted one')
})

test('no other line starts Hermes', () => {
  const app = path.join(__dirname, '..')
  const files = ['main.js', ...fs.readdirSync(path.join(app, 'lib')).map(name => path.join('lib', name))].filter(name => name.endsWith('.js'))
  const starts = files.flatMap(name => [...fs.readFileSync(path.join(app, name), 'utf8').matchAll(/\b(?:spawn|execFile|fork)(?:Sync)?\(([\w.]+)|child_process'\)\.exec/g)])
  assert.deepEqual(starts.map(found => found[1]).sort(), ['hermes', 'process.execPath', 'this.hermes'],
    'startHermes, the second copy of the self-test, and the brain that stands in for the tests')
})

test('its profile was deleted: one sentence says so, and what to do', async t => {
  const { folder, hermes, origin } = profiles(t)
  const said = await new Promise(resolve => new Brain(hermes, { onMessage () {}, onExit: resolve, origin: { ...origin, home: path.join(folder, 'gone') } }).start())
  assert.equal(said, L('noProfile', 'work'))
})

test('the link answers its own profile; another one only learns whether the app is in use, and may close it', async t => {
  const { folder, origin } = profiles(t)
  const asked = [], state = { phase: 'live', items: ['SECRET'] }
  const link = new Link(async cmd => { asked.push(cmd); return { ok: true, state } }, { folder, platform: 'win32', origin })
  link.start(() => state)
  t.after(() => link.stop())
  const file = path.join(folder, 'control.json')
  while (!fs.existsSync(file)) await new Promise(resolve => setTimeout(resolve, 5))
  const { port, token } = JSON.parse(fs.readFileSync(file, 'utf8'))
  const ask = request => new Promise(resolve => {
    let said = ''
    const socket = net.connect(port, '127.0.0.1', () => socket.write(JSON.stringify({ token, ...request }) + '\n')).setEncoding('utf8')
    socket.on('data', chunk => { said += chunk; if (said.endsWith('\n')) socket.end() }).on('error', () => {}).on('close', () => resolve(said ? JSON.parse(said) : null))
  })
  const refused = busy => ({ ok: false, error: 'other_profile', busy })
  for (const request of [{ cmd: 'state', profile: 'B' }, { cmd: 'history', profile: 'B' }, { cmd: 'start' }]) assert.deepEqual(await ask(request), refused(true))
  assert.equal(await ask({ cmd: 'watch', profile: 'B' }), null)
  state.phase = 'idle'
  assert.deepEqual(await ask({ cmd: 'state', profile: 'B' }), refused(false))
  assert.deepEqual(asked, [])
  assert.equal((await ask({ cmd: 'quit', profile: 'B' })).ok, true)
  assert.deepEqual((await ask({ cmd: 'state', profile: 'A' })).state.items, ['SECRET'])
  assert.deepEqual((await ask({ cmd: 'watch', profile: 'A' })).items, ['SECRET'])
})

test('what the install noted is read; nothing noted, nothing changes', t => {
  const { folder, origin } = profiles(t)
  assert.deepEqual(readOrigin(folder), {})
  fs.writeFileSync(path.join(folder, 'origin.json'), JSON.stringify(origin))
  assert.deepEqual(readOrigin(folder), origin)
})

test('each profile sees and clears its own sessions; those from before are the first one\'s', t => {
  const { folder, origin } = profiles(t)
  const old = { id: '1', at: 1, items: [{ kind: 'you', text: 'Avant' }] }
  new History(folder).save(old)
  const a = new History(folder, origin), b = new History(folder, { ...origin, key: 'B' })
  a.save({ ...old, id: '2' })
  b.save({ ...old, id: '3' })
  const ids = history => history.list().map(session => session.id)
  assert.deepEqual([ids(a), ids(b)], [['2', '1'], ['3']])
  assert.deepEqual([b.read('1'), b.read('2'), a.read('3')], [null, null, null])
  assert.equal(a.read('2').items[0].text, 'Avant')
  b.forget('2')
  b.forget('all')
  assert.deepEqual([ids(a), ids(b)], [['2', '1'], []])
  a.forget('all')
  assert.deepEqual(ids(a), [])
})
