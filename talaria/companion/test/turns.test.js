'use strict'
// « Chacun son tour » (lib/turns.js, turns.js) with a real session, a stand-in page for the microphone and the sound, and a stand-in brain.
const test = require('node:test')
const assert = require('node:assert')
const fs = require('node:fs')
const path = require('node:path')
const vm = require('node:vm')
const { Session } = require('../lib/session')
const { Turns } = require('../lib/turns')
const { L, holdsYes, useLanguage } = require('../lib/words')

const settled = async () => { for (let i = 0; i < 5; i++) await Promise.resolve() }
const [HUSHED, ROOM, VOICE] = [0.002, 0.004, 0.1]

function rig () {
  let now = 1000
  const timers = [], sent = [], page = [], used = [], saved = [], ui = { chimes: 0, escape: false }
  let session = null, turns = null
  const clock = () => now
  const later = (fn, ms) => timers.push([now + ms, fn])
  const brain = { send: m => sent.push(m), start () {}, stop () {}, running: () => true }
  const live = what => (...args) => used.push([what, ...args])
  session = new Session({
    brain, clock, later,
    voice: { use: name => used.push(['use', name]), start: mic => used.at(-1)[1] === 'turns' ? turns.start(mic) : used.push(['start']), gemini: live('gemini'), respond: live('respond'),
      answer: live('answer'), instruct: live('instruct'), close: () => turns.close(), speak: text => turns.speak(text), note () {}, mute: muted => turns.mute(muted),
      cut: () => turns.cut(), listen: () => turns.listen() },
    ui: { changed () {}, idle: () => 130, chime: () => { ui.chimes++ }, show () {}, hide () {}, overlay () {}, escape: on => { ui.escape = on }, snap: async () => ({}), locked: () => false },
    hermes: { choose: async args => { used.push(['choose', ...args]); return { ok: true, engine: args[1] } }, journal () {}, token: async () => null },
    history: { save: s => saved.push(s) }
  })
  turns = new Turns({ brain, session, clock, later, page: (channel, payload) => page.push([channel, payload]) })
  const r = { session, turns, sent, page, used, saved, ui, at: clock,
    tell: m => { if (!turns.onBrain(m)) session.onBrain(m) },
    pass: ms => {
      for (const end = now + ms; now < end;) {
        now += 50
        for (let due; (due = timers.findIndex(([at]) => at <= now)) >= 0;) timers.splice(due, 1)[0][1]()
      }
    },
    /** What the microphone measures, ten times a second. */
    room: (ms, level) => { for (; ms > 0; ms -= 100) { r.pass(100); turns.onLevel(level) } },
    to: channel => page.filter(([name]) => name === channel).map(([, payload]) => payload),
    asked: type => sent.filter(m => m.type === type),
    listens: () => turns.doing === 'listening',
    /** They speak, and stop: the microphone closes, and the brain has the sound. */
    speak: () => {
      r.room(300, HUSHED); r.room(800, VOICE); r.room(1300, HUSHED)
      assert.deepEqual(page.at(-1), ['turns:shut', true])
      turns.onAudio({ id: r.to('turns:listen').at(-1), audio: 'GkXf' })
      return r.asked('hear').at(-1).id
    },
    says: words => { const id = r.speak(); r.tell({ type: 'heard', id, text: words }); return id },
    /** The answer under way is said to its end. */
    said: () => {
      const { id } = r.asked('say').at(-1)
      r.tell({ type: 'sound', id, rate: 24000, pcm: 'AAA=' })
      r.tell({ type: 'said', id, ok: true })
      turns.onPlayed({ id, ok: true })
    } }
  return r
}

/** Called, with this voice: its microphone is open. */
async function open (r) {
  r.session.start()
  r.tell({ type: 'ready', model: 'm', engine: 'turns', tickets: true, color: '' })
  r.tell({ type: 'token', id: r.asked('token').at(-1).id, ticket: { ok: true, engine: 'turns' } })
  await settled()
  r.pass(700)
  assert.ok(r.listens())
  return r
}

/** Something they asked for is under way. */
async function working (words = 'Écris à Paul') {
  const r = await open(rig())
  r.says(words)
  r.pass(700)
  assert.equal(r.session.active, 'turn-1')
  return r
}

