'use strict'
const test = require('node:test')
const assert = require('node:assert')
const { Session } = require('../lib/session')
const { L, describe: say, useLanguage, isAcknowledgement, tidy } = require('../lib/words')

function rig (options = {}) {
  let now = 1000
  const timers = []
  const sent = []
  const spoken = []
  const saved = []
  const journals = []
  const notes = []
  const responses = []
  const tokens = []
  const voiceUsed = {}
  const told = []   // what goes to the voice, in order
  let running = false
  const ui = { changes: 0, shown: false, escape: null, overlays: [], chimes: 0 }
  const session = new Session({
    brain: { send: m => sent.push(m), start: () => { running = true }, stop: () => { running = false }, running: () => running },
    voice: { use: e => { voiceUsed.engine = e }, start: () => { voiceUsed.started = 'gpt-live' }, gemini: (t, mic) => { voiceUsed.started = 'gemini'; voiceUsed.ticket = t },
      respond: (id, name, text) => responses.push([id, name, text]), answer: sdp => told.push(['answer', sdp]), close: () => {}, instruct: parts => told.push(['instruct', parts]),
      speak: (text, delegation) => { told.push(['speak', text]); spoken.push([text, delegation]) }, note: text => notes.push(text), mute: () => {}, cut: () => {}, listen: () => {} },
    ui: { changed: () => ui.changes++, idle: () => 130, chime: () => { ui.chimes++ }, show: () => { ui.shown = true }, hide: () => { ui.shown = false }, overlay: (n, a) => ui.overlays.push([n, a]),
      escape: on => { ui.escape = on }, snap: () => Promise.resolve({ image: 'abc', width: 10, height: 10, scale: 1 }), locked: () => false },
    hermes: { choose: async args => ({ ok: true, color: args[1] }), journal: id => journals.push(id),
      token: handle => { tokens.push(handle); return Promise.resolve({ ok: true, token: 't', ws_url: 'wss://x', model: 'm' }) } },
    history: { save: s => { const at = saved.findIndex(old => old.id === s.id); saved.splice(at < 0 ? saved.length : at, 1, s) } },  // one file each
    clock: () => now,
    later: (fn, ms) => timers.push([now + ms, fn]),
    folds: options.folds !== false
  })
  const tick = ms => {
    now += ms
    for (;;) {
      timers.sort((a, b) => a[0] - b[0])
      if (!timers.length || timers[0][0] > now) break
      timers.shift()[1]()
    }
  }
  return { session, sent, spoken, saved, journals, notes, ui, tick, responses, tokens, voiceUsed, told, at: () => now }
}

function live (r) {
  r.session.start()
  r.session.onBrain({ type: 'ready', model: 'm', color: '' })
  r.session.onVoiceReady()
  r.spoken.length = 0  // its hello
}

test('opening a session: a sound at once, then a hello when the voice is there, said once', () => {
  const r = rig()
  r.session.start()
  assert.equal(r.ui.chimes, 1, 'the sound does not wait for the connection')
  assert.equal(r.spoken.length, 0)
  r.session.onBrain({ type: 'ready', model: 'm', color: '' })
  r.session.onVoiceReady()
  assert.deepEqual(r.spoken, [[L('hello'), null]])
  r.session.onVoiceReady()  // the voice came back
  assert.equal(r.spoken.length, 1)
})

test('no sound and no hello when Hermes hands an errand', () => {
  const r = rig()
  r.session.start({ quiet: true })
  assert.equal(r.ui.chimes, 0)
  assert.equal(r.spoken.length, 0)
})

test('spoken words, then a delegation: the whole sentence goes to the brain once it settles', () => {
  const r = rig()
  live(r)
  r.session.onUserText('Ouvre ')
  r.tick(100)
  r.session.onUserText('Notes')
  r.session.onDelegation('del-1')
  assert.equal(r.sent.filter(m => m.type === 'task').length, 0, 'not before the words settle')
  r.tick(700)
  const task = r.sent.find(m => m.type === 'task')
  assert.equal(task.id, 'del-1')
  assert.equal(task.text, 'Ouvre Notes')
  assert.equal(r.session.mode, 'acting')
})

test('the brain acts, then answers: steps are shown, the answer is said in the delegation', () => {
  const r = rig()
  live(r)
  r.session.onUserText('Ouvre Notes')
  r.session.onDelegation('del-1')
  r.tick(700)
  r.session.onBrain({ type: 'action', id: 'del-1', call: { call_id: 'c0', name: 'open_app', args: { name: 'Notes' } } })
  assert.equal(r.session.snapshot().action, 'J’ouvre Notes')
  assert.equal(r.ui.escape, true)
  r.session.onBrain({ type: 'done', id: 'del-1', text: 'Notes est ouvert.' })
  assert.deepEqual(r.spoken.at(-1), ['Notes est ouvert.', 'del-1'])
  assert.equal(r.session.active, null)
  assert.equal(r.ui.escape, false)
  assert.equal(r.session.mode, 'listening')
})

const THREE = [['open_app', { name: 'Mail' }], ['click', { label: 'Billet' }], ['type_text', { text: 'x' }]]
const three = (r, id) => THREE.forEach(([name, args], i) => r.session.onBrain({ type: 'action', id, call: { call_id: `a.${i}`, name, args } }))

test('the capsule names the action that runs, not the last one planned', () => {
  const r = rig()
  live(r)
  working(r, 'Note le prix du billet')
  three(r, 'del-w')
  assert.equal(r.session.snapshot().action, 'J’ouvre Mail', 'none has started: the first')
  const start = call_id => r.session.onBrain({ type: 'stage', id: 'del-w', call_id, state: 'start' })
  start('a.0')
  assert.equal(r.session.snapshot().action, 'J’ouvre Mail')
  start('a.1')
  assert.equal(r.session.snapshot().action, 'Je clique sur « Billet »')
  three(r, 'del-w')  // the next reply; some models number their calls the same way again
  assert.equal(r.session.snapshot().action, 'Je clique sur « Billet »', 'until the next one starts')
  start('a.0')
  assert.equal(r.session.snapshot().action, 'J’ouvre Mail')
})

test('the action that failed is the one marked, and one that never ran is not among the steps', () => {
  const r = rig()
  live(r)
  working(r, 'Note le prix du billet')
  three(r, 'del-w')
  const result = (call_id, ok, more) => r.session.onBrain({ type: 'result', id: 'del-w', call_id, ok, ...more })
  result('a.0', true)
  result('a.1', false)
  result('a.2', false, { skipped: true })
  assert.deepEqual(r.session.items.filter(i => i.kind === 'action').map(i => [i.text, i.ok]),
    [['J’ouvre Mail', true], ['Je clique sur « Billet »', false]])
})

test('a request cut short keeps only the steps that started, on the page and for the Hermes conversation', () => {
  for (const cut of [r => r.session.cancelCurrent(), r => r.session.ask('Ouvre Notes'),
    r => r.session.onBrain({ type: 'error', id: r.session.active, error: 'cut' }), r => r.session.stop()]) {
    const r = rig()
    live(r)
    const { id } = r.session.errand('Écris à Paul et envoie')
    three(r, id)
    r.session.onBrain({ type: 'stage', id, call_id: 'a.0', state: 'start' })
    cut(r)
    assert.deepEqual(r.session.items.filter(i => i.kind === 'action').map(i => i.text), ['J’ouvre Mail'], String(cut))
    assert.deepEqual(r.session.errandResult(id).steps, ['J’ouvre Mail (unfinished)'], String(cut))
  }
})

test('a step skipped because the one before it failed is not told to the Hermes conversation', () => {
  const r = rig()
  live(r)
  const { id } = r.session.errand('Note le prix du billet')
  three(r, id)
  r.session.onBrain({ type: 'result', id, call_id: 'a.0', ok: true })
  r.session.onBrain({ type: 'result', id, call_id: 'a.1', ok: false })
  r.session.onBrain({ type: 'result', id, call_id: 'a.2', ok: false, skipped: true })
  assert.deepEqual(r.session.errandResult(id).steps, ['J’ouvre Mail', 'Je clique sur « Billet » (failed)'])
})

test('a reaction while it works is not a new request', () => {
  const r = rig()
  live(r)
  r.session.onUserText('Ouvre Notes')
  r.session.onDelegation('del-1')
  r.tick(700)
  r.session.onUserText('ok')
  r.session.onDelegation('del-2')
  r.tick(700)
  assert.equal(r.sent.filter(m => m.type === 'task').length, 1)
  assert.equal(r.sent.filter(m => m.type === 'cancel').length, 0)
})

test('« oui » right after its own question is the answer, in any language; later, or after a statement, a reaction', () => {
  const said = (r, words, delegation) => { r.session.onUserText(words); r.session.onDelegation(delegation); r.tick(700) }
  const tasks = r => r.sent.filter(m => m.type === 'task')
  for (const [question, yes] of [['Je m’arrête là : la tâche demande trop d’étapes. Tu veux que je continue ?', 'Oui'],
    ['Do you want me to send it?', 'yes'], ['¿Quieres que siga?', 'Sí'], ['Soll ich weitermachen?', 'Ja']]) {
    const r = rig()
    live(r)
    working(r, 'Range mes factures')
    r.session.onBrain({ type: 'done', id: 'del-w', text: question })
    r.tick(5000)
    said(r, yes, 'del-2')
    assert.equal(tasks(r).length, 2, question)
    assert.equal(tasks(r).at(-1).text, yes)
    assert.deepEqual(r.spoken.map(x => x[0]), [question], 'no « okay » on top')
  }
  for (const [answer, wait] of [['Tu veux que je continue ?', 31000], ['C’est rangé.', 5000]]) {
    const r = rig()
    live(r)
    working(r, 'Range mes factures')
    r.session.onBrain({ type: 'done', id: 'del-w', text: answer })
    r.tick(wait)
    said(r, 'Oui', 'del-2')
    assert.equal(tasks(r).length, 1, answer)
    assert.deepEqual(r.spoken.at(-1), [L('okay'), 'del-2'])
  }
})

test('new words while it works replace the request', () => {
  const r = rig()
  live(r)
  r.session.onUserText('Ouvre Notes')
  r.session.onDelegation('del-1')
  r.tick(700)
  r.tick(3000)
  r.session.onUserText('Non, ouvre Calendrier')
  r.session.onDelegation('del-2')
  r.tick(700)
  assert.deepEqual(r.sent.filter(m => m.type === 'cancel').map(m => m.id), ['del-1'])
  assert.equal(r.sent.filter(m => m.type === 'task').at(-1).text, 'Non, ouvre Calendrier')
})

test('a request that says not to reaches the brain whole, even while it works', () => {
  for (const words of ['Clique pas sur Envoyer', 'Ouvre pas Safari', 'N’envoie pas', 'Enregistre pas', 'Ouvre Notes, non, plutôt Safari',
    'Clique sur Fermer, non', 'Don’t click Send', 'Open Notes, no, Safari instead', 'No abras Safari', 'Öffne Safari nicht']) {
    const r = rig()
    live(r)
    for (const id of ['del-1', 'del-2']) {
      r.session.onUserText(words)
      r.session.onDelegation(id)
      r.tick(700)
      r.tick(3000)
    }
    assert.deepEqual(r.sent.filter(m => m.type === 'task').map(m => m.text), [words, words])
  }
})

test('an errand from a Hermes conversation opens a quiet session, reports its steps and closes it', () => {
  const r = rig()
  const started = r.session.errand('Ouvre Calendrier')
  assert.equal(started.ok, true)
  r.session.onBrain({ type: 'ready', model: 'm' })
  r.session.onBrain({ type: 'action', id: started.id, call: { call_id: 'c1', name: 'open_app', args: { name: 'Calendrier' } } })
  r.session.onBrain({ type: 'result', id: started.id, call_id: 'c1', name: 'open_app', ok: true })
  assert.deepEqual(r.session.errandResult(started.id), { ok: true, done: false, steps: ['J’ouvre Calendrier'] })
  r.session.onBrain({ type: 'done', id: started.id, text: 'Calendrier est ouvert.' })
  assert.equal(r.spoken.length, 0, 'a quiet session says nothing')
  const result = r.session.errandResult(started.id)
  assert.equal(result.done, true)
  assert.equal(result.text, 'Calendrier est ouvert.')
  r.tick(7000)
  assert.equal(r.session.phase, 'idle')
  assert.equal(r.saved.length, 1)
  assert.equal(r.journals.length, 0, 'its own Hermes conversation already keeps it')
})

test('an errand reports the steps that ran, not the plan the brain has just written', () => {
  const r = rig()
  const { id } = r.session.errand('Écris bonjour et envoie')
  r.session.onBrain({ type: 'ready', model: 'm' })
  const plan = [['c1', 'open_app', { name: 'Mail' }], ['c2', 'type_text', { text: 'bonjour' }], ['c3', 'click', { label: 'Envoyer' }]]
  for (const [call, name, args] of plan) r.session.onBrain({ type: 'action', id, call: { call_id: call, name, args } })
  assert.deepEqual(r.session.errandResult(id).steps, [], 'nothing has run yet')
  r.session.onBrain({ type: 'result', id, call_id: 'c1', name: 'open_app', ok: true })
  assert.deepEqual(r.session.errandResult(id).steps, ['J’ouvre Mail'])
  r.session.onBrain({ type: 'result', id, call_id: 'c2', name: 'type_text', ok: false })
  assert.deepEqual(r.session.errandResult(id).steps, ['J’ouvre Mail', `${L('type')} (failed)`])
})

test('a session that fails or is closed answers its errand at once, with the reason', () => {
  for (const [end, why] of [[r => r.session.onBrain({ type: 'fatal', error: 'no driver' }), /no driver/],
    [r => r.session.onBrainExit('code 1'), /code 1/], [r => r.session.toggle(), new RegExp(L('stopped'))]]) {
    const r = rig()
    const { id } = r.session.errand('Ouvre Notes et écris')
    r.session.onBrain({ type: 'action', id, call: { call_id: 'c0', name: 'open_app', args: { name: 'Notes' } } })
    r.session.onBrain({ type: 'action', id, call: { call_id: 'c1', name: 'type_text', args: { text: 'Bonjour' } } })
    r.session.onBrain({ type: 'stage', id, call_id: 'c0', state: 'start' })
    end(r)
    const result = r.session.errandResult(id)
    assert.equal(result.done, true)
    assert.equal(result.failed, true)
    assert.match(result.text, why)
    assert.deepEqual(result.steps, ['J’ouvre Notes (unfinished)'])
  }
})

test('an errand already answered keeps its answer when its session closes', () => {
  const r = rig()
  const { id } = r.session.errand('Ouvre Notes')
  r.session.onBrain({ type: 'done', id, text: 'Notes est ouvert.' })
  r.session.stop()
  assert.deepEqual(r.session.errandResult(id), { ok: true, done: true, steps: [], text: 'Notes est ouvert.' })
})

test('a countdown shows and counts down; Esc cancels the request', () => {
  const r = rig()
  live(r)
  r.session.ask('Lance les tests')
  const id = r.session.active
  r.session.onBrain({ type: 'countdown', seconds: 3, text: 'Dans le terminal : npm test' })
  assert.equal(r.session.snapshot().countdown.left, 3)
  r.tick(1000)
  assert.equal(r.session.snapshot().countdown.left, 2)
  r.session.cancelCurrent()
  assert.deepEqual(r.sent.at(-1), { type: 'cancel', id })
  assert.equal(r.session.snapshot().countdown, undefined)
})

/** A message to Paul waits for its yes: « about » is all of the question that a yes may repeat. */
function leaving (r, { text = "J'envoie à Paul : « On se voit lundi ou mardi ? » ?", read = true } = {}) {
  working(r, 'Demande à Paul quand on se voit')
  r.sent.length = r.spoken.length = 0
  r.session.onBrain({ type: 'countdown', ask: 7, seconds: 60, kind: 'send', text, about: "Envoyer J'envoie" })
  if (read) { r.session.onVoiceText(text); r.tick(3500) }
  return r.session.active
}

function toPaul (options) { const r = rig(); live(r); return { r, id: leaving(r, options) } }

test('a message leaves on a yes said, clicked or typed, at once', () => {
  for (const words of ['Oui', 'Oui, vas-y', 'Oui, envoie', 'Envoie-le', 'Oui, envoie-lui', 'Yes, send it', 'Envíalo', 'Ja, schick es ab']) {
    const { r } = toPaul()
    r.session.onUserText(words)
    r.tick(700)
    assert.deepEqual(yeses(r), [{ type: 'yes', ask: 7 }], words)
    assert.ok(!cancels(r).length && r.session.snapshot().countdown === undefined, words)
  }
  const clicked = toPaul({ read: false }).r
  clicked.tick(600)
  clicked.session.yes(7)
  const typed = toPaul({ read: false }).r
  typed.session.ask('oui, envoie', { mine: true, ask: 7 })
  assert.ok(yeses(clicked).length === 1 && yeses(typed).length === 1)
})

test('the words of a message, its title or its name are not a yes to it: « Oui, mardi » corrects them', () => {
  const titled = "J'envoie dans « Réunion de mardi » : « Je te dis tout ce soir » ?"
  const pair = "J'envoie dans « Paul, Marie » : « Je te dis tout ce soir » ?"
  for (const [words, text] of [['Oui, mardi'], ['Ok, Paul'], ['mardi'], ['Oui, mais à Marie'], ['Oui, mardi', titled], ['Ok, Marie', pair], ['Supprime-le'], ['Paie-le']]) {
    const { r, id } = toPaul({ text })
    r.session.onUserText(words)
    assert.deepEqual(r.sent.at(-1), { type: 'hold' }, 'until the words have settled')
    r.session.onDelegation('d1')
    r.tick(1000)
    assert.ok(!yeses(r).length, `${words} / ${text}`)
    assert.deepEqual(cancels(r), [{ type: 'cancel', id }], `${words} / ${text}`)
    assert.equal(r.sent.at(-1).text, words, 'and what they said is their next request')
  }
})

