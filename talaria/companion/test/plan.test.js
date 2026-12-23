'use strict'
const test = require('node:test')
const assert = require('node:assert')
const { Plan } = require('../lib/plan')

const ABC = ['Ouvrir Mail', 'Trouver le billet', 'Noter le prix']
const states = p => p.stages.map(s => s.state).join(' ')
const texts = p => p.stages.map(s => s.text)

test('a stage is under way while its actions run, and done once the next one starts', () => {
  const p = new Plan()
  p.update('a', ABC, 'Le plus récent.')
  assert.equal(states(p), 'todo todo todo')
  p.begins(1); p.ended(true); p.begins(1); p.ended(true)
  assert.equal(states(p), 'doing todo todo')
  p.begins(2)
  assert.equal(states(p), 'done doing todo')
  p.ended(true); p.begins(3); p.ended(true); p.finish()
  assert.equal(states(p), 'done done done')
  assert.equal(p.why, '')
})

test('a failed stage is never ticked, until a later action for it works', () => {
  const p = new Plan()
  p.update('a', ABC)
  p.begins(1); p.ended(true); p.begins(2); p.ended(false)
  assert.equal(states(p), 'done failed todo')
  p.update('a', ABC)
  p.begins(2)
  assert.equal(states(p), 'done doing todo')
  p.ended(true); p.begins(3); p.ended(false); p.finish()
  assert.equal(states(p), 'done done failed')
})

test('a stage jumped over at the start of a turn is skipped, never ticked', () => {
  const p = new Plan()
  p.update('a', ABC)
  p.begins(2); p.ended(true)
  assert.equal(states(p), 'skipped doing todo')
  p.finish()
  assert.equal(states(p), 'skipped done todo', 'what was never started is not ticked either')
})

test('a stage acted on without proof is neither ticked nor skipped: under way until the next one, then said as it is', () => {
  const p = new Plan()
  p.update('a', ABC)
  p.begins(1); p.ended(true); p.begins(2); p.ended(null, true)
  assert.equal(states(p), 'done doing todo')
  p.update('a', ABC)
  p.begins(3); p.ended(null, true)
  assert.equal(states(p), 'done unsure doing')
  p.finish()
  assert.equal(states(p), 'done unsure unsure', 'the last one too: the request is over')
  p.begins(2); p.ended(true); p.finish()
  assert.equal(states(p), 'done done unsure', 'a later action proves it')
})

test('a stage the user cut short, and that the request then leaves behind, is not left to come', () => {
  const p = new Plan()
  p.update('a', ABC)
  p.begins(1); p.ended(null)
  p.update('a', ABC)
  p.begins(2); p.ended(true); p.finish()
  assert.equal(states(p), 'unsure done todo')
})

test('a new plan for the same request: done stages stay, reworded or left out', () => {
  const p = new Plan()
  p.update('a', ABC)
  p.begins(1); p.ended(true); p.begins(2); p.ended(true)
  p.update('a', ['Mail est ouvert', ' trouver  le BILLET ', 'Ouvrir Numbers', 'Noter le prix'])
  assert.deepEqual(texts(p), ['Ouvrir Mail', 'Trouver le billet', 'Ouvrir Numbers', 'Noter le prix'])
  assert.equal(states(p), 'done doing todo todo')
  p.begins(3); p.ended(true)
  p.update('a', ['Noter le prix', 'Relire', 'Fermer'])
  assert.deepEqual(texts(p), ['Ouvrir Mail', 'Trouver le billet', 'Ouvrir Numbers', 'Noter le prix', 'Relire', 'Fermer'])
  assert.equal(states(p), 'done done done todo todo todo')
})

test('the reason stays with the stage it explains', () => {
  const p = new Plan()
  p.update('a', ABC, 'Le plus récent.')
  p.begins(1)
  assert.equal(p.why, 'Le plus récent.')
  p.ended(true); p.begins(2)
  assert.equal(p.why, '')
  p.update('a', ABC, 'Le prix TTC.')
  assert.equal(p.why, '', 'not under the stage before it')
  p.begins(3)
  assert.equal(p.why, 'Le prix TTC.')
})

test('an action stopped by the user is neither done nor failed', () => {
  const p = new Plan()
  p.update('a', ABC)
  p.begins(1); p.ended(null)
  assert.equal(states(p), 'todo todo todo')
})

test('another request starts from nothing; a stage that does not exist changes nothing', () => {
  const p = new Plan()
  p.begins(1); p.ended(true); p.finish()
  p.update('a', ABC); p.begins(1); p.ended(true); p.begins(9)
  assert.equal(states(p), 'doing todo todo')
  p.update('b', ['Un', 'Deux', 'Trois'])
  assert.equal(states(p), 'todo todo todo')
  p.clear()
  assert.equal(p.stages.length, 0)
})
