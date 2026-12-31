'use strict'
const fs = require('node:fs')
const path = require('node:path')
const vm = require('node:vm')
const test = require('node:test')
const assert = require('node:assert/strict')
const { Session } = require('../lib/session')

function makeSession (aboutOverrides = {}, { tokenFn = null, clockStart = 10000 } = {}) {
  const sentBrain = []
  const voiceCalls = []
  const uiCalls = []
  const timers = []
  let now = clockStart
  let tokenCalls = 0
  let sessionRef = null
  const brain = {
    send: m => {
      sentBrain.push(m)
      if (m.type === 'choose' && sessionRef) {
        queueMicrotask(() => sessionRef.onBrain({ type: 'chosen', ref: m.ref, ok: true, engine: m.voice || 'local', local_hands_free: false }))
      }
    },
    start: () => {},
    stop: () => {},
    running: () => true
  }
  const voice = {
    use: e => voiceCalls.push(['use', e]),
    start: m => voiceCalls.push(['start', m]),
    gemini: (t, m) => voiceCalls.push(['gemini', t, m]),
    localStart: o => voiceCalls.push(['localStart', o]),
    localRecord: on => voiceCalls.push(['localRecord', on]),
    localPlay: a => voiceCalls.push(['localPlay', a]),
    localReady: () => voiceCalls.push(['localReady']),
    localDiscard: () => voiceCalls.push(['localDiscard']),
    respond: () => {},
    answer: () => {},
    instruct: () => {},
    close: () => voiceCalls.push(['close']),
    speak: (t, d, e, ref) => voiceCalls.push(['speak', t, d, e, ref]),
    note: () => {},
    mute: m => voiceCalls.push(['mute', m]),
    cut: () => voiceCalls.push(['cut']),
    listen: () => voiceCalls.push(['listen'])
  }
  const ui = {
    changed: () => uiCalls.push('changed'),
    chime: () => {},
    idle: () => 0,
    show: () => {},
    hide: () => {},
    overlay: () => {},
    locked: () => false,
    escape: on => uiCalls.push(['escape', on]),
    snap: async () => ({})
  }
  const hermes = {
    choose: async args => ({ ok: true, args, engine: 'local', local_hands_free: false }),
    journal: () => {},
    token: h => {
      tokenCalls += 1
      if (tokenFn) return tokenFn(h)
      throw new Error('cloud token must never be requested in local mode')
    }
  }
  const later = (fn, ms) => { timers.push({ at: now + ms, fn, done: false }) }
  const advance = ms => {
    const target = now + ms
    while (true) {
      timers.sort((a, b) => a.at - b.at)
      const next = timers.find(t => !t.done && t.at <= target)
      if (!next) break
      now = next.at
      next.done = true
      next.fn()
    }
    now = target
  }
  const s = new Session({
    brain, voice, ui, hermes,
    history: { save: () => {} },
    clock: () => now,
    later,
    version: '0.18.2',
    folds: true
  })
  sessionRef = s
  s.onBrain({ type: 'ready', engine: 'local', local_hands_free: false, model: 'openai/gpt-5.4-mini', provider: 'nous', ...aboutOverrides })
  return { s, sentBrain, voiceCalls, uiCalls, getTokenCalls: () => tokenCalls, advance }
}