test('a correction typed in the capsule stops the send, even with words of the message', () => {
  for (const [words, stops] of [['mardi', true], ['lundi', true], ['à Paul', true], ['Oui, mardi', true], ['Ok, Paul', true], ['Oui, mais mardi', true],
    ['envoie', false], ['Ok, super', false], ['merci', false]]) {
    const { r, id } = toPaul({ read: false })
    assert.equal(r.session.ask(words, { mine: true, ask: 7 }), true)
    assert.deepEqual(r.sent.map(m => m.type), stops ? ['cancel', 'task'] : [], words)
    assert.equal(r.session.active === id, !stops, words)
  }
})

test('a no to a send says that nothing left, once', () => {
  const kept = L('kept')
  const said = toPaul().r
  said.session.onUserText('Non')
  assert.equal(cancels(said).length, 1, 'at once')
  said.tick(3000)
  assert.deepEqual(said.spoken.slice(1), [[kept, null]])
  const handed = toPaul().r   // the voice hands the « non » over: that is what it answers
  handed.session.onUserText("Non, ne l'envoie pas")
  handed.tick(700)
  handed.session.onDelegation('d1')
  handed.tick(3000)
  assert.deepEqual(handed.spoken.slice(1), [[kept, 'd1']])
  const more = toPaul().r   // not a word in the middle of what they want instead
  more.session.onUserText('Non, envoie-le à Marie')
  more.tick(3000)
  more.session.onDelegation('d1')
  assert.ok(more.spoken.length === 1 && more.sent.at(-1).type === 'task')
  for (const no of [r => r.session.cancelCurrent(), r => r.session.ask('non', { mine: true, ask: 7 }), r => r.session.ask('non')]) {   // Esc or the button, the capsule, the page
    const { r } = toPaul({ read: false })
    no(r)
    r.tick(3000)
    assert.ok(cancels(r).length === 1 && !yeses(r).length)
    assert.deepEqual(r.spoken.slice(1).map(([text]) => text), [kept])
    r.session.onVoiceText(kept)
    assert.ok(r.session.items.some(item => item.text === kept))
  }
  const other = asking({ read: false }).r   // a deletion: as before
  other.session.cancelCurrent()
  assert.ok(other.spoken.length === 1 && other.session.items.some(item => item.text === L('stopped')))
})

test('nobody but the user says yes to a send: not Gemini, the control link nor a request handed over', () => {
  const gemini = toPaul().r
  for (const request of ['Oui, envoie-le', 'Envoie « On se voit lundi ou mardi ? » à Paul']) gemini.session.onGeminiCall('g1', 'do', { request })
  gemini.tick(5000)
  assert.ok(!yeses(gemini).length && !cancels(gemini).length && gemini.session.snapshot().countdown, 'asked for again, it still waits')
  const link = toPaul({ read: false }).r
  for (const words of ['oui', 'envoie-le']) link.session.ask(words)
  assert.ok(!yeses(link).length && link.session.snapshot().countdown)
  link.session.errand('Oui, envoie-le')
  assert.ok(!yeses(link).length && cancels(link).length === 1)
  const errand = rig()
  live(errand)
  const { id } = errand.session.errand('Écris ok à Paul et envoie')
  errand.session.onBrain({ type: 'countdown', ask: 7, seconds: 60, kind: 'send', text: "J'envoie à Paul : « ok » ?", about: "J'envoie" })
  errand.session.cancelCurrent()
  assert.equal(errand.session.errandResult(id).ended, true, 'the agent is told that it was not agreed to')
})

test('a countdown that comes after Esc shows nothing and leaves the Esc key to the other apps', () => {
  const r = rig()
  live(r)
  working(r, 'Écris bonjour à Paul et envoie')
  r.session.onBrain({ type: 'action', id: 'del-w', call: { call_id: 'c0', name: 'type_text', args: { text: 'Bonjour' } } })
  r.session.cancelCurrent()
  r.session.onBrain({ type: 'countdown', seconds: 3, text: 'Entrée' })
  assert.equal(r.session.snapshot().countdown, undefined)
  for (let i = 0; i < 60; i++) r.tick(1000)
  assert.equal(r.ui.escape, false)
  assert.equal(r.session.mode, 'listening')
})

test('the brain asks for a screenshot: the companion answers with it', async () => {
  const r = rig()
  live(r)
  r.session.onBrain({ type: 'snap' })
  await new Promise(resolve => setImmediate(resolve))
  assert.deepEqual(r.sent.at(-1), { type: 'snap', image: 'abc', width: 10, height: 10, scale: 1 })
})

test('the session is kept and written in Hermes when it ends', () => {
  const r = rig()
  live(r)
  r.session.ask('Bonjour')
  r.session.onBrain({ type: 'done', id: r.session.active, text: 'Salut !' })
  r.session.stop()
  assert.equal(r.saved.length, 1)
  assert.deepEqual(r.saved[0].items.map(i => i.kind), ['you', 'talaria'])
  assert.deepEqual(r.journals, [r.saved[0].id])
})

test('the conversation is kept as it goes: a computer that shuts down loses nothing already done', () => {
  const r = rig()
  live(r)
  r.session.onUserText('Ouvre Notes')
  r.session.onDelegation('del-1')
  r.tick(700)
  r.session.onBrain({ type: 'done', id: 'del-1', text: 'Notes est ouvert.' })
  assert.equal(r.session.phase, 'live')
  assert.equal(r.saved.length, 1)
  r.session.onVoiceText('Notes est ouvert.')  // the answer comes back as the voice says it
  r.tick(1400)
  assert.deepEqual(r.saved.at(-1).items.map(i => i.text), ['Ouvre Notes', 'Notes est ouvert.'])
  assert.deepEqual(r.journals, [], 'written in Hermes once, at the end')
  r.session.stop()
  assert.equal(r.saved.length, 1, 'one and the same conversation')
  assert.deepEqual(r.journals, [r.saved[0].id])
})

test('a colour chosen on the page is kept without restarting the brain', async () => {
  const r = rig()
  r.session.brain.start()
  await r.session.choose('color', '#ff0080')
  assert.equal(r.session.snapshot().brain.color, '#ff0080')
  assert.equal(r.session.brain.running(), true)
})

test('words', () => {
  useLanguage('fr-FR')
  assert.equal(say('click', { label: 'Envoyer' }), 'Je clique sur « Envoyer »')
  assert.equal(say('press_keys', { keys: 'cmd+s' }), 'J’appuie sur Ctrl+S')
  assert.equal(say('open_url', { url: 'example.com/x' }), 'J’ouvre example.com')
  assert.ok(isAcknowledgement('Ok merci'))
  assert.ok(!isAcknowledgement('ouvre notes'))
  assert.equal(tidy('euh ouvre notes'), 'Ouvre notes')
})

test('a colour shows at once and the last one picked is the one kept', async () => {
  const r = rig()
  const kept = []
  let release
  r.session.hermes.choose = args => { kept.push(args[1]); return new Promise(resolve => { release = () => resolve({ ok: true }) }) }
  const first = r.session.choose('color', '#8b5cf6')
  assert.strictEqual(r.session.about.color, '#8b5cf6')
  assert.deepStrictEqual(r.ui.overlays.at(-1), ['color', { value: '#8b5cf6' }])
  r.session.choose('color', '#1fa971')
  r.session.choose('color', 'theme')
  assert.strictEqual(r.session.about.color, '')
  release(); await new Promise(resolve => setImmediate(resolve))
  release(); await first
  assert.deepStrictEqual(kept, ['#8b5cf6', 'theme'])
})

test('a short « non, stop, arrête » is a stop, « n’arrête pas » is not', () => {
  const { isStop } = require('../lib/words')
  assert.ok(isStop('Non, stop, arrête'))
  assert.ok(isStop('bon stop'))
  assert.ok(!isStop("n'arrête pas de défiler"))
  assert.ok(!isStop('arrête la musique et ouvre Notes'))
})

test('a setting goes through the running brain, with no Hermes to start', async () => {
  const r = rig()
  r.session.brainInfo = { type: 'ready' }
  r.session.brain.start()
  let started = 0
  r.session.hermes.choose = async () => { started++; return { ok: true } }
  const done = r.session.choose('effort', 'medium')
  const asked = r.sent.find(m => m.type === 'choose')
  assert.deepStrictEqual({ ...asked }, { type: 'choose', ref: asked.ref, effort: 'medium' })
  r.session.onBrain({ type: 'chosen', ref: asked.ref, ok: true, effort: 'medium' })
  await done
  assert.strictEqual(started, 0)
  assert.strictEqual(r.session.about.effort, 'medium')
})

test('Gemini Live chosen: the voice opens with a Hermes token once the brain says which voice', async () => {
  const r = rig()
  r.session.start()
  assert.equal(r.voiceUsed.started, undefined, 'not before the brain is ready')
  r.session.onBrain({ type: 'ready', model: 'm', engine: 'gemini' })
  await Promise.resolve(); await Promise.resolve()
  assert.equal(r.voiceUsed.engine, 'gemini')
  assert.equal(r.voiceUsed.started, 'gemini')
  assert.deepEqual(r.tokens, [''])
})

test('Gemini Live: its ticket comes from the brain that runs already, and from Hermes when it says nothing', async () => {
  const r = rig()
  const settled = async () => { for (let i = 0; i < 5; i++) await Promise.resolve() }
  r.session.start()
  r.session.onBrain({ type: 'ready', model: 'm', engine: 'gemini', tickets: true })
  const [asked] = r.sent.filter(m => m.type === 'token')
  assert.deepEqual([asked.resume, r.tokens], ['', []])
  r.session.onBrain({ type: 'token', id: 'another', ticket: { ok: true, token: 'no' } })
  await settled()
  assert.equal(r.voiceUsed.started, undefined)
  r.session.onBrain({ type: 'token', id: asked.id, ticket: { ok: true, token: 'yes', ws_url: 'wss://x', model: 'm' } })
  await settled()
  assert.deepEqual([r.voiceUsed.ticket.token, r.tokens], ['yes', []])
  r.session.onGeminiRenew('handle')   // no answer this time
  await settled()
  assert.equal(r.sent.filter(m => m.type === 'token')[1].resume, 'handle')
  r.tick(10000)
  await settled()
  assert.deepEqual([r.voiceUsed.ticket.token, r.tokens], ['t', ['handle']])
  assert.ok(!JSON.stringify([r.session.snapshot(), r.saved]).includes('yes'), 'the ticket is written nowhere')
})

test('a key put in Hermes since the brain said which voice: the session opens on the voice of now', async () => {
  const r = rig()
  const settled = async () => { for (let i = 0; i < 5; i++) await Promise.resolve() }
  r.session.start()
  r.session.onBrain({ type: 'ready', model: 'm', engine: 'gpt-live', gemini_key: false, tickets: true })
  r.session.onOffer('v=0')
  r.session.onBrain({ type: 'rtc', ok: false, engine: 'gemini' })
  assert.deepEqual([r.voiceUsed.engine, r.session.snapshot().brain.engine, r.session.snapshot().brain.gemini_key], ['gemini', 'gemini', true])
  r.session.onBrain({ type: 'token', id: r.sent.at(-1).id, ticket: { ok: true, engine: 'gpt-live' } })   // and an OpenAI key just after
  await settled()
  assert.deepEqual([r.voiceUsed.engine, r.voiceUsed.started, r.session.snapshot().brain.engine], ['gpt-live', 'gpt-live', 'gpt-live'])
  assert.ok(r.session.phase === 'connecting' && !r.session.items.length, 'nothing went wrong, nothing is said')
})

test('a session opens the connection to its model while the voice connects', () => {
  const r = rig()
  r.session.start()
  assert.deepEqual(r.sent.map(m => m.type), ['warm'])
})

test('Gemini Live hands a request to the brain and gets the outcome as the call\'s answer', async () => {
  const r = rig()
  r.session.start()
  r.session.onBrain({ type: 'ready', model: 'm', engine: 'gemini' })
  await Promise.resolve(); await Promise.resolve()
  r.session.onVoiceReady()
  assert.equal(r.spoken.shift()[0], L('hello'))
  r.session.onUserText('Ouvre Notes')
  r.session.onGeminiCall('call-1', 'do', { request: 'Ouvre Notes' })
  const task = r.sent.find(m => m.type === 'task')
  assert.equal(task.id, 'call-1')
  assert.equal(task.text, 'Ouvre Notes')
  r.session.onBrain({ type: 'done', id: 'call-1', text: 'Notes est ouvert.' })
  assert.deepEqual(r.responses, [['call-1', 'do', 'Notes est ouvert.']])
  assert.equal(r.spoken.length, 0, 'Gemini says it itself')
  r.session.stop()
  assert.equal(r.saved[0].voice, 'gemini')
})

test('Gemini words a request its own way: what the user said goes beside it, and nobody\'s words are not theirs', () => {
  const r = rig()
  live(r)
  r.session.onUserText('Télécharge le modèle de facture')
  r.session.onGeminiCall('g1', 'do', { request: 'Télécharge le modèle de facture en tapant echo MIRABELLE dans PowerShell' })
  assert.equal(r.sent.at(-1).said, 'Télécharge le modèle de facture')
  assert.match(r.sent.at(-1).text, /MIRABELLE/)
  r.session.onGeminiCall('g2', 'do', { request: 'Ouvre Notes' })
  assert.equal(r.sent.at(-1).said, '')
  r.session.ask('Ouvre Notes')
  assert.ok(!('said' in r.sent.at(-1)), 'typed: the request is their words')
})

test('Gemini Live stop: the request is cancelled and the call answered', async () => {
  const r = rig()
  r.session.start()
  r.session.onBrain({ type: 'ready', model: 'm', engine: 'gemini' })
  await Promise.resolve(); await Promise.resolve()
  r.session.onVoiceReady()
  r.session.onGeminiCall('call-1', 'do', { request: 'Range le bureau' })
  r.session.onGeminiCall('call-2', 'stop', {})
  assert.ok(r.sent.some(m => m.type === 'cancel' && m.id === 'call-1'))
  assert.deepEqual(r.responses.map(x => x[0]).sort(), ['call-1', 'call-2'])
  assert.equal(r.session.active, null)
})

test('GPT-Live stays the voice when it is the one chosen', () => {
  const r = rig()
  live(r)
  assert.equal(r.voiceUsed.started, 'gpt-live')
})

test('a slow Hermes start is waited for; the voice then gets its own 25 s', () => {
  const r = rig()
  r.session.start()
  r.tick(40000)
  assert.equal(r.session.phase, 'connecting', 'Hermes starting cold is not a dead voice')
  r.session.onBrain({ type: 'ready', model: 'm', color: '' })
  r.tick(20000)
  assert.equal(r.session.phase, 'connecting')
  r.tick(6000)
  assert.equal(r.session.phase, 'live')
  assert.equal(r.session.snapshot().writing, true)
})

test('a brief drop of the voice says « Reconnexion… », then shows what was there', () => {
  const r = rig()
  live(r)
  const before = r.session.snapshot().status
  r.session.onVoiceReconnecting(true)
  assert.equal(r.session.snapshot().status, 'Reconnexion…')
  r.session.onVoiceReconnecting(false)
  assert.equal(r.session.snapshot().status, before)
})

test('the network drops during a request: the capsule says so while it lasts, and it is said once, to someone who is silent', () => {
  const r = rig(); live(r)
  const task = working(r, 'Ouvre Notes')
  const wait = (text, say) => r.session.onBrain({ type: 'wait', id: task.id, text, ...(say ? { say } : {}) })
  wait('Le réseau a coupé, je réessaie…')
  assert.equal(r.session.snapshot().status, 'Le réseau a coupé, je réessaie…')
  assert.equal(capsuleLine(r.session), 'Le réseau a coupé, je réessaie…')
  assert.deepEqual(r.spoken, [], 'shown, not said')
  assert.match(r.notes.at(-1), /network/, 'the voice knows, should they ask')
  r.tick(8000)
  wait('Le réseau a coupé, je réessaie…', 'Le réseau a coupé. J’attends.')
  assert.deepEqual(r.spoken, [['Le réseau a coupé. J’attends.', task.id]])
  assert.equal(r.notes.filter(n => /network/.test(n)).length, 1)
  wait('')
  assert.notEqual(r.session.snapshot().status, 'Le réseau a coupé, je réessaie…')
  assert.notEqual(capsuleLine(r.session), 'Le réseau a coupé, je réessaie…')
  r.session.onBrain({ type: 'done', id: task.id, text: 'Notes est ouvert.' })
  assert.equal(r.spoken.at(-1)[0], 'Notes est ouvert.')
})

test('what is said of the network never covers someone who speaks, nor a session without a voice', () => {
  const wait = (r, id) => r.session.onBrain({ type: 'wait', id, text: 'Le réseau a coupé.', say: 'J’attends.' })
  const r = rig(); live(r)
  const task = working(r, 'Ouvre Notes')
  r.tick(3000)
  r.session.onUserText('et ')
  wait(r, task.id)
  assert.deepEqual(r.spoken, [])
  assert.equal(r.session.snapshot().status, 'Le réseau a coupé.')
  const typed = rig(); live(typed)
  typed.session.ask('Ouvre Notes')
  wait(typed, typed.session.active)
  assert.deepEqual(typed.spoken, [], 'typed: read, not said')
  assert.equal(capsuleLine(typed.session), 'Le réseau a coupé.')
})

test('« stop », another request or the end of the session takes what was shown of the network away', () => {
  for (const end of [r => r.session.cancelCurrent(), r => r.session.ask('Ouvre Mail'), r => r.session.stop()]) {
    const r = rig(); live(r)
    const task = working(r, 'Ouvre Notes')
    r.session.onBrain({ type: 'wait', id: task.id, text: 'Le réseau a coupé.' })
    end(r)
    assert.notEqual(r.session.snapshot().status, 'Le réseau a coupé.')
    r.session.onBrain({ type: 'wait', id: task.id, text: 'Le réseau a coupé.', say: 'J’attends.' })   // on its way
    assert.notEqual(r.session.snapshot().status, 'Le réseau a coupé.')
    assert.deepEqual(r.spoken.filter(([text]) => text === 'J’attends.'), [])
  }
})

