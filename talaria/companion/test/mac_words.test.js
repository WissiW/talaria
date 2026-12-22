'use strict'
// The Mac app's words: every sentence it can show exists in the four languages. Without a row, L() answers in French.
const test = require('node:test')
const assert = require('node:assert')
const fs = require('node:fs')
const path = require('node:path')

const folder = path.join(__dirname, '..', '..', 'app', 'Sources', 'TalariaLive')
const sources = fs.readdirSync(folder).filter((name) => name.endsWith('.swift') && name !== 'SelfTest.swift')
const read = (name) => fs.readFileSync(path.join(folder, name), 'utf8')
const table = read('Language.swift').split('private let words')[1]
const rows = new Set([...table.matchAll(/^\s*"((?:[^"\\]|\\.)*)"\s*:/gm)].map((m) => m[1]))

test('every sentence of the Mac app is translated', () => {
  const missing = []
  let seen = 0
  for (const name of sources) {
    for (const call of read(name).matchAll(/\bL\(([^\n]*)/g)) {
      // The key only: L("…"), or L(test ? "…" : "…"). What follows the key's comma is a value.
      const key = call[1].match(/^(?:[^"]*\?\s*)?"((?:[^"\\]|\\.)*)"(?:\s*:\s*"((?:[^"\\]|\\.)*)")?/)
      if (!key) continue
      for (const text of [key[1], key[2]].filter(Boolean)) {
        seen += 1
        if (!rows.has(text)) missing.push(`${name}: ${text}`)
      }
    }
  }
  assert.ok(seen > 100, `only ${seen} sentences found: the search is broken`)
  assert.deepStrictEqual(missing, [])
})
