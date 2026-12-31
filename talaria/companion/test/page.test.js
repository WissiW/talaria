'use strict'
// The Talaria page in Hermes (desktop/plugin.js), rendered to text with stand-ins for React, Hermes's kit and the app.
const test = require('node:test')
const assert = require('node:assert')
const fs = require('fs')
const path = require('path')

const HERE = path.join(__dirname, '..', '..')
const SOURCE = fs.readFileSync(path.join(HERE, 'desktop', 'plugin.js'), 'utf8')

const KIT = `
const kit = globalThis.pageKit = { hooks: new Map(), effects: [], went: [], at: '', n: 0 }
const jsx = (type, props, key) => ({ type, props: props || {}, key }), jsxs = jsx, Fragment = 'fragment'
const slot = first => { const id = kit.at + '#' + kit.n++; if (!kit.hooks.has(id)) kit.hooks.set(id, first()); return id }
const useState = first => { const id = slot(() => typeof first === 'function' ? first() : first); return [kit.hooks.get(id), next => kit.hooks.set(id, typeof next === 'function' ? next(kit.hooks.get(id)) : next)] }
const useRef = current => kit.hooks.get(slot(() => ({ current })))
const useEffect = (run, deps) => { const id = slot(() => null), before = kit.hooks.get(id); if (!before || deps.some((one, i) => one !== before[i])) { kit.hooks.set(id, deps); kit.effects.push([kit.at, run]) } }
const sdk = {
  atom: value => ({ get: () => value, set: next => { value = next } }), useValue: atom => atom.get(),
  usePluginI18n: () => key => LOCALES[kit.language][key] ?? key, host: { state: {}, notify () {}, navigate: to => kit.went.push(to) }, Codicon: 'i',
  DropdownMenu: 'menu', DropdownMenuTrigger: 'trigger', DropdownMenuContent: 'content', DropdownMenuItem: 'item', ConfirmDialog: 'dialog',
  ModelCatalogMenu: 'catalog', ModelMenuCloseContext: { Provider: 'provider' }, STATUSBAR_AREAS: {}
}
kit.sdk = sdk
globalThis.document = { body: {}, activeElement: {}, querySelector: () => null, getElementById: () => null }
globalThis.requestAnimationFrame = run => setImmediate(run)
globalThis.cancelAnimationFrame = () => {}
`

function draw (node, at = '') {
  const kit = globalThis.pageKit
  if (Array.isArray(node)) return node.map((child, i) => draw(child, `${at}/${child?.key ?? i}`))
  if (!node || typeof node !== 'object') return node
  if (typeof node.type === 'function') {
    const mine = kit.at = `${at}/${node.type.name}`
    kit.n = 0
    kit.seen.add(mine)
    return draw(node.type(node.props), mine)
  }
  return { type: node.type, props: { ...node.props, children: draw(node.props.children, `${at}/${typeof node.type === 'string' ? node.type : ''}`) } }
}

const settle = async () => { for (let i = 0; i < 6; i++) await new Promise(resolve => setImmediate(resolve)) }
const plain = words => words.replace(/\u2060/g, '').replace(/[\s\u00a0]+/g, ' ').trim()
const list = node => (Array.isArray(node) ? node.flat(Infinity) : [node])
const all = (node, wanted, found = []) => {
  for (const one of list(node)) {
    if (!one || typeof one !== 'object') continue
    if (wanted(one)) found.push(one)
    all(one.props.children, wanted, found)
  }
  return found
}
const raw = node => list(node).map(one => Array.isArray(one) ? raw(one) : one === null || one === undefined || typeof one === 'boolean' ? '' : typeof one !== 'object' ? String(one)
  : one.type === 'style' ? '' : raw(one.props.children) + (['kbd', 'small', 'b', 'span', 'fragment', 'i'].includes(one.type) ? '' : ' ')).join('')
const text = node => plain(raw(node))
const has = (node, name) => (node.props.className || '').split(' ').includes(name)

let count = 0
/** The page open on this state. `answers`: what the app answers to each command, else "done" with the state as it is. */
async function open (state, { language = 'fr', answers = {}, host = null, screen = null, sent: told = () => {}, socket = () => {} } = {}) {
  const module = await import('data:text/javascript,' + encodeURIComponent(KIT + SOURCE.replace(/^import .*$/gm, '') + `\nexport { Page, $state, LOCALES }\n//${count++}`))
  const kit = globalThis.pageKit
  kit.language = language
  const sent = []
  const rest = async (path, options) => {
    if (!options) return screen ? screen() : module.$state.get()
    sent.push(options.body)
    told(options.body)
    const answer = answers[options.body.cmd]
    return typeof answer === 'function' ? answer(options.body) : answer || { ok: true }
  }
  Object.assign(kit.sdk.host, host || {})
  module.$state.set(state)
  module.default.register({ rest, i18n: { register () {}, t: key => key }, register () {}, registerMany () {}, socket, setInterval () {} })
  await settle()
  const view = () => {
    let tree
    for (let i = 0; i < 6; i++) {
      kit.seen = new Set()
      tree = draw(module.Page.name ? { type: module.Page, props: {} } : null)
      for (const id of [...kit.hooks.keys()]) if (!kit.seen.has(id.split('#')[0])) kit.hooks.delete(id)
      const effects = kit.effects.splice(0)
      for (const [at, run] of effects) if (!at.endsWith('/Orb') && !at.endsWith('/Option')) run()  // they draw: nothing to draw on here
      if (!effects.length) break
    }
    return tree
  }
  const act = async (node, how, event) => { assert.ok(node, 'nothing to press'); await node.props[how]?.(event); await settle(); view(); await settle(); return view() }
  const page = {
    sent, kit, words: module.LOCALES[language],
    state: next => { module.$state.set(next); return view() },
    now: () => module.$state.get(),
    view,
    text: () => text(view()),
    find: wanted => all(view(), wanted),
    button: label => all(view(), node => ['button', 'item'].includes(node.type) && (text(node) === plain(label) || text(node).startsWith(plain(label) + ' ') || plain(node.props['aria-label'] || '').startsWith(plain(label))))[0],
    row: title => all(view(), node => has(node, 'tal-row') && text(all(node, one => one.type === 'b')[0]) === plain(title))[0],
    field: name => all(view(), node => node.type === 'input' && (!name || has(node, name)))[0],
    press: async label => { const node = page.button(label); return act(node, node?.type === 'item' ? 'onSelect' : 'onClick') },
    type: (value, name) => act(page.field(name), 'onChange', { target: { value } }),
    submit: node => act(node, 'onSubmit', { preventDefault () {} })
  }
  return page
}
const shown = async (state, language) => (await open(state, { language })).text()
/** The same page, in a Hermes that may show another computer's agent. `linked`: the connection on screen ("local": this computer). `screen`: Talaria
 *  as that agent says it; `mine`: as this computer's own agent does, null when Hermes does not answer here. `asked`: what went where. */
const between = async ({ linked, screen, mine = null, language = 'fr', refuses = '' }) => {
  const asked = []
  let heard, moved = () => {}
  const link = { get: () => linked, listen: run => { moved = run } }
  const page = await open(null, { language, screen: () => { asked.push('screen /state'); return screen }, sent: body => {
    asked.push(`screen ${body.cmd}`)
    if (refuses) throw new Error(refuses)
  }, socket: (path, run) => { heard = run }, host: {
    state: linked === undefined ? {} : { connectionId: link },
    profileRoutes: async () => [{ mode: 'remote', primary: true, targetProfile: 'default' }, { mode: 'local', targetProfile: 'default' }],
    requestProfile: async (route, method, body) => {
      const talaria = route.mode === 'local' ? mine : screen
      if (!talaria) throw new Error('no answer')
      if (method.endsWith('.state')) return talaria
      asked.push(`${route.mode} ${body.cmd}`)
      if (refuses) throw new Error(refuses)
      return { ok: true, state: talaria }
    }
  } })
  return { ...page, asked, push: async state => { heard(state); await settle(); return page.view() }, goes: async (to, state) => { linked = to; screen = state; moved(); await settle(); return page.view() },
    where: () => page.find(node => has(node, 'tal-where')).map(text) }
}

const LANGUAGES = ['en', 'fr', 'es', 'de']
const BRAIN = { engine: 'gpt-live', provider: 'nous', model: 'openai/gpt-5.4-mini', effort: 'low', journal: true, journal_one: false, color: '', approvals: 'manual', gemini_key: true,
  heard: 'cedar', heard_start: 'cedar', voices: ['cedar', 'marin'], rules: '', protected: [] }