test('local voice starts in push-to-talk mode by default, exposes snapshot state, and runs 35 s watchdog', () => {
  const { s, sentBrain, voiceCalls, getTokenCalls, advance } = makeSession({ local_hands_free: 'false' })
  try {
    s.start()
    assert.equal(s.engine, 'local')
    assert.equal(s.phase, 'live')
    assert.equal(getTokenCalls(), 0)
    assert.equal(voiceCalls.some(c => c[0] === 'start' || c[0] === 'gemini'), false)
    const ls = voiceCalls.find(c => c[0] === 'localStart')
    assert.ok(ls && ls[1].pushToTalk === true)
    assert.equal(s.snapshot().local_state, 'listening')
    assert.equal(s.snapshot().local_push_to_talk, true)

    s.toggleMic()
    assert.deepEqual(voiceCalls.at(-1), ['localRecord', true])
    assert.equal(s.snapshot().local_state, 'recording')
    assert.equal(s.held(), true)
    s.toggleMic()
    assert.deepEqual(voiceCalls.at(-1), ['localRecord', false])
    assert.equal(s.snapshot().local_state, 'transcribing')
    const lenBefore = voiceCalls.length
    s.toggleMic()
    assert.equal(voiceCalls.length, lenBefore)

    // 35 s watchdog recovers an unanswered local transcription cleanly
    s.onLocalAudio({ audio: 'STUCK', lang: 'fr', gen: ls[1].gen, take: 9 })
    assert.ok(sentBrain.some(m => m.type === 'transcribe'))
    advance(35100)
    assert.equal(s.localRef, '')
    assert.equal(s.localState, 'listening')
    assert.ok(voiceCalls.some(c => c[0] === 'localReady'))
  } finally {
    s.stop()
  }
})

test('local audio enforces gen/ref guards, Esc discards late audio/transcripts, and finish plays matching spoken ref', () => {
  const { s, sentBrain, voiceCalls } = makeSession()
  try {
    s.start()
    const gen = voiceCalls.find(c => c[0] === 'localStart')[1].gen

    // Stale generation is ignored across audio, state, and error
    s.onLocalAudio({ audio: 'AA==', lang: 'fr', gen: gen - 1, take: 1 })
    assert.equal(sentBrain.filter(m => m.type === 'transcribe').length, 0)
    s.onLocalState({ state: 'recording', gen: gen - 1 })
    assert.equal(s.localState, 'listening')
    s.onLocalError('old err', gen - 1)
    assert.equal(s.writing, false)

    // Current generation sends transcribe; mismatched/empty refs while in flight are rejected
    s.onLocalAudio({ audio: 'BBBB', lang: 'fr', gen, take: 2 })
    const trMsg = sentBrain.find(m => m.type === 'transcribe')
    s.onBrain({ type: 'transcribed', ref: 'wrong-ref', ok: true, text: 'wrong' })
    s.onBrain({ type: 'transcribed', ref: '', ok: true, text: 'empty-ref' })
    assert.equal(s.localRef, trMsg.ref)

    // Matching ref dispatches task, and done emits tracked speak ref so matching spoken plays WAV!
    s.onBrain({ type: 'transcribed', ref: trMsg.ref, ok: true, text: 'descends' })
    const taskId = s.active
    assert.ok(taskId)
    s.onBrain({ type: 'done', id: taskId, text: 'Fait.' })
    const spCall = voiceCalls.filter(c => c[0] === 'speak').at(-1)
    assert.ok(spCall && spCall[4], 'finish() must supply tracked local speak ref')
    s.onBrain({ type: 'spoken', ref: 'stale-sp', ok: true, audio: 'NOPE' })
    assert.equal(voiceCalls.some(c => c[0] === 'localPlay'), false)
    s.onBrain({ type: 'spoken', ref: spCall[4], ok: true, audio: 'REALWAV' })
    assert.deepEqual(voiceCalls.filter(c => c[0] === 'localPlay').at(-1), ['localPlay', 'REALWAV'])

    // Esc during recording discards queued late audio AND late transcripts
    s.toggleMic()
    s.stopEverything()
    assert.ok(voiceCalls.some(c => c[0] === 'localDiscard'))
    const trBefore = sentBrain.filter(m => m.type === 'transcribe').length
    s.onLocalAudio({ audio: 'LATE', lang: 'fr', gen, take: 3 })
    assert.equal(sentBrain.filter(m => m.type === 'transcribe').length, trBefore)
  } finally {
    s.stop()
  }
})

