'use strict'
const test = require('node:test')
const assert = require('node:assert')
const { unseen } = require('../lib/unseen')

const page = (log, answer = async () => {}) => script => { log.push(script.includes('opacity = 0') ? 'hidden' : 'shown'); return answer() }

test('the capsule is hidden before the picture and shown again after', async () => {
  const log = []
  assert.equal(await unseen(page(log), async () => { log.push('picture'); return 'jpeg' }), 'jpeg')
  assert.deepEqual(log, ['hidden', 'picture', 'shown'])
})

test('a picture that fails still brings the capsule back', async () => {
  const log = []
  await assert.rejects(unseen(page(log), async () => { throw new Error('no screen') }), /no screen/)
  assert.deepEqual(log, ['hidden', 'shown'])
})

test('a window that never answers, or is gone, does not hold the picture up', async () => {
  const mute = page([], () => new Promise(() => {}))
  assert.equal(await unseen(mute, async () => 'jpeg', 10), 'jpeg')
  assert.equal(await unseen(() => { throw new Error('destroyed') }, async () => 'jpeg', 10), 'jpeg')
})

test('two pictures at once: the capsule comes back after the last one', async () => {
  const log = []
  let release
  const slow = unseen(page(log), () => new Promise(resolve => { release = () => { log.push('slow'); resolve() } }))
  await unseen(page(log), async () => log.push('quick'))
  release()
  await slow
  assert.deepEqual(log.slice(-3), ['quick', 'slow', 'shown'])
  assert.equal(log.filter(l => l === 'shown').length, 1)
})
