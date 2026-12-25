'use strict'
// The capsule: the sphere and one sentence at a time (what you said, what Talaria does, what it answers).

const pill = document.getElementById('pill')
const line = document.getElementById('line')
const input = document.getElementById('input')
const keyboardButton = document.getElementById('keyboard')
const micButton = document.getElementById('mic')
const confirmBox = document.getElementById('confirm')
const confirmText = document.getElementById('confirm-text')
const cardsBox = document.getElementById('cards')
const planBox = document.getElementById('plan')
const listBox = document.getElementById('list')
const hint = document.getElementById('hint')
const liveStatus = document.getElementById('live-status')
const liveAlert = document.getElementById('live-alert')
const closeButton = document.getElementById('close')
let shownChoices = ''
let state = { mode: 'idle' }
let typing = false
let begunFor = null  // the question that was up when the words in the field were begun, 0 for none

const HINT = { fr: 'Échap pour annuler', en: 'Esc to cancel', es: 'Esc para cancelar', de: 'Esc zum Abbrechen' }
const PLACEHOLDER = { fr: 'Écris à Talaria…', en: 'Write to Talaria…', es: 'Escribe a Talaria…', de: 'Schreib Talaria…' }
const KEYBOARD_TITLE = { fr: 'Clavier', en: 'Keyboard', es: 'Teclado', de: 'Tastatur' }
const MIC_TITLES = {
  mute: { fr: 'Couper le micro', en: 'Turn the mic off', es: 'Apagar el micrófono', de: 'Mikrofon ausschalten' },
  unmute: { fr: 'Rouvrir le micro', en: 'Turn the mic on', es: 'Encender el micrófono', de: 'Mikrofon einschalten' }
}
// The stop button: closes an error, stops a running task or the voice of « turn by turn » first, then the session (as on the Mac).
const STOP_TITLES = {
  close: { fr: 'Fermer', en: 'Close', es: 'Cerrar', de: 'Schließen' },
  task: { fr: 'Arrêter la tâche (Échap)', en: 'Stop the task (Esc)', es: 'Detener la tarea (Esc)', de: 'Aufgabe stoppen (Esc)' },
  voice: { fr: 'Couper la voix (Échap)', en: 'Stop the voice (Esc)', es: 'Cortar la voz (Esc)', de: 'Stimme stoppen (Esc)' },
  agent: { fr: 'Arrêter ton agent', en: 'Stop your agent', es: 'Detener a tu agente', de: 'Deinen Agenten stoppen' },
  session: { fr: 'Arrêter Talaria', en: 'Stop Talaria', es: 'Detener Talaria', de: 'Talaria beenden' }
}
const lang = (navigator.language || 'fr').slice(0, 2)
input.placeholder = PLACEHOLDER[lang] || PLACEHOLDER.en
document.getElementById('confirm-hint').textContent = HINT[lang] || HINT.en
keyboardButton.title = KEYBOARD_TITLE[lang] || KEYBOARD_TITLE.en
keyboardButton.setAttribute('aria-label', keyboardButton.title)
let micMuted = null
function setMicLabel (muted) {
  if (micMuted === muted) return
  micMuted = muted
  const mic = MIC_TITLES[muted ? 'unmute' : 'mute']
  micButton.title = mic[lang] || mic.en
  micButton.setAttribute('aria-label', micButton.title)
  micButton.setAttribute('aria-pressed', muted ? 'true' : 'false')
}
setMicLabel(false)

const wake = window.TalariaOrb.animate(document.getElementById('orb'), () => ({
  mode: state.mode,
  tone: state.mode === 'confirm' ? 'warn' : state.mode === 'muted' || state.mode === 'idle' ? 'off' : '',
  color: state.brain && state.brain.color,
  level: Math.max(
    typeof Voice !== 'undefined' && Voice.level ? Voice.level() : 0,
    typeof Turns !== 'undefined' ? Turns.level() : 0,
    typeof LocalVoice !== 'undefined' && LocalVoice.level ? LocalVoice.level() : 0
  )
}))

// A number keeps its thousands and its unit, and a French sign its word: never cut between two lines (as on the Mac).
const tied = text => text.replace(/(\d) (?=\d{3}(?!\d)|(?:h|min|s|km|m|cm|kg|g|°C|Go|Mo|ko)(?![\p{L}\d])|[€%])/gu, '$1\u00a0')
  .replace(/« /g, '«\u00a0').replace(/ (?=[?!:;»])/g, '\u00a0')

function announce (region, text) {
  if (!region) return
  const next = String(text || '').trim()
  if (region.textContent !== next) region.textContent = next
}