test('countdown holds across 3 s boundary, binds yes strictly, runs corrections, shows send refusal, and stops agent', () => {
  const { s, sentBrain, voiceCalls, advance } = makeSession()
  try {
    s.start()
    const gen = voiceCalls.find(c => c[0] === 'localStart')[1].gen
    s.ask('ouvre le site')
    const tid1 = s.active

    // 1. 3-second non-ask countdown: recording holds past 3 s, 'ok' is consumed without starting a new task
    s.onBrain({ type: 'countdown', id: tid1, text: 'Ouvrir exemple.com', seconds: 3 })
    sentBrain.length = 0
    advance(1000)
    s.toggleMic()  // onset hold MUST fire immediately!
    assert.equal(sentBrain.filter(m => m.type === 'hold').length, 1)
    advance(3500)  // past 3 s! UI countdown stays alive and repeated holds fire every 1 s
    assert.ok(s.countdown !== null, 'countdown must stay held while recording')
    assert.ok(sentBrain.filter(m => m.type === 'hold').length >= 4)
    s.toggleMic()
    s.onLocalAudio({ audio: 'ACK', lang: 'fr', gen, take: 1 })
    const trAck = sentBrain.filter(m => m.type === 'transcribe').at(-1)
    s.onBrain({ type: 'transcribed', ref: trAck.ref, ok: true, text: 'ok' })
    assert.equal(sentBrain.filter(m => m.type === 'task').length, 0)
    assert.equal(sentBrain.filter(m => m.type === 'cancel').length, 0)

    // 2. Ask countdown: premature yes rejected, valid kind+to yes accepted, correction runs as new task, send refusal is visible!
    s.onBrain({ type: 'done', id: tid1, text: 'Ouvert.' })
    s.ask('envoie le mail')
    const tid2 = s.active
    s.toggleMic()
    advance(500)
    s.onBrain({ type: 'countdown', id: tid2, text: 'Envoyer à Bob ?', ask: 7, kind: 'send', to: 'Bob', about: 'Envoyer' })
    s.toggleMic()
    s.onLocalAudio({ audio: 'PRE', lang: 'fr', gen, take: 2 })
    const trPre = sentBrain.filter(m => m.type === 'transcribe').at(-1)
    s.onBrain({ type: 'transcribed', ref: trPre.ref, ok: true, text: 'oui' })
    assert.equal(sentBrain.filter(m => m.type === 'yes').length, 0)

    // Correction during question cancels and runs new request!
    advance(500)
    s.toggleMic(); s.toggleMic()
    s.onLocalAudio({ audio: 'CORR', lang: 'fr', gen, take: 3 })
    const trCorr = sentBrain.filter(m => m.type === 'transcribe').at(-1)
    s.onBrain({ type: 'transcribed', ref: trCorr.ref, ok: true, text: 'envoie-le plutôt à Paul' })
    assert.equal(sentBrain.filter(m => m.type === 'task').at(-1).text, 'envoie-le plutôt à Paul')

    // Send refusal shows visible acknowledgement in items!
    const tid3 = s.active
    s.onBrain({ type: 'countdown', id: tid3, text: 'Envoyer à Paul ?', ask: 8, kind: 'send', to: 'Paul', about: 'Envoyer' })
    advance(500)
    const itemsBefore = s.items.length
    s.toggleMic(); s.toggleMic()
    s.onLocalAudio({ audio: 'NO', lang: 'fr', gen, take: 4 })
    const trNo = sentBrain.filter(m => m.type === 'transcribe').at(-1)
    s.onBrain({ type: 'transcribed', ref: trNo.ref, ok: true, text: 'non' })
    assert.ok(s.items.slice(itemsBefore).some(i => i.kind === 'talaria' && i.text.length > 0))

    // Valid yes with kind+to approves, and spoken stop cancels both task and background agent
    s.ask('envoie encore')
    const tid4 = s.active
    s.onBrain({ type: 'countdown', id: tid4, text: 'Envoyer à Bob ?', ask: 9, kind: 'send', to: 'Bob', about: 'Envoyer' })
    advance(500)
    s.toggleMic(); s.toggleMic()
    s.onLocalAudio({ audio: 'YES', lang: 'fr', gen, take: 5 })
    const trYes = sentBrain.filter(m => m.type === 'transcribe').at(-1)
    s.onBrain({ type: 'transcribed', ref: trYes.ref, ok: true, text: 'oui, envoie-le à Bob' })
    assert.deepEqual(sentBrain.filter(m => m.type === 'yes').at(-1), { type: 'yes', ask: 9 })

    s.onBrain({ type: 'tool', id: tid4, name: 'ask_agent' })
    s.toggleMic(); s.toggleMic()
    s.onLocalAudio({ audio: 'STP', lang: 'fr', gen, take: 6 })
    const trStop = sentBrain.filter(m => m.type === 'transcribe').at(-1)
    s.onBrain({ type: 'transcribed', ref: trStop.ref, ok: true, text: 'stop' })
    assert.ok(sentBrain.some(m => m.type === 'cancel'))
    assert.ok(sentBrain.some(m => m.type === 'stop_agent'))
  } finally {
    s.stop()
  }
})

