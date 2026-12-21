'use strict'
// The few sentences the companion says or shows itself, in the four languages of the Talaria page.

const WORDS = {
  fr: {
    ready: 'Je t’écoute', connecting: 'Connexion…', working: 'Je m’en occupe…', done: 'C’est fait.',
    stopped: 'Arrêté.', okay: 'D’accord.', unheard: 'Je n’ai pas bien entendu, tu peux répéter ?',
    failed: 'Je n’y arrive pas : %s.', agentDone: 'Ton agent a fini', brainError: 'Le cerveau de Talaria : %s',
    voiceLost: 'Connexion à la voix perdue.', voiceTimeout: 'La voix ne répond pas. Vérifie ta connexion, puis réessaie.', voiceClosed: 'La session vocale s’est terminée.',
    noHermes: 'Hermes est introuvable. Réinstalle Talaria depuis sa page dans Hermes.',
    muted: 'Micro coupé', placeholder: 'Écris à Talaria…', confirm: 'Échap pour annuler',
    click: 'Je clique sur « %s »', clickAny: 'Je clique', double: 'Je double-clique sur « %s »', right: 'Je fais un clic droit sur « %s »',
    open: 'J’ouvre %s', openPage: 'la page', type: 'J’écris', keys: 'J’appuie sur %s', up: 'Je remonte', down: 'Je descends',
    scroll: 'Je fais défiler', drag: 'Je fais glisser', show: 'Je te montre à l’écran', caption: 'J’affiche un message', wait: 'J’attends'
  },
  en: {
    ready: 'Listening', connecting: 'Connecting…', working: 'On it…', done: 'Done.',
    stopped: 'Stopped.', okay: 'Okay.', unheard: 'I didn’t catch that, can you say it again?',
    failed: 'I can’t do it: %s.', agentDone: 'Your agent is done', brainError: 'Talaria’s brain: %s',
    voiceLost: 'Voice connection lost.', voiceTimeout: 'The voice is not answering. Check your connection, then try again.', voiceClosed: 'The voice session ended.',
    noHermes: 'Hermes was not found. Reinstall Talaria from its page in Hermes.',
    muted: 'Mic off', placeholder: 'Write to Talaria…', confirm: 'Esc to cancel',
    click: 'Clicking “%s”', clickAny: 'Clicking', double: 'Double-clicking “%s”', right: 'Right-clicking “%s”',
    open: 'Opening %s', openPage: 'the page', type: 'Typing', keys: 'Pressing %s', up: 'Scrolling up', down: 'Scrolling down',
    scroll: 'Scrolling', drag: 'Dragging', show: 'Showing you on screen', caption: 'Showing a message', wait: 'Waiting'
  },
  es: {
    ready: 'Te escucho', connecting: 'Conectando…', working: 'Me encargo…', done: 'Hecho.',
    stopped: 'Detenido.', okay: 'De acuerdo.', unheard: 'No te he oído bien, ¿puedes repetir?',
    failed: 'No lo consigo: %s.', agentDone: 'Tu agente ha terminado', brainError: 'El cerebro de Talaria: %s',
    voiceLost: 'Conexión de voz perdida.', voiceTimeout: 'La voz no responde. Revisa tu conexión y vuelve a intentarlo.', voiceClosed: 'La sesión de voz ha terminado.',
    noHermes: 'No se encuentra Hermes. Reinstala Talaria desde su página en Hermes.',
    muted: 'Micro apagado', placeholder: 'Escribe a Talaria…', confirm: 'Esc para cancelar',
    click: 'Hago clic en «%s»', clickAny: 'Hago clic', double: 'Hago doble clic en «%s»', right: 'Hago clic derecho en «%s»',
    open: 'Abro %s', openPage: 'la página', type: 'Escribo', keys: 'Pulso %s', up: 'Subo', down: 'Bajo',
    scroll: 'Desplazo', drag: 'Arrastro', show: 'Te lo muestro en pantalla', caption: 'Muestro un mensaje', wait: 'Espero'
  },
  de: {
    ready: 'Ich höre zu', connecting: 'Verbinde…', working: 'Ich kümmere mich darum…', done: 'Erledigt.',
    stopped: 'Gestoppt.', okay: 'Okay.', unheard: 'Ich habe dich nicht verstanden, kannst du es wiederholen?',
    failed: 'Das klappt nicht: %s.', agentDone: 'Dein Agent ist fertig', brainError: 'Talarias Gehirn: %s',
    voiceLost: 'Sprachverbindung verloren.', voiceTimeout: 'Die Stimme antwortet nicht. Prüfe deine Verbindung und versuche es erneut.', voiceClosed: 'Die Sprachsitzung ist beendet.',
    noHermes: 'Hermes wurde nicht gefunden. Installiere Talaria über seine Seite in Hermes neu.',
    muted: 'Mikro aus', placeholder: 'Schreib Talaria…', confirm: 'Esc zum Abbrechen',
    click: 'Ich klicke auf „%s“', clickAny: 'Ich klicke', double: 'Ich doppelklicke auf „%s“', right: 'Ich rechtsklicke auf „%s“',
    open: 'Ich öffne %s', openPage: 'die Seite', type: 'Ich schreibe', keys: 'Ich drücke %s', up: 'Ich scrolle hoch', down: 'Ich scrolle runter',
    scroll: 'Ich scrolle', drag: 'Ich ziehe', show: 'Ich zeige es dir', caption: 'Ich zeige eine Nachricht', wait: 'Ich warte'
  }
}

let language = 'fr'

function useLanguage (code) {
  const short = String(code || '').slice(0, 2).toLowerCase()
  language = WORDS[short] ? short : 'en'
  return language
}