const RUNNING = { running: true, mode: 'idle', phase: 'idle', status: '', items: [], brain: BRAIN, hello: true, keys: 'ctrl+space', shortcut: '⌃ Espace', shortcuts: ['ctrl+space', 'option+space', 'ctrl+shift+space'],
  guided: false, autostart: 'on', version: '0.19.1', permissions: { screen: true, accessibility: true, microphone: true } }  // a Mac: it does not name its system
const { permissions: _permissions, guided: _guided, ...PC } = { ...RUNNING, platform: 'win32', shortcuts: ['ctrl+space', 'ctrl+alt+space', 'ctrl+shift+space'] }
// What plugin_api.py's closed_state() answers for an installed app that is not running.
const CLOSED = { running: false, supported: true, platform: 'darwin', installed: true, installing: false, install_error: '',
  install_step: '', install_note: '', mode: 'idle', phase: 'idle', items: [], keys: 'ctrl+space' }
const LIVE = { ...RUNNING, mode: 'listening', phase: 'live', mic: true, turn: 1 }

test('four languages with the same words, none that the page no longer says', async () => {
  const { LOCALES } = await import('data:text/javascript,' + encodeURIComponent(KIT + SOURCE.replace(/^import .*$/gm, '') + '\nexport { LOCALES }'))
  const code = SOURCE.slice(SOURCE.indexOf('const CSS'))
  const said = key => new RegExp(`['"]${key}['"]`).test(code) || ['effort_', 'colour_', 'key_'].some(kind => key.startsWith(kind) && code.includes(`'${kind}'`)) ||
    ['idle', 'connecting', 'listening', 'speaking', 'acting', 'paused', 'muted', 'confirm', 'error'].includes(key)  // the status bar: t(state.mode)
  const keys = Object.keys(LOCALES.en)
  assert.deepEqual(keys.filter(key => !said(key.replace(/Pc$/, ''))), [], 'said nowhere')
  for (const language of LANGUAGES) {
    assert.deepEqual(Object.keys(LOCALES[language]).sort(), [...keys].sort(), language)
    for (const key of keys) {
      const marks = words => (words.match(/\[(KEYS?|>)|\{n\}/g) || []).sort().join()
      assert.equal(marks(LOCALES[language][key]), marks(LOCALES.en[key]), `${language} ${key}`)
    }
  }
  for (const [, key] of code.matchAll(/\bt\('(\w+)'\)/g)) assert.ok(key in LOCALES.en, key)
})

test('words that would say the wrong thing', async () => {
  const { LOCALES } = await import('data:text/javascript,' + encodeURIComponent(KIT + SOURCE.replace(/^import .*$/gm, '') + '\nexport { LOCALES }'))
  for (const language of LANGUAGES) {
    const words = LOCALES[language]
    assert.notEqual(words.stop, words.quit, `${language}: ending a session is not quitting the app`)
    assert.match(words.keepOff, /agent/i, 'what is handed to the agent is a conversation of Hermes')
    assert.ok(!words.wayWriteTextPc.includes(words.readyButton), 'that button is not always there')
  }
})

test('nothing on the page that this version does not do', async () => {
  for (const language of LANGUAGES) {
    for (const state of [RUNNING, PC, { ...RUNNING, brain: { ...BRAIN, engine: 'gemini', rules: 'Réponds court' } }, CLOSED]) {
      const told = await shown(state, language)
      assert.doesNotMatch(told, /consigne|your instructions|instrucciones|anweisung/i, 'how it speaks to you is not offered yet')
      assert.doesNotMatch(told, /encoche|notch|muesca|appui long|long press|pulsación larga|langer druck/i)
      assert.doesNotMatch(told, /undefined|null|NaN|\[|\{/, told.match(/.{30}(undefined|null|NaN|\[|\{).{30}/)?.[0])
    }
  }
})

const MINI = { ...RUNNING, computer: 'Mac mini', hello: false }, AIR = { ...RUNNING, computer: 'Air' }

test('another computer\'s agent on screen, Talaria on both: the page is this computer\'s, and so are its buttons', async () => {
  const page = await between({ linked: 'conn-1', screen: MINI, mine: AIR })
  assert.equal(page.now().computer, 'Air')
  assert.deepEqual(page.where(), [])
  await page.push({ ...MINI, note: 'from there' })
  assert.equal(page.now().computer, 'Air', 'what the other one says as it goes is not shown either')
  await page.press(page.words.helloNo)
  assert.deepEqual(page.asked.filter(one => !one.endsWith('/state')), ['local hello'])
})

test('Talaria only on the other computer: the page shows that one and says so first, open or closed', async () => {
  for (const language of LANGUAGES) {
    for (const state of [RUNNING, CLOSED, LIVE, { ...RUNNING, permissions: { ...RUNNING.permissions, screen: false } }]) {
      for (const mine of [null, { ...CLOSED, installed: false }]) {
        const page = await between({ linked: 'conn-1', screen: { ...state, computer: 'Mac mini' }, mine, language })
        const [line, ...more] = page.where()
        assert.match(line, /Mac mini/)
        assert.equal(more.length, 0)
        assert.ok(page.text().startsWith(line), 'before anything one could press')
      }
      const [old] = (await between({ linked: 'conn-1', screen: state, language })).where()   // a Talaria from before does not name its computer
      assert.ok(old.length > 20 && !/undefined|\[|«\s*»|“”/.test(old), old)
      for (const linked of ['local', null, undefined]) assert.deepEqual((await between({ linked, screen: { ...state, computer: 'Air' }, language })).where(), [], String(linked))
    }
  }
})

test('from one agent to another: the page follows at once, and a button never goes to the computer that was on screen before', async () => {
  const page = await between({ linked: 'local', screen: AIR, mine: AIR })
  await page.goes('conn-1', MINI)
  assert.equal(page.now().computer, 'Air')
  await page.press(page.words.helloNo)
  assert.deepEqual(page.asked.filter(one => !one.endsWith('/state')), ['local hello'])
  await page.goes('local', AIR)
  await page.push({ ...AIR, hello: false })
  assert.equal(page.now().hello, false, 'its own live link again')
})

const OTHERS = { ...CLOSED, other_profile: 'work' }   // what plugin_api.py says to a profile the app does not belong to

test('the app of another profile: one sentence and one button, and no other agent is asked', async () => {
  for (const language of LANGUAGES) {
    const page = await between({ linked: 'local', screen: OTHERS, mine: LIVE, language })
    assert.deepEqual(page.asked, ['screen /state'])
    assert.ok(page.text().includes('work') && !/\[|undefined/.test(page.text()), page.text())
    assert.equal(page.find(node => node.type === 'button').length, 1)
    assert.equal(page.find(node => has(node, 'tal-about')).length, 0)
    await page.press(page.words.attachButton)
    assert.equal(page.asked.at(-1), 'screen update')
    page.state({ ...OTHERS, updating: true })
    assert.ok(page.text().includes(plain(page.words.attachingText)) && !page.button(page.words.attachButton))
    page.state({ ...OTHERS, update_error: 'No space left' })
    assert.ok(page.text().includes('No space left') && page.button(page.words.attachButton))
  }
})

test('another profile comes on screen: the page is that one\'s at once, its models too', async () => {
  const routes = [{ mode: 'local', connectionId: 'local', profile: 'default' }, { mode: 'local', connectionId: 'local', profile: 'work' }]
  let profile = 'default', moved, screen = RUNNING
  const asked = []
  const page = await open(null, { screen: () => screen, host: {
    state: { connectionId: { get: () => 'local', listen () {} }, profile: { get: () => profile, listen: run => { moved = run } } },
    profileRoutes: async () => routes, requestProfile: async (route, method) => { asked.push(`${route.profile} ${method}`); return { providers: [] } }
  } })
  profile = 'work'; screen = OTHERS; moved(); await settle()
  assert.equal(page.now().other_profile, 'work')
  screen = RUNNING; moved(); await settle()
  await page.find(node => node.type === 'catalog')[0].props.request('model.options', {})
  assert.deepEqual(asked, ['work model.options', 'work plugin.talaria.blind'])
})

test('Hermes still runs the Talaria from before an update: the row says what to do, and « try again » is not it', async () => {
  for (const linked of ['local', 'conn-1']) {
    const page = await between({ linked, screen: AIR, mine: AIR, refuses: 'plugin_rpc_failed detail=HTTPException: 400: unknown command' })
    await page.press(page.words.helloNo)
    assert.ok(text(page.row(page.words.hello)).includes('hermes gateway restart'))
    assert.ok(!page.text().includes(page.words.failed))
  }
})

test('one title, one button for each situation, and the keys only where they work', async () => {
  for (const language of LANGUAGES) {
    const ready = await open(RUNNING, { language })
    const words = ready.words
    const key = plain(`ctrl + ${words.key_space}`)
    assert.ok(ready.text().includes(plain(words.readyText.replace('[KEY]', key))), ready.text().slice(0, 300))
    await ready.press(words.readyButton)
    assert.equal(ready.sent[0].cmd, 'start')
    const pc = plain((await open(PC, { language })).text())
    assert.ok(pc.includes(plain(words.readyText.replace('[KEY]', `${words.key_ctrlPc} + ${words.key_space}`))), pc.slice(0, 300))
    for (const platform of ['darwin', 'win32', 'linux']) {
      const closed = await open({ ...CLOSED, platform }, { language })
      const told = closed.text()
      assert.ok(told.startsWith(plain(words.closedTitle)) && !told.includes(plain(words.readyTitle)), told.slice(0, 200))
      assert.ok(closed.button(words.closedButton) && told.includes(plain(words.closedSettings)))
      assert.equal(closed.row(words.shortcut), undefined, 'the app is not there to say its settings')
      const missing = await open({ ...CLOSED, platform, installed: false }, { language })
      assert.ok(missing.text().startsWith(plain(words.installTitle)))
      await missing.press(words.installButton)
      assert.deepEqual(missing.sent, [{ cmd: 'install' }])
    }
  }
})

test('the page names the keys that were chosen, and none for those written by hand', async () => {
  assert.match(await shown({ ...RUNNING, keys: 'option+space' }), /Appuie sur option \+ Espace et dis-lui/)
  assert.match(await shown({ ...CLOSED, keys: 'ctrl+shift+space' }), /ctrl \+ maj \+ Espace ne fait rien/)
  assert.match(await shown({ ...CLOSED, platform: 'win32', keys: 'ctrl+alt+space' }, 'de'), /Strg \+ Alt \+ Leertaste/)
  const own = await open({ ...RUNNING, keys: '' })
  assert.match(own.text(), /Appuie sur ton raccourci et dis-lui/)
  assert.match(own.text(), /Ton raccourci Encore une fois/)
  assert.match(text(own.row('Raccourci')), /Réglé à la main/)
})

test('keys that something else holds: the sentence leads to the row that changes them', async () => {
  for (const language of LANGUAGES) {
    const page = await open({ ...RUNNING, shortcut: null }, { language })
    const words = page.words
    const link = words.takenText.match(/\[>([^\]]+)\]/)[1]
    assert.ok(!page.text().includes(plain(words.keyAgain)), 'they do not close it either')
    assert.ok(text(page.row(words.shortcut)).includes(plain(words.shortcutTaken.replace('[KEYS]', `ctrl + ${words.key_space}`))))
    const fold = () => page.find(node => has(node, 'tal-extra'))[0].props.open
    assert.equal(fold(), false)
    await page.press(link)
    assert.equal(fold(), true)
    // Wayland: the desktop itself gives the keys, none to choose here.
    const wayland = await open({ ...PC, platform: 'linux', shortcut: null, shortcuts: [] }, { language })
    assert.ok(!wayland.text().includes(plain(link)) && !wayland.row(words.shortcut))
    assert.ok(wayland.text().includes(plain(words.takenAlone.replace('[KEY] ', ''))))
    assert.ok(!wayland.text().includes(plain(words.moreListPc)), 'the fold does not name a shortcut it does not have')
    assert.ok((await shown(PC, language)).includes(plain(words.moreListPc)))
    const closed = await open({ ...CLOSED, platform: 'linux', shortcuts: [] }, { language })
    assert.ok(closed.text().startsWith(plain(`${words.closedTitle} ${words.closedButton}`)), closed.text().slice(0, 200))
    assert.ok(!closed.text().includes(plain(words.keyAgain)))
  }
})

test('what is missing on a Mac: named, asked in the right order, the microphone apart', async () => {
  for (const language of LANGUAGES) {
    const lacking = missing => open({ ...RUNNING, permissions: { screen: true, accessibility: true, microphone: true, ...missing } }, { language })
    for (const [missing, title, said, which] of [
      [{ screen: false }, 'accessTitle', 'accessSee', 'screen'], [{ accessibility: false }, 'accessTitle', 'accessAct', 'accessibility'],
      [{ screen: false, accessibility: false, microphone: false }, 'accessTitleTwo', 'accessTwo', 'accessibility']]) {
      const page = await lacking(missing)
      assert.ok(page.text().includes(plain(`${page.words[title]} ${page.words[said]}`)), page.text().slice(0, 300))
      await page.press(page.words.accessButton)
      assert.deepEqual(page.sent, [{ cmd: 'permissions', which }])
    }
    const mic = await lacking({ microphone: false })
    assert.ok(mic.text().includes(plain(mic.words.micTitle)))
    await mic.press(mic.words.micButton)
    assert.deepEqual(mic.sent, [{ cmd: 'permissions', which: 'microphone' }])
  }
})

test('what is being typed is still there if the session ends meanwhile', async () => {
  const page = await open(LIVE)
  await page.type('A long request')
  page.state({ ...RUNNING, brain: {} })
  assert.equal(page.field(), undefined, 'the session is over: no field')
  page.state(LIVE)
  assert.equal(page.field().props.value, 'A long request')
  page.state({ ...LIVE, mode: 'confirm', countdown: { ask: 1, left: 9, total: 60, text: 'Je supprime ?' } })
  assert.equal(page.field().props.value, 'A long request')
})

test('a request typed while it connects goes by itself once it is ready, unless one goes on writing', async () => {
  for (const language of LANGUAGES) {
    const connecting = { ...LIVE, mode: 'connecting', phase: 'connecting' }
    const page = await open(connecting, { language })
    const words = page.words
    const form = () => page.find(node => has(node, 'tal-bar'))[0]
    const goes = async state => { page.state(state); await settle(); page.view() }
    await page.type('Ouvre Notes')
    assert.ok(!page.text().includes(plain(words.sendLater)))
    await page.submit(form())
    assert.deepEqual([page.sent, page.field().props.value], [[], 'Ouvre Notes'])
    assert.ok(page.text().includes(plain(words.sendLater)), page.text())
    await goes(LIVE)
    assert.deepEqual([page.sent, page.field().props.value], [[{ cmd: 'say', text: 'Ouvre Notes' }], ''])
    await goes({ ...LIVE, mode: 'speaking' })
    assert.equal(page.sent.length, 1, 'once')
    await goes(connecting)
    await page.type('Ouvre')
    await page.submit(form())
    await page.type('Ouvre Mail')
    await goes(LIVE)
    assert.deepEqual([page.sent.length, page.field().props.value], [1, 'Ouvre Mail'])
  }
})

test('the sphere is one and the same from rest to session and back', async () => {
  const page = await open(RUNNING)
  const place = (node, at = '') => {   // React keeps what stays at the same place in the tree
    if (Array.isArray(node)) return node.map((one, i) => place(one, `${at}[${one?.key ?? i}]`)).find(Boolean)
    if (!node || typeof node !== 'object') return ''
    return node.type === 'canvas' ? at : place(node.props.children, `${at}/${node.type}`)
  }
  const rest = place(page.view())
  assert.ok(rest)
  for (const state of [{ ...LIVE, mode: 'connecting', phase: 'connecting' }, LIVE, CLOSED, RUNNING]) assert.equal(place(page.state(state)), rest, state.mode)
})

test('« Réglages » takes the keyboard there too, and « Quitter » brings back to the top', async () => {
  const page = await open(RUNNING, { answers: { quit: { ok: true, state: CLOSED } } })
  const went = []
  page.find(node => node.type === 'section' && node.props.ref)[0].props.ref.current = { scrollIntoView: () => went.push('there') }
  const title = page.find(node => node.type === 'h2' && node.props.ref)[0]
  assert.ok(title, 'the title of the settings takes the focus')
  assert.deepEqual([text(title), title.props.tabIndex], ['Réglages', -1])
  title.props.ref.current = { focus: how => went.push(how) }
  globalThis.matchMedia = () => ({ matches: false })
  try { await page.press('Réglages') } finally { delete globalThis.matchMedia }
  assert.deepEqual(went, ['there', { preventScroll: true }])
  const { querySelector } = globalThis.document
  globalThis.document.querySelector = what => ({ scrollTo: where => went.push([what, where.top]), focus: () => went.push([what, 'focus']) })
  try { await page.press('Quitter Talaria') } finally { globalThis.document.querySelector = querySelector }
  assert.deepEqual(went.slice(2), [['.tal', 0], ['.tal-go', 'focus']])
})

test('Hermes tools left off by the install: the page says so and what to run, whether the app runs or not', async () => {
  for (const language of LANGUAGES) {
    for (const state of [RUNNING, CLOSED]) {
      const page = await open({ ...state, install_note: 'setup' }, { language })
      assert.ok(page.text().includes('hermes talaria setup --apply') && page.text().includes(plain(page.words.toolsOff)))
      assert.ok(!(await shown(state, language)).includes('setup --apply'))
    }
  }
})

test('an install that stopped says what to run, or what was answered', async () => {
  const failed = { ...CLOSED, installed: false }
  assert.match(await shown({ ...failed, install_error: 'no_tools' }), /xcode-select --install/)
  assert.match(await shown({ ...failed, install_error: 'driver' }), /hermes computer-use install/)
  assert.match(await shown({ ...failed, install_error: 'No space left' }), /n'a pas abouti\. .*No space left/)
  assert.match(await shown({ ...failed, installing: true, install_step: 'driver' }), /Hermes installe ce qu'il lui faut/)
})

test('the Mac app comes already built: the page says it downloads, and nothing of a build nor of Apple', async () => {
  const builds = { en: /buil[dt]/i, fr: /constr/i, es: /constru/i, de: /gebaut|baut/i }
  for (const language of LANGUAGES) {
    const page = await open({ ...CLOSED, installed: false }, { language })
    const words = page.words
    assert.ok(page.text().includes(plain(words.installText)))
    page.state({ ...CLOSED, installed: false, installing: true, install_step: 'get' })
    assert.ok(page.text().includes(plain(words.stepGet)) && !page.text().includes(plain(words.installingSub)))
    for (const said of [words.installText, words.stepGet, words.updateText, words.updatingText]) assert.doesNotMatch(said, builds[language], said)
    page.state({ ...CLOSED, installed: false, installing: true, install_step: 'app' })
    assert.ok(page.text().includes(plain(words.installingSub)) && builds[language].test(words.installingSub))
  }
})

test('an install shows each step as it goes, though there is no app yet, and never takes the place of the Talaria that is shown', async () => {
  const missing = { ...CLOSED, installed: false, computer: 'Air' }
  for (const linked of ['local', undefined, 'conn-1']) {
    for (const mine of [null, missing]) {
      const page = await between({ linked, screen: missing, mine })
      page.view()
      await settle()   // it asks once when it opens; from there, only what is pushed
      for (const [now, said] of [[{ installing: true, install_step: 'hermes' }, 'stepHermes'], [{ installing: true, install_step: 'get' }, 'stepGet'], [{ install_step: 'get', install_error: 'download' }, 'getFailed']]) {
        await page.push({ ...missing, ...now })
        assert.ok(page.text().includes(plain(page.words[said])), `${linked} ${said}: ${page.text().slice(0, 200)}`)
      }
    }
  }
  const page = await between({ linked: 'conn-1', screen: MINI, mine: AIR })
  await page.push({ ...missing, computer: 'Mac mini', installing: true })
  assert.equal(page.now().computer, 'Air')
})

test('a ready app that did not come: its own reason, never raw nor blamed on Apple, and two ways out', async () => {
  const missing = { ...CLOSED, installed: false }
  for (const language of LANGUAGES) {
    for (const [error, key] of [['download', 'getFailed'], ['bad_download', 'getWrong'], ['quarantined', 'getMarked']]) {
      const page = await open({ ...missing, install_error: error }, { language })
      const words = page.words
      for (const [state, button] of [[{ ...missing, install_error: error }, words.retry], [{ ...RUNNING, update: '0.19.1', update_error: error }, words.updateButton]]) {
        page.state(state)
        assert.ok(page.text().includes(plain(`${words[key]} ${words.buildInstead}`)) && page.text().includes('xcode-select --install') && page.button(button), page.text())
        assert.ok(!/bad_download|quarantined/.test(page.text()) && ![words.noTools, words.noToolsUpdate].some(said => page.text().includes(plain(said))))
      }
      // Built here instead: why stays on the page all along.
      page.state({ ...missing, installing: true, install_step: 'app', install_why: error })
      assert.ok(page.text().includes(plain(`${words[key]} ${words.installingSub}`)), page.text())
    }
    const page = await open({ ...missing, install_error: 'old_macos' }, { language })
    assert.ok(page.text().includes(plain(page.words.oldMac)) && !page.text().includes('old_macos') && !page.text().includes(plain(page.words.buildInstead)))
    assert.equal(page.find(node => node.type === 'code').length, 0, 'no empty command')
  }
})

test('a question waits for a yes, a countdown counts: each says how to answer', async () => {
  for (const language of LANGUAGES) {
    const asking = { ...LIVE, mode: 'confirm', countdown: { ask: 7, left: 58, total: 60, text: 'Je supprime « Rapport.pdf » ?' } }
    const page = await open(asking, { language })
    const words = page.words
    assert.ok(page.text().includes('Rapport.pdf') && page.text().includes(plain(words.askHint)) && page.text().includes(plain(words.askSilence)))
    assert.ok(!page.text().includes('58'))
    await page.press(words.askNo)
    page.state({ ...asking, countdown: { left: 2.4, total: 3, text: 'Dans le terminal : npm test' } })
    assert.ok(page.text().includes(plain(words.sendHint.replace('{n}', 3).replace(/[[\]]/g, ''))), page.text())
    await page.press(words.cancel)
    assert.deepEqual(page.sent, [{ cmd: 'cancel' }, { cmd: 'cancel' }])
  }
})

test('the page says that a send, a publication and the Hermes agent wait for a yes, no longer three seconds', async () => {
  const said = { en: [/sending, publishing/, /your yes/], fr: [/envoyer, de publier/, /ton oui/], es: [/enviar, publicar/, /tu sí/], de: [/Senden, Veröffentlichen/, /dein Ja/] }
  for (const language of LANGUAGES) {
    const { words } = await open(RUNNING, { language })
    const [sends, yes] = said[language]
    assert.ok(sends.test(words.yesText) && /Hermes/.test(words.yesText), language)
    assert.ok(yes.test(words.wayLongText), language)
    assert.doesNotMatch(words.secondsText, /send|publi|envoy|envia|veröff/i, language)
  }
})

test('during a session: model, effort and colour, the others wait for its end', async () => {
  const page = await open({ ...LIVE, items: [{ id: 1, turn: 1, kind: 'you', text: 'Trie-le' }, { id: 2, turn: 1, kind: 'action', ok: true, text: 'J’ouvre' }, { id: 3, turn: 1, kind: 'action', ok: true, text: 'Je clique' }, { id: 4, turn: 1, kind: 'talaria', text: "C'est fait." }] })
  assert.match(page.text(), /^Trie-le C'est fait\. Voir ses 2 gestes/)
  await page.press('Voir ses 2 gestes')
  assert.match(page.text(), /J’ouvre Je clique/)
  assert.equal(page.row('Modèle'), undefined)
  await page.press('Réglages')
  assert.deepEqual(['Modèle', 'Effort', 'Couleur de la sphère', 'Voix', "Quand tu l'appelles", 'Garder tes échanges dans Hermes', 'Raccourci'].filter(title => page.row(title)), ['Modèle', 'Effort', 'Couleur de la sphère'])
  assert.match(page.text(), /dès ta prochaine demande/)
  page.state({ ...LIVE, brain: { ...BRAIN, engine: 'gemini' } })
  assert.doesNotMatch(page.text(), /dès ta prochaine demande/, 'with Gemini Live on a Mac, neither changes this session')
  await page.press('Fermer Talaria')
  assert.deepEqual(page.sent, [{ cmd: 'stop' }])
})

test('the thinking effort: every level the app takes, drawn from its state', async () => {
  const swift = fs.readFileSync(path.join(HERE, 'app', 'Sources', 'TalariaLive', 'SessionController.swift'), 'utf8')
  const taken = JSON.parse(swift.match(/case "effort" where (\[[^\]]+\])/)[1]).filter(level => level !== 'default')  // the plugin keeps « low » for it: not a choice of its own
  for (const language of LANGUAGES) {
    const page = await open(RUNNING, { language })
    for (const level of taken) {
      const item = all(page.row(page.words.effort), node => node.type === 'item').find(node => text(node).startsWith(page.words['effort_' + level]))
      assert.ok(item, `${language} : ${level}`)
      assert.strictEqual(item.props['aria-checked'], level === 'low')
      page.sent.length = 0
      item.props.onSelect()
      await settle()
      assert.deepStrictEqual(page.sent, level === 'low' ? [] : [{ cmd: 'choose', which: 'effort', text: level }])
    }
    assert.ok(text(page.row(page.words.effort)).includes(page.words.effort_low), 'pressed is not kept')
    page.state({ ...RUNNING, brain: { ...BRAIN, effort: 'high' } })
    assert.equal(all(page.row(page.words.effort), node => node.props['aria-checked'] === true).map(text)[0], page.words.effort_high)
  }
})

test('a choice that was not kept says so on its own row, and shows what holds', async () => {
  for (const language of LANGUAGES) {
    const answers = { choose: () => ({ ok: false, error: 'busy' }) }
    const page = await open(RUNNING, { language, answers })
    const words = page.words
    await page.press(words.keepOffName)
    assert.ok(text(page.row(words.keep)).includes(plain(words.busy)))
    assert.ok(!text(page.row(words.voice)).includes(plain(words.busy)))
    assert.equal(page.button(words.keepEachName).props['aria-pressed'], true)
    // Asked, then refused by Hermes: the app says why, on the row it names.
    page.state({ ...RUNNING, choosing: false, choice: 'effort', choice_error: 'Hermes n’a pas gardé ce choix.' })
    assert.ok(text(page.row(words.effort)).includes('Hermes n’a pas gardé'))
    assert.ok(!text(page.row(words.model)).includes('Hermes n’a pas gardé'))
    assert.ok(!text(page.row(words.voice)).includes('Hermes n’a pas gardé'))
  }
  const silent = await open(RUNNING, { answers: { choose: () => { throw new Error('gone') } } })
  await silent.press('Non')
  assert.match(text(silent.row('Garder tes échanges dans Hermes')), /n'a pas répondu/)
})

test('a site one protects shows once Hermes has kept it; what was typed stays until then', async () => {
  const answers = {}
  const page = await open(RUNNING, { answers })
  const add = () => page.find(node => has(node, 'tal-add'))[0]
  const typed = () => page.field('tal-type').props.value
  const form = () => all(add(), node => node.type === 'form')[0]
  answers.choose = () => ({ ok: true, state: { ...RUNNING, choosing: true, choice: 'protect', choice_error: '' } })
  await page.type('  mabanque.fr/login ', 'tal-type')
  await page.submit(form())
  assert.deepEqual(page.sent, [{ cmd: 'choose', which: 'protect', text: 'mabanque.fr/login' }])
  assert.equal(typed().trim(), 'mabanque.fr/login', 'asked is not kept')
  assert.doesNotMatch(text(add()), /Site ·/)
  const kept = { ...RUNNING, choosing: false, choice: 'protect', choice_error: '', brain: { ...BRAIN, protected: [{ kind: 'site', name: 'mabanque.fr' }] } }
  page.state(kept)
  assert.equal(typed(), '')
  assert.match(text(add()), /Site · mabanque\.fr/)
  assert.doesNotMatch(text(add()), /Elle n'ouvrira pas/, 'on a Mac the address of the page is read')
  // Refused by Hermes, then by the app itself: the sentence comes, the words stay.
  answers.choose = () => ({ ok: true, state: { ...kept, choosing: true } })
  await page.type('banquedulac', 'tal-type')
  await page.submit(form())
  page.state({ ...kept, choice_error: 'Pour un site, colle son adresse, par exemple mabanque.fr.' })
  assert.match(text(add()), /Pour un site, colle son adresse/)
  assert.equal(typed(), 'banquedulac')
  for (const error of ['busy', 'in_session', 'not_running']) {
    answers.choose = () => ({ ok: false, error, state: kept })
    await page.submit(form())
    assert.equal(typed(), 'banquedulac', error)
    assert.ok(text(add()).includes(plain({ busy: page.words.busy, in_session: page.words.inSession, not_running: page.words.failed }[error])), error)
  }
  answers.choose = () => ({ ok: false, error: 'no_answer' })   // asked, answered too late: it comes without a state
  await page.submit(form())
  assert.equal(typed(), 'banquedulac')
  assert.ok(text(add()).includes(plain(page.words.failed)) && /Site · mabanque\.fr/.test(text(add())))
  // A colour picked meanwhile, or another choice seen first: the wait ends, and nothing is said to be kept that is not known to be.
  answers.choose = () => ({ ok: true, state: { ...kept, choosing: true } })
  await page.submit(form())
  page.state({ ...kept, choice: 'effort' })
  assert.equal(typed(), 'banquedulac')
  page.sent.length = 0
  answers.choose = () => ({ ok: true, state: { ...kept, choosing: true, color_error: '' } })
  await page.submit(form())
  assert.equal(page.sent.length, 1, 'it can be asked again')
  page.state({ ...kept, choice_error: 'Colle son adresse.', color_error: 'Couleur refusée.' })
  assert.match(text(add()), /Colle son adresse\./)
  assert.match(text(page.row('Couleur de la sphère')), /Couleur refusée\./)
  assert.doesNotMatch(text(page.row('Couleur de la sphère')), /Colle son adresse/)
  // Taken away: only what the state no longer has is gone.
  page.sent.length = 0
  answers.choose = () => ({ ok: false, error: 'in_session', state: kept })
  await page.press('Retirer mabanque.fr')
  assert.deepEqual(page.sent, [{ cmd: 'choose', which: 'unprotect', text: 'site mabanque.fr' }])
  assert.match(text(add()), /Une séance est ouverte\. .*Site · mabanque\.fr/)
})

test('on Windows and Linux, a page already open is told to be closed, as long as a site is protected', async () => {
  const seen = async (platform, kind) => (await shown({ ...PC, platform, brain: { ...BRAIN, protected: [{ kind, name: 'x.fr' }] } })).includes("Elle n'ouvrira pas les sites ajoutés ici")
  assert.equal(await seen('win32', 'site'), true)
  assert.equal(await seen('linux', 'site'), true)
  assert.equal(await seen('win32', 'app'), false)
  assert.match(await shown({ ...PC, brain: { ...BRAIN, protected: [{ kind: 'site', name: 'x.fr' }] } }), / Site · x\.fr /)
})

test('on the Nous account the voice is Hermes\'s: one sentence says so, and no choice without effect', async () => {
  for (const language of LANGUAGES) {
    const page = await open({ ...RUNNING, brain: { ...BRAIN, voices: [] } }, { language })
    const row = page.row(page.words.voice)
    assert.equal(all(row, node => node.type === 'menu').length, 1, 'the service alone')
    assert.ok(page.words.voiceHermes && text(row).includes(plain(page.words.voiceHermes)), text(row))
    assert.ok(!text((await open(RUNNING, { language })).row(page.words.voice)).includes(plain(page.words.voiceHermes)), 'a voice of its own: nothing to explain')
  }
})

test('a row whose key the state does not have is not shown', async () => {
  const { voices, protected: _protected, ...older } = BRAIN
  const { hello, shortcuts, autostart, ...rest } = RUNNING
  const page = await open({ ...rest, brain: older })
  for (const title of ["Quand tu l'appelles", 'Raccourci', 'Ouvrir avec le Mac']) assert.equal(page.row(title), undefined, title)
  assert.equal(all(page.row('Voix'), node => node.type === 'menu').length, 1, 'the service, no voices to choose from')
  assert.doesNotMatch(page.text(), /Protéger un site/)
  // A Mac just started: nothing is known yet of what Hermes keeps.
  const early = await open({ ...RUNNING, brain: {} })
  assert.doesNotMatch(early.text(), /undefined/)
  assert.ok(early.row('Raccourci') && !early.row('Voix') && !early.row('Garder tes échanges dans Hermes'))
})

test('the voice one hears, with the one it starts with; Gemini Live waits for its key', async () => {
  const page = await open({ ...RUNNING, brain: { ...BRAIN, gemini_key: false, heard: 'marin' } })
  const items = all(page.row('Voix'), node => node.type === 'item')
  assert.deepEqual(items.map(text), ['Chacun son tour', 'GPT-Live', 'Gemini Live', 'Cedar réglage de départ', 'Marin'])
  assert.deepEqual(items.slice(0, 3).map(item => Boolean(item.props.disabled)), [false, false, true])
  assert.match(text(page.row('Voix')), /Ajoute d'abord ta clé Gemini/)
  await page.press('Cedar')
  assert.deepEqual(page.sent, [{ cmd: 'choose', which: 'heard', text: 'cedar' }])
  const localPage = await open({ ...PC, brain: { ...BRAIN, engine: 'local', voices: [] } })
  const pcItems = all(localPage.row('Voix'), node => node.type === 'item')
  assert.deepEqual(pcItems.map(text), ['Chacun son tour', 'GPT-Live', 'Gemini Live', 'La voix de mon ordinateur'])
  assert.match(text(localPage.row('Voix')), /Privé et sans crédits voix/)
  assert.match(localPage.text(), /Ta voix reste sur ton ordinateur/)
  assert.match(localPage.text(), /second raccourci est transcrit par Hermes/)
})

test('turn by turn, on the three systems: no voice to choose here, and what one must know of it', async () => {
  for (const language of LANGUAGES) {
    for (const state of [RUNNING, PC, { ...PC, platform: 'linux' }]) {
      const page = await open({ ...state, brain: { ...BRAIN, gemini_key: false } }, { language })
      await page.press(page.words.turns)
      assert.deepEqual(page.sent, [{ cmd: 'choose', which: 'voice', text: 'turns' }])
      page.state({ ...state, brain: { ...BRAIN, engine: 'turns', gemini_key: false, heard: '', heard_start: '', voices: [] } })
      const row = page.row(page.words.voice), told = key => text(row).includes(plain(page.words[key]))
      assert.equal(all(row, node => node.type === 'menu').length, 1, 'the service alone')
      assert.equal(text(all(row, node => node.type === 'trigger')[0]), plain(page.words.turns))
      assert.ok(told('voiceText') && told(state === RUNNING ? 'voiceTurns' : 'voiceTurnsPc') && !told(state === RUNNING ? 'voiceTurnsPc' : 'voiceTurns') && !told('voiceHermes'), text(row))
      page.state({ ...state, brain: { ...BRAIN, engine: 'turns', gemini_key: false, heard: '', heard_start: '', voices: [], accent: 'Mets fr-FR-DeniseNeural.' } })
      assert.ok(text(page.row(page.words.voice)).includes('Mets fr-FR-DeniseNeural.'), 'a voice of Hermes in another language')
      page.state({ ...state, brain: { ...BRAIN, accent: 'Mets fr-FR-DeniseNeural.' } })
      assert.ok(!text(page.row(page.words.voice)).includes('Mets fr-FR-DeniseNeural.'), 'not the voice in use')
    }
  }
})

test('with Gemini Live, a Mac says what goes where; elsewhere the model still does the work', async () => {
  const gemini = state => ({ ...state, brain: { ...BRAIN, engine: 'gemini' } })
  const mac = await shown(gemini(RUNNING))
  assert.match(mac, /c'est la voix qui agit/)
  assert.match(mac, /vont à Gemini, tant que la séance est ouverte/)
  assert.doesNotMatch(mac, /Pour un long travail/)
  const pc = await shown(gemini(PC))
  assert.doesNotMatch(pc, /c'est la voix qui agit|vont à Gemini/)
  assert.match(pc, /Le cerveau de Talaria/)
})

test('each system reads what is true on it', async () => {
  const mac = await shown(RUNNING), pc = await shown(PC)
  for (const [words, there] of [[/La souris Prends-la/, 'mac'], [/Curseur lent/, 'mac'], [/Ouvrir avec le Mac/, 'mac'], [/puis clique sur le clavier/, 'mac'], [/Jamais quand tu lui écris/, 'mac'],
    [/Si une autre app s'ouvre aussi/, 'mac'],
    [/Ouvrir avec l'ordinateur/, 'pc'], [/Appelle-la, puis écris dans le champ de cette page/, 'pc']]) {
    assert.equal(words.test(mac), there === 'mac', `Mac ${words}`)
    assert.equal(words.test(pc), there === 'pc', `Windows ${words}`)
  }
  for (const both of [/un site que tu n'as pas nommé/, /Elle te montre la demande/]) assert.ok(both.test(mac) && both.test(pc), `${both}`)
})

test('the history of this computer: read, one erased, all erased after a question', async () => {
  const sessions = [{ id: '2', at: Date.now(), title: 'Trie-le par date' }, { id: '1', at: new Date(2020, 11, 18, 14, 30).getTime(), title: '' }]
  const answers = {
    history: { ok: true, sessions },
    conversation: ({ which }) => ({ ok: true, session: { id: which, items: [{ id: 1, turn: 1, kind: 'you', text: 'Trie-le par date' }, { id: 2, turn: 1, kind: 'action', ok: true, text: 'Je clique' }, { id: 3, turn: 1, kind: 'talaria', text: "C'est fait." }] } }),
    forget: ({ which }) => ({ ok: true, sessions: which === 'all' ? [] : sessions.filter(one => one.id !== which) })
  }
  const page = await open(RUNNING, { answers })
  const past = () => text(page.find(node => has(node, 'tal-past'))[0])
  assert.deepEqual(page.sent, [])
  await page.press(page.words.past)
  assert.match(past(), /^Trie-le par date Aujourd'hui, \d+ h \d\d 18 décembre 2020, 14 h 30 Tout effacer/)
  await page.press('Trie-le par date')
  assert.match(past(), /Toi Trie-le par date Talaria C'est fait\./)
  assert.doesNotMatch(past(), /Je clique/)
  const { forget } = answers
  answers.forget = { ok: false, error: 'in_session' }
  await page.press('Effacer : Trie-le par date')
  assert.match(past(), /Trie-le par date .*Une séance est ouverte/)
  answers.forget = forget
  await page.press('Effacer : Trie-le par date')
  assert.doesNotMatch(past(), /Trie-le/)
  const asked = () => page.find(node => node.type === 'dialog')[0].props
  assert.equal(asked().open, false)
  await page.press('Tout effacer')
  assert.ok(asked().open && asked().destructive)
  assert.equal(page.sent.filter(({ which }) => which === 'all').length, 0, 'not before the answer')
  await asked().onConfirm()
  await settle()
  assert.match(past(), /^Rien ici pour l'instant\.$/)
  answers.forget = { ok: false, error: 'in_session' }
  await assert.rejects(asked().onConfirm(), /Une séance est ouverte/)
})

test('other keys: those refused are named, those in place stay', async () => {
  const answers = { shortcut: { ok: false, error: 'taken' } }
  const page = await open(RUNNING, { answers })
  const row = () => text(page.row('Raccourci'))
  await page.press('option + Espace')
  assert.deepEqual(page.sent, [{ cmd: 'shortcut', which: 'option+space' }])
  assert.match(row(), /Ton Mac se sert déjà de option \+ Espace\. Choisis-en un autre\./)
  assert.equal(all(page.row('Raccourci'), node => node.props['aria-checked'] === true).map(text)[0], 'ctrl + Espace')
  answers.shortcut = { ok: true, state: { ...RUNNING, keys: 'ctrl+shift+space' } }
  await page.press('ctrl + maj + Espace')
  assert.doesNotMatch(row(), /se sert déjà/)
  assert.match(page.text(), /Appuie sur ctrl \+ maj \+ Espace/)
  answers.shortcut = { ok: false, error: 'not_kept' }
  await page.press('option + Espace')
  assert.match(row(), /n'a pas été gardé/)
})

test('the greeting, opening with the computer, quitting: as the system says they are', async () => {
  const answers = { hello: { ok: false, error: 'not_kept' } }
  const page = await open(RUNNING, { answers })
  assert.match(text(page.row("Quand tu l'appelles")), /Un son, puis « Bonjour ! »\./)
  await page.press('Sans bruit')
  assert.deepEqual(page.sent.at(-1), { cmd: 'hello', which: 'off' })
  assert.match(text(page.row("Quand tu l'appelles")), /Un son, puis « Bonjour ! »\. .*n'a pas été gardé/)
  page.state({ ...RUNNING, hello: false })
  assert.match(text(page.row("Quand tu l'appelles")), /Ni son ni bonjour/)
  const opens = title => all(page.row(title), node => node.props.role === 'switch')[0]
  assert.equal(opens('Ouvrir avec le Mac').props['aria-checked'], true)
  await page.press('Ouvrir avec le Mac')
  assert.deepEqual(page.sent.at(-1), { cmd: 'autostart', which: 'off' })
  assert.equal(opens('Ouvrir avec le Mac').props['aria-checked'], true, 'until the system says so')
  page.state({ ...RUNNING, autostart: 'refused' })
  assert.equal(opens('Ouvrir avec le Mac').props['aria-checked'], false)
  assert.match(text(page.row('Ouvrir avec le Mac')), /Ton Mac l'a refusé/)
  await page.press('Ouvrir avec le Mac')
  assert.deepEqual(page.sent.at(-1), { cmd: 'autostart', which: 'on' })
  answers.quit = { ok: true, state: CLOSED }
  await page.press('Quitter Talaria')
  assert.match(page.text(), /^Talaria est fermée/)
})

test('a new version: one button, and nothing more to press while it works', async () => {
  for (const language of LANGUAGES) {
    const news = { ...RUNNING, update: '0.19.1' }
    const page = await open(news, { language })
    const words = page.words
    assert.ok(page.text().includes(plain(words.updateText)))
    await page.press(words.updateButton)
    assert.deepEqual(page.sent, [{ cmd: 'update' }])
    page.state({ ...news, updating: true })
    await page.press(words.updateBusy)
    assert.equal(page.sent.length, 1)
    assert.ok(page.text().includes(plain(words.updatingText)) && !page.text().includes(plain(words.updateText)), 'it is no longer waiting')
    page.state({ ...CLOSED, updating: true })
    assert.ok(page.text().startsWith(plain(`${words.updateBusy} ${words.updatingText}`)) && !page.text().includes(plain(words.closedTitle)), 'closed for that only')
    page.state({ ...CLOSED, platform: 'win32', updating: true })
    assert.ok(page.text().startsWith(plain(`${words.updateBusy} ${words.updatingTextPc}`)))
    page.state({ ...news, update_error: 'no_tools' })
    assert.ok(page.text().includes(plain(words.noToolsUpdate)) && page.text().includes('xcode-select --install') && page.button(words.updateButton))
    assert.ok(!page.text().includes(plain(words.noTools)), 'an update opens no window of Apple')
    page.state({ ...news, update_error: 'failed' })
    assert.ok(page.text().includes(plain(words.updateFailed)))
    assert.ok((await shown({ ...PC, update: '0.19.1' }, language)).includes(plain(words.updateTextPc)))
    assert.ok(!(await shown(RUNNING, language)).includes(plain(words.updateButton)))
  }
})

test('an empty Hermes quota: what was answered, and the way out', async () => {
  const python = fs.readFileSync(path.join(HERE, 'live_rtc.py'), 'utf8')
  for (const language of LANGUAGES) {
    const [, day, dated, without] = python.match(new RegExp(`"${language}": \\(\\{"day": "([^"]+)"[^}]*\\}, "([^"]+)",\\s*"([^"]+)"\\)`))
    for (const status of [dated.replace('{quota}', day).replace('{when}', '02:00'), without]) {
      const out = { ...RUNNING, mode: 'error', status }
      const page = await open(out, { language })
      const words = page.words
      assert.ok(page.text().includes(plain(`${words.quotaTitle} ${status}`)), page.text().slice(0, 300))
      assert.ok(page.button(words.quotaButton) && page.button(words.retry) && !page.button(words.readyButton))
      assert.ok(page.text().includes(plain(`${words.quotaNote} ${words.quotaNoteVoice}`)))
      // Another model: it can go on, in writing. With Gemini Live a Mac does not need Hermes's; elsewhere the model still does.
      page.state({ ...out, brain: { ...BRAIN, provider: 'openai-codex', gemini_key: false } })
      assert.ok(page.text().startsWith(plain(`${words.settings} ${words.readyTitle} ${words.writesText}`)), page.text().slice(0, 200))
      assert.equal(text(page.find(node => has(node, 'tal-go'))[0]), plain(words.wayWrite), 'not « talk to it », which it cannot do')
      page.state({ ...out, brain: { ...BRAIN, engine: 'gemini' } })
      assert.ok(page.text().includes(plain(words.readyTitle)))
      // Turn by turn, it speaks whatever the model: nothing of writing to it.
      const turns = { ...BRAIN, engine: 'turns', voices: [] }
      page.state({ ...out, brain: { ...turns, provider: 'openai-codex' } })
      assert.ok(page.text().includes(plain(words.readyTitle)) && !page.text().includes(plain(words.writesText)))
      page.state({ ...out, brain: turns })
      assert.ok(page.text().includes(plain(words.quotaTitle)) && !page.text().includes(plain(words.quotaNote)))
      page.state({ ...PC, mode: 'error', status, brain: { ...BRAIN, engine: 'gemini' } })
      assert.ok(page.text().includes(plain(words.quotaTitle)) && !page.text().includes(plain(words.quotaNote)))
    }
  }
  const page = await open({ ...RUNNING, mode: 'error', status: 'La voix ne répond pas. [Errno 8]' })
  assert.match(page.text(), /Elle ne peut pas continuer La voix ne répond pas\. \[Errno 8\] Lui parler/)
})

test('approvals off in Hermes: said at the top, with the way back; the yes stays, the three seconds go', async () => {
  for (const language of LANGUAGES) {
    for (const state of [RUNNING, PC]) {
      const page = await open({ ...state, brain: { ...BRAIN, approvals: 'off' } }, { language })
      const words = page.words
      const told = page.text()
      for (const kept of ['offText', 'yesTitle', 'yesText', 'neverTitle', 'never3', 'wayLongText']) assert.ok(told.includes(plain(words[kept])), kept)
      for (const gone of ['secondsTitle', 'secondsText']) assert.ok(!told.includes(plain(words[gone])), gone)
      assert.match(words.offText, { fr: /ton oui/, en: /your yes/, es: /tu sí/, de: /dein Ja/ }[language])
      await page.press(words.offLink)
      assert.deepEqual(page.kit.went, ['/settings?panel=settings&tab=config%3Asafety'])
    }
  }
})

test('the three seconds are promised only when Hermes is known to give them; the yes always is', async () => {
  const { approvals: _approvals, ...unsaid } = BRAIN
  for (const language of LANGUAGES) {
    for (const [state, counts, alarm] of [
      [{ ...CLOSED, approvals: 'manual' }, true, false], [{ ...CLOSED, platform: 'linux', approvals: 'smart' }, true, false], [{ ...CLOSED, approvals: 'off' }, false, true],
      [{ ...CLOSED, installed: false, approvals: 'off' }, false, true], [CLOSED, false, false], [{ ...RUNNING, brain: unsaid }, false, false], [{ ...PC, brain: unsaid }, false, false],
      [{ ...RUNNING, approvals: 'off' }, false, true], [{ ...RUNNING, approvals: 'manual', brain: { ...BRAIN, approvals: 'off' } }, true, false]]) {
      const page = await open(state, { language })
      const words = page.words
      const told = page.text()
      for (const promise of ['secondsTitle', 'secondsText']) assert.equal(told.includes(plain(words[promise])), counts, `${language} ${promise} ${JSON.stringify(state).slice(0, 80)}`)
      for (const promise of ['yesTitle', 'yesText', 'wayLongText']) assert.ok(told.includes(plain(words[promise])), promise)
      assert.equal(told.includes(plain(words.offText)), alarm)
      assert.ok(told.includes(plain(words.never1)) && told.includes(plain(words.guardOrder)))
    }
  }
})

test('Windows and Linux: the lines Hermes lacks for the mouse and the keyboard, where they go, and whom they are for', async () => {
  const missing = ['cua:scroll:background', 'cua:drag:background']
  const field = { en: 'Command Allowlist', fr: "Liste d'autorisation des commandes", es: 'Lista de comandos permitidos', de: 'Befehls-Whitelist' }   // as Hermes Desktop names it
  for (const language of LANGUAGES) {
    for (const state of [PC, { ...CLOSED, platform: 'linux' }]) {
      const page = await open({ ...state, hands: { missing, of: 7 } }, { language })
      const words = page.words, told = page.text()
      const scope = given => plain(words.handsScope.replace('{n}', given))
      for (const said of [words.handsTitle, words.handsText, scope('5/7')]) assert.ok(told.includes(plain(said)), said)
      assert.ok(words.handsText.includes(field[language]))
      assert.deepEqual(page.find(node => node.type === 'code').map(text), [missing.join(', ')], 'that field takes them on one line, with commas')
      await page.press(words.handsLink)
      assert.deepEqual(page.kit.went, ['/settings?panel=settings&tab=config%3Asafety'])
      page.state({ ...state, hands: { missing: [], of: 7 } })
      const all = page.text()
      assert.ok(all.includes(plain(words.handsAll)) && all.includes(scope('7/7')) && !all.includes(plain(words.handsText)))
      for (const without of [state, { ...state, running: false, installed: false, hands: { missing, of: 7 } }]) {
        page.state(without)
        assert.ok(!page.text().includes(plain(words.handsText)))
      }
    }
  }
})

test('the agent on screen is another computer\'s: no button to its settings, which are not those of the Talaria shown', async () => {
  const mine = { ...PC, hands: { missing: ['cua:drag:background'], of: 7 }, brain: { ...BRAIN, approvals: 'off' } }
  for (const [linked, there] of [['conn-1', false], ['local', true]]) {
    const page = await between({ linked, screen: linked === 'local' ? mine : LIVE, mine })
    for (const said of ['handsText', 'offText']) assert.ok(page.text().includes(plain(page.words[said])), said)
    for (const link of ['handsLink', 'offLink']) assert.equal(Boolean(page.button(page.words[link])), there, `${linked} ${link}`)
  }
})

test('the agent does not answer: why, and a way to try again', async () => {
  const page = await open(CLOSED)
  page.state(null)
  assert.equal(page.text(), '')
  assert.match(await shown({ ...CLOSED, supported: false }), /Pas sur ce système/)
})

test('what the held key sends, and when the microphone is open, are said where that key exists', async () => {
  for (const language of LANGUAGES) {
    const gemini = { ...BRAIN, engine: 'gemini' }
    const page = await open({ ...RUNNING, place: 'free' }, { language })
    const words = page.words, told = key => page.text().includes(plain(words[key]))
    assert.ok(told('seesHeld') && told('capsuleTextHeld') && !told('capsuleText'), language)
    page.state({ ...RUNNING, place: 'free', brain: gemini })
    assert.ok(told('seesHeld') && told('modelGeminiHeld') && !told('modelGemini'), language)
    for (const old of [RUNNING, PC, { ...PC, place: 'top' }]) {
      page.state(old)
      assert.ok(!told('seesHeld') && told('capsuleText') && !told('capsuleTextHeld'), language)
    }
    page.state({ ...RUNNING, brain: gemini })
    assert.ok(!told('seesHeld') && told('modelGemini') && !told('modelGeminiHeld'), language)
    // Quitting ends it: said before the click.
    page.state({ ...RUNNING, place: 'free', behind: true })
    assert.ok(told('quitBehind'), language)
    page.state({ ...RUNNING, place: 'free' })
    assert.ok(!told('quitBehind'), language)
  }
})

test('Windows and Linux: the second shortcut, on, off or given by the desktop, and where the voice goes', async () => {
  for (const language of LANGUAGES) {
    const on = { ...PC, behind_shortcut: 'Control+Shift+Space' }
    const page = await open(on, { language })
    const words = page.words, keys = plain(`${words.key_ctrlPc} + ${words.key_shiftPc} + ${words.key_space}`)
    const told = said => page.text().includes(plain(said))
    assert.ok(told(`${keys} ${words.behindText}`) && told(words.capsuleTextBehind), page.text())
    assert.match(words.behindText, /Hermes.*(online|en ligne|en línea)/)
    page.state({ ...on, behind_shortcut: null })
    assert.ok(told(`${keys} ${words.behindOff}`) && told(words.capsuleText) && !told(words.behindText), language)
    page.state({ ...on, platform: 'linux', shortcuts: [] })   // Wayland
    assert.ok(told(`${words.behindName} ${words.behindText} ${words.behindDesk}`) && !told(keys), language)
    page.state({ ...on, platform: 'linux', shortcuts: [], behind_shortcut: null })
    assert.ok(told(`${words.behindName} ${words.behindOff}`) && !told(keys), language)
    for (const none of [PC, RUNNING, CLOSED]) {
      page.state(none)
      assert.ok(!told(words.behindText) && !told(words.behindOff) && told(words.capsuleText), language)
    }
  }
})

test('Windows and Linux: other keys for the second shortcut, or none, chosen where it is shown', async () => {
  for (const language of LANGUAGES) {
    const answers = {}
    const on = { ...PC, behind_shortcut: 'Control+Shift+Space', behind_keys: 'ctrl+shift+space' }
    const page = await open(on, { language, answers })
    const { words } = page, named = (...keys) => plain(keys.map(key => words[key]).join(' + '))
    const alt = named('key_ctrlPc', 'key_alt', 'key_space'), shift = named('key_ctrlPc', 'key_shiftPc', 'key_space')
    const place = () => page.find(node => has(node, 'tal-keys'))[0]
    const lines = () => all(place(), node => node.type === 'item')
    const pick = async label => { await lines().find(node => text(node) === plain(label)).props.onSelect(); await settle() }
    assert.deepEqual(lines().map(node => [text(node), node.props['aria-checked'], Boolean(node.props.disabled)]),
      [[named('key_ctrlPc', 'key_space'), false, true], [alt, false, false], [shift, true, false], [words.off, false, false]], 'not the keys that call Talaria')
    answers.behind_shortcut = { ok: false, error: 'taken' }
    await pick(alt)
    assert.deepEqual(page.sent, [{ cmd: 'behind_shortcut', which: 'ctrl+alt+space' }])
    assert.ok(text(place()).includes(plain(words.shortcutTakenPc.replace('[KEYS]', alt))), text(place()))
    answers.behind_shortcut = { ok: false, error: 'not_kept' }
    await pick(alt)
    assert.ok(text(place()).includes(plain(words.notKept)) && text(place()).includes(`${shift} ${plain(words.behindText)}`), text(place()))
    answers.behind_shortcut = { ok: true, state: { ...on, behind_shortcut: 'Control+Alt+Space', behind_keys: 'ctrl+alt+space' } }
    await pick(alt)
    assert.ok(text(place()).includes(`${alt} ${plain(words.behindText)}`) && !text(place()).includes(plain(words.notKept)), text(place()))
    answers.behind_shortcut = { ok: true, state: { ...on, behind_shortcut: '', behind_keys: 'off' } }
    await pick(words.off)
    assert.deepEqual(page.sent.at(-1), { cmd: 'behind_shortcut', which: 'off' })
    assert.ok(text(place()).includes(plain(`${words.behindName} ${words.behindNone}`)) && page.text().includes(plain(words.capsuleText)), text(place()))
    assert.equal(lines().find(node => node.props['aria-checked']).props.role && text(lines().find(node => node.props['aria-checked'])), words.off)
    page.state({ ...on, behind_shortcut: null })   // another app has them: pressed again, they are asked for again
    assert.ok(text(place()).includes(plain(words.behindOff)) && lines().length === 4, language)
    // An app from before, a Mac, a desktop that gives the keys itself: nothing to choose.
    const { behind_keys: _, ...before } = on
    for (const none of [before, PC, RUNNING, CLOSED, { ...on, platform: 'linux', shortcuts: [] }]) { page.state(none); assert.equal(lines().length, 0, language) }
  }
})

test('two presses and a place for the capsule: on a Mac whose app says where it is, and one click moves it', async () => {
  for (const language of LANGUAGES) {
    const page = await open({ ...RUNNING, place: 'top' }, { language })
    const words = page.words
    for (const name of ['pressShort', 'keyShort', 'pressLong', 'keyLong', 'place', 'placeText', 'placeFree', 'placeTop']) assert.ok(page.text().includes(plain(words[name])), `${language} : ${name}`)
    const now = label => page.button(label).props['aria-pressed']
    assert.deepEqual([now(words.placeFree), now(words.placeTop)], [false, true])
    await page.press(words.placeTop)
    assert.deepEqual(page.sent, [], 'already there')
    await page.press(words.placeFree)
    assert.deepEqual(page.sent, [{ cmd: 'place', which: 'free' }])
    // A shortcut that does not work is not explained; Windows, Linux and an older Mac app have one press and no such place.
    page.state({ ...RUNNING, place: 'top', shortcut: null })
    assert.ok(!page.text().includes(plain(words.keyLong)) && page.row(words.place))
    for (const old of [RUNNING, PC, { ...PC, place: 'top' }]) {
      page.state(old)
      assert.ok(!page.row(words.place) && !page.text().includes(plain(words.keyLong)) && page.text().includes(plain(words.keyAgain)), language)
    }
  }
  assert.match(fs.readFileSync(path.join(HERE, 'dashboard', 'plugin_api.py'), 'utf8').match(/COMMANDS = frozenset\(\{([^}]+)\}/)[1], /"place"/)
})