test('pending Gemini token and brain ticket fallback cannot reopen cloud voice after switching to local, and announce writes visible text', async () => {
  // 1. Direct pending hermes.token() promise (no brain tickets) resolving late after switching to local
  let resolveToken
  const { s: s1, voiceCalls: vc1 } = makeSession(
    { engine: 'gemini' },
    { tokenFn: () => new Promise(r => { resolveToken = r }) }
  )
  try {
    s1.start()
    s1.stop()
    s1.onBrain({ type: 'ready', engine: 'local', local_hands_free: false, model: 'openai/gpt-5.4-mini', provider: 'nous' })
    s1.start()
    resolveToken({ ok: true, token: 'secret-token' })
    await Promise.resolve()
    assert.equal(vc1.some(c => c[0] === 'gemini'), false)
  } finally {
    s1.stop()
  }

  // 2. Brain-backed Gemini ticket (tickets: true) cancelled on stop/switch never triggers 10 s hermes.token() fallback
  const { s, voiceCalls, getTokenCalls, advance } = makeSession(
    { engine: 'gemini', tickets: true },
    { tokenFn: () => Promise.resolve({ ok: true, token: 'secret-token' }) }
  )
  try {
    s.start()
    s.stop()
    s.onBrain({ type: 'ready', engine: 'local', tickets: true, local_hands_free: false, model: 'openai/gpt-5.4-mini', provider: 'nous' })
    s.start()
    advance(10500)
    assert.equal(getTokenCalls(), 0, 'cancelled Gemini brain ticket fallback must never call hermes.token() in local mode')
    assert.equal(voiceCalls.some(c => c[0] === 'gemini'), false)

    // localReadyAck starts false until renderer sends local:state, letting main.js re-trigger startVoice() on did-finish-load
    assert.equal(s.localReadyAck, false)
    s.onLocalState({ state: 'listening', gen: s.localGen, epoch: 0 })
    assert.equal(s.localReadyAck, true)

    s.onBrain({ type: 'announce', text: 'Agent termine.' })
    assert.ok(s.items.some(i => i.kind === 'talaria' && i.text.includes('Agent termine')))
    s.onBrain({ type: 'spoken', ref: 'old-ref', ok: true, audio: 'AAAA' })
    assert.equal(voiceCalls.some(c => c[0] === 'localPlay'), false)
  } finally {
    s.stop()
  }
})