function show (text, kind, spoken = false) {
  text = tied(text)
  if (line.textContent === text && line.dataset.kind === kind) return
  line.textContent = text
  line.dataset.kind = kind
  // Announce written replies, actions, statuses and errors via the polite live region; skip voice transcripts
  // (items with `raw`, speaking deltas, and active voice-handled countdowns) so spoken words are not re-announced.
  if (kind === 'you') {
    announce(liveStatus, '')
  } else if (!(kind === 'talaria' && (spoken || state.mode === 'speaking' || (state.countdown && !state.writing && !state.quiet)))) {
    const extra = kind === 'talaria' && (state.choices || []).length && state.choice_hint ? ` ${state.choice_hint}` : ''
    announce(liveStatus, text + extra)
  }
  while (kind === 'you' && line.scrollHeight > line.clientHeight + 2 && text.includes(' ')) {  // of your words, the latest
    text = text.replace(/^(… )?\S+\s+/, '')
    line.textContent = '… ' + text
  }
  const long = kind !== 'action' && line.scrollHeight > line.clientHeight + 2
  line.toggleAttribute('data-long', long)
  line.scrollTop = long ? line.scrollHeight : 0
}

function choiceButton (choice, number, kind) {
  const button = document.createElement('button')
  button.type = 'button'
  button.className = kind
  button.setAttribute('aria-label', `${number}. ${choice.title}${choice.detail ? ', ' + choice.detail : ''}`)
  const badge = document.createElement('span')
  badge.className = 'number'
  badge.textContent = String(number)
  const text = document.createElement('span')
  const title = document.createElement('span')
  title.className = 'title'
  title.textContent = choice.title
  text.append(title)
  if (choice.detail) {
    const detail = document.createElement('span')
    detail.className = 'detail'
    detail.textContent = choice.detail
    text.append(detail)
  }
  button.append(badge, text)
  button.addEventListener('click', () => {
    button.toggleAttribute('data-picked', true)
    button.setAttribute('aria-pressed', 'true')
    window.talaria.send('ui:choice', number)
  })
  return button
}

// Cards above the capsule for a few short choices, a numbered list inside it otherwise: the app decides (state.choices_cards).
function renderChoices (choices) {
  const key = JSON.stringify([choices, state.choices_cards, state.choice_hint])
  if (key === shownChoices) return
  shownChoices = key
  const cards = choices.length > 0 && state.choices_cards === true
  cardsBox.replaceChildren(...(cards ? choices.map((c, i) => choiceButton(c, i + 1, 'card')) : []))
  listBox.replaceChildren(...(!cards ? choices.map((c, i) => { const li = document.createElement('li'); li.append(choiceButton(c, i + 1, 'choice')); return li }) : []))
  cardsBox.hidden = !cards
  listBox.hidden = cards || choices.length === 0
  hint.hidden = choices.length === 0
  hint.textContent = state.choice_hint || ''
}

const SIGNS = { todo: 'M12 3a9 9 0 1 0 .01 0', doing: 'M12 3a9 9 0 1 1-8.5 6', done: 'M4 13l5 5L20 6', skipped: 'M5 12h14', unsure: 'M5 12h14', failed: 'M6 6l12 12M18 6 6 18' }
let shownPlan = ''

function renderPlan (stages, why) {
  const key = JSON.stringify([stages, why])
  if (key === shownPlan) return
  shownPlan = key
  planBox.hidden = stages.length === 0
  pill.toggleAttribute('data-plan', stages.length > 0)
  planBox.replaceChildren(...stages.map(stage => {
    const row = document.createElement('li')
    row.dataset.state = stage.state
    const reason = stage.state === 'doing' ? why : ''
    row.setAttribute('aria-label', `${stage.text}, ${(state.stage_names || {})[stage.state] || stage.state}${reason ? '. ' + reason : ''}`)
    const sign = document.createElementNS('http://www.w3.org/2000/svg', 'svg')
    sign.setAttribute('viewBox', '0 0 24 24')
    const path = document.createElementNS('http://www.w3.org/2000/svg', 'path')
    path.setAttribute('d', SIGNS[stage.state] || SIGNS.todo)
    sign.append(path)
    const text = document.createElement('span')
    text.textContent = tied(stage.text)
    row.append(sign, text)
    if (reason) {
      const small = document.createElement('small')
      small.textContent = tied(reason)
      row.append(small)
    }
    return row
  }))
}

