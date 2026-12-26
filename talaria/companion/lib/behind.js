'use strict'
// A request from any window: a press, the words, a press, then the answer in writing in a bubble at the top (top.html). Their window
// keeps the keyboard. The brain sees nothing of the screen, but to find what they ask to be shown (class Behind in brain.py). No Electron
// here, as in session.js.

const { L, clean, cleanChoices, isQuestion } = require('./words')

const REPEAT_MS = 1000   // a key held down presses again and again
const LISTEN_MS = 60000
const LATE_MS = 4000     // after that minute, a press was still to end it, and is no new request
const ASK_MS = 60000     // « Je le fais devant toi ? » is about now
const CLICK_MS = 500     // a click this soon was meant for what was there before
const LOCKED_MS = 1000
const SLOW_MS = 8000     // to write their words down; a first time can download what does it
const NOTHING_MS = 5000  // « Je n’ai rien entendu. », « C’est fait. »: not there to be kept
const OPENS_MS = 30000   // this long after they spoke, they are at something else (as on the Mac)
const REST_MS = 5000     // to stop typing; some Linux desktops never say it
const ANSWER_MS = 120000 // words this soon after its own question answer it (as on the Mac)

class Behind {
  constructor ({ brain, ui, clock = Date.now, later = setTimeout }) {
    this.brain = brain       // { send(message), start(), running() }
    this.ui = ui             // { changed(state), show(), hide(), listen(id), shut(keep), busy() -> bool, locked() -> bool, idle() -> seconds, front(words, window, before), mark(places, reach) -> bool, unmark() }
    this.clock = clock
    this.later = later
    this.phase = 'idle'      // idle | listening | thinking | asking | shown | drawn (boxes on their screen, no bubble)
    this.count = 0
    this.id = ''             // the request under way
    this.sent = false        // the brain has it
    this.hidden = ''         // a personal answer, until a click
    this.asked = null        // its last answer, when that was a question
    this.pressedAt = -Infinity
  }

  press () {
    const held = this.clock() - this.pressedAt < REPEAT_MS
    this.pressedAt = this.clock()
    if (held || this.ui.busy()) return
    if (this.phase === 'listening') return this.heard()
    this.drop()
    if (!this.brain.running()) this.brain.start()
    this.id = `behind-${++this.count}`
    this.say('listening', L('behindListen'), '')
    this.ui.show()
    this.ui.listen(this.id)
    this.brain.send({ type: 'warm', hears: true })   // what writes their words down loads while they speak
    this.still(LISTEN_MS, () => { this.pressedAt = this.clock() + LATE_MS; this.heard() })
    this.watchLock()
  }

  /** The second press, or a minute: the page gives its sound (onAudio). */
  heard () {
    this.say('thinking', L('behindSearch'))
    this.ui.shut(true)
  }

  /** Empty: the microphone had not opened yet. */
  onAudio (id, audio) {
    if (id !== this.id || this.sent) return
    if (!audio) return this.nothing()
    this.say('thinking', L('behindSearch'))
    this.sent = true
    this.spokeAt = this.clock()
    this.before = this.asked && this.clock() - this.asked.at < ANSWER_MS ? this.asked.before : undefined   // the question these words are for
    this.brain.send({ type: 'task', id, behind: true, audio, mime: 'audio/webm', opens: false, shows: true, ...(this.before ? { before: this.before } : {}) })
    this.still(SLOW_MS, () => this.say('thinking', L('behindSlow')))
  }

  nothing () {
    this.end(L('behindNothing'))
    this.still(NOTHING_MS, () => this.close())
  }

  onMicError (id) { if (id === this.id) this.end(L('noMic')) }

  /** True for what answers the bubble: the conversation has no use for it. */
  onBrain (message) {
    if (message.type === 'fatal') this.onBrainExit(L('brainError', String(message.error || '')))
    if (message.type === 'ready' && this.sent) this.late = this.id   // it was still starting: the window it notes is the one of now
    const id = String(message.id || '')
    if (!id.startsWith('behind-')) return false
    if (id !== this.id) return true   // closed meanwhile
    if (message.type === 'heard' && !message.text) this.nothing()
    else if (message.type === 'heard') {
      this.asked = null
      this.say('thinking', L('behindSearch'), message.text)
    } else if (message.type === 'open') this.opens(id)
    else if (message.type === 'show') this.marks(message)
    else if (message.type === 'wait') this.say('thinking', message.text || L('behindSearch'))   // no network on this computer
    else if (message.type === 'error') this.reply(L('failed', String(message.error || '').replace(/\.$/, '')), message.personal)
    else if (message.type === 'done') this.answer(message)
    return true
  }