test('local.js renderer isolates stale rejected getUserMedia, enables PTT track, resets capture on play, and reports ended track', async () => {
  const listeners = {}
  const sent = []
  let closedContexts = 0
  let endedCb = null
  let audioNode = null
  const pending = []

  const sandbox = {
    window: {
      talaria: {
        on: (ch, fn) => { listeners[ch] = fn },
        send: (ch, payload) => { sent.push([ch, payload]) }
      }
    },
    navigator: {
      mediaDevices: {
        getUserMedia: () => new Promise((resolve, reject) => pending.push({ resolve, reject }))
      }
    },
    AudioContext: class {
      constructor () { this.sampleRate = 16000; this.state = 'running'; this.destination = {} }
      resume () { return Promise.resolve() }
      createMediaStreamSource () { return { connect () {} } }
      createAnalyser () { return { fftSize: 512, getFloatTimeDomainData () {} } }
      createScriptProcessor () { audioNode = { connect () {}, disconnect () {}, onaudioprocess: null }; return audioNode }
      decodeAudioData () { return Promise.resolve({ duration: 0.1 }) }
      createBufferSource () { return { connect () {}, start () { if (this.onended) this.onended() }, stop () {} } }
      close () { closedContexts += 1; return Promise.resolve() }
    },
    Float32Array, Int16Array, Uint8Array, ArrayBuffer, DataView,
    btoa: s => Buffer.from(s, 'binary').toString('base64'),
    atob: s => Buffer.from(s, 'base64').toString('binary'),
    setTimeout: fn => { fn(); return 1 },
    clearTimeout: () => {}
  }
  const code = fs.readFileSync(path.join(__dirname, '..', 'local.js'), 'utf8')
  vm.runInNewContext(code, sandbox)

  listeners['local:start']({ gen: 1, pushToTalk: true, mic: false })
  listeners['local:start']({ gen: 2, pushToTalk: true, mic: false })
  const track2 = {
    enabled: false, stopped: false,
    addEventListener (ev, fn) { if (ev === 'ended') endedCb = fn },
    stop () { this.stopped = true }
  }
  pending[1].resolve({ getTracks: () => [track2], getAudioTracks: () => [track2] })
  await new Promise(r => setImmediate(r))
  pending[0].reject(new Error('stale rejection'))
  await new Promise(r => setImmediate(r))

  assert.equal(track2.stopped, false)
  assert.equal(track2.enabled, true, 'PTT must enable mic track even if previous session was muted')
  assert.equal(closedContexts, 0)
  assert.equal(sent.some(e => e[0] === 'local:error'), false)

  // Play resets buffered capture so pre-playback audio never leaks
  listeners['local:record'](true)
  const loud = new Float32Array(2048).fill(0.5)
  audioNode.onaudioprocess({ inputBuffer: { getChannelData: () => loud }, outputBuffer: { getChannelData: () => new Float32Array(2048) } })
  listeners['local:play'](Buffer.from('wav').toString('base64'))
  await new Promise(r => setImmediate(r))
  listeners['local:record'](false)
  assert.equal(sent.some(e => e[0] === 'local:audio'), false)

  // Track ended reports local:error
  endedCb()
  assert.ok(sent.some(e => e[0] === 'local:error' && e[1].error === 'microphone lost'))

  listeners['local:close']()
  assert.equal(track2.stopped, true)
  assert.equal(closedContexts, 1)
})

