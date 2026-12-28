'use strict'
// What the capsule says when something is missing or went wrong.
const test = require('node:test')
const assert = require('node:assert')
const { Session } = require('../lib/session')
const { L, useLanguage } = require('../lib/words')

function live () {
  const spoken = []
  const nothing = () => {}
  const session = new Session({
    brain: { send: nothing, start: nothing, stop: nothing, running: () => true },
    voice: { use: nothing, start: nothing, answer: nothing, close: nothing, instruct: nothing, speak: text => spoken.push(text), note: nothing, mute: nothing, cut: nothing, listen: nothing },
    ui: { changed: nothing, chime: nothing, show: nothing, hide: nothing, overlay: nothing, escape: nothing },
    hermes: { journal: nothing }, history: { save: nothing }, clock: () => 1000, later: nothing
  })
  session.start()
  session.onBrain({ type: 'ready', model: 'm', color: '' })
  session.onVoiceReady()
  spoken.length = 0
  return { session, spoken }
}

test('a task the agent failed is never announced as done', () => {
  const { session, spoken } = live()
  session.onBrain({ type: 'announce', failed: true, text: 'Ton agent n’a pas pu finir.', detail: 'boom' })
  assert.deepEqual(spoken, ['Ton agent n’a pas pu finir.'])
  assert.ok(!session.items.some(item => item.text === L('agentDone')), JSON.stringify(session.items))
  session.onBrain({ type: 'announce', text: 'Le rapport est prêt.' })
  assert.ok(session.items.some(item => item.text === L('agentDone')))
})

test('no route for the voice: the Internet connection comes first, in the four languages', () => {
  for (const language of ['fr', 'en', 'es', 'de']) {
    useLanguage(language)
    assert.match(L('noRoute'), /Internet/, language)
  }
  useLanguage('fr')
})

