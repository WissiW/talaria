'use strict'
// The Talaria page in Hermes (desktop/plugin.js), rendered to text with stand-ins for React and Hermes's kit.
const test = require('node:test')
const assert = require('node:assert')
const fs = require('fs')
const path = require('path')

const KIT = `
const jsx = (type, props) => ({ type, props }), jsxs = jsx, Fragment = 'fragment'
const useEffect = () => {}, useRef = current => ({ current }), useState = first => [typeof first === 'function' ? first() : first, () => {}]
const sdk = {
  atom: value => ({ get: () => value, set: next => { value = next } }), useValue: atom => atom.get(),
  usePluginI18n: () => key => LOCALES[globalThis.pageLanguage][key] ?? key, host: { state: {}, notify () {} }, Codicon: 'i',
  DropdownMenu: 'menu', DropdownMenuTrigger: 'trigger', DropdownMenuContent: 'content', STATUSBAR_AREAS: {}
}
`

let loaded = null
function page () {
  const source = fs.readFileSync(path.join(__dirname, '..', '..', 'desktop', 'plugin.js'), 'utf8')
    .replace(/^import .*$/gm, '')
  loaded = loaded || import('data:text/javascript,' + encodeURIComponent(KIT + source + '\nexport { Page, $state, LOCALES }'))
  return loaded
}

function text (node) {
  if (node === null || node === undefined || typeof node === 'boolean') return ''
  if (typeof node !== 'object') return String(node) + ' '
  if (Array.isArray(node)) return node.map(text).join('')
  if (typeof node.type === 'function') return text(node.type(node.props || {}))
  return node.type === 'style' ? '' : text((node.props || {}).children)
}

async function shown (state, language = 'en') {
  const { Page, $state } = await page()
  globalThis.pageLanguage = language
  $state.set(state)
  return text(Page()).replace(/\s+/g, ' ')
}

const LANGUAGES = ['en', 'fr', 'es', 'de']
const RUNNING = { running: true, platform: 'darwin', mode: 'idle', phase: 'idle', items: [], brain: {},
  permissions: { screen: true, accessibility: true, microphone: true } }
// What plugin_api.py's closed_state() answers for an installed app that is not running.
const CLOSED = { running: false, supported: true, platform: 'darwin', installed: true, installing: false, install_error: '',
  install_step: '', install_note: '', mode: 'idle', phase: 'idle', items: [] }

test('ready, and its shortcut, only while the app runs', async () => {
  const { LOCALES } = await page()
  for (const language of LANGUAGES) {
    const words = LOCALES[language]
    const ready = new RegExp(`${words.ready} (⌃|Ctrl)`)
    assert.match(await shown(RUNNING, language), ready)
    for (const platform of ['darwin', 'win32']) {
      const closed = await shown({ ...CLOSED, platform }, language)
      assert.doesNotMatch(closed, ready, 'the shortcut does nothing yet')
      assert.ok(words.closed && closed.includes(words.closed), closed.slice(0, 200))
      assert.ok(closed.includes(words.tryNow), 'the button that opens it')
    }
  }
})

test('what is being typed is still there if the session ends meanwhile', async () => {
  const { Page, $state } = await page()
  globalThis.pageLanguage = 'en'
  const field = node => {
    if (!node || typeof node !== 'object') return null
    if (Array.isArray(node)) return node.map(field).find(Boolean) || null
    if (typeof node.type === 'function') return field(node.type(node.props || {}))
    return node.type === 'input' ? node : field((node.props || {}).children)
  }
  const live = { ...RUNNING, mode: 'listening', phase: 'live', mic: true }
  $state.set(live)
  field(Page()).props.onChange({ target: { value: 'A long request' } })
  $state.set(RUNNING)
  assert.equal(field(Page()), null, 'the session is over: no field')
  $state.set(live)
  assert.equal(field(Page()).props.value, 'A long request')
})

test('Hermes tools left off by the install: the page says so and what to run, whether the app runs or not', async () => {
  const { LOCALES } = await page()
  for (const language of LANGUAGES) {
    for (const state of [RUNNING, CLOSED]) {
      const told = await shown({ ...state, install_note: 'setup' }, language)
      assert.ok(told.includes('hermes talaria setup --apply'), told.slice(0, 300))
      assert.ok(told.includes(LOCALES[language].toolsOff))
      assert.ok(!(await shown(state, language)).includes('setup --apply'))
    }
  }
})