const question = (r, more) => r.tell({ type: 'countdown', id: r.session.active, text: 'J’envoie ce message à Paul ?', kind: 'send', ask: 1, seconds: 60, ...more })

test('it opens on its sound alone, asks which voice is set now, and the microphone comes after that sound', async () => {
  const r = rig()
  r.session.start()
  assert.equal(r.ui.chimes, 1)
  r.tell({ type: 'ready', model: 'm', engine: 'turns', tickets: true })
  assert.deepEqual([r.used.at(-1), r.asked('token').length, r.session.phase], [['use', 'turns'], 1, 'connecting'])
  r.tell({ type: 'token', id: r.asked('token')[0].id, ticket: { ok: true, engine: 'turns' } })
  await settled()
  assert.equal(r.session.phase, 'live')
  r.pass(500)
  assert.deepEqual([r.to('turns:listen'), r.asked('say')], [[], []], 'no hello is said')
  r.pass(200)
  assert.deepEqual([r.to('turns:listen').length, r.session.mode, r.session.snapshot().mic], [1, 'listening', true])
})

test('another voice set since the brain started is the one that opens; without an answer, this one', async () => {
  const r = rig()
  r.session.start()
  r.tell({ type: 'ready', model: 'm', engine: 'turns', tickets: true })
  r.tell({ type: 'token', id: r.asked('token')[0].id, ticket: { ok: true, engine: 'gpt-live' } })
  await settled()
  assert.deepEqual(r.used.slice(-2), [['use', 'gpt-live'], ['start']])
  r.tell({ type: 'rtc', ok: false, engine: 'turns' })   // and back: that account is gone
  assert.deepEqual(r.used.at(-1), ['use', 'turns'])
  const old = rig()
  old.session.start()
  old.tell({ type: 'ready', model: 'm', engine: 'turns' })
  await settled()
  assert.equal(old.session.phase, 'live')
})

test('a sentence, then its answer: written down, done, said, and only then the microphone opens again', async () => {
  const r = await open(rig())
  const id = r.speak()
  assert.deepEqual(r.asked('hear'), [{ type: 'hear', id, audio: 'GkXf', mime: 'audio/webm' }])
  assert.deepEqual([r.session.mode, r.session.status], ['acting', L('working')], 'it is being written down')
  r.tell({ type: 'heard', id, text: 'Quelle heure est-il à Tokyo ?' })
  assert.equal(r.session.snapshot().you, 'Quelle heure est-il à Tokyo ?')
  r.pass(700)
  assert.equal(r.asked('task')[0].text, 'Quelle heure est-il à Tokyo ?')
  r.pass(20000)
  assert.equal(r.to('turns:listen').length, 1, 'nobody listens while it works')
  r.tell({ type: 'done', id: 'turn-1', text: 'Il est 21 h 12.' })
  const say = r.asked('say')[0]
  assert.equal(say.text, 'Il est 21 h 12.')
  assert.deepEqual([r.session.snapshot().said, r.session.mode], ['Il est 21 h 12.', 'speaking'], 'on the screen at once')
  r.tell({ type: 'sound', id: say.id, rate: 24000, pcm: 'AAA=' })
  r.tell({ type: 'said', id: say.id, ok: true })
  assert.deepEqual(r.page.slice(-2), [['turns:sound', { type: 'sound', id: say.id, rate: 24000, pcm: 'AAA=' }], ['turns:end', say.id]])
  r.pass(150000)
  assert.deepEqual([r.to('turns:listen').length, r.session.mode], [1, 'speaking'], 'a long answer: the session waits for its end')
  r.turns.onPlayed({ id: say.id, ok: true })
  r.pass(200)
  assert.equal(r.to('turns:listen').length, 1, 'the end of its own voice is not heard')
  r.pass(200)
  assert.deepEqual([r.listens(), r.session.mode], [true, 'listening'])
})