test('parity guards: quiet bubble clears PTT, Escape epoch blocks queued audio, onset/agree/task guards, visible errors, and silent ARIA alert', () => {
  const { s, sentBrain, voiceCalls, advance } = makeSession({ local_hands_free: true, heard: 'off' })
  try {
    // 1. Quiet bubble handoff after a stopped local PTT session never inherits stale local_push_to_talk
    s.about.local_hands_free = false
    s.start()
    assert.equal(s.snapshot().local_push_to_talk, true)
    assert.equal(s.form(), 'sphere')
    s.toggleMic()
    assert.equal(s.form(), 'open', 'capsule must stay open while local voice is recording')
    s.stop()
    s.front('Ouvre Notes', { app: 'Notes' })
    assert.equal(s.quiet, true)
    assert.equal(s.snapshot().local_push_to_talk, false)
    s.toggleMic()
    assert.notEqual(s.localState, 'transcribing')
    s.stop()

    // 2. Escape advances epoch so queued pre-Escape recording + audio events never resurrect discarded audio
    s.about.local_hands_free = true
    s.start()
    const gen = voiceCalls.filter(c => c[0] === 'localStart').at(-1)[1].gen
    s.stopEverything()
    const trBefore = sentBrain.filter(m => m.type === 'transcribe').length
    s.onLocalState({ state: 'recording', gen, epoch: 0, startedAt: 1000 })
    s.onLocalAudio({ audio: 'STALE_PRE_ESC', lang: 'fr', gen, epoch: 0, take: 1, startedAt: 1000 })
    assert.equal(sentBrain.filter(m => m.type === 'transcribe').length, trBefore)

    // 3. Hands-free speech begun before confirmation (startedAt < c.from) cannot approve it
    s.ask('Envoie le mail')
    const tid = s.active
    advance(500)
    s.onBrain({ type: 'countdown', text: 'Envoyer ?', ask: 'ask-onset', kind: 'send', seconds: 60 })
    const beforeFrom = s.countdown.from - 250
    s.onLocalState({ state: 'recording', gen, epoch: s.localEpoch, startedAt: beforeFrom })
    s.onLocalAudio({ audio: 'PRE_YES', lang: 'fr', gen, epoch: s.localEpoch, take: 2, startedAt: beforeFrom })
    const preRef = sentBrain.filter(m => m.type === 'transcribe').at(-1).ref
    s.onBrain({ type: 'transcribed', ref: preRef, ok: true, text: 'oui' })
    assert.equal(sentBrain.some(m => m.type === 'yes' && m.ask === 'ask-onset'), false)

    // 4. Clicking Yes while a spoken yes is in flight invalidates pending transcript & spoken question playback
    s.onBrain({ type: 'countdown', text: 'Envoyer encore ?', ask: 'ask-onset-2', kind: 'send', seconds: 60 })
    const qSpeakRef = s.localSpeakRef
    assert.ok(qSpeakRef, 'readQuestion must set a non-empty localSpeakRef')
    advance(600)
    s.onLocalAudio({ audio: 'INFLIGHT_YES', lang: 'fr', gen, epoch: s.localEpoch, take: 3, startedAt: s.countdown.from + 100 })
    const inflightRef = sentBrain.filter(m => m.type === 'transcribe').at(-1).ref
    assert.equal(s.localRef, inflightRef)
    s.yes('ask-onset-2')
    assert.equal(sentBrain.some(m => m.type === 'yes' && m.ask === 'ask-onset-2'), true)
    assert.equal(s.localRef, '')
    assert.equal(s.localSpeakRef, '')
    const tasksAfterYes = sentBrain.filter(m => m.type === 'task').length
    s.onBrain({ type: 'transcribed', ref: inflightRef, ok: true, text: 'oui' })
    assert.equal(sentBrain.filter(m => m.type === 'task').length, tasksAfterYes)
    s.onBrain({ type: 'spoken', ref: qSpeakRef, ok: true, audio: 'LATE_Q' })
    assert.equal(voiceCalls.some(c => c[0] === 'localPlay' && c[1] === 'LATE_Q'), false)

    // 5. Typed task replacement invalidates pending local transcript
    s.onLocalAudio({ audio: 'OLD_VOICE', lang: 'fr', gen, epoch: s.localEpoch, take: 4 })
    const oldRef = sentBrain.filter(m => m.type === 'transcribe').at(-1).ref
    assert.notEqual(oldRef, inflightRef)
    assert.equal(s.localRef, oldRef)
    s.ask('Ouvre Mail')
    assert.equal(s.localRef, '')
    const tasksAfterTyped = sentBrain.filter(m => m.type === 'task').length
    s.onBrain({ type: 'transcribed', ref: oldRef, ok: true, text: 'Ouvre Notes' })
    assert.equal(sentBrain.filter(m => m.type === 'task').length, tasksAfterTyped)

    // 6. First local transcription failure creates a visible error item
    s.stop()
    s.start()
    const gen2 = voiceCalls.filter(c => c[0] === 'localStart').at(-1)[1].gen
    s.onLocalAudio({ audio: 'FAIL_WAV', lang: 'en', gen: gen2, epoch: s.localEpoch, take: 5 })
    const failRef = sentBrain.filter(m => m.type === 'transcribe').at(-1).ref
    s.onBrain({ type: 'transcribed', ref: failRef, ok: false, error: 'Whisper model missing' })
    assert.ok(s.items.some(i => i.kind === 'talaria' && i.ok === false && i.text.includes('Whisper model missing')))

    // 7. Deferred cloud Gemini callback cannot dispatch into a newly started local session
    s.stop()
    s.engine = 'gemini'
    s.phase = 'live'
    s.ask('Envoie')
    s.onBrain({ type: 'countdown', text: 'Envoyer ?', ask: 'g-1', kind: 'send', seconds: 60 })
    s.onGeminiCall('call-1', 'do', { request: 'Ouvre Calc' })
    s.stop()
    s.onBrain({ type: 'ready', engine: 'local', local_hands_free: false, model: 'openai/gpt-5.4-mini', provider: 'nous' })
    s.start()
    const tasksBeforeDeferred = sentBrain.filter(m => m.type === 'task').length
    advance(200)
    assert.equal(sentBrain.filter(m => m.type === 'task').length, tasksBeforeDeferred)
    assert.ok(tid)
  } finally {
    s.stop()
  }

  // 8. capsule.js announces silent local confirmations via live-alert, and silences live-alert when local TTS speaks
  const capsuleSrc = fs.readFileSync(path.join(__dirname, '..', 'capsule.js'), 'utf8')
  const makeEl = () => ({
    textContent: '', hidden: false, title: '', value: '', disabled: false,
    dataset: {}, style: {},
    attrs: {},
    setAttribute (k, v) { this.attrs[k] = String(v) },
    getAttribute (k) { return this.attrs[k] || '' },
    toggleAttribute (k, v) { if (v) this.attrs[k] = ''; else delete this.attrs[k] },
    addEventListener () {},
    replaceChildren () {},
    append () {},
    focus () {},
    blur () {},
    getBoundingClientRect () { return { height: 40 } }
  })
  const els = new Proxy({}, { get: (t, k) => (t[k] ||= makeEl()) })
  const handlers = {}
  const capSandbox = {
    window: {
      TalariaOrb: { animate: () => () => {} },
      talaria: { on: (ch, fn) => { handlers[ch] = fn }, send: () => {} },
      addEventListener: () => {}
    },
    document: {
      body: makeEl(),
      documentElement: { style: { setProperty () {} } },
      getElementById: id => els[id],
      querySelector: () => makeEl(),
      querySelectorAll: () => [],
      createElement: () => makeEl(),
      addEventListener: () => {}
    },
    navigator: { language: 'en-US' },
    requestAnimationFrame: fn => fn(),
    setTimeout: () => 1,
    clearTimeout: () => {}
  }
  vm.runInNewContext(capsuleSrc, capSandbox)
  handlers.state({
    phase: 'live', mode: 'confirm', engine: 'local', writing: false, quiet: false, mic: true,
    brain: { engine: 'local', heard: 'off' },
    countdown: { ask: 'a1', text: 'Send to Alice?', left: 60, yes: 'Yes', no: 'No' },
    items: []
  })
  assert.equal(els['live-alert'].textContent, 'Send to Alice?')
  handlers.state({
    phase: 'live', mode: 'confirm', engine: 'local', writing: false, quiet: false, mic: true,
    brain: { engine: 'local', heard: 'piper' },
    countdown: { ask: 'a2', text: 'Delete file?', left: 60, yes: 'Yes', no: 'No' },
    items: []
  })
  assert.equal(els['live-alert'].textContent, '')
})

