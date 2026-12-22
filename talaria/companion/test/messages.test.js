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
    voice: { use: nothing, start: nothing, answer: nothing, close: nothing, speak: text => spoken.push(text), note: nothing, mute: nothing },
    ui: { changed: nothing, chime: nothing, show: nothing, hide: nothing, overlay: nothing, escape: nothing },
    hermes: { rtcClose: nothing, journal: nothing }, history: { save: nothing }, clock: () => 1000, later: nothing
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