test('nobody speaks: the microphone rests, a click opens it again, and it stays on for the next session', async () => {
  const r = await open(rig())
  r.room(9500, ROOM)
  assert.ok(r.listens())
  r.room(700, ROOM)
  assert.deepEqual([r.page.at(-1), r.asked('hear')], [['turns:shut', false], []])
  const shown = r.session.snapshot()
  assert.deepEqual([shown.mic, shown.mode, shown.form, shown.status, r.session.mic], [false, 'muted', 'open', L('muted'), true])
  r.pass(60000)
  assert.equal(r.to('turns:listen').length, 1)
  r.session.toggleMic()
  r.pass(400)
  assert.deepEqual([r.listens(), r.session.mic, r.session.snapshot().mic], [true, true, true])
  r.room(11000, ROOM)
  r.pass(130000)
  assert.equal(r.session.phase, 'idle', 'it closes by itself as ever')
  await open(r)
  assert.ok(r.session.snapshot().mic)
})

test('a noisy room, a knock or a microphone that starts are not a voice; a voice in that room is, for a minute at most', async () => {
  const noisy = await open(rig())
  noisy.turns.onLevel(0)
  noisy.room(5000, 0.05)
  noisy.room(100, 0.3)
  noisy.room(4000, 0.05)
  assert.ok(noisy.listens())
  noisy.room(2000, 0.05)
  assert.deepEqual([noisy.asked('hear'), noisy.session.rests], [[], true])

  const r = await open(rig())
  r.room(1000, 0.05)
  for (let i = 0; i < 60; i++) { r.room(700, 0.3); r.room(200, 0.05) }
  assert.ok(r.listens())
  r.room(8000, 0.3)
  assert.deepEqual(r.page.at(-1), ['turns:shut', true])
})

test('a cough: the microphone opens again for what is left of its ten seconds, then rests', async () => {
  const r = await open(rig())
  r.tell({ type: 'heard', id: r.speak(), text: '' })
  assert.deepEqual([r.listens(), r.to('turns:listen').length], [true, 2])
  r.room(7000, ROOM)
  assert.ok(r.listens())
  r.room(1000, ROOM)
  assert.deepEqual([r.session.rests, r.to('turns:listen').length, r.session.items], [true, 2, []])
  const spoke = await open(rig())
  spoke.tell({ type: 'heard', id: spoke.speak(), text: '' })
  spoke.says('Ouvre Notes')
  spoke.pass(700)
  assert.equal(spoke.asked('task').at(-1).text, 'Ouvre Notes')
  const late = await open(rig())
  const id = late.speak()
  late.pass(9000)
  late.tell({ type: 'heard', id, text: '' })
  assert.deepEqual([late.session.rests, late.to('turns:listen').length], [true, 1])
})

test('a microphone that had not opened yet: it rests', async () => {
  const r = await open(rig())
  r.room(300, HUSHED); r.room(800, VOICE); r.room(1300, HUSHED)
  r.turns.onAudio({ id: r.turns.id, audio: '' })
  r.pass(5000)
  assert.deepEqual([r.session.rests, r.to('turns:listen').length], [true, 1])
})

test('people who talk further away do not make their sentence longer', async () => {
  const r = await open(rig())
  r.room(300, HUSHED)
  r.room(1500, 0.2)
  for (let i = 0; i < 2; i++) { r.room(300, 0.04); r.room(500, ROOM) }
  assert.deepEqual(r.page.at(-1), ['turns:shut', true])
  const soft = await open(rig())
  soft.room(300, HUSHED)
  soft.room(1500, 0.2)
  for (let i = 0; i < 4; i++) { soft.room(300, 0.08); soft.room(500, ROOM) }
  assert.ok(soft.listens(), 'they end lower than they began')
})

test('a yes to the question it has just read', async () => {
  const r = await working()
  question(r)
  assert.equal(r.asked('say').at(-1).text, 'J’envoie ce message à Paul ?')
  assert.equal(r.session.snapshot().said, 'J’envoie ce message à Paul ?')
  r.said()
  r.pass(400)
  assert.deepEqual([r.listens(), r.session.mode], [true, 'confirm'])
  r.says('Oui')
  r.pass(700)
  assert.deepEqual(r.asked('yes'), [{ type: 'yes', ask: 1 }])
  assert.equal(r.session.active, 'turn-1', 'it goes on')
  r.pass(5000)
  assert.equal(r.to('turns:listen').length, 2)
})