  /** The brain is about to open what they asked for: not under their typing, that would go there. Without that rest, it is the question. */
  opens (id, until = this.clock() + REST_MS) {
    if (this.ui.locked()) return this.close()
    const now = this.clock(), rests = this.ui.idle() >= 1
    if (!rests && now < until) return this.still(250, () => this.opens(id, until))
    this.brain.send({ type: 'results', id, opened: rests && now - this.spokeAt <= OPENS_MS })
  }

  /** Where what they asked to see is: boxes around it, nothing else. They go when the brain says so, or as the bubble does. */
  marks ({ places, reach }) {
    if (this.ui.locked()) return this.close()
    const soon = this.clock() - this.spokeAt <= OPENS_MS
    if (soon) this.say('drawn', '')
    if (!soon || !this.ui.mark(places, reach)) {
      this.drop()
      return this.end(L(soon ? 'behindNowhere' : 'behindScreen'))
    }
    this.ui.hide()   // the bubble could be over it
    this.watchLock()
  }

  answer ({ text, needs, window, app, personal, choices, quiet }) {
    if (quiet && this.phase === 'drawn') {   // they have seen it, or it is not there any more
      this.sent = false
      return this.close()
    }
    if (quiet) {   // it has opened what they asked for, which is in front
      this.end(L('done'))
      return this.still(NOTHING_MS, () => this.close())
    }
    if (needs === 'agent') return this.end(L('behindAgent'))
    if (needs === 'screen' || needs === 'app') {
      this.window = this.late === this.id ? undefined : window
      return needs === 'app' ? this.ask(L('behindApp', app), app) : this.askScreen()
    }
    const list = cleanChoices(choices).map((c, i) => `${i + 1}. ${c.title}${c.detail ? ' — ' + c.detail : ''}`)
    const shown = [clean(text) || L('done'), ...list].join('\n')
    if (list.length || isQuestion(shown)) this.asked = { at: this.clock(), before: { said: this.said, asked: shown, personal: Boolean(personal) } }
    this.reply(shown, personal)
  }

  reply (text, personal) {
    this.end(personal ? L('behindRead') : text)
    if (personal) this.hidden = text
  }

  askScreen () {
    if (!this.window) return this.end(L('behindScreen'))   // which one they spoke of is not known: a yes could do nothing
    this.ask(L('behindFront'))
  }

  /** `app`: the one to open after a yes. */
  ask (text, app = '') {
    this.app = app
    this.end(text, 'asking')
    this.still(ASK_MS, () => this.close())
  }

  /** The click a personal answer waits for. */
  read () { if (this.hidden) { this.say('shown', this.hidden); this.hidden = '' } }

  yes () {
    if (this.phase !== 'asking' || this.clock() - this.since < CLICK_MS) return
    const { said, window, before, app } = this
    if (app) {
      this.id = `behind-${++this.count}`
      this.sent = true
      this.spokeAt = this.clock()
      this.say('thinking', L('behindSearch'))
      return this.brain.send({ type: 'task', id: this.id, behind: true, text: said, opens: false, app })
    }
    this.close()
    this.ui.front(said, window, before)
  }

  /** Not that app: it is asked as for any name that is not found. */
  no () { if (this.phase === 'asking' && this.app) this.askScreen(); else this.close() }

  onBrainExit (reason) {
    this.sent = false
    if (this.id) this.end(reason)
  }

  /** The cross, « Non », a conversation that opens, a computer that locks. */
  close () {
    if (this.phase === 'idle') return
    this.asked = null
    this.drop()
    this.say('idle', '', '')
    this.ui.hide()
  }

  /** What is under way stops: the microphone, or the brain. */
  drop () {
    if (this.sent) this.brain.send({ type: 'cancel', id: this.id })
    else if (this.id) this.ui.shut(false)
    this.sent = false
    this.id = this.hidden = ''
  }

  /** Nothing is under way any more, and this stays to be read. */
  end (text, phase = 'shown') {
    if (!this.sent) this.ui.shut(false)
    this.sent = false
    this.id = ''
    this.say(phase, text)
  }

  say (phase, text, said = this.said) {
    const drew = this.phase === 'drawn' && phase !== 'drawn'
    Object.assign(this, { phase, text, said, since: this.clock(), now: {} })
    if (drew) this.ui.unmark()
    this.ui.changed({ phase, text, said, yes: L('yes'), no: L('no'), close: L('close') })
    if (drew && (phase === 'shown' || phase === 'asking')) this.ui.show()   // hidden while they were there
  }

  /** Done later, if the bubble still says the same. */
  still (ms, act) {
    const now = this.now
    this.later(() => { if (this.now === now) act() }, ms)
  }

  watchLock () { this.still(LOCKED_MS, () => { if (this.ui.locked()) this.close(); else this.watchLock() }) }
}

module.exports = { Behind }
