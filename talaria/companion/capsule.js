'use strict'
// The capsule: the sphere and one sentence at a time (what you said, what Talaria does, what it answers).

const pill = document.getElementById('pill')
const line = document.getElementById('line')
const input = document.getElementById('input')
const micButton = document.getElementById('mic')
const confirmBox = document.getElementById('confirm')
let state = { mode: 'idle' }
let typing = false

const HINT = { fr: 'Échap pour annuler', en: 'Esc to cancel', es: 'Esc para cancelar', de: 'Esc zum Abbrechen' }
const PLACEHOLDER = { fr: 'Écris à Talaria…', en: 'Write to Talaria…', es: 'Escribe a Talaria…', de: 'Schreib Talaria…' }
const lang = (navigator.language || 'fr').slice(0, 2)
input.placeholder = PLACEHOLDER[lang] || PLACEHOLDER.en
document.getElementById('confirm-hint').textContent = HINT[lang] || HINT.en

window.TalariaOrb.animate(document.getElementById('orb'), () => ({
  mode: state.mode,
  tone: state.mode === 'confirm' ? 'warn' : state.mode === 'muted' || state.mode === 'idle' ? 'off' : '',
  color: state.brain && state.brain.color,
  level: typeof Voice !== 'undefined' && Voice.level ? Voice.level() : 0
}))

function show (text, kind) {
  line.textContent = text
  line.dataset.kind = kind
}

function render () {
  document.body.toggleAttribute('data-shown', state.phase && state.phase !== 'idle' || state.mode === 'error')
  pill.dataset.mode = state.mode
  micButton.setAttribute('aria-pressed', state.mic === false ? 'true' : 'false')
  if (state.brain && /^#[0-9a-f]{6}$/i.test(state.brain.color || '')) document.documentElement.style.setProperty('--accent', state.brain.color)
  if (state.countdown) {
    confirmBox.hidden = false
    document.getElementById('confirm-text').textContent = state.countdown.text
    document.getElementById('confirm-left').textContent = state.countdown.left + ' s'
  } else {
    confirmBox.hidden = true
  }
  if (state.mode === 'error') return show(state.status, 'error')
  const items = state.items || []
  const latest = items[items.length - 1]
  if (!latest || state.mode === 'connecting') return show(state.status || '', 'status')
  if (state.action && state.mode === 'acting') return show(state.action, 'action')
  if (latest.kind === 'you') return show(latest.text, 'you')
  if (latest.kind === 'action') return show(latest.text, 'action')
  return show(latest.text, latest.kind === 'error' ? 'error' : 'talaria')
}

window.talaria.on('state', next => { state = next; render() })

pill.addEventListener('mouseenter', () => window.talaria.send('ui:hover', true))
pill.addEventListener('mouseleave', () => { if (!typing) window.talaria.send('ui:hover', false) })
micButton.addEventListener('click', () => window.talaria.send('ui:mic'))
document.getElementById('close').addEventListener('click', () => window.talaria.send('ui:stop'))
document.getElementById('keyboard').addEventListener('click', () => setTyping(!typing))

function setTyping (on) {
  typing = on
  input.hidden = !on
  line.hidden = on
  window.talaria.send('ui:keyboard', on)
  if (on) setTimeout(() => input.focus(), 30)
  else window.talaria.send('ui:hover', false)
}

input.addEventListener('keydown', event => {
  if (event.key === 'Enter' && input.value.trim()) {
    window.talaria.send('ui:ask', input.value.trim())
    input.value = ''
    setTyping(false)
  } else if (event.key === 'Escape') {
    setTyping(false)
  }
})