test('capsule exposes ARIA live regions, localizes tool labels, and avoids re-announcing streaming deltas or countdown ticks', () => {
  const fs = require('node:fs')
  const path = require('node:path')
  const vm = require('node:vm')
  const html = fs.readFileSync(path.join(__dirname, '..', 'capsule.html'), 'utf8')
  const css = fs.readFileSync(path.join(__dirname, '..', 'capsule.css'), 'utf8')
  assert.match(html, /id="live-status"[^>]*class="sr-only"[^>]*role="status"[^>]*aria-live="polite"[^>]*aria-atomic="true"/)
  assert.match(html, /id="live-alert"[^>]*class="sr-only"[^>]*role="alert"[^>]*aria-live="assertive"[^>]*aria-atomic="true"/)
  assert.doesNotMatch(html, /id="confirm-text"[^>]*(?:role="alert"|aria-live=)/)
  assert.match(html, /id="confirm-left"[^>]*aria-hidden="true"/)
  assert.match(html, /id="keyboard"[^>]*aria-pressed="false"/)
  assert.match(html, /id="mic"[^>]*aria-pressed="false"/)
  assert.doesNotMatch(html, /id="line"[^>]*aria-live=/)
  assert.match(css, /#mic\[aria-pressed="true"\]/)
  assert.doesNotMatch(css, /\bbutton\[aria-pressed="true"\]/)
  assert.match(css, /\.sr-only\s*\{[^}]*position:\s*absolute/)

  const htmlIds = new Set([...html.matchAll(/id="([^"]+)"/g)].map(m => m[1]))

  function runCapsule (locale) {
    const els = {}
    const makeEl = id => {
      let textVal = ''
      let textWrites = 0
      const attrs = {}
      const el = {
        id,
        title: '',
        placeholder: '',
        value: '',
        hidden: html.includes(`id="${id}"`) && new RegExp(`id="${id}"[^>]*\\bhidden\\b`).test(html),
        dataset: {},
        style: { setProperty () {} },
        listeners: {},
        get textContent () { return textVal },
        set textContent (v) { textVal = String(v); textWrites += 1 },
        get textWrites () { return textWrites },
        setAttribute (k, v) { attrs[k] = String(v) },
        getAttribute (k) { return attrs[k] },
        toggleAttribute (k, on) { if (on) attrs[k] = ''; else delete attrs[k] },
        addEventListener (ev, fn) { this.listeners[ev] = fn },
        replaceChildren () {},
        append () {},
        focus () {},
        closest () { return null },
        contains () { return false }
      }
      if (id) els[id] = el
      return el
    }
    for (const id of htmlIds) makeEl(id)
    const handlers = {}
    const sandbox = {
      document: {
        body: makeEl('body'),
        documentElement: makeEl('root'),
        getElementById: id => els[id] || null,
        createElement: tag => makeEl(''),
        addEventListener () {}
      },
      navigator: { language: locale },
      window: {
        TalariaOrb: { animate: () => () => {} },
        talaria: { on: (ch, fn) => { handlers[ch] = fn }, send () {} }
      },
      AudioContext: class {},
      setTimeout: () => 1,
      clearTimeout () {}
    }
    const code = fs.readFileSync(path.join(__dirname, '..', 'capsule.js'), 'utf8')
    vm.runInNewContext(code, sandbox)
    return { els, handlers }
  }

  for (const [locale, kb, muteLabel, unmuteLabel] of [
    ['en-US', 'Keyboard', 'Turn the mic off', 'Turn the mic on'],
    ['fr-FR', 'Clavier', 'Couper le micro', 'Rouvrir le micro'],
    ['es-ES', 'Teclado', 'Apagar el micrófono', 'Encender el micrófono'],
    ['de-DE', 'Tastatur', 'Mikrofon ausschalten', 'Mikrofon einschalten'],
    ['ja-JP', 'Keyboard', 'Turn the mic off', 'Turn the mic on']
  ]) {
    const { els, handlers } = runCapsule(locale)
    assert.equal(els.keyboard.title, kb)
    assert.equal(els.keyboard.getAttribute('aria-label'), kb)
    assert.equal(els.mic.title, muteLabel)
    assert.equal(els.mic.getAttribute('aria-label'), muteLabel)
    assert.equal(els.mic.getAttribute('aria-pressed'), 'false')
    handlers.state({ phase: 'live', mode: 'muted', mic: false, status: 'Muted' })
    assert.equal(els.mic.title, unmuteLabel)
    assert.equal(els.mic.getAttribute('aria-label'), unmuteLabel)
    assert.equal(els.mic.getAttribute('aria-pressed'), 'true')
    handlers.state({ phase: 'live', mode: 'listening', mic: true, status: 'Listening' })
    assert.equal(els.mic.title, muteLabel)
    assert.equal(els.mic.getAttribute('aria-label'), muteLabel)
    assert.equal(els.mic.getAttribute('aria-pressed'), 'false')
  }

  const { els, handlers } = runCapsule('en-US')

  // Status, action, and error lines all announce via #live-status
  handlers.state({ phase: 'live', mode: 'listening', mic: true, status: 'Listening' })
  assert.equal(els['live-status'].textContent, 'Listening')
  handlers.state({ phase: 'live', mode: 'acting', mic: true, action: 'Opening Mail', items: [{ kind: 'action', text: 'Opening Mail' }] })
  assert.equal(els['live-status'].textContent, 'Opening Mail')
  handlers.state({ phase: 'idle', mode: 'error', status: 'Connection lost' })
  assert.equal(els['live-status'].textContent, 'Connection lost')

  // Streaming user speech deltas, live speaking deltas, and countdown read-aloud deltas do NOT spam #live-status
  handlers.state({ phase: 'live', mode: 'listening', mic: true, items: [{ kind: 'you', text: 'Open' }] })
  const statusWritesBefore = els['live-status'].textWrites
  handlers.state({ phase: 'live', mode: 'listening', mic: true, items: [{ kind: 'you', text: 'Open the' }] })
  handlers.state({ phase: 'live', mode: 'speaking', mic: true, items: [{ kind: 'talaria', text: 'Sure,' }] })
  handlers.state({ phase: 'live', mode: 'confirm', mic: true, writing: false, quiet: false, countdown: { text: 'Delete OK.txt?', left: 60, ask: 1, yes: 'Yes', no: 'No' }, items: [{ kind: 'talaria', text: 'Look at the screen', raw: 'Look at the screen' }] })
  handlers.state({ phase: 'live', mode: 'confirm', mic: true, writing: false, quiet: false, countdown: { text: 'Delete OK.txt?', left: 59, ask: 1, yes: 'Yes', no: 'No' }, items: [{ kind: 'talaria', text: 'Look at the screen: shall I?', raw: 'Look at the screen: shall I?' }] })
  assert.equal(els['live-status'].textWrites, statusWritesBefore)
  // When the voice already handles the question, #confirm-text renders visually while #live-alert stays empty (no double read / mic echo)
  assert.equal(els['confirm-text'].textContent, 'Delete OK.txt?')
  assert.equal(els['live-alert'].textContent, '')
  assert.equal(els['live-alert'].textWrites, 0)

  // Consecutive identical written replies separated by user speech still announce cleanly, and choice_hint is omitted when choices is empty
  handlers.state({ phase: 'live', mode: 'listening', mic: true, choices: [], choice_hint: 'Say the number', items: [{ kind: 'talaria', text: 'Done.' }] })
  assert.equal(els['live-status'].textContent, 'Done.')
  const writesDone1 = els['live-status'].textWrites
  handlers.state({ phase: 'live', mode: 'listening', mic: true, choices: [], choice_hint: 'Say the number', items: [{ kind: 'you', text: 'again' }] })
  handlers.state({ phase: 'live', mode: 'listening', mic: true, choices: [], choice_hint: 'Say the number', items: [{ kind: 'talaria', text: 'Done.' }] })
  assert.ok(els['live-status'].textWrites > writesDone1 && els['live-status'].textContent === 'Done.')

  // Settled reply / choice question + hint announces once in #live-status
  handlers.state({ phase: 'live', mode: 'listening', mic: true, question: 'Which one?', choice_hint: 'Say the number', choices: [{ title: 'One' }] })
  assert.equal(els['live-status'].textContent, 'Which one? Say the number')

  // Silent confirmation in writing mode fills #live-alert once across ticks and clears once when dismissed
  handlers.state({ phase: 'live', mode: 'confirm', writing: true, quiet: false, countdown: { text: 'Send mail?', left: 3, ask: 1, yes: 'Yes', no: 'No' } })
  assert.equal(els['confirm-text'].textContent, 'Send mail?')
  assert.equal(els['live-alert'].textContent, 'Send mail?')
  const confirmWritesAfterConfirm = els['confirm-text'].textWrites
  const alertWritesAfterConfirm = els['live-alert'].textWrites
  handlers.state({ phase: 'live', mode: 'confirm', writing: true, quiet: false, countdown: { text: 'Send mail?', left: 2, ask: 1, yes: 'Yes', no: 'No' } })
  assert.equal(els['confirm-text'].textWrites, confirmWritesAfterConfirm)
  assert.equal(els['live-alert'].textWrites, alertWritesAfterConfirm)
  assert.equal(els['confirm-left'].textContent, '2 s')
  handlers.state({ phase: 'live', mode: 'listening', writing: true, quiet: false })
  assert.equal(els['confirm-text'].textContent, '')
  assert.equal(els['live-alert'].textContent, '')
  const alertWritesAfterClear = els['live-alert'].textWrites
  handlers.state({ phase: 'live', mode: 'listening', writing: true, quiet: false })
  assert.equal(els['live-alert'].textWrites, alertWritesAfterClear)

  // Quiet session (no voice) also fills #live-alert for ask confirmations
  handlers.state({ phase: 'live', mode: 'confirm', writing: false, quiet: true, countdown: { text: 'Delete file?', left: 60, ask: 2, yes: 'Yes', no: 'No' } })
  assert.equal(els['live-alert'].textContent, 'Delete file?')

  // Timed countdown without ask (voice never speaks it) fills #live-alert once, and a spoken ask right after clears #live-alert
  handlers.state({ phase: 'live', mode: 'confirm', mic: true, writing: false, quiet: false, countdown: { text: 'In terminal: npm test', left: 3 } })
  assert.equal(els['live-alert'].textContent, 'In terminal: npm test')
  const timedWrites = els['live-alert'].textWrites
  handlers.state({ phase: 'live', mode: 'confirm', mic: true, writing: false, quiet: false, countdown: { text: 'In terminal: npm test', left: 2 } })
  assert.equal(els['live-alert'].textWrites, timedWrites)
  handlers.state({ phase: 'live', mode: 'confirm', mic: true, writing: false, quiet: false, countdown: { text: 'Send mail?', left: 60, ask: 3, yes: 'Yes', no: 'No' } })
  assert.equal(els['confirm-text'].textContent, 'Send mail?')
  assert.equal(els['live-alert'].textContent, '')

  // Keyboard toggle updates aria-pressed immediately and resets when session becomes idle
  els.keyboard.listeners.click()
  assert.equal(els.keyboard.getAttribute('aria-pressed'), 'true')
  handlers.state({ phase: 'idle', mode: 'idle' })
  assert.equal(els.keyboard.getAttribute('aria-pressed'), 'false')

  // Real Session + capsule: voice-read confirmation never leaks into #live-status after Yes/done or reconnect,
  // and losing the voice mid-countdown announces the written notice while filling #live-alert.
  const { Session } = require('../lib/session')
  const live = runCapsule('en-US')
  const statusHistory = []
  const alertHistory = []
  let now = 1000
  const session = new Session({
    brain: { send () {}, start () {}, stop () {}, running: () => true },
    voice: { use () {}, start () {}, answer () {}, instruct () {}, close () {}, speak () {}, respond () {}, note () {}, mute () {}, cut () {}, listen () {} },
    ui: {
      changed: () => {
        live.handlers.state(session.snapshot())
        if (live.els['live-status'].textContent) statusHistory.push(live.els['live-status'].textContent)
        if (live.els['live-alert'].textContent) alertHistory.push(live.els['live-alert'].textContent)
      },
      chime () {}, show () {}, hide () {}, overlay () {}, escape () {}, snap: () => ({}), idle: () => 0, locked: () => false
    },
    hermes: { choose: () => ({ ok: true }), journal () {}, token: () => ({ ok: true, token: 't' }) },
    history: { save () {} }, clock: () => now, later: () => {}
  })
  session.onBrain({ type: 'ready', model: 'm', provider: 'p', engine: 'gpt-live' })
  session.start()
  session.onVoiceReady()
  session.voiceFor.d1 = 'd1'
  session.sendTask('d1', 'Delete report.txt')
  session.onBrain({ type: 'action', id: 'd1', call: { call_id: 'c1', name: 'click', args: { label: 'Delete' } } })
  session.onBrain({ type: 'countdown', ask: 1, seconds: 60, text: 'Delete report.txt?' })
  session.onVoiceText('Delete report.txt?')
  now += 600
  session.yes(1)
  session.onBrain({ type: 'result', id: 'd1', call_id: 'c1', ok: true })
  session.onBrain({ type: 'done', id: 'd1', text: 'Deleted.' })
  session.onVoiceReconnecting(true)
  session.onVoiceReconnecting(false)
  assert.ok(!statusHistory.some(s => s.includes('Delete report.txt')), `stale spoken question leaked into #live-status: ${statusHistory}`)
  assert.deepEqual(alertHistory, [])

  // Voice drops during a second question: #live-alert fills and the written voice-lost notice announces in #live-status
  session.voiceFor.d2 = 'd2'
  session.sendTask('d2', 'Send mail')
  session.onBrain({ type: 'countdown', ask: 2, seconds: 60, text: 'Send mail to Paul?' })
  session.onVoiceClosed('Voice dropped.')
  assert.equal(live.els['live-alert'].textContent, 'Send mail to Paul?')
  assert.match(live.els['live-status'].textContent, /Voice dropped\./)
})
