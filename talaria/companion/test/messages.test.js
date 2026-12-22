'use strict'
// What the capsule says when something is missing or went wrong.
const test = require('node:test')
const assert = require('node:assert')
const { L, useLanguage } = require('../lib/words')

test('no route for the voice: the Internet connection comes first, in the four languages', () => {
  for (const language of ['fr', 'en', 'es', 'de']) {
    useLanguage(language)
    assert.match(L('noRoute'), /Internet/, language)
  }
  useLanguage('fr')
})