function render () {
  const shown = state.phase && state.phase !== 'idle' || state.mode === 'error'
  document.body.toggleAttribute('data-shown', shown)
  if (shown && wake) wake()
  pill.dataset.mode = state.mode
  if (typing && state.phase === 'idle') setTyping(false)  // the field closes with its session
  placeField()
  pill.dataset.form = state.form || 'open'  // 'sphere': nothing left to read, the sphere alone until hovered
  const stop = STOP_TITLES[state.mode === 'error' ? 'close' : state.busy ? 'task' : state.speaks ? 'voice' : state.agent ? 'agent' : 'session']
  closeButton.title = stop[lang] || stop.en
  closeButton.setAttribute('aria-label', closeButton.title)
  setMicLabel(state.mic === false)
  if (state.brain && /^#[0-9a-f]{6}$/i.test(state.brain.color || '')) document.documentElement.style.setProperty('--accent', state.brain.color)
  if (state.countdown) {
    const { ask, control, text } = state.countdown
    confirmBox.hidden = false
    const nextConfirm = tied(text) + (control ? ` — ${control}` : '')   // the control: to the letter
    if (confirmText.textContent !== nextConfirm) confirmText.textContent = nextConfirm
    // Fill the assertive alert only when the voice does not handle the question (avoids double-reading and mic echo).
    const localSilent = state.engine === 'local' && (!state.brain || !state.brain.heard || state.brain.heard === 'off')
    const voiceAsked = Boolean(ask && !state.writing && !state.quiet && !localSilent)
    announce(liveAlert, voiceAsked ? '' : nextConfirm)
    document.getElementById('confirm-hint').hidden = Boolean(ask)
    for (const answer of ['yes', 'no']) {
      const button = document.getElementById('confirm-' + answer)
      button.hidden = !ask
      button.textContent = state.countdown[answer] || ''
    }
    document.getElementById('confirm-left').textContent = state.countdown.left + ' s'
  } else {
    confirmBox.hidden = true
    if (confirmText.textContent) confirmText.textContent = ''
    announce(liveAlert, '')
  }
  const choices = state.countdown || state.mode === 'error' ? [] : (state.choices || [])
  renderChoices(choices)
  renderPlan(choices.length || state.countdown || state.mode === 'error' ? [] : (state.plan || []), state.why || '')
  pill.toggleAttribute('data-choices', choices.length > 0)
  if (state.mode === 'error') return show(state.status, 'error')
  if (state.reconnecting || state.cut) return show(state.status, 'status')
  if (choices.length) return show(state.question || '', 'talaria')
  const items = state.items || []
  const latest = items[items.length - 1]
  if (state.mode === 'connecting' && state.you) return show(state.you, 'you')  // already typed: it waits
  if (!latest || state.mode === 'connecting') return show(state.status || '', 'status')
  if (state.action && state.mode === 'acting') return show(state.action, 'action')
  if (state.problem) return show(state.problem, 'error')  // until the next request, whatever is announced meanwhile
  if (latest.kind === 'you') return show(latest.text, 'you')
  if (latest.kind === 'action') return show(state.action || latest.text, 'action')
  return show(latest.text, latest.kind === 'error' ? 'error' : 'talaria', Boolean(latest.raw))
}

/** The sound of a session opening: two soft notes going up, drawn here (no file). The Mac app plays the same. */
window.talaria.on('chime', () => {
  try {
    const audio = new AudioContext()
    for (const [pitch, at] of [[659.26, 0], [987.77, 0.09]]) {
      const note = audio.createOscillator()
      const level = audio.createGain()
      const start = audio.currentTime + 0.02 + at
      note.frequency.value = pitch
      level.gain.setValueAtTime(0, start)
      level.gain.linearRampToValueAtTime(0.11, start + 0.008)
      level.gain.exponentialRampToValueAtTime(0.0005, start + 0.42)
      note.connect(level).connect(audio.destination)
      note.start(start)
      note.stop(start + 0.45)
    }
    setTimeout(() => audio.close(), 900)
  } catch (e) {}
})

window.talaria.on('state', next => { state = next; render() })

for (const area of [pill, cardsBox, confirmBox]) {
  area.addEventListener('mouseenter', () => window.talaria.send('ui:hover', true))
  area.addEventListener('mouseleave', () => { if (!typing) window.talaria.send('ui:hover', false) })
}
micButton.addEventListener('click', () => window.talaria.send('ui:mic'))
closeButton.addEventListener('click', () => window.talaria.send('ui:stop'))
// Yes takes a real click: Return or Space on a button comes as a click with no count.
document.getElementById('confirm-yes').addEventListener('click', event => {
  if (event.detail && state.countdown && state.countdown.ask) window.talaria.send('ui:yes', state.countdown.ask)
})
document.getElementById('confirm-no').addEventListener('click', () => window.talaria.send('ui:cancel'))
document.getElementById('keyboard').addEventListener('click', () => setTyping(!typing))

/** The field takes the place of the words; without a voice it is always there, under them. */
function placeField () {
  const writing = Boolean(state.writing) && state.phase === 'live'
  input.hidden = !typing && !writing
  line.hidden = typing && !writing
}

function setTyping (on) {
  typing = on
  keyboardButton.setAttribute('aria-pressed', on ? 'true' : 'false')
  placeField()
  window.talaria.send('ui:keyboard', on)
  if (on) setTimeout(() => input.focus(), 30)
  else window.talaria.send('ui:hover', false)
}

input.addEventListener('mousedown', () => { if (!typing) setTyping(true) })  // open by itself: the keyboard comes with your click
input.addEventListener('input', () => {
  if (!input.value) begunFor = null
  else if (begunFor === null) begunFor = (state.countdown && state.countdown.ask) || 0
})
input.addEventListener('keydown', event => {
  if (event.key === 'Enter' && input.value.trim()) {
    window.talaria.send('ui:ask', { text: input.value.trim(), ask: begunFor || 0 })
    input.value = ''
    begunFor = null
    setTyping(false)
  } else if (event.key === 'Escape') {
    setTyping(false)
  }
})