test('local audio tags transcribe with explicit asking boolean across confirmations, choices, questions, retries and onset latch', () => {
  const { s, sentBrain, advance } = makeSession()
  try {
    s.start()
    advance(100)
    const gen = s.localGen
    const lastTr = () => sentBrain.filter(m => m.type === 'transcribe').at(-1)

    // 1. Ordinary take: explicit asking: false + session id
    s.onLocalAudio({ audio: 'UklGRg==', lang: 'fr', gen, epoch: s.localEpoch, take: 1, startedAt: 10050 })
    assert.equal(lastTr().asking, false)
    assert.equal(lastTr().session, s.id)
    s.onBrain({ type: 'transcribed', ref: lastTr().ref, ok: true, text: 'envoie le mail' })

    // 2. Confirmation countdown active (ask: 7): asking: true
    const tid = s.active
    advance(100)
    s.onBrain({ type: 'countdown', id: tid, ask: 7, seconds: 60, text: 'Send to Alice?', kind: 'send', to: 'Alice', about: 'Send' })
    s.onLocalAudio({ audio: 'UklGRg==', lang: 'fr', gen, epoch: s.localEpoch, take: 2, startedAt: 10200 })
    assert.equal(lastTr().asking, true)
    s.onBrain({ type: 'transcribed', ref: lastTr().ref, ok: true, text: 'non' })

    // 3. After confirmation clears via done statement: returns to asking: false
    advance(100)
    s.onBrain({ type: 'done', id: tid, text: 'Cancelled.' })
    s.onLocalAudio({ audio: 'UklGRg==', lang: 'fr', gen, epoch: s.localEpoch, take: 3, startedAt: 10300 })
    assert.equal(lastTr().ref, `loc-${gen}-3`)
    assert.equal(lastTr().asking, false)
    s.onBrain({ type: 'transcribed', ref: lastTr().ref, ok: true, text: 'ouvre un fichier' })

    // 4. Structured choices with period-ending text ('Pick one.'): asking: true
    const tid2 = s.active
    advance(100)
    s.onBrain({ type: 'done', id: tid2, text: 'Pick one.', choices: [{ title: 'Alpha' }, { title: 'Beta' }] })
    s.onLocalAudio({ audio: 'UklGRg==', lang: 'fr', gen, epoch: s.localEpoch, take: 4, startedAt: 10400 })
    assert.equal(lastTr().ref, `loc-${gen}-4`)
    assert.equal(lastTr().asking, true)
    s.onBrain({ type: 'transcribed', ref: lastTr().ref, ok: true, text: '1' })

    // 5. Plain Talaria question (this.asking() === true) + failed transcription retry still waiting on question
    const tid3 = s.active
    advance(100)
    s.onBrain({ type: 'done', id: tid3, text: 'Send to whom?' })
    s.onLocalAudio({ audio: 'UklGRg==', lang: 'fr', gen, epoch: s.localEpoch, take: 5, startedAt: 10500 })
    assert.equal(lastTr().ref, `loc-${gen}-5`)
    assert.equal(lastTr().asking, true)
    // Simulate failed transcription replacing last item with an error; retry must STILL send asking: true
    s.onBrain({ type: 'transcribed', ref: lastTr().ref, ok: false, error: 'too noisy' })
    advance(100)
    s.onLocalAudio({ audio: 'UklGRg==', lang: 'fr', gen, epoch: s.localEpoch, take: 6, startedAt: 10600 })
    assert.equal(lastTr().ref, `loc-${gen}-6`)
    assert.equal(lastTr().asking, true)
    s.onBrain({ type: 'transcribed', ref: lastTr().ref, ok: true, text: 'Alice' })

    // 6. Onset latch: recording starts during a countdown, countdown ends before flush -> STILL asking: true
    const tid4 = s.active
    advance(100)
    s.onBrain({ type: 'countdown', id: tid4, ask: 9, seconds: 60, text: 'Send to Alice?', kind: 'send', to: 'Alice', about: 'Send' })
    s.toggleMic() // starts recording while countdown is active -> latches promptOff
    advance(100)
    s.onBrain({ type: 'done', id: tid4, text: 'Timed out.' }) // countdown ends before flush
    s.onLocalAudio({ audio: 'UklGRg==', lang: 'fr', gen, epoch: s.localEpoch, take: 7, startedAt: 10700 })
    assert.equal(lastTr().ref, `loc-${gen}-7`)
    assert.equal(lastTr().asking, true)
  } finally {
    s.stop()
  }
})