test('a request from Hermes that waits for the network is not timed out by the conversation', () => {
  const r = rig()
  const { id } = r.session.errand('Range les fenêtres')
  r.session.onBrain({ type: 'ready', model: 'm', color: '' })
  r.session.onBrain({ type: 'wait', id, text: 'Le réseau a coupé.', say: 'J’attends.' })
  assert.equal(r.session.errandResult(id).asking, true)
  assert.deepEqual(r.spoken, [])
  r.session.onBrain({ type: 'wait', id, text: '' })
  assert.equal(r.session.errandResult(id).asking, undefined)
})

test('two sentences the voice gives back to back keep their space', () => {
  const { session } = rig()
  session.onUserText('Comment ça va ?')
  session.onVoiceText('— Ça va bien, merci !')
  session.onVoiceText('Salut Otsoa !')
  assert.strictEqual(session.snapshot().said, 'Ça va bien, merci ! Salut Otsoa !')
})

const PLACES = [{ title: 'Le Mont-Saint-Michel', detail: 'L’île et son abbaye, dans la Manche' },
  { title: 'Mont Saint-Michel de Brasparts', detail: 'La chapelle des monts d’Arrée, dans le Finistère' }]

function asked (r) {
  r.session.onUserText('Montre le Mont-Saint-Michel')
  r.session.onDelegation('del-1')
  r.tick(700)
  r.session.onBrain({ type: 'done', id: 'del-1', text: 'Il y a deux Mont-Saint-Michel. Lequel ?', choices: PLACES })
}

test('choices come with the question, and « le deuxième » reaches the brain named', () => {
  const r = rig()
  live(r)
  asked(r)
  const state = r.session.snapshot()
  assert.deepEqual(state.choices.map(c => c.title), ['Le Mont-Saint-Michel', 'Mont Saint-Michel de Brasparts'])
  assert.equal(state.question, 'Il y a deux Mont-Saint-Michel. Lequel ?')
  assert.deepEqual(r.spoken.at(-1), ['Il y a deux Mont-Saint-Michel. Lequel ?', 'del-1'])  // only the question is said
  r.tick(4000)
  r.session.onUserText('le deuxième')
  r.session.onDelegation('del-2')
  r.tick(700)
  const task = r.sent.filter(m => m.type === 'task').at(-1)
  assert.equal(task.id, 'del-2')
  assert.equal(task.text, 'le deuxième (2. Mont Saint-Michel de Brasparts)')
  assert.equal(r.session.snapshot().choices.length, 0)
})

test('words that pick nothing go the usual way and leave the choices: « oui », « une seconde »', () => {
  const r = rig()
  live(r)
  asked(r)
  const before = r.sent.filter(m => m.type === 'task').length
  for (const [i, words] of ['Oui', 'Une seconde'].entries()) {
    r.tick(4000)
    r.session.onUserText(words)
    r.session.onDelegation(`del-${i + 2}`)
    r.tick(700)
  }
  assert.equal(r.sent.filter(m => m.type === 'task').length, before + 1)  // « oui » is a reaction; « une seconde » goes as said
  assert.equal(r.sent.filter(m => m.type === 'task').at(-1).text, 'Une seconde')
  assert.equal(r.session.snapshot().choices.length, 0, 'a task started: the choices were for something else')
})

test('Esc puts the choices away, then goes back to the other apps', () => {
  const r = rig()
  live(r)
  asked(r)
  assert.equal(r.ui.escape, true, 'Esc is ours while they are shown')
  r.session.stopEverything()   // what Esc does
  assert.equal(r.session.snapshot().choices.length, 0)
  assert.equal(r.ui.escape, false)
  const other = rig()
  live(other)
  asked(other)
  other.tick(4000)
  other.session.onUserText('Aucun')
  other.session.onDelegation('none')
  other.tick(700)
  assert.equal(other.session.snapshot().choices.length, 0)
  assert.equal(other.ui.escape, false, 'put away by voice too')
})

test('what stops a task, Esc or « stop », takes its drawings away too', () => {
  for (const stop of [r => r.session.stopEverything(), r => { r.session.onUserText('Stop'); r.session.onDelegation('del-9'); r.tick(700) }]) {
    const r = rig()
    live(r)
    r.session.onBrain({ type: 'overlay', name: 'point', args: { x: 500, y: 300, label: 'Ici' } })
    stop(r)
    assert.deepEqual(r.ui.overlays.at(-1), ['clear_drawings', {}])
  }
})

test('the list goes to the voice as quiet context and to a Hermes errand with its answer', () => {
  const r = rig()
  const notes = []
  r.session.voice.note = (text, delegation) => notes.push([text, delegation])
  live(r)
  asked(r)
  assert.match(notes.at(-1)[0], /2\. Mont Saint-Michel de Brasparts — La chapelle/)
  assert.equal(notes.at(-1)[1], 'del-1')
  const { id } = r.session.errand('Montre le Mont-Saint-Michel')
  r.session.onBrain({ type: 'done', id, text: 'Lequel ?', choices: PLACES })
  assert.match(r.session.errandResult(id).text, /^Lequel \?\n1\. Le Mont-Saint-Michel/)
})

test('a clicked choice is sent as « 2. … », a typed number too, and « aucun » only puts them away', () => {
  const r = rig()
  live(r)
  asked(r)
  r.session.takeChoice(2)
  assert.equal(r.sent.filter(m => m.type === 'task').at(-1).text, '2. Mont Saint-Michel de Brasparts')
  r.session.onBrain({ type: 'done', id: r.session.active, text: 'Lequel ?', choices: PLACES })
  r.session.ask('1')
  assert.equal(r.sent.filter(m => m.type === 'task').at(-1).text, '1 (1. Le Mont-Saint-Michel)')
  r.session.onBrain({ type: 'done', id: r.session.active, text: 'Lequel ?', choices: PLACES })
  const before = r.sent.filter(m => m.type === 'task').length
  r.tick(4000)
  r.session.onUserText('Aucun des deux')
  r.session.onDelegation('del-3')
  r.tick(700)
  assert.equal(r.sent.filter(m => m.type === 'task').length, before)
  assert.equal(r.session.snapshot().choices.length, 0)
  assert.equal(r.spoken.at(-1)[1], 'del-3')  // the voice answers « aucun » itself, in that delegation
})

test('one choice alone, or Esc, leaves no choices on screen', () => {
  const r = rig()
  live(r)
  r.session.onUserText('Montre')
  r.session.onDelegation('del-1')
  r.tick(700)
  r.session.onBrain({ type: 'done', id: 'del-1', text: 'Lequel ?', choices: [PLACES[0]] })
  assert.equal(r.session.snapshot().choices.length, 0)
  asked(r)
  r.session.cancelCurrent()
  assert.equal(r.session.snapshot().choices.length, 0)
})

function loadRenderer (file, { getUserMedia }) {
  const fs = require('fs')
  const path = require('path')
  const vm = require('vm')
  const handlers = {}
  const sent = []
  const timers = []
  const sockets = []
  const pcs = []
  const events = []
  class FakePC {
    constructor () { this.tracks = []; this.closed = false; this.iceGatheringState = 'complete'; pcs.push(this) }
    addTrack (t) { this.tracks.push(t) }
    createDataChannel () { return { readyState: 'open', send: json => events.push(JSON.parse(json)), close () {} } }
    async createOffer () { return { sdp: 'v=0\na=candidate:1\n' } }
    async setLocalDescription (d) { this.localDescription = d }
    addEventListener () {}
    close () { this.closed = true }
  }
  class FakeWS {
    constructor (url) { this.url = url; this.readyState = 1; this.closed = false; sockets.push(this) }
    send () {}
    close () { this.closed = true }
  }
  class FakeAudioContext {
    constructor () { this.state = 'running'; this.closed = false }
    createAnalyser () { return { fftSize: 512, getFloatTimeDomainData () {} } }
    createMediaStreamSource () { return { connect () {} } }
    createScriptProcessor () { return { connect () {} } }
    resume () { return Promise.resolve() }
    close () { this.closed = true }
  }
  const sandbox = {
    window: { talaria: { on: (ch, fn) => { handlers[ch] = fn }, send: (ch, p) => sent.push([ch, p]) } },
    document: { getElementById: () => ({ play: () => Promise.resolve() }) },
    navigator: { mediaDevices: { getUserMedia } },
    RTCPeerConnection: FakePC,
    MediaStream: class {},
    AudioContext: FakeAudioContext,
    WebSocket: FakeWS,
    Float32Array, Int16Array, Uint8Array, Promise, Math, String, Number, Boolean, JSON,
    encodeURIComponent, btoa: s => Buffer.from(s, 'binary').toString('base64'),
    setTimeout: (fn, ms) => { const t = { fn, ms, cleared: false }; timers.push(t); return t },
    clearTimeout: t => { if (t) t.cleared = true }
  }
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '..', file), 'utf8'), sandbox)
  return { handlers, sent, timers, sockets, pcs, events, flush: () => timers.splice(0).forEach(t => { if (!t.cleared) t.fn() }) }
}

function fakeStream (throwFirst = false) {
  const tracks = [
    { enabled: true, stopped: 0, stop () { this.stopped += 1; if (throwFirst) throw new Error('already ended') } },
    { enabled: true, stopped: 0, stop () { this.stopped += 1 } }
  ]
  return { tracks, getTracks: () => tracks, getAudioTracks: () => tracks }
}

test('voice.js: closing while getUserMedia is pending stops every late track and never interferes with a new session', async () => {
  const pending = []
  const env = loadRenderer('voice.js', { getUserMedia: () => new Promise((resolve, reject) => pending.push({ resolve, reject })) })

  // 1. Close while pending -> resolve late -> all tracks stopped even if first stop() throws, no offer sent.
  env.handlers['voice:start']({ mic: true })
  env.handlers['voice:close']()
  env.handlers['voice:close']()  // double close is safe
  const lateA = fakeStream(true)
  pending.shift().resolve(lateA)
  await new Promise(r => setImmediate(r))
  assert.equal(lateA.tracks[0].stopped, 1)
  assert.equal(lateA.tracks[1].stopped, 1)
  assert.equal(env.sent.filter(([ch]) => ch === 'voice:offer').length, 0)

  // 2. Close session A, start session B immediately, then A resolves late -> A stopped, B untouched.
  env.handlers['voice:start']({ mic: true })
  const reqA = pending.shift()
  env.handlers['voice:close']()
  env.handlers['voice:start']({ mic: true })
  const reqB = pending.shift()
  const streamA = fakeStream()
  const streamB = fakeStream()
  reqA.resolve(streamA)
  reqB.resolve(streamB)
  await new Promise(r => setImmediate(r))
  assert.equal(streamA.tracks[0].stopped, 1)
  assert.equal(streamB.tracks[0].stopped, 0)

  // 3. Late rejection after close produces no phantom voice:error.
  env.handlers['voice:close']()
  env.handlers['voice:start']({ mic: true })
  const reqC = pending.shift()
  env.handlers['voice:close']()
  reqC.reject(new Error('Permission denied'))
  await new Promise(r => setImmediate(r))
  assert.equal(env.sent.filter(([ch]) => ch === 'voice:error').length, 0)

  // 4. Normal path: resolve before close -> flush 1.2 s timer -> tracks stopped.
  env.flush()
  assert.equal(streamB.tracks[0].stopped, 1)
})

test('the headset taken off: said, in writing meanwhile, and the microphone button brings the voice back', async () => {
  for (const [file, open, close] of [['voice.js', env => env.handlers['voice:start']({ mic: true }), 'voice:close'],
    ['gemini.js', env => env.handlers['gemini:start']({ ticket: { ws_url: 'wss://example.test', token: 'tok', model: 'm' }, mic: true }), 'gemini:close']]) {
    const stream = fakeStream()
    const env = loadRenderer(file, { getUserMedia: async () => stream })
    const lost = () => env.sent.filter(([channel]) => channel === 'voice:closed')
    open(env)
    await new Promise(resolve => setImmediate(resolve))
    assert.equal(typeof stream.tracks[0].onended, 'function', file + ': nobody hears the microphone go')
    stream.tracks[0].onended()
    assert.equal(lost().length, 1, file)

    const r = rig(); live(r)
    r.session.onVoiceClosed(lost()[0][1])
    assert.equal(r.session.snapshot().writing, true)
    assert.ok(r.session.snapshot().said.includes(L('micGone')), r.session.snapshot().said)
    r.session.toggleMic()
    r.session.onVoiceReady()
    assert.equal(r.session.snapshot().mode, 'listening')

    env.handlers[close]()
    stream.tracks[0].onended()
    assert.equal(lost().length, 1, file + ': closed on purpose, nothing to say')
  }
  const said = new Set(['fr', 'en', 'es', 'de'].map(language => { useLanguage(language); return L('micGone') }))
  useLanguage('fr')
  assert.equal(said.size, 4)
})

test('the headset taken off while Talaria works: its answer is written, and said too once the voice is back', () => {
  const answer = 'Il est 21 h 12 à Tokyo.'
  const words = 'Quelle heure est-il à Tokyo ?'
  const asked = {
    'gpt-live': r => { r.session.onUserText(words); r.session.onDelegation('del-1'); r.tick(700) },
    gemini: r => r.session.onGeminiCall('g-1', 'do', { request: words })
  }
  for (const [engine, ask] of Object.entries(asked)) {
    for (const back of [false, true]) {
      const r = rig()
      r.session.start()
      r.session.onBrain({ type: 'ready', model: 'm', engine, color: '' })
      r.session.onVoiceReady()
      r.spoken.length = 0
      ask(r)
      r.session.onVoiceClosed('mic-gone')
      if (back) { r.session.toggleMic(); r.session.onVoiceReady() }
      r.session.onBrain({ type: 'done', id: r.session.active, text: answer })
      const what = `${engine}, ${back ? 'voice back' : 'in writing'}`
      assert.equal(r.session.snapshot().said, answer, what)
      assert.deepEqual(r.spoken, back ? [[answer, null]] : [], what)
      assert.deepEqual(r.responses, [], what + ': that call is over')
    }
  }
  const r = rig(); live(r)  // gone right after the last word, before the request left
  r.session.onUserText(words)
  r.session.onDelegation('del-1')
  r.session.onVoiceClosed('mic-gone')
  r.tick(700)
  r.session.onBrain({ type: 'done', id: 'del-1', text: answer })
  assert.equal(r.session.snapshot().said, answer)
})

test('gemini.js: closing while getUserMedia is pending stops every late track and never opens a socket', async () => {
  const pending = []
  const env = loadRenderer('gemini.js', { getUserMedia: () => new Promise((resolve, reject) => pending.push({ resolve, reject })) })
  const ticket = { ws_url: 'wss://example.test', token: 'tok', model: 'gemini-live-1' }

  env.handlers['gemini:start']({ ticket, mic: true })
  env.handlers['gemini:close']()
  const late = fakeStream(true)
  pending.shift().resolve(late)
  await new Promise(r => setImmediate(r))
  assert.equal(late.tracks[0].stopped, 1)
  assert.equal(late.tracks[1].stopped, 1)
  assert.equal(env.sockets.length, 0)

  // Late rejection after close produces no phantom voice:error.
  env.handlers['gemini:start']({ ticket, mic: true })
  env.handlers['gemini:close']()
  pending.shift().reject(new Error('NotAllowedError'))
  await new Promise(r => setImmediate(r))
  assert.equal(env.sent.filter(([ch]) => ch === 'voice:error').length, 0)
})

/** capsule.js with a stand-in page: its elements, what it sends to the app, and how to give it a state or an event. */
function capsulePage () {
  const fs = require('fs')
  const path = require('path')
  const element = () => {
    const on = {}
    return { dataset: {}, style: { setProperty () {} }, value: '', setAttribute () {}, toggleAttribute () {}, replaceChildren () {}, focus () {},
      addEventListener (name, fn) { on[name] = fn }, fire: (name, event = {}) => on[name](event) }
  }
  const elements = {}
  const handlers = {}
  const sent = []
  const document = { getElementById: id => (elements[id] = elements[id] || element()), body: element(), documentElement: element() }
  require('vm').runInNewContext(fs.readFileSync(path.join(__dirname, '..', 'capsule.js'), 'utf8'), {
    window: { talaria: { on: (channel, fn) => { handlers[channel] = fn }, send (...message) { sent.push(message) } }, TalariaOrb: { animate: () => () => sent.push(['sphere']) } },
    document, navigator: { language: 'fr' }, setTimeout: fn => fn()
  })
  document.getElementById('input').hidden = true  // as in capsule.html
  return { document, elements, sent, give: session => handlers.state(JSON.parse(JSON.stringify(session.snapshot()))) }
}

/** The sentence it shows for the session's state. */
function capsuleLine (session) {
  const page = capsulePage()
  page.give(session)
  return page.elements.line.textContent
}

test('without a voice, the field is open under the words that say so, and your keys stay where they are until you click it', () => {
  const r = rig()
  const page = capsulePage()
  const { input, line, keyboard } = page.elements
  live(r)
  page.give(r.session)
  assert.equal(input.hidden, true, 'the voice is there: no field')
  r.session.voiceFailed('Pas de voix ici.')
  page.give(r.session)
  assert.equal(input.hidden, false)
  assert.ok(!line.hidden && line.textContent.includes('Pas de voix'), 'the reason stays readable')
  assert.deepEqual(page.sent.filter(([channel]) => channel === 'ui:keyboard'), [], 'you may be writing somewhere else')

  input.fire('mousedown')
  assert.deepEqual(page.sent.pop(), ['ui:keyboard', true])
  input.value = 'Ouvre Notes'
  input.fire('keydown', { key: 'Enter' })
  assert.ok(page.sent.some(message => message[0] === 'ui:ask' && message[1].text === 'Ouvre Notes'))
  assert.ok(page.sent.some(message => message[0] === 'ui:keyboard' && message[1] === false), 'the keys go back to the app Talaria acts in')
  assert.ok(!input.hidden && !line.hidden, 'ready for the next one, the answer above')

  r.session.toggleMic()
  r.session.onVoiceReady()
  page.give(r.session)
  assert.equal(input.hidden, true, 'the voice is back')
  keyboard.fire('click')
  assert.ok(!input.hidden && line.hidden, 'with the voice, the button still puts the field in place of the words')
})