test('a no, or words that are neither: it stops, or the question still waits and the microphone opens again', async () => {
  const no = await working()
  question(no)
  no.said()
  no.pass(400)
  no.says('Non')
  no.pass(3000)
  assert.deepEqual([no.asked('yes'), no.asked('cancel').map(m => m.id), no.asked('say').at(-1).text], [[], ['turn-1'], L('kept')])
  const r = await working()
  question(r)
  r.said()
  r.pass(400)
  r.says('Euh')
  r.pass(1200)
  assert.ok(r.session.countdown && r.listens())
})

test('a yes begun, being written down or just coming back when a question comes is thrown away: that question is read, and waits', async () => {
  const errand = r => { r.session.errand('Écris à Paul'); question(r) }   // from the Hermes conversation
  const begun = r => { r.room(300, HUSHED); r.room(500, VOICE); errand(r); r.pass(100) }
  const written = r => { const id = r.speak(); errand(r); r.pass(100); r.tell({ type: 'heard', id, text: 'Oui' }) }
  const back = r => { const id = r.speak(); errand(r); r.tell({ type: 'heard', id, text: 'Oui' }) }
  for (const [name, comes] of Object.entries({ begun, written, back })) {
    const r = await open(rig())
    comes(r)
    r.pass(700)
    assert.deepEqual([r.asked('yes'), r.session.countdown?.ask, r.asked('say').map(m => m.text)], [[], 1, ['J’envoie ce message à Paul ?']], name)
    assert.ok(!r.session.items.some(item => item.text === 'Oui'), name)
    assert.deepEqual(r.asked('cancel').map(m => m.id), name === 'written' ? ['hear-1'] : [], name)
    r.said()
    r.pass(400)
    r.says('Oui')
    r.pass(700)
    assert.equal(r.asked('yes').length, 1, name)
  }
})

test('a question long to read keeps its minute to be answered', async () => {
  const r = await working()
  question(r)
  const { id } = r.asked('say').at(-1)
  for (let i = 0; i < 9; i++) { r.tell({ type: 'sound', id, rate: 24000, pcm: 'AAA=' }); r.pass(10000) }
  assert.deepEqual([r.session.snapshot().countdown.left, r.asked('hold').length >= 89], [60, true])
  r.said()
  r.pass(3000)
  assert.ok(r.session.snapshot().countdown.left < 60)
})

test('which one? The answer said is the choice', async () => {
  const r = await working('Ouvre le mont')
  r.tell({ type: 'done', id: 'turn-1', text: 'Lequel ?', choices: [{ title: 'Mont Blanc' }, { title: 'Brasparts' }] })
  assert.equal(r.asked('say').at(-1).text, 'Lequel ?')
  r.said()
  r.pass(400)
  assert.equal(r.session.snapshot().choice_hint, L('choiceHint'))
  r.room(10100, ROOM)
  assert.deepEqual([r.session.rests, r.session.snapshot().choice_hint], [true, L('choiceClick')], 'nobody hears its number any more')
  r.session.toggleMic()
  r.pass(400)
  r.says('Le deuxième')
  r.pass(700)
  assert.equal(r.asked('task').at(-1).text, 'Le deuxième (2. Brasparts)')
})

test('a gesture done without a word: the microphone opens again a second later', async () => {
  const r = await working('Baisse le son')
  r.tell({ type: 'done', id: 'turn-1', text: 'Son : 38 %', quiet: true })
  r.pass(800)
  assert.equal(r.to('turns:listen').length, 1)
  r.pass(400)
  assert.deepEqual([r.listens(), r.asked('say')], [true, []])
})

test('its voice is cut at once by the microphone button, a typed request, Escape, and the end; nothing left is said', async () => {
  const cuts = { button: r => r.session.toggleMic(), typed: r => r.session.ask('Ouvre Notes'), escape: r => r.session.pressEscape(), stop: r => r.session.pressStop(), end: r => r.session.stop() }
  for (const [name, cut] of Object.entries(cuts)) {
    const r = await working()
    r.tell({ type: 'done', id: 'turn-1', text: 'C’est écrit.' })
    r.turns.speak('Et ton agent a fini.')
    const { id } = r.asked('say').at(-1)
    r.tell({ type: 'sound', id, rate: 24000, pcm: 'AAA=' })
    r.sent.length = 0
    const before = r.page.length
    cut(r)
    assert.equal(r.page[before][0], 'turns:hush', name)
    assert.equal(r.sent[0].type, 'hush', name)
    r.tell({ type: 'sound', id, rate: 24000, pcm: 'AAA=' })   // on its way
    r.tell({ type: 'said', id, ok: true })
    r.pass(900)
    assert.ok(!r.page.slice(before + 1).some(([channel]) => ['turns:sound', 'turns:end'].includes(channel)) && !r.asked('say').length, name)
    assert.notEqual(r.session.mode, 'speaking', name)
  }
})