test('a question is answered in the capsule: the page says so instead of a countdown', async () => {
  const { LOCALES } = await page()
  for (const language of LANGUAGES) {
    const asking = { ...RUNNING, mode: 'confirm', phase: 'live', countdown: { ask: 7, left: 58, total: 60, text: 'Je supprime « Rapport.pdf » ?' } }
    const seen = await shown(asking, language)
    assert.ok(seen.includes('Rapport.pdf') && seen.includes(LOCALES[language].inCapsule), seen.slice(0, 200))
    assert.ok(!seen.includes('58'))
    assert.ok((await shown({ ...asking, countdown: { left: 3, total: 3, text: 'Envoyer' } }, language)).includes('3'))
  }
  assert.equal(new Set(LANGUAGES.map(language => LOCALES[language].inCapsule)).size, 4)
})

test('the slow cursor is offered on the Mac only: elsewhere the switch did nothing', async () => {
  const { LOCALES } = await page()
  for (const language of LANGUAGES) {
    const name = LOCALES[language].guided
    assert.ok((await shown(RUNNING, language)).includes(name), 'offered on the Mac')
    for (const platform of ['win32', 'linux']) assert.ok(!(await shown({ ...RUNNING, platform }, language)).includes(name), platform)
  }
})

function buttons (node, found = []) {
  if (Array.isArray(node)) node.forEach(child => buttons(child, found))
  else if (node && typeof node === 'object') {
    if (node.type === 'button') found.push(node)
    buttons(typeof node.type === 'function' ? node.type(node.props || {}) : (node.props || {}).children, found)
  }
  return found
}

test('the thinking effort has its own line, with every level the app takes, and one click changes it', async () => {
  const module = await page()
  const sent = []
  const rest = async (path, options) => {
    if (options) sent.push(options.body)
    return { ok: true, running: true }
  }
  const ctx = { rest, i18n: { register () {}, t: key => key }, register () {}, registerMany () {}, socket () {}, setInterval () {} }
  module.default.register(ctx)
  const swift = fs.readFileSync(path.join(__dirname, '..', '..', 'app', 'Sources', 'TalariaLive', 'SessionController.swift'), 'utf8')
  const taken = JSON.parse(swift.match(/case "effort" where (\[[^\]]+\])/)[1])
    .filter(level => level !== 'default') // the plugin keeps « low » for it: not a choice of its own
  for (const language of LANGUAGES) {
    const words = module.LOCALES[language]
    const state = { ...RUNNING, brain: { engine: 'gpt-live', provider: 'nous', model: 'anthropic/claude-opus-5.6', effort: 'low' } }
    const told = await shown(state, language)
    assert.ok(words.effortLabel && told.includes(words.effortLabel), told.slice(-600))
    const all = buttons(module.Page())
    for (const level of taken) {
      const label = words['effort_' + level]
      const button = all.find(b => text(b).trim().toLowerCase() === label.toLowerCase() && 'aria-pressed' in b.props)
      assert.ok(button, `${language} : ${level}`)
      assert.strictEqual(button.props['aria-pressed'], level === 'low')
      sent.length = 0
      button.props.onClick()
      await new Promise(resolve => setImmediate(resolve))
      assert.deepStrictEqual(sent, level === 'low' ? [] : [{ cmd: 'choose', which: 'effort', text: level }])
    }
  }
})

test('where the capsule sits: offered once the Mac app says where it is, and one click moves it', async () => {
  const module = await page()
  const sent = []
  const rest = async (path, options) => {
    if (options) sent.push(options.body)
    return { ok: true }
  }
  module.default.register({ rest, i18n: { register () {}, t: key => key }, register () {}, registerMany () {}, socket () {}, setInterval () {} })
  for (const language of LANGUAGES) {
    const words = module.LOCALES[language]
    assert.ok(words.placeRow && words.placeSub && words.placeFree && words.placeTop, language)
    const top = await shown({ ...RUNNING, place: 'top' }, language)
    for (const name of ['placeRow', 'placeSub', 'placeFree', 'placeTop']) assert.ok(top.includes(words[name]), `${language} : ${name}`)
    const choices = () => buttons(module.Page()).filter(b => [words.placeFree, words.placeTop].includes(text(b).trim()))
    assert.deepStrictEqual(choices().map(b => b.props['aria-checked']), [false, true])
    sent.length = 0
    choices()[1].props.onClick()  // already there
    choices()[0].props.onClick()
    await new Promise(resolve => setImmediate(resolve))
    assert.deepStrictEqual(sent, [{ cmd: 'place', which: 'free' }])
    // Windows, Linux, and a Mac app older than the page: no such place.
    for (const old of [RUNNING, { ...RUNNING, platform: 'win32' }]) assert.ok(!(await shown(old, language)).includes(words.placeRow), language)
  }
  const known = fs.readFileSync(path.join(__dirname, '..', '..', 'dashboard', 'plugin_api.py'), 'utf8').match(/COMMANDS = frozenset\(\{([^}]+)\}/)[1]
  assert.ok(known.includes('"place"'), 'the page may send it')
})