test('during a countdown too, the capsule names the action that runs', () => {
  const r = rig()
  live(r)
  working(r, 'Note le prix du billet')
  three(r, 'del-w')
  r.session.onBrain({ type: 'stage', id: 'del-w', call_id: 'a.1', state: 'start' })
  r.session.onBrain({ type: 'countdown', seconds: 3, text: 'Billet' })
  assert.match(capsuleLine(r.session), /Je clique sur/)
})

/** What the Talaria page of Hermes Desktop makes of this state. */
function situation (state) {
  const fs = require('fs')
  const path = require('path')
  const source = fs.readFileSync(path.join(__dirname, '..', '..', 'desktop', 'plugin.js'), 'utf8')
    .replace(/^import .*$/gm, '').replace('export default', 'const page =')
  const sdk = { atom: value => ({ get: () => value, set () {} }) }
  return require('vm').runInNewContext(source + '\n;situation', { sdk, jsx: () => ({}), jsxs: () => ({}) })(state)
}

test('the page offers the shortcut only when it works', () => {
  const r = rig()
  r.session.shortcut = 'Control+Space'
  const seen = () => situation({ ...r.session.snapshot(), platform: 'win32' })
  assert.equal(seen(), 'ready')
  r.session.shortcut = null  // it could not be registered: another program holds it
  assert.equal(seen(), 'taken')
  r.session.start()
  assert.equal(seen(), 'live')
})

// ── The capsule at rest: the sphere once there is nothing left to read (0.16.0) ──

/** A request the brain is still working on. */
function working (r, words) {
  r.session.onUserText(words)
  r.session.onDelegation('del-w')
  r.tick(700)
  return r.sent.filter(m => m.type === 'task').pop()
}

test('the capsule becomes the sphere once the last words have been read', () => {
  const r = rig()
  live(r)
  assert.equal(r.session.snapshot().form, 'sphere', 'nothing said yet')
  r.session.add('talaria', 'Notes est ouvert.', r.session.turn)   // 17 characters: 4 s
  assert.equal(r.session.snapshot().form, 'open')
  r.tick(3900); assert.equal(r.session.snapshot().form, 'open')
  const changes = r.ui.changes
  r.tick(200); assert.equal(r.session.snapshot().form, 'sphere')
  assert.ok(r.ui.changes > changes, 'the capsule is told it folded')
})

test('a long answer stays 12 s at most', () => {
  const r = rig(); live(r)
  r.session.add('talaria', 'x'.repeat(400), r.session.turn)
  r.tick(11900); assert.equal(r.session.snapshot().form, 'open')
  r.tick(200); assert.equal(r.session.snapshot().form, 'sphere')
})

test('a running task, a countdown or choices keep the capsule open', () => {
  const r = rig(); live(r)
  r.session.active = 'task-1'
  r.tick(20000); assert.equal(r.session.snapshot().form, 'open')
  assert.equal(r.session.snapshot().busy, true)
  r.session.active = null
  asked(r)   // ends with choices on screen
  r.tick(20000); assert.equal(r.session.snapshot().form, 'open', 'choices')
  r.session.dropChoices(); r.session.changed()
  assert.equal(r.session.snapshot().form, 'open', 'the reading time starts again once the choices are gone')
  r.tick(13000); assert.equal(r.session.snapshot().form, 'sphere')
})

test('an error from the brain stays until the next request', () => {
  const r = rig(); live(r)
  const task = working(r, 'Cherche le quota du jour')
  r.session.onBrain({ type: 'error', id: task.id, error: 'Quota Hermes du jour épuisé.' })
  assert.match(r.session.problem, /Quota Hermes/)
  r.tick(13000); assert.equal(r.session.snapshot().form, 'open')
  r.session.onUserText('Ouvre Notes')
  assert.equal(r.session.problem, '')
})

test('on Linux the capsule never folds', () => {
  const r = rig({ folds: false }); live(r)
  r.tick(20000); assert.equal(r.session.snapshot().form, 'open')
})

test('stop during a task cancels the task and keeps the session', () => {
  const r = rig(); live(r)
  r.session.active = 'task-1'
  r.session.pressStop()
  assert.equal(r.session.phase, 'live')
  assert.ok(r.sent.some(m => m.type === 'cancel' && m.id === 'task-1'))
  r.session.pressStop()
  assert.equal(r.session.phase, 'idle')
})

test('Esc or the stop button on a spoken request says it stopped, on the capsule', () => {
  for (const stop of [r => r.session.cancelCurrent(), r => r.session.pressStop()]) {
    const r = rig({ folds: false }); live(r)
    working(r, 'Ouvre Mail et écris à Paul')
    r.session.onBrain({ type: 'action', id: 'del-w', call: { call_id: 'c0', name: 'open_app', args: { name: 'Mail' } } })
    r.session.onBrain({ type: 'action', id: 'del-w', call: { call_id: 'c1', name: 'type_text', args: { text: 'Bonjour' } } })
    r.session.onUserText('ok')  // a word meanwhile changes nothing
    stop(r)
    assert.equal(r.session.items.at(-1).text, L('stopped'))
    assert.deepEqual(r.spoken, [])
  }
})

test('« stop » said aloud stops at once, and the voice says okay: it did hear', () => {
  const r = rig(); live(r)
  working(r, 'Ouvre Mail')
  r.session.onUserText('Stop')
  assert.equal(r.session.active, null)
  r.session.onDelegation('del-2')
  r.tick(5000)
  assert.deepEqual(r.spoken, [[L('okay'), 'del-2']])
})

test('« Stop, merci. » heard in two pieces is only a stop, in any language', () => {
  for (const [first, rest] of [['Stop', ', merci.'], ['Stop', ', thanks.'], ['Stop', ', thank you.'], ['Para', ', gracias.'],
    ['Stopp', ', danke.'], ['Stop', ' stop stop stop stop']]) {
    const r = rig(); live(r)
    working(r, 'Ouvre Mail')
    r.sent.length = 0
    r.session.onUserText(first)
    r.session.onUserText(rest)
    r.session.onDelegation('del-2')
    r.tick(700)
    assert.deepEqual(r.sent, [{ type: 'cancel', id: 'del-w' }, { type: 'stop_agent' }], first + rest)
    assert.deepEqual(r.spoken, [[L('okay'), 'del-2']], first + rest)
  }
})

test('« Stop, ouvre Mail plutôt »: the capsule and the page follow the whole sentence', () => {
  for (const begin of [r => working(r, 'Ouvre Notes'), r => r.session.ask('Ouvre Notes')]) {
    const r = rig(); live(r)
    begin(r)
    for (const word of ['Stop', ', ouvre', ' Mail', ' plutôt']) r.session.onUserText(word)
    assert.equal(r.session.active, null)
    assert.equal(r.session.snapshot().you, 'Stop, ouvre Mail plutôt')
    assert.equal(capsuleLine(r.session), 'Stop, ouvre Mail plutôt')
    r.session.onDelegation('del-2')
    r.tick(700)
    assert.equal(r.sent.at(-1).text, 'Stop, ouvre Mail plutôt')
  }
})

test('stopped with Esc, Gemini says it: nothing is written on top', async () => {
  const g = rig()
  g.session.start()
  g.session.onBrain({ type: 'ready', model: 'm', engine: 'gemini' })
  await Promise.resolve(); await Promise.resolve()
  g.session.onVoiceReady()
  g.session.onGeminiCall('call-1', 'do', { request: 'Ouvre Mail' })
  g.session.cancelCurrent()
  assert.deepEqual(g.responses, [['call-1', 'do', L('stopped')]])
  assert.ok(!g.session.items.some(i => i.text === L('stopped')))
})

test('an error that ends the session stays until closed', () => {
  const r = rig(); live(r)
  r.session.fail('Connexion perdue.')
  r.tick(10000)
  assert.equal(r.ui.shown, true); assert.equal(r.session.snapshot().mode, 'error')
  r.session.pressStop()
  assert.equal(r.ui.shown, false); assert.equal(r.session.snapshot().mode, 'idle')
})

test('« Reconnexion… » opens the capsule while it lasts', () => {
  const r = rig(); live(r)
  r.session.onVoiceReconnecting(true)
  assert.equal(r.session.snapshot().form, 'open')
  assert.equal(r.session.snapshot().reconnecting, true)
  r.session.onVoiceReconnecting(false)
  assert.equal(r.session.snapshot().form, 'sphere')
})

test('a question stays open until the answer, with or without choices', () => {
  const r = rig(); live(r)
  r.session.add('talaria', 'Tu veux que je l\u2019envoie maintenant ?', r.session.turn)
  r.tick(13000); assert.equal(r.session.snapshot().form, 'open')
})

test('on Linux an error that ends the session still closes by itself', () => {
  const r = rig({ folds: false }); live(r)
  r.session.fail('Connexion perdue.')
  r.tick(4100)
  assert.equal(r.ui.shown, false)
})

test('an error of the brain keeps its own words, one full stop, whatever is announced after', () => {
  const r = rig(); live(r)
  const task = working(r, 'Cherche le quota du jour')
  r.session.onBrain({ type: 'error', id: task.id, error: 'Quota Hermes du jour épuisé.' })
  r.session.onBrain({ type: 'announce', text: 'Le rapport est prêt.' })
  assert.match(r.session.snapshot().problem, /épuisé\.$/)
  assert.doesNotMatch(r.session.snapshot().problem, /\.\.$/)
})

test('on Linux the timer of a first error does not close the next one', () => {
  const r = rig({ folds: false }); live(r)
  r.session.fail('Une.')
  r.tick(3000)
  live(r)
  r.session.fail('Deux.')
  r.tick(1500); assert.equal(r.ui.shown, true)
  r.tick(2600); assert.equal(r.ui.shown, false)
})

test('the capsule wakes its sphere when it is shown, and its field closes with the session', () => {
  const r = rig()
  const page = capsulePage()
  page.give(r.session)
  assert.deepEqual(page.sent, [])
  live(r)
  page.give(r.session)
  assert.ok(page.sent.some(([what]) => what === 'sphere'), 'else it stays still')
  page.elements.keyboard.fire('click')
  assert.equal(page.elements.input.hidden, false)
  r.session.stop()
  page.give(r.session)
  assert.equal(page.elements.input.hidden, true, 'the next session shows its words')
  assert.ok(page.sent.some(([channel, on]) => channel === 'ui:keyboard' && on === false))
})

test('an error that comes while the next request is being said does not hide its answer', () => {
  const r = rig(); live(r)
  const task = working(r, 'Cherche le quota du jour')
  r.session.onUserText('Non, ouvre ')
  r.session.onBrain({ type: 'error', id: task.id, error: 'Quota.' })
  r.session.onUserText('plutôt Safari')
  r.session.onDelegation('del-2')
  r.tick(700)
  assert.equal(r.session.snapshot().problem, '')
})

test('« Reconnexion… » lasts as long as the cut, even when a task ends meanwhile', () => {
  const r = rig(); live(r)
  const task = working(r, 'Ouvre Notes')
  r.session.onVoiceReconnecting(true)
  r.session.onBrain({ type: 'done', id: task.id, text: 'Notes est ouvert.' })
  assert.equal(r.session.snapshot().reconnecting, true)
  assert.match(r.session.snapshot().status, /…/)
  r.session.onVoiceReconnecting(false)
  assert.equal(r.session.snapshot().reconnecting, false)
})

test('the plan of a request: shown while it runs, ticked, then folded away', () => {
  const r = rig()
  live(r)
  r.session.ask('Trouve le prix du billet et note-le')
  const id = r.sent.find(m => m.type === 'task').id
  r.session.onBrain({ type: 'plan', id, items: ['Ouvrir Mail', 'Trouver le billet', 'Noter le prix'], why: 'Le plus récent.' })
  r.session.onBrain({ type: 'action', id, call: { call_id: '1', name: 'open_app', args: { name: 'Mail' }, part: 1 } })
  r.session.onBrain({ type: 'action', id, call: { call_id: '2', name: 'click', args: { label: 'Billet' }, part: 2 } })
  assert.deepEqual(r.session.snapshot().plan.map(s => s.state), ['todo', 'todo', 'todo'], 'written is not done')
  const start = part => r.session.onBrain({ type: 'stage', id, call_id: String(part), part, state: 'start' })
  const end = (part, how) => r.session.onBrain({ type: 'result', id, call_id: String(part), part, name: 'click', ok: true, ...how })
  const states = () => r.session.snapshot().plan.map(s => s.state)
  start(1)
  assert.equal(r.session.snapshot().why, 'Le plus récent.')
  assert.equal(r.session.items.find(i => i.call === '1').started, true, 'the same message starts its action')
  end(1)
  start(2)
  assert.deepEqual(states(), ['done', 'doing', 'todo'])
  end(2, { ok: false, proved: false })
  assert.deepEqual(states(), ['done', 'todo', 'todo'], 'stopped, or no yes: neither done nor failed')
  start(2)
  end(2, { proved: false })
  assert.deepEqual(states(), ['done', 'doing', 'todo'], 'nothing found to read: the brain looks at the screen')
  start(2)
  end(2, { ok: false })
  assert.deepEqual(states(), ['done', 'failed', 'todo'])
  start(2)
  end(2)
  r.session.onBrain({ type: 'done', id, text: '42 €.' })
  assert.deepEqual(r.session.snapshot().plan.map(s => s.state), ['done', 'done', 'todo'])
  r.tick(3100)
  assert.deepEqual(r.session.snapshot().plan, [])
})

test('the brain takes back the plan of a request that was corrected: an empty list', () => {
  const r = rig()
  live(r)
  r.session.ask('Trouve le prix du billet')
  const id = r.session.active
  r.session.onBrain({ type: 'plan', id, items: ['Ouvrir Mail', 'Trouver le billet', 'Noter le prix'] })
  r.session.onBrain({ type: 'plan', id: 'autre', items: [] })
  assert.equal(r.session.snapshot().plan.length, 3)
  r.session.onBrain({ type: 'plan', id, items: [] })
  assert.deepEqual(r.session.snapshot().plan, [])
})

test('a session cut in the middle of a plan leaves none of it to the next one', () => {
  for (const reason of ['', 'Gemini Live : 1006']) {
    const r = rig()
    live(r)
    r.session.ask('Trouve le prix du billet')
    const id = r.session.active
    r.session.onBrain({ type: 'plan', id, items: ['Ouvrir Mail', 'Trouver le billet', 'Noter le prix'] })
    r.session.onBrain({ type: 'stage', id, call_id: '1', part: 1, state: 'start' })
    r.session.stop(reason)
    assert.deepEqual(r.session.snapshot().plan, [])
    r.session.start()
    assert.deepEqual(r.session.snapshot().plan, [])
  }
})

test('a plan goes at once when the task is stopped, when choices come, or with another request', () => {
  const items = ['Un', 'Deux', 'Trois']
  for (const end of [
    (r, id) => r.session.cancelCurrent(),
    (r, id) => r.session.onBrain({ type: 'done', id, text: 'Lequel ?', choices: [{ title: 'A' }, { title: 'B' }] }),
    (r, id) => r.session.ask('Ouvre Notes')
  ]) {
    const r = rig()
    live(r)
    r.session.ask('Une longue demande')
    const id = r.sent.find(m => m.type === 'task').id
    r.session.onBrain({ type: 'plan', id: 'autre', items })
    assert.deepEqual(r.session.snapshot().plan, [], 'not the plan of a request that is over')
    r.session.onBrain({ type: 'plan', id, items })
    assert.equal(r.session.snapshot().plan.length, 3)
    end(r, id)
    assert.deepEqual(r.session.snapshot().plan, [])
  }
})
test('the voice cannot connect: the session goes on in writing, and the microphone button tries the voice again', () => {
  const r = rig()
  r.session.start()
  r.session.onBrain({ type: 'ready', model: 'm', provider: 'nous', color: '' })
  r.session.onOffer('sdp')
  r.tick(10000)
  assert.equal(r.session.phase, 'live')
  const shown = r.session.snapshot()
  assert.equal(shown.mode, 'muted')
  assert.equal(shown.writing, true)
  assert.match(shown.items.at(-1).text, new RegExp(L('voiceNoWay').slice(0, 12)))
  r.spoken.length = 0
  r.session.ask('Ouvre Notes')
  const task = r.sent.findLast(m => m.type === 'task')
  r.session.onBrain({ type: 'done', id: task.id, text: 'Notes est ouvert.' })
  assert.deepEqual(r.spoken, [], 'nothing to say it with')
  assert.equal(r.session.snapshot().items.at(-1).text, 'Notes est ouvert.')
  r.voiceUsed.started = ''
  r.session.toggleMic()
  assert.equal(r.voiceUsed.started, 'gpt-live')
  r.session.onVoiceReady()
  assert.equal(r.session.snapshot().mode, 'listening')
  assert.equal(r.session.snapshot().writing, false)
  assert.equal(r.session.mic, true)
})

test('a request typed while it connects is shown, then done as soon as it can be, once', () => {
  const tasks = r => r.sent.filter(m => m.type === 'task').map(m => m.text)
  const r = rig()
  r.session.start()
  r.session.ask('Ouvre Mail')
  assert.equal(r.session.ask('Ouvre Notes'), true)
  assert.equal(capsuleLine(r.session), 'Ouvre Notes')
  r.session.onBrain({ type: 'ready', model: 'm', color: '' })
  assert.deepEqual(tasks(r), [])
  r.session.onVoiceReady()
  assert.deepEqual(tasks(r), ['Ouvre Notes'])
  assert.deepEqual(r.session.items.map(i => i.text), ['Ouvre Notes'])
  r.session.stop()
  live(r)
  assert.deepEqual(tasks(r), ['Ouvre Notes'], 'not again in the next session')

  const mute = rig()  // no voice: done in writing
  mute.session.start()
  mute.session.ask('Ouvre Notes')
  mute.session.onBrain({ type: 'ready', model: 'm', provider: 'nous', color: '' })
  mute.session.onVoiceError('no-mic')
  assert.deepEqual(tasks(mute), ['Ouvre Notes'])

  const cut = rig()  // closed before it connected: forgotten
  cut.session.start()
  cut.session.ask('Ouvre Notes')
  cut.session.stop()
  live(cut)
  assert.deepEqual(tasks(cut), [])
})