test('Escape and the stop button cut its voice alone: the session and the agent at work go on, and it listens', async () => {
  for (const press of ['pressEscape', 'pressStop']) {
    const r = await working()
    assert.equal(r.session.snapshot().speaks, false)
    r.tell({ type: 'tool', name: 'ask_agent' })
    r.tell({ type: 'done', id: 'turn-1', text: 'Ton agent s’en occupe.' })
    assert.deepEqual([r.ui.escape, r.session.snapshot().speaks], [true, true], press)
    r.session[press]()
    assert.deepEqual([r.ui.escape, r.session.phase, r.session.agentRuns, r.asked('stop_agent'), r.session.snapshot().speaks], [false, 'live', true, [], false], press)
    r.pass(1300)
    assert.ok(r.listens(), press)
  }
  const read = await working()
  question(read)
  read.said()
  assert.equal(read.ui.escape, true, 'the question still waits: Escape is a no')
  read.session.pressEscape()
  assert.deepEqual([read.asked('cancel').length, read.session.phase], [1, 'live'])
})

test('a microphone they turned off: the next session opens without its sound, and says so', async () => {
  const r = await open(rig())
  r.session.toggleMic()
  r.session.stop()
  r.session.start()
  r.tell({ type: 'token', id: r.asked('token').at(-1).id, ticket: { ok: true, engine: 'turns' } })
  await settled()
  assert.deepEqual([r.ui.chimes, r.session.phase, r.session.status, r.session.mode], [1, 'live', L('muted'), 'muted'])
})

test('a voice of Hermes in another language is told at the opening, and kept for the page', async () => {
  const r = rig()
  r.session.start()
  r.tell({ type: 'ready', model: 'm', engine: 'turns', tickets: true, accent: 'before' })
  assert.equal(r.session.snapshot().brain.accent, 'before')
  r.tell({ type: 'token', id: r.asked('token')[0].id, ticket: { ok: true, engine: 'turns', accent: 'Mets une voix française.', note: 'Mets une voix française.' } })
  await settled()
  assert.deepEqual([r.session.snapshot().said, r.session.snapshot().brain.accent, r.asked('say')], ['Mets une voix française.', 'Mets une voix française.', []])
  r.session.stop()
  r.session.start()
  r.tell({ type: 'token', id: r.asked('token').at(-1).id, ticket: { ok: true, engine: 'turns', accent: '' } })
  await settled()
  assert.deepEqual([r.session.items, r.session.snapshot().brain.accent], [[], ''])
})

test('the microphone button: off, the answers are still said and nobody listens; on again, it listens', async () => {
  const r = await working()
  r.session.toggleMic()
  assert.equal(r.session.mic, false)
  r.tell({ type: 'done', id: 'turn-1', text: 'C’est écrit.' })
  r.said()
  r.pass(5000)
  assert.deepEqual([r.asked('say').length, r.listens(), r.session.mode], [1, false, 'muted'])
  r.session.toggleMic()
  r.pass(400)
  assert.ok(r.session.mic && r.listens())
})

test('a sentence cut by a typed request goes nowhere', async () => {
  const r = await open(rig())
  const id = r.speak()
  r.session.ask('Ouvre Notes')
  assert.deepEqual(r.asked('cancel'), [{ type: 'cancel', id }])
  r.tell({ type: 'heard', id, text: 'Ferme Notes' })
  r.pass(3000)
  assert.deepEqual(r.asked('task').map(m => m.text), ['Ouvre Notes'])
})

