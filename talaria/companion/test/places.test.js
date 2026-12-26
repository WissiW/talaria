'use strict'
// Where the brain found something (Control.box, in driver.py), in the points this app draws in.
const test = require('node:test')
const assert = require('node:assert')
const { onScreen } = require('../lib/places')

const box = { x: 1210, y: 84, w: 96, h: 32, name: 'Exporter' }

test('Windows gives the pixels of each screen: the system turns them into points, on a screen at the left too', () => {
  const asked = []
  const toDip = rect => { asked.push(rect); return { x: rect.x / 1.5, y: rect.y / 1.5, width: rect.width / 1.5, height: rect.height / 1.5 } }
  const found = onScreen([{ x: -1800.4, y: 90, w: 144, h: 48, name: 'Exporter' }], 1900, { platform: 'win32', toDip, display: { size: { width: 1280 }, scaleFactor: 1.5 } })
  assert.deepEqual(asked, [{ x: -1800, y: 90, width: 144, height: 48 }], 'Electron refuses fractions')
  assert.deepEqual(found, [{ x: -1200, y: 60, w: 96, h: 32, name: 'Exporter' }])
})

test('Linux gives pixels under X11, and points under Wayland but when they reach past all the screens', () => {
  const at = (reach, scaleFactor, wayland) => onScreen([box], reach, { platform: 'linux', wayland, edge: 3520, toDip: () => assert.fail('Windows only'), display: { scaleFactor } })[0]
  const smaller = { x: 807, y: 56, w: 64, h: 21, name: 'Exporter' }
  assert.deepEqual(at(1440, 1.5, false), smaller, 'a window on the left half of its screen')
  assert.deepEqual(at(2400, 1.5, true), box, 'a window on the second screen')
  assert.deepEqual(at(5200, 1.5, true), smaller)
  assert.deepEqual(at(3200, 1, false), box, 'nothing enlarged')
})

test('what has no size, or no place, is not drawn, and eight at most are', () => {
  const how = { platform: 'linux', display: { size: { width: 1600 }, scaleFactor: 1 } }
  const bad = [{ ...box, w: 0 }, { ...box, h: -4 }, { ...box, x: NaN }, { ...box, y: undefined }, { ...box, w: Infinity }, null]
  assert.deepEqual(onScreen([...bad, box], 0, how), [box])
  assert.equal(onScreen(Array(12).fill(box), 0, how).length, 8)
  assert.deepEqual(onScreen(undefined, undefined, how), [])
})