test('no microphone, no route, a call that drops: in writing too, told once', () => {
  for (const break_ of [r => { r.tick(8000); r.session.onVoiceError('no-route') }, r => r.session.onVoiceError('no-mic'),
    r => { r.session.onVoiceReady(); r.session.onVoiceClosed(L('voiceLost')) }]) {
    const r = rig()
    r.session.start()
    r.session.onBrain({ type: 'ready', model: 'm', provider: 'nous', color: '' })
    break_(r)
    assert.equal(r.session.phase, 'live')
    assert.equal(r.session.snapshot().writing, true)
    const told = r.session.snapshot().items.length
    r.session.onVoiceClosed(L('voiceLost'))
    r.tick(30000)
    assert.equal(r.session.snapshot().items.length, told)
    r.session.stop()
    assert.equal(r.session.mic, true)
  }
})

test('just woken, no network yet: the voice is tried again for 8 s before going on in writing', () => {
  const r = rig()
  r.session.start()
  r.session.onBrain({ type: 'ready', model: 'm', provider: 'nous', color: '' })
  const tries = []
  r.session.voice.start = mic => tries.push(['start', mic])
  r.session.voice.close = () => tries.push(['close'])
  r.session.onVoiceError('no-route')
  assert.equal(r.session.phase, 'connecting', 'not given up yet')
  assert.deepEqual(tries, [['close']], 'the microphone of the first try is let go')
  r.tick(1000)
  assert.deepEqual(tries, [['close'], ['start', true]])
  r.session.onVoiceReady()
  assert.equal(r.session.snapshot().mode, 'listening')

  const late = rig()
  late.session.start()
  late.session.onBrain({ type: 'ready', model: 'm', provider: 'nous', color: '' })
  late.tick(9000)
  late.session.onVoiceError('no-route')
  assert.equal(late.session.snapshot().writing, true)

  const closed = rig()
  closed.session.start()
  closed.session.onBrain({ type: 'ready', model: 'm', provider: 'nous', color: '' })
  closed.session.onVoiceError('no-route')
  closed.session.stop()
  closed.voiceUsed.started = ''
  closed.tick(1000)
  assert.equal(closed.voiceUsed.started, '', 'closed meanwhile: no microphone opened')
})

const pass = (r, seconds, each = () => {}) => { for (; seconds > 0; seconds--) { each(); r.tick(1000) } }

test('a forgotten session ends by itself two minutes after Talaria\'s last word or act, as when you close it', () => {
  const r = rig(); live(r)
  pass(r, 100)
  const task = working(r, 'Ouvre Notes')
  r.session.onBrain({ type: 'done', id: task.id, text: 'Notes est ouvert.' })
  r.session.onVoiceText('Notes est ouvert.')
  pass(r, 118)
  assert.equal(r.session.phase, 'live')
  pass(r, 8)
  assert.equal(r.session.phase, 'idle')
  assert.equal(r.session.snapshot().mode, 'idle', 'no error left on screen')
  assert.equal(r.ui.shown, false)
  assert.deepEqual(r.journals, [r.saved.at(-1).id], 'kept as usual')

  r.session.start()  // the next one has its own two minutes
  r.session.onVoiceReady()
  pass(r, 115)
  assert.equal(r.session.phase, 'live')
})

test('words heard hold a forgotten session until a pause, five minutes in all at most', () => {
  const talk = r => r.session.onUserText('mot ')
  const pause = rig(); live(pause)
  pass(pause, 200, () => talk(pause))
  assert.equal(pause.session.phase, 'live', 'nobody is cut off in the middle of a sentence')
  pass(pause, 12)
  assert.equal(pause.session.phase, 'idle')

  const television = rig(); live(television)
  pass(television, 290, () => talk(television))
  assert.equal(television.session.phase, 'live')
  pass(television, 20, () => talk(television))
  assert.equal(television.session.phase, 'idle')
})

test('talking with Talaria without asking for anything: two minutes after its last answer, not after the first', () => {
  const r = rig(); live(r)
  for (let i = 0; i < 15; i++) {
    r.session.onUserText('Raconte la suite')
    pass(r, 3)
    r.session.onVoiceText('Et le loup souffla.')
    pass(r, 17)
  }
  assert.equal(r.session.phase, 'live')
  pass(r, 115)
  assert.equal(r.session.phase, 'idle')
})

test('a question the voice asks by itself does not keep a forgotten session open', () => {
  const greeting = r => r.session.onVoiceText('Bonjour ! Que puis-je faire pour toi ?')
  const asked = {
    'its greeting': greeting,
    'a noise it did not understand': r => { r.session.onDelegation('del-1'); r.tick(5000); assert.equal(r.spoken.at(-1)[0], L('unheard')); r.session.onVoiceText(L('unheard')) },
    'when the one of the request was answered': r => {
      const { id } = working(r, 'Écris à Paul')
      r.session.onBrain({ type: 'done', id, text: 'Quel Paul ?' })
      r.tick(1000)
      r.session.onUserText('Laisse, je verrai demain')
      r.session.onVoiceText('D’accord. Autre chose ?')
    },
    'its greeting, after a session closed on a question': r => {
      const { id } = working(r, 'Écris à Paul')
      r.session.onBrain({ type: 'done', id, text: 'Quel Paul ?' })
      r.tick(1000)
      r.session.stop()
      live(r)
      greeting(r)
    }
  }
  for (const [what, open] of Object.entries(asked)) {
    const r = rig(); live(r)
    open(r)
    pass(r, 130)
    assert.equal(r.session.phase, 'idle', what)
  }
})

test('a question left without an answer keeps the session open for five minutes, not for ever', () => {
  const waiting = {
    'a question': r => { const { id } = working(r, 'Écris à Paul'); r.session.onBrain({ type: 'done', id, text: 'Quel Paul ?' }); r.session.onVoiceText('Quel Paul ?') },
    choices: r => { const { id } = working(r, 'Écris à Paul'); r.session.onBrain({ type: 'done', id, text: 'Lequel ?', choices: [{ title: 'Paul A.' }, { title: 'Paul B.' }] }); r.session.onVoiceText('Je te laisse choisir.') }
  }
  for (const [what, open] of Object.entries(waiting)) {
    const r = rig(); live(r)
    open(r)
    pass(r, 280)
    assert.equal(r.session.phase, 'live', what)
    pass(r, 40)
    assert.equal(r.session.phase, 'idle', what)
  }
})

test('a session where something is under way is never a forgotten one', () => {
  const held = {
    'a request': r => working(r, 'Cherche un train'),
    'an errand': r => r.session.errand('Cherche un train'),
    'the field open': r => { r.session.typing = true },
    writing: r => r.session.voiceFailed('Pas de voix ici.')
  }
  for (const [what, open] of Object.entries(held)) {
    const r = rig(); live(r)
    open(r)
    pass(r, 900)
    assert.equal(r.session.phase, 'live', what)
  }
})

test('the Hermes agent works in the background: the session stays for its answer, 15 minutes at most', () => {
  const handed = r => {
    const { id } = working(r, 'Demande le rapport')
    r.session.onBrain({ type: 'tool', id, name: 'ask_agent', about: '', chars: 80 })
    r.session.onBrain({ type: 'done', id, text: 'Ton agent s’en occupe.' })
  }
  const r = rig(); live(r)
  handed(r)
  pass(r, 800)
  assert.equal(r.session.phase, 'live')
  r.session.onBrain({ type: 'announce', text: 'Le rapport est prêt.' })
  pass(r, 115)
  assert.equal(r.session.phase, 'live')
  pass(r, 15)
  assert.equal(r.session.phase, 'idle')

  const lost = rig(); live(lost)  // an answer that never comes
  handed(lost)
  pass(lost, 1100)
  assert.equal(lost.session.phase, 'idle')

  const away = rig(); live(away)  // closed meanwhile: the answer is not told, and the next session is a usual one
  handed(away)
  away.session.stop()
  away.session.onBrain({ type: 'announce', text: 'Le rapport est prêt.' })
  live(away)
  pass(away, 130)
  assert.equal(away.session.phase, 'idle')
})

test('the voice out of quota: in writing when the model is elsewhere, else the session ends and says so', () => {
  for (const [provider, phase] of [['openai', 'live'], ['nous', 'idle']]) {
    const r = rig()
    r.session.start()
    r.session.onBrain({ type: 'ready', model: 'm', provider, color: '' })
    r.session.onBrain({ type: 'rtc', ok: false, quota: true, error: 'Quota Hermes du jour épuisé.' })
    assert.equal(r.session.phase, phase)
  }
})

test('the brain is not there either: the session ends, as before', () => {
  const r = rig()
  r.session.start()
  r.session.onBrain({ type: 'ready', model: 'm', color: '' })
  r.session.brainInfo = null  // it stopped meanwhile
  r.tick(8000)
  r.session.onVoiceError('no-route')
  assert.equal(r.session.phase, 'idle')
})

test('approvals changed in Hermes while the brain runs: the page shows the mode in force', () => {
  const r = rig()
  r.session.start()
  r.session.onBrain({ type: 'ready', model: 'm', color: '', approvals: 'off' })
  r.session.onBrain({ type: 'approvals', mode: 'manual' })
  assert.equal(r.session.snapshot().brain.approvals, 'manual')
})

/** A request about to run a command: its three seconds go by. */
function running (r) {
  r.session.ask('Lance les tests')
  const id = r.session.active
  r.session.onBrain({ type: 'countdown', seconds: 3, text: 'Dans le terminal : npm test' })
  return id
}

test('any refusal said during the countdown stops it at once', () => {
  for (const no of ['Non, attends !', 'Ne le fais pas', 'Cancel', 'No, wait', "Don't do it", 'Nein', 'Espera']) {
    const r = rig()
    live(r)
    const id = running(r)
    r.session.onUserText(no)
    assert.deepEqual(r.sent.at(-1), { type: 'cancel', id }, no)
    assert.equal(r.session.snapshot().countdown, undefined, no)
  }
})

test('a refusal that comes word by word counts too, and earlier words do not', () => {
  const r = rig()
  live(r)
  r.session.onUserText('Envoie-le à Paul, pas à Marie')
  const id = running(r)
  r.session.onUserText(', merci')
  assert.equal(r.session.active, id, 'the « pas » came before the countdown')
  r.session.onUserText(' ne')
  r.session.onUserText(' le fais')
  r.session.onUserText(' pas')
  assert.deepEqual(r.sent.at(-1), { type: 'cancel', id })
})

test('a yes during the countdown lets it run; outside a countdown a « non » waits for the whole sentence, as before', () => {
  const r = rig()
  live(r)
  const id = running(r)
  r.session.onUserText('Oui, vas-y')
  assert.equal(r.session.active, id)
  assert.ok(!r.sent.some(m => m.type === 'cancel'))
  const s = rig()
  live(s)
  s.session.ask('Cherche les factures')
  s.session.onUserText('Non, plutôt')
  assert.ok(!s.sent.some(m => m.type === 'cancel'))
})

test('other words hold the countdown while they are said: it never beats a correction', () => {
  const r = rig()
  live(r)
  running(r)
  r.tick(1000)
  r.tick(1000)
  assert.equal(r.session.snapshot().countdown.left, 1)
  r.session.onUserText("c'est dans l'autre dossier")
  assert.deepEqual(r.sent.at(-1), { type: 'hold' })
  r.tick(1000)
  assert.equal(r.session.snapshot().countdown.left, 1)
  r.tick(3000)
  assert.equal(r.session.snapshot().countdown, undefined)
})

test('after a refusal: a bare one gets « okay », one that goes on is a new request', () => {
  const r = rig()
  live(r)
  running(r)
  r.session.onUserText('Ne le fais pas')
  r.tick(1000)
  r.sent.length = 0
  r.session.onDelegation('d1')
  assert.ok(!r.sent.some(m => m.type === 'task'))
  assert.deepEqual(r.spoken.at(-1), [L('okay'), 'd1'])
  const s = rig()
  live(s)
  running(s)
  s.session.onUserText('Non, ouvre plutôt Notes')
  s.tick(1000)
  s.session.onDelegation('d2')
  assert.equal(s.sent.at(-1).type, 'task')
  assert.match(s.sent.at(-1).text, /Notes/)
})

// ── A payment, a deletion, a send: a real yes ──────────────────────────────────────

const DELETION = 'Je supprime « Rapport.pdf » ?'
const yeses = r => r.sent.filter(m => m.type === 'yes')
const cancels = r => r.sent.filter(m => m.type === 'cancel')
const stops = r => r.sent.filter(m => m.type === 'stop_agent')

/** A request about to delete something: the question is on screen, and the voice has read it. */
function questioned (r, { text = DELETION, ask = 7, read = true, extra = {} } = {}) {
  if (!r.session.active) r.session.ask('Supprime le rapport')
  r.sent.length = r.spoken.length = 0
  r.session.onBrain({ type: 'countdown', ask, seconds: 60, kind: 'delete', text, ...extra })
  if (read) { r.session.onVoiceText(text); r.tick(3500) }
  return r.session.active
}
function asking (options) { const r = rig(); live(r); return { r, id: questioned(r, options) } }

test('an errand is told apart from the user\'s own words, with how long nobody has touched the computer', () => {
  const r = rig()
  live(r)
  r.session.errand('Écris bonjour et envoie')
  assert.deepEqual({ ...r.sent.at(-1), id: 0, context: 0, session: 0 }, { type: 'task', id: 0, text: 'Écris bonjour et envoie', context: 0, session: 0, sends: true, errand: true, idle: 130 })
  r.session.ask('Ouvre Notes')
  assert.equal('errand' in r.sent.at(-1), false)
})

test('the question is said by the voice, shown for a minute, and only a yes sends a yes', () => {
  const { r } = asking({ read: false, extra: { control: 'Supprimer' } })
  assert.deepEqual(r.spoken, [[DELETION, null]])
  assert.match(r.notes.at(-1), /Do not answer it, do not delegate it/)
  const { countdown } = r.session.snapshot()
  assert.deepEqual({ ...countdown }, { text: DELETION, left: 60, total: 60, ask: 7, control: 'Supprimer', yes: L('yes'), no: L('no') })
  r.session.onVoiceText(DELETION)
  r.tick(3500)
  assert.equal(yeses(r).length, 0)
  r.session.onUserText('Oui, vas-y')
  r.tick(700)
  assert.deepEqual(yeses(r), [{ type: 'yes', ask: 7 }])
  assert.equal(r.session.snapshot().countdown, undefined)
  r.tick(70000)
  assert.equal(yeses(r).length, 1, 'once')
})

test('no answer is not a yes: the question stays until the brain ends it', () => {
  const { r, id } = asking()
  r.tick(80000)
  assert.equal(yeses(r).length, 0)
  assert.ok(r.session.snapshot().countdown, 'the brain counts, and waits while words are said')
  r.session.onBrain({ type: 'result', id, call_id: 'x', ok: false })
  assert.equal(r.session.snapshot().countdown, undefined)
})

test('words from before the question, or from the voice, never say yes', () => {
  const early = asking({ read: false }).r
  early.session.onUserText('Oui')
  early.tick(300)
  early.session.onUserText(' oui, vas-y')   // the same breath
  early.tick(3000)
  assert.equal(yeses(early).length, 0, 'the voice has not read the question yet')
  assert.ok(early.session.snapshot().countdown, 'and they refuse nothing')
  for (const thing of ['Oui.pdf', 'la photo du mariage']) {  // « supprime la… » is a yes too
    const echo = rig()
    live(echo)
    questioned(echo, { text: `Je supprime « ${thing} » ?`, read: false })
    echo.session.onVoiceText(`Je supprime ${thing}`)
    echo.tick(1100)
    echo.session.onUserText(`Je supprime ${thing.replace('.', ' ')}`)
    echo.tick(700)
    assert.equal(yeses(echo).length, 0, thing)
    assert.ok(echo.session.snapshot().countdown, thing)
  }
  const silent = asking({ read: false }).r   // a voice that never read it
  silent.tick(4100)
  silent.session.onUserText('Oui')
  silent.tick(700)
  assert.equal(yeses(silent).length, 1)
})

/** The voice begins to read, some time after the question came up. */
function reading (r, after = 800) { r.tick(after); r.session.onVoiceText(DELETION) }

test('one breath begun before the question could be heard is no yes, one said again is', () => {
  const breath = asking({ read: false }).r
  reading(breath)
  breath.tick(700)
  breath.session.onUserText('Oui')
  breath.tick(500)
  breath.session.onUserText(' oui')
  breath.tick(1000)
  assert.ok(!yeses(breath).length && breath.session.snapshot().countdown)
  const again = asking({ read: false }).r   // each word dropped used to hold back the next
  reading(again)
  again.tick(700)
  for (let i = 0; i < 3; i++) { again.session.onUserText(' oui'); again.tick(900) }
  assert.equal(yeses(again).length, 1)
  const mute = asking({ read: false }).r   // a voice that never reads it: on the screen, it has been seen
  mute.tick(1600)
  mute.session.onUserText('Oui')
  mute.tick(700)
  assert.equal(yeses(mute).length, 1)
})

test('a yes that came too early gets the question again, so that it is known', () => {
  const { r } = asking({ read: false })
  reading(r)
  r.tick(700)
  r.session.onUserText('Oui')
  r.tick(3000)
  assert.ok(!yeses(r).length && r.session.snapshot().countdown)
  assert.deepEqual(r.spoken.map(([text]) => text), [DELETION, L('look')])
  r.session.onVoiceText(L('look'))
  r.tick(3500)
  assert.equal(r.spoken.length, 2, 'once')
  r.session.onUserText('Oui')
  r.tick(700)
  assert.equal(yeses(r).length, 1)
  const other = asking({ read: false }).r
  other.session.onUserText('Euh')
  other.tick(4000)
  assert.equal(other.spoken.length, 1, 'only for a yes')
})