test('something to say while they speak waits for the end of their sentence; before a word, the microphone closes', async () => {
  const r = await open(rig())
  r.room(300, HUSHED)
  r.room(500, VOICE)
  r.tell({ type: 'announce', text: 'Ton agent a fini.' })
  assert.deepEqual([r.listens(), r.asked('say')], [true, []])
  r.room(1300, HUSHED)
  r.turns.onAudio({ id: 'hear-1', audio: 'GkXf' })
  r.tell({ type: 'heard', id: 'hear-1', text: 'Ouvre Notes' })
  assert.equal(r.asked('say').length, 1)
  r.pass(700)
  assert.equal(r.asked('task').at(-1).text, 'Ouvre Notes')
  const early = await open(rig())
  early.tell({ type: 'announce', text: 'Ton agent a fini.' })
  assert.deepEqual([early.page.at(-1), early.asked('say').length], [['turns:shut', false], 1])
})

test('no sound: said once in the session, in writing, and everything goes on', async () => {
  const fails = {
    refused: r => r.tell({ type: 'said', id: r.asked('say').at(-1).id, ok: false }),
    stalled: r => { r.pass(15000); r.tell({ type: 'sound', id: r.asked('say').at(-1).id, rate: 24000, pcm: 'AAA=' }); r.pass(15000); assert.equal(r.turns.doing, 'saying'); r.pass(5100) },
    unread: r => { const { id } = r.asked('say').at(-1); r.tell({ type: 'sound', id, file: 'AAA=' }); r.tell({ type: 'said', id, ok: true }); r.turns.onPlayed({ id, ok: false }) }
  }
  for (const [name, fail] of Object.entries(fails)) {
    const r = await working()
    r.tell({ type: 'done', id: 'turn-1', text: 'C’est écrit.' })
    fail(r)
    assert.equal(r.asked('hush').length, 1, name)
    assert.equal(r.session.snapshot().said, `C’est écrit. ${L('noSound')}`, name)
    r.pass(400)
    r.says('Ouvre Notes')
    r.pass(700)
    r.tell({ type: 'done', id: r.session.active, text: 'Notes est ouvert.' })
    assert.equal(r.asked('say').length, 2, name)
    fail(r)
    assert.equal(r.session.snapshot().said, 'Notes est ouvert.', name)
    r.pass(400)
    assert.ok(r.listens(), name)
  }
  for (const language of ['fr', 'en', 'es', 'de']) {
    useLanguage(language)
    assert.ok(L('noSound').length > 20 && !holdsYes(L('noSound')), 'told during a question, it must not pass for a yes: ' + language)
  }
  useLanguage('fr')
})

test('the first sound may take longer: Hermes can be downloading what makes it', async () => {
  const r = await working()
  r.tell({ type: 'done', id: 'turn-1', text: 'C’est écrit.' })
  r.pass(85000)
  assert.equal(r.turns.doing, 'saying')
  r.said()
  r.pass(400)
  r.says('Ouvre Notes')
  r.pass(700)
  r.tell({ type: 'done', id: r.session.active, text: 'Notes est ouvert.' })
  r.pass(20100)
  assert.equal(r.session.snapshot().said, `Notes est ouvert. ${L('noSound')}`)
  const never = await working()
  never.tell({ type: 'done', id: 'turn-1', text: 'C’est écrit.' })
  never.pass(90100)
  assert.equal(never.session.snapshot().said, `C’est écrit. ${L('noSound')}`)
})

test('no microphone, no dictation, a headset taken off: in writing, and the microphone button tries again', async () => {
  const ways = {
    [L('noMic')]: r => r.turns.onMicError('hear-1'),
    [L('failed', 'la dictée est coupée')]: r => r.tell({ type: 'error', id: r.speak(), error: 'la dictée est coupée' }),
    [L('micGone')]: r => r.session.onVoiceClosed('mic-gone')
  }
  for (const [told, gone] of Object.entries(ways)) {
    const r = await open(rig())
    gone(r)
    assert.deepEqual([r.session.snapshot().writing, r.session.snapshot().said, r.asked('cancel')], [true, `${told} ${L('writeMe')}`, []])
    r.pass(5000)
    r.session.ask('Ouvre Notes')
    r.tell({ type: 'done', id: r.session.active, text: 'C’est ouvert.' })
    assert.deepEqual([r.to('turns:listen').length, r.asked('say')], [1, []], told)
    r.session.toggleMic()
    r.tell({ type: 'token', id: r.asked('token').at(-1).id, ticket: { ok: true, engine: 'turns' } })
    await settled()
    r.pass(700)
    assert.ok(r.listens() && !r.session.snapshot().writing, told)
  }
})