function L (key, value) {
  const text = (WORDS[language] && WORDS[language][key]) || WORDS.en[key] || key
  return value === undefined ? text : text.replace('%s', value)
}

const SIGNS = { cmd: 'Ctrl', command: 'Ctrl', meta: 'Ctrl', ctrl: 'Ctrl', control: 'Ctrl', shift: 'Maj', alt: 'Alt', option: 'Alt',
  return: 'Entrée', enter: 'Entrée', tab: 'Tab', escape: 'Échap', esc: 'Échap', delete: 'Suppr', backspace: '⌫',
  up: '↑', down: '↓', left: '←', right: '→' }

function keys (combo) {
  return String(combo || '').toLowerCase().split('+').map(k => k.trim()).filter(Boolean)
    .map(k => SIGNS[k] || (k.length === 1 ? k.toUpperCase() : k)).join('+')
}

/** An action as Talaria says it. What is typed is never repeated. */
function describe (name, args = {}, result = {}) {
  const text = key => {
    const value = typeof args[key] === 'string' ? args[key].trim() : ''
    return value ? value.slice(0, 60) : null
  }
  const target = (typeof result.clicked === 'string' && result.clicked) || text('label')
  switch (name) {
    case 'click':
      if (Number(args.clicks) === 2) return target ? L('double', target) : L('clickAny')
      if (args.button === 'right') return target ? L('right', target) : L('clickAny')
      return target ? L('click', target) : L('clickAny')
    case 'open_app': return L('open', text('name') || 'l’app')
    case 'open_url': {
      let host = null
      try { host = new URL(/^https?:/.test(text('url') || '') ? text('url') : 'https://' + text('url')).host } catch (e) {}
      return L('open', host || L('openPage'))
    }
    case 'type_text': return L('type')
    case 'press_keys': return L('keys', keys(text('keys')))
    case 'scroll': return args.direction === 'up' ? L('up') : args.direction === 'down' ? L('down') : L('scroll')
    case 'drag': return L('drag')
    case 'point': case 'draw': return L('show')
    case 'show_text': return L('caption')
    case 'wait': return L('wait')
    default: return String(name || '').replace(/_/g, ' ')
  }
}

/** What was heard, as one would write it: no "euh", a capital. */
function tidy (heard) {
  let text = String(heard || '').replace(/(^|[\s,])(euh+|heu+|hum+|uh+|um+)(?=[\s,.…!?]|$)[ ,…]*/giu, '$1')
  text = text.replace(/[ \t\n]{2,}/g, ' ').trim()
  return text.charAt(0).toUpperCase() + text.slice(1)
}

const ACKNOWLEDGEMENTS = new Set(['ok', 'okay', 'ouais', 'oui', 'merci', 'top', 'super', 'parfait', 'd accord', 'daccord', 'cool',
  'yes', 'yeah', 'thanks', 'thank you', 'great', 'nice', 'vale', 'gracias', 'si', 'danke', 'ja', 'gut', 'alles klar'])

function fold (text) {
  return String(text || '').normalize('NFKD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim()
}

function isAcknowledgement (words) {
  const folded = fold(words)
  return folded.length > 0 && (ACKNOWLEDGEMENTS.has(folded) || folded.split(' ').every(w => ACKNOWLEDGEMENTS.has(w)))
}

const STOPS = new Set(['stop', 'arrete', 'arretes', 'stoppe', 'annule', 'pause', 'halt', 'para', 'parar'])
const STOP_FILLER = new Set(['non', 'mais', 'bon', 'toi', 'ca', 'tout', 'ok', 'attends', 'attend', 'c', 'est', 'no', 'wait'])

/** « Stop », « non, stop, arrête », « bon stop »: four words at most, all a stop or a filler, one a stop. */
function isStop (words) {
  const list = fold(words).split(' ').filter(Boolean)
  return list.length > 0 && list.length <= 4 && list.some(w => STOPS.has(w)) && list.every(w => STOPS.has(w) || STOP_FILLER.has(w))
}

const FILLERS = new Set(['du', 'coup', 'euh', 'heu', 'hum', 'bon', 'ben', 'bah', 'alors', 'voila', 'bref', 'enfin', 'hmm', 'so',
  'well', 'um', 'uh', 'like', 'pues', 'bueno', 'also', 'naja', 'tu', 'je'])
const QUESTIONS = [' t en es ', ' tu en es ', ' ca avance ', ' c est long ', ' t attends ', ' tu attends ', ' quoi ', ' pourquoi ',
  ' how long ', ' are you done ', ' what are you ']
const CORRECTIONS = ['non', 'no', 'pas ca', 'plutot', 'laisse tomber', 'annule', 'attends', 'cancel', 'instead', 'wait']

/** Words said while a task runs that leave it running: a filler (« du coup »), a reaction, or a question about it
 * (« t'en es où ? »). A correction (« non, plutôt… ») or anything else is a new request. */
function keepsTask (words) {
  const folded = fold(words)
  if (!folded) return true
  if (CORRECTIONS.some(c => folded === c || folded.startsWith(c + ' '))) return false
  if (isAcknowledgement(words) || folded.split(' ').every(w => FILLERS.has(w))) return true
  return String(words).trim().endsWith('?') || QUESTIONS.some(q => (' ' + folded + ' ').includes(q))
}

/** Nothing but fillers or a reaction: not worth telling the brain. */
function isFiller (words) {
  const folded = fold(words)
  return !folded || isAcknowledgement(words) || folded.split(' ').every(w => FILLERS.has(w))
}

module.exports = { L, useLanguage, describe, tidy, keys, fold, isAcknowledgement, isStop, keepsTask, isFiller, WORDS }