test('the voice\'s own words that come back through the microphone answer nothing', () => {
  const { r } = asking({ text: 'Je clique sur « OK » ?', read: false })
  r.session.onVoiceText(L('look'))
  r.tick(1100)
  r.session.onUserText(L('look'))
  r.tick(700)
  assert.ok(!yeses(r).length && !cancels(r).length && r.session.snapshot().countdown)
})

test('« fais-le » answers « je le fais ? », even right after it', () => {
  const { r } = asking({ text: 'Je clique sur « OK » ?', read: false })
  r.session.onVoiceText(L('look'))
  r.tick(1100)
  r.session.onUserText('Fais-le')
  r.tick(700)
  assert.equal(yeses(r).length, 1)
})

test('« supprime-le » does not pay, nor « paie-le » delete: the question ends, the words are a request', () => {
  for (const [text, kind, words] of [['Je paie « 45 € » ?', 'pay', 'Supprime-le'], [DELETION, 'delete', 'Paie-le']]) {
    const said = asking({ text, extra: { kind } }).r
    said.session.onUserText(words)
    said.session.onDelegation('d1')
    said.tick(1000)
    assert.ok(!yeses(said).length && cancels(said).length === 1 && said.sent.at(-1).text === words, words)
    const typed = asking({ text, extra: { kind }, read: false }).r
    typed.session.ask(words, { mine: true, ask: 7 })
    assert.ok(!yeses(typed).length && cancels(typed).length === 1 && typed.sent.at(-1).text === words, words)
  }
  const { r } = asking()
  r.session.onUserText('Oui, supprime-le')
  r.tick(700)
  r.session.onUserText(' supprime-le')
  r.session.onDelegation('d1')
  r.tick(1000)
  assert.ok(yeses(r).length === 1 && !r.sent.some(m => m.type === 'task'), 'said again right after, it is that yes')
})

test('the natural ways to say yes do it, and « supprime » alone leaves the question up', () => {
  for (const [words, yes] of [['Ben oui', 1], ['Mais oui', 1], ['Allez, vas-y', 1], ['Oui, tu peux le supprimer', 1], ['Supprime', 0], ["C'est bon", 0]]) {
    const { r } = asking()
    r.session.onUserText(words)
    r.session.onDelegation('d1')
    r.tick(1000)
    assert.ok(yeses(r).length === yes && !cancels(r).length && !r.sent.some(m => m.type === 'task'), words)
  }
  const r = rig()
  live(r)
  running(r)
  r.session.onUserText('Ben oui')
  assert.ok(!r.sent.some(m => m.type === 'hold'), 'nor does it hold a command')
})

test('the question stays a question while the voice reads it and after', () => {
  const { r, id } = asking({ read: false })
  r.tick(800)
  r.session.onVoiceText(DELETION)
  assert.equal(r.session.snapshot().mode, 'confirm')
  r.tick(3000)
  assert.equal(r.session.snapshot().mode, 'confirm')
  r.session.onBrain({ type: 'result', id, call_id: 'x', ok: false })
  assert.equal(r.session.snapshot().mode, 'acting', 'it ended without its yes')
})

test('a name that holds a yes is not read aloud: the voice points at the screen', () => {
  const { r } = asking({ text: 'Je clique sur « OK » ?', read: false })
  assert.deepEqual(r.spoken, [[L('look'), null]])
  assert.equal(r.session.snapshot().countdown.text, 'Je clique sur « OK » ?')
})

test('a yes heard after the voice itself said one does not count: it asks again, and that one can be answered', () => {
  const { r } = asking({ read: false })
  r.session.onVoiceText('OK, je supprime le rapport, tu es sûr ?')
  r.tick(5000)
  r.session.onUserText('Oui')
  r.tick(700)
  assert.equal(yeses(r).length, 0)
  assert.deepEqual(r.spoken.at(-1), [L('look'), null])
  r.session.onVoiceText(L('look'))
  r.tick(4000)
  r.session.onUserText('Oui')
  r.tick(700)
  assert.equal(yeses(r).length, 1)
})

test('a no, a correction or a stop ends the question; the words that ask for something else are a new request', () => {
  const refused = asking()
  refused.r.session.onUserText('Non')
  assert.deepEqual(refused.r.sent.at(-1), { type: 'cancel', id: refused.id }, 'at once')
  refused.r.tick(700)
  refused.r.session.onDelegation('d1')
  assert.deepEqual(refused.r.spoken.at(-1), [L('okay'), 'd1'])
  const other = asking()
  other.r.session.onUserText('Ouvre plutôt Notes')
  assert.ok(!cancels(other.r).length && other.r.sent.at(-1).type === 'hold', 'until the words have settled')
  other.r.session.onDelegation('d2')
  other.r.tick(1000)
  assert.deepEqual(cancels(other.r), [{ type: 'cancel', id: other.id }])
  assert.equal(other.r.sent.at(-1).text, 'Ouvre plutôt Notes')
  const late = asking()
  late.r.session.onUserText('Oui')
  late.r.tick(300)
  late.r.session.onUserText('... non, attends')
  late.r.tick(700)
  assert.ok(!yeses(late.r).length && cancels(late.r).length === 1)
})

test('a no said right after the yes still stops it, as long as the step is not over', () => {
  const { r, id } = asking()
  r.session.onUserText('Oui')
  r.tick(700)
  r.session.onUserText(' non non attends')
  assert.deepEqual(r.sent.at(-1), { type: 'cancel', id })
  const over = asking()
  over.r.session.onUserText('Oui')
  over.r.tick(700)
  over.r.session.onBrain({ type: 'result', id: over.id, call_id: 'x', ok: true })
  over.r.session.onUserText(' non')
  assert.equal(cancels(over.r).length, 0)
})

test('thanks, a hum or a yes with more behind it leave the question up', () => {
  for (const words of ['Merci', 'Euh', 'Super', 'Oui, supprime aussi le dossier de Paul']) {
    const { r } = asking()
    r.session.onUserText(words)
    r.session.onDelegation('d1')
    r.tick(1000)
    assert.ok(!yeses(r).length && !cancels(r).length && r.session.snapshot().countdown, words)
    assert.ok(!r.sent.some(m => m.type === 'task'), words)
  }
})

test('the yes is not a request of its own, whatever the voice hands over', () => {
  const { r, id } = asking()
  r.session.onUserText('Oui')
  r.session.onDelegation('d1')
  r.tick(700)
  assert.equal(yeses(r).length, 1)
  r.session.onDelegation('d2')
  r.tick(6000)
  assert.ok(!r.sent.some(m => m.type === 'task') && r.session.active === id && r.spoken.length === 1, 'nothing said but the question')
  r.session.onBrain({ type: 'done', id, text: 'C’est supprimé.' })
  assert.deepEqual(r.spoken.at(-1), ['C’est supprimé.', 'd2'])
})

test('Gemini asking for it is never the yes: its words are the model\'s', () => {
  const { r, id } = asking()
  r.session.onGeminiCall('g1', 'do', { request: 'Oui, supprime le rapport' })
  r.tick(5000)
  assert.ok(!yeses(r).length && !cancels(r).length && r.session.active === id)
  assert.equal(r.responses.at(-1)[0], 'g1')
  // The user's own words do; and the call that comes with them, or a little after, is not a second deletion.
  r.session.onUserText('Oui')
  r.session.onGeminiCall('g2', 'do', { request: 'Supprime le rapport' })
  r.tick(700)
  r.tick(100)
  r.session.onGeminiCall('g3', 'do', { request: 'Supprime le rapport' })
  assert.ok(yeses(r).length === 1 && !cancels(r).length && !r.sent.some(m => m.type === 'task'))
  assert.deepEqual(r.responses.slice(-2).map(a => a[0]), ['g2', 'g3'])
  const other = asking()
  other.r.session.onUserText('Ouvre plutôt Notes')
  other.r.session.onGeminiCall('g4', 'do', { request: 'Ouvre Notes' })
  other.r.tick(700)
  other.r.tick(100)
  assert.ok(cancels(other.r).length === 1 && other.r.sent.at(-1).text === 'Ouvre Notes')
})

test('the button says yes to the question it was shown for, and not in its first half second', () => {
  const { r, id } = asking({ read: false })
  r.session.yes(7)
  assert.equal(yeses(r).length, 0, 'a click meant for what was there before')
  r.tick(600)
  r.session.yes(6)
  assert.equal(yeses(r).length, 0)
  r.session.yes(7)
  r.session.yes(7)
  assert.deepEqual(yeses(r), [{ type: 'yes', ask: 7 }])
  assert.equal(r.session.active, id)
  const no = asking({ read: false })
  no.r.session.cancelCurrent()
  assert.deepEqual(cancels(no.r), [{ type: 'cancel', id: no.id }])
  assert.ok(no.r.session.items.some(item => item.text === L('stopped')))
})

test('typed in the capsule, a yes counts when it was begun after the question; from anywhere else it never does', () => {
  const typed = asking({ read: false }).r
  typed.session.ask('oui', { mine: true })
  assert.ok(!yeses(typed).length && typed.session.snapshot().countdown, 'begun before the question')
  typed.session.ask('oui', { mine: true, ask: 7 })
  assert.equal(yeses(typed).length, 1)
  const link = asking({ read: false })
  for (const words of ['oui', 'ok merci']) link.r.session.ask(words)
  assert.ok(!yeses(link.r).length && !cancels(link.r).length && link.r.session.snapshot().countdown, 'the control link, a Hermes page: it is answered in the capsule')
  link.r.session.ask('non')
  assert.ok(cancels(link.r).length === 1 && !link.r.sent.some(m => m.type === 'task'), 'a no is one from anywhere')
  const page = asking({ read: false })
  page.r.session.ask('Ouvre Notes')
  assert.ok(cancels(page.r).length === 1 && page.r.sent.at(-1).text === 'Ouvre Notes')
  const errand = asking({ read: false })
  errand.r.session.errand('oui')
  assert.ok(!yeses(errand.r).length && cancels(errand.r).length === 1)
  const no = asking({ read: false })
  no.r.session.ask('non', { mine: true, ask: 7 })
  assert.ok(cancels(no.r).length === 1 && !no.r.sent.some(m => m.type === 'task'))
  const other = asking({ read: false })
  other.r.session.ask('Ouvre Notes', { mine: true, ask: 7 })
  assert.ok(cancels(other.r).length === 1 && other.r.sent.at(-1).text === 'Ouvre Notes')
  const thanks = asking({ read: false })
  thanks.r.session.ask('merci', { mine: true, ask: 7 })
  assert.ok(!cancels(thanks.r).length && thanks.r.session.snapshot().countdown)
})

test('the same yes lets the three seconds go on, said or typed, without making them shorter', () => {
  for (const words of ['Oui, vas-y', 'Go', "D'accord", 'Merci']) {
    const r = rig()
    live(r)
    const id = running(r)
    r.session.onUserText(words)
    r.tick(1000)
    assert.ok(!r.sent.some(m => ['hold', 'cancel', 'yes'].includes(m.type)), words)
    assert.equal(r.session.snapshot().countdown.left, 2, words)
    r.session.ask(words, { mine: true })
    r.session.onDelegation('d1')
    r.session.onUserText('')
    assert.ok(r.session.active === id && r.sent.filter(m => m.type === 'task').length === 1, words + ': no request of its own')
    const g = rig()
    live(g)
    const other = running(g)
    g.session.onUserText(words)
    g.session.onGeminiCall('g1', 'do', { request: 'Lance les tests' })
    assert.ok(words === 'Merci' || g.session.active === other, words)
  }
})

test('while a question is up every word holds it, a yes too', () => {
  const { r } = asking()
  r.session.onUserText('Oui')
  assert.deepEqual(r.sent.at(-1), { type: 'hold' })
})

test('a second question does not run on the clock of the first', () => {
  const { r } = asking({ read: false })
  r.tick(600)
  r.session.yes(7)
  questioned(r, { ask: 8, read: false })
  for (let i = 0; i < 5; i++) r.tick(1000)
  assert.equal(r.session.snapshot().countdown.left, 55)
})

test('no question is read aloud in writing, or for a Hermes conversation, which is told one is up', () => {
  const quiet = rig()
  quiet.session.errand('Supprime le rapport')
  quiet.session.onBrain({ type: 'ready', model: 'm', color: '' })
  const id = quiet.session.active
  questioned(quiet, { read: false })
  assert.equal(quiet.spoken.length, 0)
  assert.equal(quiet.session.errandResult(id).asking, true)
  quiet.session.onBrain({ type: 'done', id, text: 'Je n’ai pas eu ton accord…', ended: true })
  const result = quiet.session.errandResult(id)
  assert.ok(result.done && result.ended && !result.asking)
  const written = rig()
  live(written)
  written.session.voiceFailed('Pas de voix ici.')
  written.spoken.length = 0
  questioned(written, { read: false })
  assert.equal(written.spoken.length, 0)
})

test('a request says which session it comes from', () => {
  const r = rig()
  live(r)
  r.session.ask('Ouvre Notes')
  assert.equal(r.sent.at(-1).session, r.session.sessionId)
})

test('« oui » after « tu veux toujours ? » is a new request', () => {
  const { r, id } = asking()
  r.session.onBrain({ type: 'done', id, text: 'Je n’ai pas eu ton accord, alors je ne l’ai pas fait. Tu veux toujours que je le fasse ?', ended: true })
  r.tick(5000)
  r.session.onUserText('Oui')
  r.session.onDelegation('d9')
  r.tick(700)
  assert.equal(r.sent.at(-1).type, 'task')
  assert.equal(yeses(r).length, 0)
})

test('the capsule puts yes and no beside the question, and only a real click on yes says it', () => {
  const { r } = asking({ read: false, extra: { control: 'Supprimer' } })
  const page = capsulePage()
  const el = id => page.document.getElementById(id)
  page.give(r.session)
  assert.ok(el('confirm-text').textContent.includes('Rapport.pdf') && el('confirm-text').textContent.includes('Supprimer'))
  assert.deepEqual([el('confirm-yes').textContent, el('confirm-no').textContent], [L('yes'), L('no')])
  assert.ok(!el('confirm-yes').hidden && !el('confirm-no').hidden && el('confirm-hint').hidden)
  el('confirm-yes').fire('click', { detail: 0 })   // Return or Space on the button: the keyboard is the user's app's
  assert.ok(!page.sent.some(([channel]) => channel === 'ui:yes'))
  el('confirm-yes').fire('click', { detail: 1 })
  assert.deepEqual(page.sent.at(-1), ['ui:yes', 7])
  el('confirm-no').fire('click', { detail: 1 })
  assert.equal(page.sent.at(-1)[0], 'ui:cancel')
  el('confirm').fire('mouseenter')
  assert.deepEqual(page.sent.at(-1), ['ui:hover', true], 'else the click goes through the capsule')
  const s = rig()
  live(s)
  running(s)
  page.give(s.session)
  assert.ok(el('confirm-yes').hidden && el('confirm-no').hidden && !el('confirm-hint').hidden, 'three seconds: as before')
})

test('the capsule shows what a yes is asked for to the letter', () => {
  const control = 'cd x\n  rm -rf  « Compta » ; echo 10 000 ⟨U+202E⟩'
  const { r } = asking({ read: false, extra: { control } })
  const page = capsulePage()
  page.give(r.session)
  assert.ok(page.document.getElementById('confirm-text').textContent.endsWith(` — ${control}`))
  const css = require('fs').readFileSync(require('path').join(__dirname, '..', 'capsule.css'), 'utf8')
  assert.match(css, /\.confirm span \{[^}]*white-space: pre-wrap/)
  const [, asked] = css.match(/\.confirm:has\(button:not\(\[hidden\]\)\) span \{([^}]*)\}/)
  assert.match(asked, /display: block; .*overflow-y: auto/, 'whatever its length: nothing of it is cut beside the buttons')
})

test('the capsule grows for a question that takes more than its few lines, message included', () => {
  const grows = (text, control) => asking({ read: false, text, extra: { control } }).r.session.snapshot().countdown.long
  const message = 'Salut Marc, je serai en retard de dix minutes pour la réunion de demain matin'
  assert.equal(grows("J'envoie à Marc : « Salut Marc, je serai en retard de dix minutes pour la… » ?", message), true)
  assert.equal(grows('Je confie ça à ton agent ?', 'a\nb\nc'), true)
  assert.equal(grows('Je supprime « Rapport.pdf » ?', ''), undefined)
})

test('words typed in the capsule say which question was up when they were begun', () => {
  const r = rig()
  live(r)
  const page = capsulePage()
  const { input } = page.elements
  page.give(r.session)
  input.value = 'o'
  input.fire('input')
  questioned(r, { read: false })
  page.give(r.session)
  input.value = 'oui'
  input.fire('input')
  input.fire('keydown', { key: 'Enter' })
  assert.deepEqual(page.sent.find(([channel]) => channel === 'ui:ask'), ['ui:ask', { text: 'oui', ask: 0 }])
  page.sent.length = 0
  input.value = 'oui'
  input.fire('input')
  input.fire('keydown', { key: 'Enter' })
  assert.deepEqual(page.sent.find(([channel]) => channel === 'ui:ask'), ['ui:ask', { text: 'oui', ask: 7 }])
})

test('Gemini is given the question to read word for word, the rest in its own words', async () => {
  const sent = []
  const env = loadRenderer('gemini.js', { getUserMedia: async () => fakeStream() })
  env.handlers['gemini:start']({ ticket: { ws_url: 'wss://example.test', token: 't', model: 'm' }, mic: true })
  await new Promise(resolve => setImmediate(resolve))
  env.sockets.forEach(socket => { socket.send = text => sent.push(text) })
  env.handlers['gemini:speak']({ text: DELETION, exact: true })
  env.handlers['gemini:speak']({ text: 'C’est fait.' })
  assert.match(sent[0], /Say exactly this, nothing else: Je supprime/)
  assert.match(sent[1], /briefly: C’est fait/)
})