test('words that never come back: said after a while, and the session ends within five minutes', async () => {
  const r = await open(rig())
  r.speak()
  r.pass(8100)
  assert.equal(r.session.snapshot().status, L('behindSlow'))
  r.pass(200000)
  assert.equal(r.session.phase, 'live')
  r.pass(100000)
  assert.equal(r.session.phase, 'idle')
})

test('its numbers never start again, and an answer to the last session is not one to this one', async () => {
  const r = await open(rig())
  const old = r.speak()
  r.session.stop()
  r.pass(1000)
  assert.equal(r.turns.doing, '')
  await open(r)
  r.tell({ type: 'heard', id: old, text: 'Ouvre Notes' })
  assert.deepEqual([r.session.items, r.speak()], [[], 'hear-2'])
})

test('it can be chosen on the page', async () => {
  const r = rig()
  assert.equal(await r.session.choose('voice', 'turns'), undefined)
  assert.deepEqual(r.used.at(-1), ['choose', '--voice', 'turns'])
})

// ── The capsule's page: the microphone and the sound ────────────────────────

function capsulePage () {
  const on = {}, sent = [], beats = [], timers = [], contexts = [], recorders = [], grants = []
  class Context {
    constructor () { Object.assign(this, { currentTime: 1, closed: false, started: [], destination: 'speakers' }); contexts.push(this) }
    createAnalyser () { return { connect () {}, disconnect: () => { this.cut = true }, getFloatTimeDomainData: d => d.fill(0.5) } }
    createMediaStreamSource () { return { connect () {} } }
    createBuffer (channels, length, rate) { const data = new Float32Array(length); return { duration: length / rate, rate, data, getChannelData: () => data } }
    createBufferSource () { const node = { connect () {}, start: at => this.started.push([at, node]) }; return node }
    async decodeAudioData (bytes) { if (bytes.byteLength < 3) throw new Error('not a sound'); return { duration: 2, file: true } }
    close () { this.closed = true }
  }
  class Recorder {
    constructor (stream, options) { Object.assign(this, { options, state: 'inactive' }); recorders.push(this) }
    start () { this.state = 'recording' }
    stop () { this.state = 'inactive'; this.ondataavailable({ data: 'GkXf' }); this.onstop() }
  }
  const window = { talaria: { on: (channel, fn) => { on[channel] = fn }, send: (channel, payload) => sent.push([channel, payload]) } }
  const page = vm.createContext({ window, AudioContext: Context, MediaRecorder: Recorder, atob, Uint8Array, Int16Array, Float32Array,
    Blob: class { constructor (parts) { this.parts = parts } },
    FileReader: class { readAsDataURL (blob) { this.result = 'data:;base64,' + blob.parts.join(''); this.onload() } },
    navigator: { mediaDevices: { getUserMedia: () => new Promise((resolve, reject) => grants.push({ resolve, reject })) } },
    setInterval: fn => beats.push(fn), clearInterval: beat => { beats[beat - 1] = null }, setTimeout: (fn, ms) => timers.push([ms, fn]) })
  vm.runInContext(fs.readFileSync(path.join(__dirname, '..', 'turns.js'), 'utf8'), page)
  const track = { stopped: 0, stop () { this.stopped++ } }
  return { on, sent, beats, timers, contexts, recorders, grants, track, level: () => vm.runInContext('Turns.level()', page),
    grant: async () => { grants.shift().resolve({ getTracks: () => [track] }); await settled() }, base64: bytes => Buffer.from(bytes).toString('base64') }
}

