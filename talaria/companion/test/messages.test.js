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
    voice: { use: nothing, start: nothing, answer: nothing, close: nothing, instruct: nothing, speak: text => spoken.push(text), note: nothing, mute: nothing },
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
  assert.match(html, /id="live-status"[^>]*role="status"[^>]*aria-live="polite"[^>]*aria-atomic="true"/)
  assert.match(html, /id="confirm-text"[^>]*role="alert"[^>]*aria-live="assertive"[^>]*aria-atomic="true"/)
  assert.match(html, /id="confirm-left"[^>]*aria-hidden="true"/)
  assert.match(html, /id="keyboard"[^>]*aria-pressed="false"/)
  assert.doesNotMatch(html, /id="line"[^>]*aria-live=/)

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

  for (const [locale, kb, mic] of [
    ['en-US', 'Keyboard', 'Mute microphone'],
    ['fr-FR', 'Clavier', 'Couper le micro'],
    ['es-ES', 'Teclado', 'Silenciar micrófono'],
    ['de-DE', 'Tastatur', 'Mikrofon stummschalten'],
    ['ja-JP', 'Keyboard', 'Mute microphone']
  ]) {
    const { els } = runCapsule(locale)
    assert.equal(els.keyboard.title, kb)
    assert.equal(els.keyboard.getAttribute('aria-label'), kb)
    assert.equal(els.mic.title, mic)
    assert.equal(els.mic.getAttribute('aria-label'), mic)
  }

  const { els, handlers } = runCapsule('en-US')
  // Mic mute toggle exposes WAI-ARIA pressed=true when muted, false when unmuted
  handlers.state({ phase: 'live', mode: 'listening', mic: true, status: 'Listening' })
  assert.equal(els.mic.getAttribute('aria-pressed'), 'false')
  handlers.state({ phase: 'live', mode: 'muted', mic: false, status: 'Muted' })
  assert.equal(els.mic.getAttribute('aria-pressed'), 'true')

  // Streaming user speech deltas, live speaking deltas, and countdown read-aloud deltas do NOT spam #live-status
  handlers.state({ phase: 'live', mode: 'listening', mic: true, items: [{ kind: 'you', text: 'Open' }] })
  const statusWritesBefore = els['live-status'].textWrites
  handlers.state({ phase: 'live', mode: 'listening', mic: true, items: [{ kind: 'you', text: 'Open the' }] })
  handlers.state({ phase: 'live', mode: 'speaking', mic: true, items: [{ kind: 'talaria', text: 'Sure,' }] })
  handlers.state({ phase: 'live', mode: 'confirm', mic: true, countdown: { text: 'Delete file?', left: 3, ask: 1, yes: 'Yes', no: 'No' }, items: [{ kind: 'talaria', text: 'Delete' }] })
  handlers.state({ phase: 'live', mode: 'confirm', mic: true, countdown: { text: 'Delete file?', left: 3, ask: 1, yes: 'Yes', no: 'No' }, items: [{ kind: 'talaria', text: 'Delete file?' }] })
  assert.equal(els['live-status'].textWrites, statusWritesBefore)

  // Consecutive identical written replies separated by user speech still announce cleanly
  handlers.state({ phase: 'live', mode: 'listening', mic: true, items: [{ kind: 'talaria', text: 'Done.' }] })
  const writesDone1 = els['live-status'].textWrites
  handlers.state({ phase: 'live', mode: 'listening', mic: true, items: [{ kind: 'you', text: 'again' }] })
  handlers.state({ phase: 'live', mode: 'listening', mic: true, items: [{ kind: 'talaria', text: 'Done.' }] })
  assert.ok(els['live-status'].textWrites > writesDone1 && els['live-status'].textContent === 'Done.')

  // Settled reply / choice question + hint announces once in #live-status
  handlers.state({ phase: 'live', mode: 'listening', mic: true, question: 'Which one?', choice_hint: 'Say the number', choices: [{ title: 'One' }] })
  assert.equal(els['live-status'].textContent, 'Which one? Say the number')

  // Countdown alert writes once across 3 -> 2 ticks, clears once when dismissed, and stays quiet on idle renders
  handlers.state({ phase: 'live', mode: 'confirm', countdown: { text: 'Send mail?', left: 3, ask: 1, yes: 'Yes', no: 'No' } })
  const writesAfterConfirm = els['confirm-text'].textWrites
  handlers.state({ phase: 'live', mode: 'confirm', countdown: { text: 'Send mail?', left: 2, ask: 1, yes: 'Yes', no: 'No' } })
  assert.equal(els['confirm-text'].textWrites, writesAfterConfirm)
  assert.equal(els['confirm-left'].textContent, '2 s')
  handlers.state({ phase: 'live', mode: 'listening' })
  assert.equal(els['confirm-text'].textContent, '')
  const writesAfterClear = els['confirm-text'].textWrites
  handlers.state({ phase: 'live', mode: 'listening' })
  assert.equal(els['confirm-text'].textWrites, writesAfterClear)

  // Keyboard toggle updates aria-pressed immediately and resets when session becomes idle
  els.keyboard.listeners.click()
  assert.equal(els.keyboard.getAttribute('aria-pressed'), 'true')
  handlers.state({ phase: 'idle', mode: 'idle' })
  assert.equal(els.keyboard.getAttribute('aria-pressed'), 'false')
})