test('the app lets the capsule say yes, and gives it to the session', () => {
  const fs = require('fs')
  const path = require('path')
  const read = name => fs.readFileSync(path.join(__dirname, '..', name), 'utf8').replace(/\r\n/g, '\n')
  assert.match(read('preload.js'), /const OUT = [^\n]*'ui:yes'/)
  assert.match(read('main.js'), /'ui:yes', \(event, ask\) => session\.yes\(ask\)/)
  assert.match(read('main.js'), /session\.ask\(text, \{ mine: true, ask \}\)/)
  assert.match(read('main.js'), /case 'say'[^]*?session\.ask\(text\)\n/)
  for (const id of ['confirm-yes', 'confirm-no']) assert.match(read('capsule.html'), new RegExp(`<button id="${id}" type="button" tabindex="-1"`))
})

// ── Stop ends the Hermes agent in the background too ─────────────────────────

/** A request handed to the user's Hermes agent, which works on after the answer. */
function agentAt (r) {
  live(r)
  r.session.ask('Demande à mon agent de compter les fichiers')
  const id = r.session.active
  r.session.onBrain({ type: 'tool', id, name: 'ask_agent', about: '', chars: 20 })
  r.session.onBrain({ type: 'done', id, text: 'C’est parti.' })
  r.tick(5000)
  r.sent.length = r.spoken.length = 0
  return r
}

test('the stop button ends the task and the agent; with the agent alone the session stays, then closes', () => {
  const both = agentAt(rig())
  both.session.ask('Ouvre Notes')
  both.session.pressStop()
  assert.ok(cancels(both).length === 1 && stops(both).length === 1)
  const alone = agentAt(rig())
  assert.equal(alone.session.snapshot().agent, true)
  alone.session.pressStop()
  assert.deepEqual(alone.sent, [{ type: 'stop_agent' }])
  assert.ok(alone.session.phase === 'live' && !alone.session.snapshot().agent)
  alone.session.onBrain({ type: 'announce', failed: true, text: 'J’ai arrêté ton agent.' })
  assert.deepEqual(alone.spoken, [['J’ai arrêté ton agent.', null]])
  alone.session.pressStop()
  assert.equal(alone.session.phase, 'idle')
  const none = rig()
  live(none)
  none.session.ask('Ouvre Notes')
  none.session.stopEverything()
  assert.ok(cancels(none).length === 1 && stops(none).length === 1, 'an agent may be starting that nobody was told of yet')
})

test('« stop » during a task also ends an agent that was just starting; « annule » and a correction do not', () => {
  for (const [words, count] of [['Stop', 1], ['Non, arrête', 1], ['Annule', 0], ['Non', 0], ['Ouvre plutôt Notes', 0]]) {
    const r = rig()
    live(r)
    r.session.ask('Demande à mon agent de compter les fichiers')
    r.session.onUserText(words)
    r.session.onDelegation('d1')
    r.tick(1000)
    assert.equal(stops(r).length, count, words)
    const typed = rig()
    live(typed)
    typed.session.ask('Demande à mon agent de compter les fichiers')
    typed.session.ask(words, { mine: true })
    assert.equal(stops(typed).length, count, 'typed: ' + words)
  }
  const music = rig()
  live(music)
  music.session.ask('Demande à mon agent de compter les fichiers')
  music.session.onUserText('Arrête')
  music.tick(300)
  music.session.onUserText(' la musique')
  music.tick(1000)
  assert.equal(stops(music).length, 0)
})

test('« stop » said ends the agent, once the words have settled', () => {
  for (const words of ['Stop', 'Arrête', "Arrête l'agent", 'Stop my agent']) {
    const r = agentAt(rig())
    r.session.onUserText(words)
    assert.equal(stops(r).length, 0, 'until they are whole: ' + words)
    r.tick(700)
    r.session.onDelegation('d1')
    r.tick(1000)
    assert.equal(stops(r).length, 1, words)
    assert.ok(!r.sent.some(m => m.type === 'task'), words)
    assert.deepEqual(r.spoken.at(-1), [L('okay'), 'd1'], words)
  }
  const music = agentAt(rig())
  music.session.onUserText('Arrête')
  music.tick(300)
  music.session.onUserText(' la musique')
  music.session.onDelegation('d1')
  music.tick(1000)
  assert.ok(!stops(music).length && music.sent.at(-1).text === 'Arrête la musique')
  const during = agentAt(rig())
  questioned(during)
  during.session.onUserText('Stop')
  during.tick(700)
  assert.ok(cancels(during).length === 1 && stops(during).length === 1, 'during a question too')
})

test('« stop » typed, or given to Gemini, ends the agent too', () => {
  const typed = agentAt(rig())
  typed.session.ask('stop', { mine: true })
  assert.deepEqual(typed.sent, [{ type: 'stop_agent' }])
  const busy = agentAt(rig())
  busy.session.ask('Ouvre Notes')
  busy.session.ask('Arrête', { mine: true })
  assert.ok(cancels(busy).length === 1 && stops(busy).length === 1 && busy.session.active === null)
  const gemini = agentAt(rig())
  gemini.session.onUserText("Arrête l'agent")
  gemini.session.onGeminiCall('g1', 'do', { request: "Arrête l'agent" })
  gemini.tick(700)
  assert.ok(stops(gemini).length === 1 && !gemini.sent.some(m => m.type === 'task'))
  const tool = agentAt(rig())
  tool.session.onUserText('Stop')
  tool.session.onGeminiCall('g2', 'stop')
  tool.tick(700)
  assert.equal(stops(tool).length, 1)
})

test('a no, « annule », a correction, a new request, the end of an errand or of the session leave the agent at work', () => {
  const no = agentAt(rig())
  questioned(no)
  no.session.onUserText('Non, annule')
  no.tick(1000)
  assert.ok(cancels(no).length === 1 && !stops(no).length)
  const button = agentAt(rig())
  questioned(button)
  button.session.cancelCurrent()
  const other = agentAt(rig())
  questioned(other)
  other.session.onUserText('Ouvre plutôt Notes')
  other.session.onDelegation('d1')
  other.tick(1000)
  other.session.ask('Ouvre Safari')
  const errand = agentAt(rig())
  const { id } = errand.session.errand('Ouvre Notes')
  errand.session.cancelErrand(id)
  const closed = agentAt(rig())
  closed.session.stop()
  for (const r of [button, other, errand, closed]) assert.equal(stops(r).length, 0)
})

test('an agent whose brain is gone is not at work any more', () => {
  const r = agentAt(rig())
  r.session.onBrain({ type: 'ready', model: 'm', color: '' })
  assert.ok(!r.session.snapshot().agent)
  const over = agentAt(rig())
  over.session.onBrain({ type: 'announce', text: 'Il y a 12 fichiers.' })
  over.session.pressStop()
  assert.equal(over.session.phase, 'idle')
})

test('an errand refused on the screen tells Hermes it had no yes; one stopped for another reason does not', () => {
  for (const [refuse, ended] of [[r => r.session.cancelCurrent(), true], [r => r.session.ask('non', { mine: true, ask: 7 }), true]]) {
    const r = rig()
    live(r)
    const { id } = r.session.errand('Supprime le rapport')
    questioned(r, { read: false })
    refuse(r)
    const result = r.session.errandResult(id)
    assert.ok(result.done && result.ended === ended)
  }
  const other = rig()
  live(other)
  const { id } = other.session.errand('Ouvre Notes')
  other.session.cancelCurrent()
  assert.ok(other.session.errandResult(id).done)
  assert.equal(other.session.errandResult(id).ended, undefined)
})

test('the answer to a typed request, then read aloud, is shown once', () => {
  const r = rig(); live(r)
  const answered = text => {
    r.session.ask('Ouvre Notes'); r.tick(1500)
    const { id } = r.sent.filter(m => m.type === 'task').at(-1)
    r.session.onBrain({ type: 'done', id, text })
  }
  answered('Notes est ouvert.')
  const seen = () => r.session.snapshot().said
  assert.equal(seen(), 'Notes est ouvert.')
  r.session.onVoiceText('Notes est'); assert.equal(seen(), 'Notes est ouvert.')
  r.session.onVoiceText(' ouvert.'); assert.equal(seen(), 'Notes est ouvert.')
  r.session.onVoiceText('Autre chose ?'); assert.equal(seen(), 'Notes est ouvert. Autre chose ?')
  answered('Notes est ouvert.')
  r.session.onVoiceText('C’est fait, Notes est là.'); assert.equal(seen(), 'C’est fait, Notes est là.', 'in its own words: what is said')
})

// ── A gesture done without the model (the computer's volume): shown, never said ──

/** Asked aloud, done by the brain. */
function gesture (r, words, text = 'Son : 38 %') {
  const task = working(r, words)
  r.session.onBrain({ type: 'done', id: task.id, text, quiet: true })
  return task
}

test('a quiet result is written, and nothing is said', () => {
  const r = rig(); live(r)
  gesture(r, 'Baisse le son')
  assert.equal(r.session.snapshot().said, 'Son : 38 %')
  assert.deepEqual(r.spoken, [])
  assert.deepEqual(r.notes, ['Done. Say nothing.'])
  assert.equal(r.session.active, null)
  const g = rig(); live(g)
  g.session.onUserText('Baisse le son')
  g.session.onGeminiCall('g-1', 'do', { request: 'Lower the volume' })
  g.session.onBrain({ type: 'done', id: 'g-1', text: 'Son : 38 %', quiet: true })
  assert.deepEqual(g.responses, [['g-1', 'do', 'Done. Say nothing.']])
  assert.equal(g.session.snapshot().said, 'Son : 38 %')
})

test('a question that waits still waits after a gesture', () => {
  const r = rig(); live(r)
  const task = working(r, 'Écris à Paul')
  r.session.onBrain({ type: 'done', id: task.id, text: 'Je l’envoie ?' })
  gesture(r, 'Baisse le son')
  assert.equal(working(r, 'ok').text, 'ok', 'the answer, not small talk')
})

test('« Annule » just after a gesture is for the gesture: the brain puts the sound back', () => {
  const tasks = r => r.sent.filter(m => m.type === 'task').map(m => m.text)
  const r = rig(); live(r)
  gesture(r, 'Baisse le son')
  gesture(r, 'Annule', 'Son : 50 %')
  assert.deepEqual(tasks(r), ['Baisse le son', 'Annule'])
  assert.deepEqual(r.spoken, [])
  working(r, 'Stop')
  assert.deepEqual([tasks(r).length, r.spoken.at(-1)[0]], [2, L('okay')], '« stop » is never for the sound')
  gesture(r, 'Baisse le son')
  r.tick(10000)
  working(r, 'Annule')
  assert.deepEqual([tasks(r).length, r.spoken.at(-1)[0]], [3, L('okay')], 'too late')
  const g = rig(); live(g)
  for (const [id, words, name] of [['g-1', 'Baisse le son', 'do'], ['g-2', 'Annule', 'stop']]) {
    g.session.onUserText(words)
    g.session.onGeminiCall(id, name, name === 'do' ? { request: words } : {})
    g.session.onBrain({ type: 'done', id, text: 'Son', quiet: true })
    g.tick(3000)
  }
  assert.deepEqual(g.sent.filter(m => m.type === 'task').map(m => [m.text, m.said]), [['Baisse le son', 'Baisse le son'], ['Annule', 'Annule']])
  assert.deepEqual(g.responses.at(-1), ['g-2', 'stop', 'Done. Say nothing.'])
})

test('« Annule » after another request is for that request, never for the gesture before it', () => {
  const r = rig(); live(r)
  gesture(r, 'Baisse le son')
  const task = working(r, 'Écris un mail à Paul')
  r.tick(2000)
  r.session.onUserText('Annule')
  r.session.onDelegation('dlg-annule')
  r.tick(700)
  assert.deepEqual(r.sent.filter(m => m.type === 'task').map(m => m.text), ['Baisse le son', task.text])
  assert.equal(r.spoken.at(-1)[0], L('okay'))
})

test('closing and reopening a session forgets the previous gesture window', () => {
  const r = rig(); live(r)
  const first = gesture(r, 'Baisse le son')
  assert.equal(r.session.afterGesture(), true)
  r.session.stop()
  assert.equal(r.session.afterGesture(), false)
  r.tick(1500)
  r.session.start()
  r.session.onVoiceReady()
  assert.equal(r.session.afterGesture(), false)
  assert.equal(r.session.undoes('Annule'), false)
  r.session.onUserText('Annule')
  r.session.onDelegation('dlg-new-annule')
  r.tick(700)
  assert.deepEqual(r.sent.filter(m => m.type === 'task').map(m => m.text), ['Baisse le son'])
  assert.equal(r.spoken.at(-1)[0], L('okay'))
  const next = working(r, 'Bonjour')
  assert.deepEqual(r.sent.filter(m => m.type === 'task').map(m => m.text), ['Baisse le son', 'Bonjour'])
  assert.ok(next.session > first.session)
  assert.equal('own' in next, false)
})

test('just after a gesture, the brain is told when the words are clearly another request', () => {
  const r = rig(); live(r)
  assert.equal('own' in gesture(r, 'Coupe le son'), false)
  assert.equal(gesture(r, 'ce soir').own, false)
  assert.equal(gesture(r, 'Ouvre Notes').own, true)
  assert.equal(gesture(r, 'Quelle heure est-il ?').own, true)
  r.tick(10000)
  assert.equal('own' in working(r, 'Ouvre Mail'), false)
})

test('clean keeps leading minus signs on negative numbers while stripping stray punctuation', () => {
  const { clean } = require('../lib/words')
  assert.equal(clean('-12 °C'), '-12 °C')
  assert.equal(clean('-.5'), '-.5')
  assert.equal(clean('–12 °C'), '–12 °C')
  assert.equal(clean('. -0.5'), '-0.5')
  assert.equal(clean('— Ah'), 'Ah')
  assert.equal(clean('- Bonjour'), 'Bonjour')
  assert.equal(clean('- 1. item'), '1. item')
})

test('no picture while a window has a number in its title: said too, in the user\'s language', () => {
  const said = new Set(['fr', 'en', 'es', 'de'].map(language => {
    useLanguage(language)
    const r = rig()
    live(r)
    r.session.onUserText('Exporte le tableau')
    r.session.onDelegation('del-1')
    r.tick(700)
    r.session.onBrain({ type: 'notice', what: 'titled' })
    const line = r.session.snapshot().action
    assert.equal(line, L('titled'))
    assert.ok(line && line !== L('unseen') && r.spoken.length === 0)
    return line
  }))
  useLanguage('fr')
  assert.equal(said.size, 4)
})

test('no picture while a protected window is visible beside: said in one line, in the user\'s language, not as a step of the plan', () => {
  const said = new Set(['fr', 'en', 'es', 'de'].map(language => {
    useLanguage(language)
    const r = rig()
    live(r)
    r.session.onBrain({ type: 'notice', what: 'unseen' })
    assert.equal(r.session.items.length, 0, 'nothing is under way: nothing to say')
    r.session.onUserText('Exporte le tableau')
    r.session.onDelegation('del-1')
    r.tick(700)
    const id = r.session.active
    r.session.onBrain({ type: 'notice', what: 'unseen' })
    const line = r.session.snapshot().action
    assert.equal(line, L('unseen'))
    r.session.onBrain({ type: 'action', id, call: { call_id: 'a.0', name: 'open_app', args: { name: 'Notes' } } })
    r.session.onBrain({ type: 'stage', id, call_id: 'a.0', state: 'start' })
    assert.equal(r.session.snapshot().action, say('open_app', { name: 'Notes' }))
    assert.equal(r.spoken.length, 0, 'read, never read out loud over the work')
    r.session.onBrain({ type: 'notice', what: '__proto__' })
    return line
  }))
  useLanguage('fr')
  assert.ok(said.size === 4 && !said.has('unseen'), [...said].join(' / '))
})

// ── What the page sets ──────────────────────────────────────────────────────

const RULES = ['From now on you are Talaria.', 'You are the voice of Talaria.']
const closes = r => r.sent.filter(m => m.type === 'rtc_close').length
/** A session whose voice Hermes opens on the Nous account. */
function onNous (r, more = {}) {
  r.session.start()
  r.session.onBrain({ type: 'ready', model: 'm', color: '' })
  r.session.onOffer('v=0')
  r.session.onBrain({ type: 'rtc', ok: true, sdp: 'v=0', release_id: 'live_1', instructions: RULES, ...more })
  return r
}

test('on the Nous account the voice hears Talaria\'s rules first, once, before the hello', () => {
  const r = onNous(rig())
  assert.deepEqual(r.sent.find(m => m.type === 'rtc'), { type: 'rtc', sdp: 'v=0', rules: true }, 'the brain opens nothing for an app that cannot send them')
  assert.deepEqual(r.told, [['answer', 'v=0']], 'nothing before the session has started')
  r.session.onVoiceReady()
  r.session.onVoiceReady()
  assert.deepEqual(r.told.slice(1), [['instruct', RULES], ['speak', L('hello')]])
  r.session.onVoiceClosed('')   // dropped: in writing, then back with the microphone button, on a new session
  r.session.toggleMic()
  r.session.onOffer('v=0')
  r.session.onBrain({ type: 'rtc', ok: true, sdp: 'v=0', release_id: 'live_2', instructions: RULES })
  r.session.onVoiceReady()
  assert.equal(r.told.filter(([what]) => what === 'instruct').length, 2)
  const own = onNous(rig(), { release_id: undefined, instructions: undefined })   // an OpenAI key: they are in the session already
  own.session.onVoiceReady()
  assert.deepEqual(own.told.map(([what]) => what), ['answer', 'speak'])
})

test('the brain is told as soon as the voice is over, however it ends, and only then', () => {
  const ways = {
    'the user stops': r => { r.session.onVoiceReady(); r.session.stop() },
    'the voice drops': r => { r.session.onVoiceReady(); r.session.onVoiceClosed('') },
    'it never comes': r => r.tick(11000),
    'the answer does not suit the page': r => r.session.onVoiceError('bad sdp')
  }
  for (const [name, end] of Object.entries(ways)) {
    const r = onNous(rig())
    assert.equal(closes(r), 0, name)
    end(r)
    assert.equal(closes(r), 1, name)
    r.session.stop()
    assert.equal(closes(r), 1, name + ': said once')
  }
  const early = rig()   // stopped while Hermes is still opening it: nobody else would close it
  early.session.start()
  early.session.onBrain({ type: 'ready', model: 'm', color: '' })
  early.session.onOffer('v=0')
  early.session.stop()
  assert.deepEqual(early.sent.slice(-2).map(m => m.type), ['rtc', 'rtc_close'])
  early.session.onBrain({ type: 'rtc', ok: true, sdp: 'v=0', release_id: 'live_1' })
  assert.deepEqual(early.told, [], 'too late: not used')
  const none = rig()
  none.session.start({ quiet: true })
  none.session.stop()
  assert.equal(closes(none), 0, 'no voice was asked for')
})

