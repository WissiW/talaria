const test = require('node:test')
const assert = require('node:assert')
const { keepsTask, isFiller } = require('../lib/words')

test('a filler, a reaction or a question about the task leaves it running', () => {
  for (const words of ['Du coup', 'euh bon', 'ok merci', "T'en es où ?", "t'attends quoi là", 'c\'est long']) {
    assert.ok(keepsTask(words), words)
  }
  assert.ok(isFiller('du coup') && !isFiller("t'en es où ?"))
})

test('a correction or a new request replaces it', () => {
  for (const words of ['Non, plutôt Safari', 'ouvre Notes', 'annule', 'la météo à Paris']) {
    assert.ok(!keepsTask(words), words)
  }
})