test('the page: it records one sentence, measures it, and closes the microphone', async () => {
  const p = capsulePage()
  p.on['turns:listen']('hear-1')
  await p.grant()
  p.beats[0]()
  assert.deepEqual([p.sent, p.recorders[0].state, p.level()], [[['turns:level', 0.5]], 'recording', 0.5])
  p.on['turns:shut'](true)
  assert.deepEqual([p.sent.at(-1), p.track.stopped, p.beats, p.contexts[0].closed, p.level()], [['turns:audio', { id: 'hear-1', audio: 'GkXf' }], 1, [null], true, 0])
  p.on['turns:listen']('hear-3')
  await p.grant()
  p.on['turns:shut'](false)
  assert.deepEqual([p.sent.length, p.track.stopped], [2, 2], 'thrown away')
})

test('the page: a microphone refused, not open yet, or gone', async () => {
  const p = capsulePage()
  p.on['turns:listen']('hear-1')
  p.grants.shift().reject(new Error('NotAllowedError'))
  await settled()
  assert.deepEqual(p.sent, [['turns:error', 'hear-1']])
  p.on['turns:listen']('hear-2')
  p.on['turns:shut'](true)
  assert.deepEqual(p.sent.at(-1), ['turns:audio', { id: 'hear-2', audio: '' }])
  await p.grant()
  assert.deepEqual([p.track.stopped, p.recorders.length], [1, 0], 'nobody waits for it any more')
  p.on['turns:listen']('hear-3')
  await p.grant()
  p.track.onended()
  assert.deepEqual(p.sent.at(-1), ['voice:closed', 'mic-gone'])
})

test('the page: the sounds one after the other, at their own rate, and the end told when it is really over', async () => {
  const p = capsulePage()
  p.on['turns:sound']({ file: p.base64([1, 2, 3, 4]) })
  p.on['turns:sound']({ rate: 16000, pcm: p.base64(new Uint8Array(new Int16Array([0, 16384, -32768, 32767]).buffer)) })
  p.on['turns:end']('say-1')
  await settled(); await settled()
  const [[first, file], [second, pcm]] = p.contexts[0].started
  assert.ok(file.buffer.file && second === first + 2, 'a file takes a moment to be read: what follows waits for it')
  assert.deepEqual([pcm.buffer.rate, [...pcm.buffer.data].map(v => Math.round(v * 100) / 100)], [16000, [0, 0.5, -1, 1]])
  assert.deepEqual(p.sent, [])
  pcm.onended()
  assert.deepEqual(p.sent, [['turns:played', { id: 'say-1', ok: true }]])
  p.timers.forEach(([, fn]) => fn())
  assert.equal(p.sent.length, 1)
})

test('the page: a sound whose end never comes is over two seconds later; one it cannot read is told', async () => {
  const p = capsulePage()
  p.on['turns:sound']({ file: p.base64([1, 2, 3, 4]) })
  p.on['turns:end']('say-1')
  await settled(); await settled()
  const [[ms, over]] = p.timers
  assert.ok(ms >= 4000 && ms < 4100, String(ms))
  over()
  assert.deepEqual(p.sent, [['turns:played', { id: 'say-1', ok: true }]])
  p.on['turns:sound']({ file: p.base64([1]) })
  p.on['turns:end']('say-2')
  await settled(); await settled()
  assert.deepEqual(p.sent.at(-1), ['turns:played', { id: 'say-2', ok: false }])
})

test('the page: cut, it is silent at once, and what was still being read is not played', async () => {
  const p = capsulePage()
  p.on['turns:sound']({ rate: 24000, pcm: 'AAA=' })
  p.on['turns:sound']({ file: p.base64([1, 2, 3, 4]) })
  p.on['turns:end']('say-1')
  p.on['turns:hush']()
  await settled(); await settled()
  assert.deepEqual([p.contexts[0].cut, p.contexts[0].closed, p.contexts[0].started, p.sent, p.level()], [true, true, [], [], 0])
})

test('the page may use every channel of this voice', () => {
  const read = name => fs.readFileSync(path.join(__dirname, '..', name), 'utf8')
  const [ins, outs] = read('preload.js').split('const OUT')
  const page = read('turns.js')
  const names = [...page.matchAll(/(on|send)\('(turns:\w+)'/g)]
  assert.equal(new Set(names.map(([, , name]) => name)).size, 9)
  for (const [, way, name] of names) assert.ok((way === 'on' ? ins : outs).includes(`'${name}'`), name)
  assert.ok(read('capsule.html').includes('src="turns.js"'))
})
