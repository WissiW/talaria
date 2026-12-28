'use strict'
// A stand-in for `hermes talaria brain --drive` in the companion's self-test: it asks for a screenshot, "acts",
// and answers with what it saw; to the bubble, with the recording it got; in turns, it writes a sentence down and says silence. Run with ELECTRON_RUN_AS_NODE=1 by the app itself.
const readline = require('readline')
const send = m => process.stdout.write(JSON.stringify(m) + '\n')
send({ type: 'ready', model: 'fake', provider: 'test', engine: 'gpt-live', color: '#8b5cf6', drive: true, behind: true, tickets: true, approvals: 'manual' })
let task = null
readline.createInterface({ input: process.stdin }).on('line', line => {
  const m = JSON.parse(line)
  if (m.type === 'task' && m.behind) {
    const sound = Buffer.from(m.audio, 'base64')
    send({ type: 'heard', id: m.id, text: 'Bip bip' })
    send({ type: 'done', id: m.id, text: sound.toString('hex', 0, 4) === '1a45dfa3' ? `Entendu, ${sound.length} octets.` : 'Pas du webm.' })
  } else if (m.type === 'task') {
    task = m
    send({ type: 'snap' })
  } else if (m.type === 'snap' && task) {
    const id = task.id
    send({ type: 'action', id, call: { call_id: 'c1', name: 'open_app', args: { name: 'Notes' } } })
    send({ type: 'actions_end', id })
    send({ type: 'result', id, call_id: 'c1', name: 'open_app', ok: true })
    send({ type: 'overlay', name: 'point', args: { x: 500, y: 300, label: 'Ici' } })
    send({ type: 'done', id, text: `Vu ${m.width || 0}×${m.height || 0}, image ${m.image ? 'reçue' : 'absente'}.` })
    task = null
  } else if (m.type === 'token') {
    send({ type: 'token', id: m.id, ticket: { ok: true, engine: 'turns' } })
  } else if (m.type === 'hear') {
    send({ type: 'heard', id: m.id, text: Buffer.from(m.audio, 'base64').toString('hex', 0, 4) === '1a45dfa3' ? 'Ouvre Notes' : '' })
  } else if (m.type === 'say') {
    for (let i = 0; i < 3; i++) send({ type: 'sound', id: m.id, rate: 24000, pcm: Buffer.alloc(4800).toString('base64') })
    send({ type: 'said', id: m.id, ok: true })
  } else if (m.type === 'quit') {
    process.exit(0)
  }
})