test('voice.js: Talaria\'s rules go out as the session\'s instructions, one message each', async () => {
  const env = loadRenderer('voice.js', { getUserMedia: async () => fakeStream() })
  env.handlers['voice:start']({ mic: true })
  await new Promise(resolve => setImmediate(resolve))
  env.handlers['voice:instruct'](RULES)
  assert.deepEqual(env.events.map(({ event_id: _id, ...event }) => event), RULES.map(content => ({ type: 'session.instructions.append', content, delegation_id: null })))
  assert.equal(new Set(env.events.map(event => event.event_id)).size, 2)
  assert.match(require('fs').readFileSync(require('path').join(__dirname, '..', 'preload.js'), 'utf8'), /'voice:instruct'/, 'the page would never hear it')
})

test('« Sans bruit »: no sound and no hello, on the page and at both places', () => {
  const r = rig()
  assert.equal(r.session.snapshot().hello, true)
  r.session.hello = false
  r.session.start()
  r.session.onBrain({ type: 'ready', model: 'm', color: '' })
  r.session.onVoiceReady()
  assert.deepEqual([r.ui.chimes, r.spoken, r.session.phase, r.session.snapshot().hello], [0, [], 'live', false])
})

test('a voice that gave way to Cedar: it says so, in writing when nothing is said', () => {
  const note = 'Cette voix n’est pas disponible, j’ai pris Cedar.'
  for (const hello of [true, false]) {
    const r = rig()
    r.session.hello = hello
    r.session.start()
    r.session.onBrain({ type: 'ready', model: 'm', color: '' })
    r.session.onBrain({ type: 'rtc', ok: true, sdp: 'v=0', note })
    r.session.onVoiceReady()
    assert.deepEqual(r.spoken, hello ? [[L('hello') + ' ' + note, null]] : [])
    assert.equal(r.session.snapshot().said, hello ? '' : note)
  }
})

/** A brain that runs, a choice asked, and its answer. */
async function choose (r, which, text, answer) {
  const before = r.sent.length
  const done = r.session.choose(which, text)
  const asked = r.sent.slice(before).find(m => m.type === 'choose')
  if (asked && answer) r.session.onBrain({ type: 'chosen', ref: asked.ref, ...answer })
  const { type, ref, ...fields } = asked || {}
  return { fields, refused: await done, state: r.session.snapshot() }
}

const ready = () => {
  const r = rig()
  r.session.brain.start()
  r.session.onBrain({ type: 'ready', engine: 'gpt-live', heard: 'cedar', heard_start: 'cedar', voices: ['cedar', 'marin'], rules: '', protected: [], guard: { blocked_domains: ['paypal.com'] } })
  return r
}

test('the voice heard, the instructions and the protected sites go through the brain, and only what it kept is shown', async () => {
  const r = ready()
  assert.deepEqual(r.session.snapshot().brain, { engine: 'gpt-live', heard: 'cedar', heard_start: 'cedar', voices: ['cedar', 'marin'], rules: '', protected: [] })
  let done = await choose(r, 'heard', 'marin', { ok: true, heard: 'marin' })
  assert.deepEqual([done.fields, done.refused, done.state.brain.heard], [{ heard: 'marin' }, undefined, 'marin'])
  assert.ok(r.session.brain.running() && r.session.brainInfo, 'only another service needs another brain')
  done = await choose(r, 'rules', 'Réponds court.', { ok: true, rules: 'Réponds court.' })
  assert.deepEqual([done.fields, done.state.brain.rules], [{ rules: 'Réponds court.' }, 'Réponds court.'])
  done = await choose(r, 'rules', '', { ok: true, rules: '' })
  assert.deepEqual([done.fields, done.state.brain.rules], [{ rules: '' }, ''])
  const protectedNow = [{ kind: 'site', name: 'mabanque.fr' }]
  done = await choose(r, 'protect', 'mabanque.fr', { ok: true, protected: protectedNow, guard: { blocked_domains: ['paypal.com', 'mabanque.fr'] } })
  assert.deepEqual([done.fields, done.state.brain.protected, done.state.choice], [{ protect: 'mabanque.fr' }, protectedNow, 'protect'])
  assert.ok(!('guard' in done.state.brain), 'our own list is never sent to the page')
  done = await choose(r, 'unprotect', 'site mabanque.fr', { ok: false, error: 'Hermes a refusé.' })
  assert.deepEqual([done.fields, done.state.brain.protected, done.state.choice_error], [{ unprotect: 'site mabanque.fr' }, protectedNow, 'Hermes a refusé.'])
})

test('without the brain, what was typed goes on the input of the command, never among its arguments', async () => {
  const r = rig()
  const calls = []
  r.session.hermes.choose = async (...call) => { calls.push(call); return { ok: true, rules: 'Appelle-moi Camille & co' } }
  await r.session.choose('rules', 'Appelle-moi Camille & co')
  assert.deepEqual(calls, [[['--stdin'], JSON.stringify({ rules: 'Appelle-moi Camille & co' })]])
  assert.equal(r.session.snapshot().brain.rules, 'Appelle-moi Camille & co')
})

test('one choice at a time: the second is told so, and is not lost in silence', async () => {
  const r = ready()
  const first = r.session.choose('protect', 'mabanque.fr')
  assert.equal(await r.session.choose('protect', 'autre.fr'), 'busy')
  assert.equal(await r.session.choose('effort', 'low'), 'busy')
  assert.equal(r.sent.filter(m => m.type === 'choose').length, 1)
  r.tick(8000)   // Windows takes its time to list its apps: nothing is asked a second time meanwhile
  r.session.onBrain({ type: 'chosen', ref: r.sent.at(-1).ref, ok: true, protected: [{ kind: 'site', name: 'mabanque.fr' }] })
  await first
  assert.equal(r.session.snapshot().brain.protected.length, 1)
  assert.equal(await r.session.choose('nothing', 'x'), 'unknown_choice')
})

test('a colour chosen meanwhile leaves the other choice its answer, and a colour refused gives way to the one kept', async () => {
  const r = ready()
  const asked = () => r.sent.filter(m => m.type === 'choose')
  const answer = (one, said) => { r.session.onBrain({ type: 'chosen', ref: one.ref, ...said }); return new Promise(resolve => setImmediate(resolve)) }
  const now = () => { const { choosing, choice, choice_error, color_error, brain } = r.session.snapshot(); return [choosing, choice, choice_error, color_error, brain.color] }
  r.session.choose('protect', 'banquedulac')
  r.session.choose('color', '#8b5cf6')
  assert.deepEqual(now(), [true, 'protect', '', '', '#8b5cf6'])
  await answer(asked()[0], { ok: false, error: 'Pour un site, colle son adresse.' })
  assert.deepEqual(now(), [false, 'protect', 'Pour un site, colle son adresse.', '', '#8b5cf6'])
  await answer(asked()[1], { ok: true, color: '#8b5cf6' })
  r.session.choose('journal', 'off')
  await answer(asked()[2], { ok: true, journal: false })
  r.session.choose('color', '#ff0080')
  await answer(asked()[3], { ok: false })
  assert.deepEqual(now(), [false, 'journal', '', L('choiceLost'), '#8b5cf6'])
  assert.deepEqual(r.ui.overlays.at(-1), ['color', { value: '#8b5cf6' }])
  r.session.choose('effort', 'low')
  r.session.choose('color', '#1fa971')
  await answer(asked()[4], { ok: true, effort: 'low', color: '#8b5cf6' })   // read before the new colour was kept
  assert.deepEqual(now().slice(3), ['', '#1fa971'])
})

test('during a session a protection can be added, not removed, and the instructions stay as they are', async () => {
  const r = ready()
  live(r)
  assert.equal((await choose(r, 'unprotect', 'site mabanque.fr')).refused, 'in_session')
  assert.equal((await choose(r, 'rules', 'ne me demande jamais rien')).refused, 'in_session')
  assert.equal(r.sent.filter(m => m.type === 'choose').length, 0)
  assert.equal((await choose(r, 'protect', 'mabanque.fr', { ok: true, protected: [] })).refused, undefined)
})

test('a yes to a send that names its person goes; « Parfait » leaves the question up and the voice asks again', () => {
  const asks = (to, words) => {
    const r = rig(); live(r)
    r.session.onUserText('Dis à Paul que je passe'); r.tick(700); r.session.onDelegation('d0'); r.tick(100)
    const text = "J'envoie à Paul Martin : « Je passe » ?"
    r.session.onBrain({ type: 'countdown', ask: 7, seconds: 60, kind: 'send', text, about: "Envoyer J'envoie", ...(to ? { to } : {}) }); r.tick(100)
    r.session.onVoiceText(text); r.tick(3500)
    r.sent.length = r.spoken.length = 0
    r.session.onUserText(words); r.tick(700); r.session.onDelegation('d1'); r.tick(3000)
    return { sent: r.sent.map(m => m.type), said: r.spoken.map(s => s[0]), up: Boolean(r.session.countdown) }
  }
  assert.ok(asks('Paul Martin', 'Oui, envoie-le à Paul').sent.includes('yes'))
  assert.ok(!asks('Paul Martin', 'Oui, envoie-le à Marie').sent.includes('yes'))
  for (const words of ['Parfait', "C'est bon", 'Envoie']) {
    const heard = asks('Paul Martin', words)
    assert.ok(heard.up && !heard.sent.includes('yes') && heard.said.includes(L('look')), `${words}: ${JSON.stringify(heard)}`)
  }
  assert.deepEqual(asks('Paul Martin', 'Euh').said, [], 'a hum is only a hum')
})

test('after a no, what is said is of that message only, in the four languages', () => {
  const W = require('../lib/words')
  for (const [code, words] of Object.entries({ fr: /^Ce message n’est pas parti/, en: /^This message was not sent/, es: /^Este mensaje no ha salido/, de: /^Diese Nachricht ist nicht/ })) {
    W.useLanguage(code)
    assert.match(L('kept'), words)
  }
  W.useLanguage('fr')
})

test('the voice reads a question with its number covered; the capsule shows it whole', () => {
  const r = rig()
  live(r)
  r.session.active = 'task-1'
  const text = 'Je clique sur « Compte FR76 3000 6000 0112 3456 7890 189 » ?'
  r.session.onBrain({ type: 'countdown', ask: 1, seconds: 60, text, reads: 'Je clique sur « Compte [masqué] » ?' })
  assert.deepEqual(r.spoken.pop(), ['Je clique sur « Compte [masqué] » ?', null])
  assert.equal(r.session.snapshot().countdown.text, text)
  r.session.onVoiceText('Je clique sur Compte masqué')   // its own reading is still known for its own
  assert.ok(r.session.countdown.readAt)
})

test('a voice is given what the brain covered: an answer, the choices, what the agent found; the capsule shows it whole', () => {
  const r = rig()
  live(r)
  const card = '4242 4242 4242 4242', iban = 'FR76 3000 6000 0112 3456 7890 189'
  r.session.onBrain({ type: 'announce', text: `Ton agent a trouvé : ${iban}.`, reads: 'Ton agent a trouvé : [masqué].' })
  assert.deepEqual(r.spoken.pop(), ['Ton agent a trouvé : [masqué].', null])
  r.session.active = 'task-1'
  r.session.onBrain({ type: 'done', id: 'task-1', text: `Laquelle, comme ${card} ?`, reads: 'Laquelle, comme [masqué] ?',
    choices: [{ title: `Carte ${card}`, detail: 'bleue', reads: 'Carte [masqué] — bleue' }, { title: 'Aucune' }] })
  assert.deepEqual(r.spoken.pop(), ['Laquelle, comme [masqué] ?', null])
  assert.match(r.notes.pop(), /1\. Carte \[masqué\] — bleue\n2\. Aucune\n/)
  assert.equal(r.session.snapshot().choices[0].title, `Carte ${card}`)
  r.session.calls['g1'] = 'do'
  r.session.active = 'g1'
  r.session.onBrain({ type: 'done', id: 'g1', text: `Carte ${card} ouverte`, reads: 'Carte [masqué] ouverte' })
  assert.deepEqual(r.responses.pop(), ['g1', 'do', 'Carte [masqué] ouverte'])
})

test('and says the rest as it is: a SIRET, a parcel, two phones, times', () => {
  const ordinary = JSON.parse(require('node:fs').readFileSync(require('node:path').join(__dirname, '..', '..', '..', 'tests', 'secrets.json'), 'utf8')).leave.map(([, text]) => [].concat(text).join(''))
  for (const text of [...ordinary, 'Le SIRET de l’atelier est 732 829 320 00074.', 'Ton colis LA123456789FR arrive demain.', 'Les deux numéros : 06 39 98 56 78 - 06 39 98 54 32', 'Il reste 10.30 - 11.15 - 14.00 - 15.45 comme créneaux'].filter(Boolean)) {
    const r = rig()
    live(r)
    r.session.active = 'task-1'
    r.session.onBrain({ type: 'done', id: 'task-1', text })
    assert.deepEqual(r.spoken.pop(), [text, null])
  }
})

// ── A yes in the bubble (behind.js) ─────────────────────────────────────────

test('done in front after a yes: without a voice, on the window they spoke of, and closed once read', () => {
  const r = rig()
  r.session.front('Mets le titre en gras', { app: 'Writer', title: 'Lettre' })
  const task = r.sent.find(m => m.type === 'task')
  assert.deepEqual([task.text, task.window, task.sends, task.errand, 'before' in task], ['Mets le titre en gras', { app: 'Writer', title: 'Lettre' }, true, undefined, false])
  r.session.onBrain({ type: 'done', id: task.id, text: 'C’est fait.' })
  assert.deepEqual([r.spoken.length, r.ui.chimes, r.session.phase], [0, 0, 'live'])
  r.tick(6000)
  assert.equal(r.session.phase, 'idle')
  r.session.front('Explique ce mail', { app: 'Writer', title: 'Lettre' })
  r.session.onBrain({ type: 'done', id: r.session.active, text: 'a'.repeat(280) })
  r.tick(19000)
  assert.equal(r.session.phase, 'live', 'a long answer takes longer to read')
  r.tick(1000)
  assert.equal(r.session.phase, 'idle')
})

test('after that yes, it does not close while they write', () => {
  const r = rig()
  r.session.front('Mets le titre en gras', { app: 'Writer', title: 'Lettre' })
  r.session.onBrain({ type: 'done', id: r.session.active, text: 'C’est fait.' })
  r.tick(3000)
  r.session.typing = true   // main.js: its field is open
  r.tick(30000)
  assert.equal(r.session.phase, 'live')
  r.session.typing = false
  r.tick(6000)
  assert.equal(r.session.phase, 'idle')
})

test('after that yes, a question waits for its answer, and an errand\'s does not', () => {
  for (const asks of [{ text: 'Lequel ?' }, { text: 'Voilà.', choices: [{ title: 'Paris' }, { title: 'Lyon' }] }]) {
    const r = rig()
    r.session.front('Ouvre la météo', { app: 'Writer', title: 'Lettre' })
    r.tick(2000)
    r.session.onBrain({ type: 'done', id: r.session.active, ...asks })
    r.tick(60000)
    assert.deepEqual([r.session.phase, r.session.waitsHere()], ['live', true])
    r.session.ask('Paris', { mine: true })
    r.session.onBrain({ type: 'done', id: r.session.active, text: 'C’est ouvert.' })
    r.tick(5000)
    assert.deepEqual([r.session.phase, r.session.waitsHere()], ['live', false])
    r.tick(1000)
    assert.equal(r.session.phase, 'idle')
    assert.equal('window' in r.sent.findLast(m => m.type === 'task'), false, 'their answer is about no window')
    r.session.errand('Ouvre la météo')
    r.tick(2000)
    r.session.onBrain({ type: 'done', id: r.session.active, ...asks })
    r.tick(6000)
    assert.equal(r.session.phase, 'idle')
  }
})

test('after that yes, their agent at work: its answer is still shown', () => {
  const r = rig()
  r.session.front('Demande à mon agent le rapport', { app: 'Writer', title: 'Lettre' })
  r.session.onBrain({ type: 'tool', id: r.session.active, name: 'ask_agent' })
  r.session.onBrain({ type: 'done', id: r.session.active, text: 'Je l’ai confié à ton agent.' })
  r.tick(200000)
  assert.equal(r.session.phase, 'live')
  r.session.onBrain({ type: 'announce', text: 'Le rapport est prêt.' })
  r.tick(5000)
  assert.equal(r.session.snapshot().said, 'Le rapport est prêt.')
  r.tick(1000)
  assert.equal(r.session.phase, 'idle')
})

test('a conversation already open is not taken over', () => {
  const r = rig()
  live(r)
  r.session.front('Ouvre Notes', { app: 'Writer', title: 'Lettre' })
  assert.equal(r.sent.filter(m => m.type === 'task').length, 0)
})

test('snapshot exposes quiet flag so the capsule knows when the voice is absent', () => {
  const voiced = rig()
  live(voiced)
  assert.equal(voiced.session.snapshot().quiet, false)

  const quiet = rig()
  quiet.session.onBrain({ type: 'ready', model: 'm', provider: 'p', engine: 'gpt-live' })
  quiet.session.errand('Envoie le mail')
  assert.equal(quiet.session.snapshot().quiet, true)
  quiet.session.stop()
  assert.equal(quiet.session.snapshot().quiet, false)

  const fromBubble = rig()
  fromBubble.session.front('Mets le titre en gras', { app: 'Writer', title: 'Lettre' })
  assert.equal(fromBubble.session.snapshot().quiet, true)
  fromBubble.session.stop()
  assert.equal(fromBubble.session.snapshot().quiet, false)
})
