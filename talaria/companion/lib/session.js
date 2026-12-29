'use strict'
// One Talaria session on Windows and Linux: the voice (GPT-Live or Gemini Live in the capsule, or lib/turns.js), the brain (`hermes talaria brain
// --drive`, which also runs the actions through Hermes's computer_use), and what the capsule and the page show.
// No Electron here: the main process injects the parts, the tests inject fakes.

const { L, describe, tidy, clean, spaced, isAcknowledgement, isStop, isRefusal, isBareRefusal, isImperative, keepsTask, isFiller, isYes, holdsYes, opensWithYes, leavesQuestion, isHum, stopsAll, stopsAgent, fold, pickChoice, isNoChoice, cleanChoices, asCards, isQuestion } = require('./words')
const { Plan } = require('./plan')

const PLAN_READ_MS = 3000   // a finished plan stays this long, its ticks in view
const SETTLE_MS = 600        // the words trail the voice: they count as said after this much quiet
const DELEGATION_WAIT_MS = 4000
const HOLD_MS = 1500         // a countdown waits this long after the user's last words (HOLD in driver.py)
const KEPT_MS = 1200         // a « non » to a send that nobody handed over by then: Talaria answers it itself
const REFUSED_MS = 6000      // the voice hands over a refusal this soon after it stopped something
const READ_MS = 1000         // a yes counts from here on, once the voice has begun to read the question
const UNREAD_MS = 1500       // the voice has not begun by then: it was read on the screen
const AGAIN_MS = 2500        // a yes that came too early, and nothing after it: the voice asks again
const ECHO_MS = 1500         // the voice's own words come back through the microphone this long after it
const CLICK_MS = 500         // a click this soon was meant for what was there before
const AGREED_MS = 6000       // what the voice hands over this soon after a yes is that yes
const QUIET_CLOSE_MS = 6000  // a session opened by a Hermes conversation closes itself after its errand
const GESTURE_MS = 10000     // words this soon after a gesture done without the model may speak of it (AGAIN in gestures.py)
const ANSWER_MS = 30000      // « oui » this soon after its own question is the answer, not small talk (as on the Mac)
// A forgotten session ends by itself, with the same numbers as on the Mac: Talaria has said and done nothing for 2 min.
// Somebody still talking is not cut off, until 5 min: a television never stops.
const FORGOTTEN_MS = 120000
const PAUSE_MS = 5000
const FORGOTTEN_MAX_MS = 300000
const AGENT_MS = 900000      // the longest the Hermes agent works in the background (AGENT_TIMEOUT_S in brain.py)
const RETRY_MS = 8000        // a computer just woken finds its network again within a few seconds
const SLOW_MS = 8000         // to write down what was said; a first time can download what does it (as in behind.js)
const TICKET_MS = 10000      // the brain has not brought the voice's ticket by then: Hermes is asked for it
const MAX_ITEMS = 400
// The capsule folds into the sphere once its last words have had time to be read: 4 to 12 s, 14 characters a second,
// the reading time of the Mac app (closeTurn).
const READ_CHARS_PER_S = 14
const READ_MIN_S = 4
const READ_MAX_S = 12

/** A step as the Hermes conversation is told: done, unless it says otherwise. */
const stepText = item => item.text + (item.ok === false ? ' (failed)' : item.ended ? '' : ' (unfinished)')

class Session {
  constructor ({ brain, voice, ui, hermes, history, clock = Date.now, later = setTimeout, version = '', folds = process.platform !== 'linux' }) {
    this.brain = brain       // { send(message), start(), stop(), running() }
    this.voice = voice       // { use(engine), start(mic), gemini(ticket, mic), respond(id, name, text), answer(sdp), close(), instruct(parts),
                             //   speak(text, delegation), note(text, delegation), mute(bool), cut(), listen() }: these two for lib/turns.js alone
    this.ui = ui             // { changed(), show(), hide(), overlay(name, args), escape(on), snap() -> Promise, locked() -> bool }
    this.hermes = hermes     // { choose(args) -> Promise<json>, journal(id), token(handle) -> Promise<json> }
    this.history = history   // { save(session) }
    this.clock = clock
    this.later = later
    this.version = version
    this.shortcut = ''       // what calls Talaria; null when another program holds it (main.js)
    this.behindShortcut = '' // what opens the bubble (behind.js); '' turned off, null when it cannot: held, or already what calls Talaria
    this.folds = folds       // the capsule folds into the sphere; not on Linux, where its hover cannot be relied on
    this.phase = 'idle'      // idle | connecting | live
    this.mode = 'idle'       // idle | connecting | listening | speaking | acting | muted | confirm | error
    this.status = ''
    this.mic = true
    this.rests = false       // in turns: nobody spoke, the microphone is closed until a click or the next answer; `mic` is theirs
    this.hears = false       // in turns: their sentence is being written down
    this.quiet = false       // opened for an errand from a Hermes conversation, or after a yes in the bubble: no voice
    this.given = false       // the second of these: somebody is there to read and to answer
    this.items = []
    this.nextItem = 1
    this.turn = 0
    this.taskTurn = {}       // request id → turn
    this.brainInfo = null
    this.tickets = 0
    this.ticketAsked = null
    this.about = {}          // what the page shows of the brain's settings
    this.pendingOffer = null
    this.call = ''           // the GPT-Live session: '', 'open' (asked for, maybe billed), 'closing' (the brain is told)
    this.rules = []          // Talaria's instructions, for a voice that started without them
    this.utterance = ''
    this.waiting = ''        // typed while connecting: sent once live
    this.lastWords = 0
    this.refusedAt = -Infinity
    this.unsent = false      // a no said to a send: they are still to be told that nothing left
    this.active = null       // the request the brain is on
    this.voiceFor = {}       // request id → delegation id (its words are said in that delegation)
    this.errands = {}        // id → { done, text, steps, failed? }
    this.lastSaid = { text: '', at: 0 }  // how the last request ended
    this.quietAt = -Infinity             // when a gesture was last done without a word (« Son : 38 % »)
    this.typedCount = 0
    this.errandCount = 0
    this.countdown = null
    this.agreed = { at: -Infinity, said: '', over: true }  // the last yes, and what was said since
    this.agentRuns = false        // the Hermes agent is on a task in the background (ask_agent)
    this.agentStopAt = -Infinity
    this.choosing = false
    this.choice = ''         // the last one asked on the page: its error goes beside it
    this.choiceError = ''
    this.colorError = ''     // the colour's own: it is picked while another choice is being kept
    this.hello = true        // the sound and the hello when it is called
    this.keys = 'ctrl+space'
    this.behindKeys = 'ctrl+shift+space'   // the bubble's, or 'off'
    this.shortcuts = []      // the ones offered on this computer
    this.voiceNote = ''
    this.startedAt = null
    this.sessionId = 0
    this.speakingUntil = 0
    this.engine = 'gpt-live' // the voice of this session, as chosen on the Talaria page
    this.voiceWaiting = false
    this.calls = {}          // Gemini tool call id → its name: each one gets its answer when the brain is done
    this.plan = new Plan()   // the stages of the request under way
    this.choices = []        // the brain asked which one: its choices, shown numbered until the user answers
    this.question = ''
    this.problem = ''        // the brain could not do the request: kept in view until the next one
    this.reconnecting = false  // the voice dropped and is coming back
    this.cut = ''              // what is shown while the brain waits for this computer's network
    this.writing = false       // the voice cannot be there: requests are typed, answers read
    this.voiceTrying = false   // from the call until the voice is there, or given up
    this.shownAt = 0         // when the last words shown changed, or what held the capsule open went away
    this.foldSeen = ''
    this.foldWatch = null
    this.doneAt = 0          // Talaria's last word or act
    this.typing = false      // the capsule's field is open (main.js)
    this.agentUntil = 0      // the Hermes agent works in the background until then at most
    this.forgottenWatch = null
  }

  // ── Lifecycle ─────────────────────────────────────────────────────────────

  toggle () { return this.phase === 'idle' ? this.start() : this.stop() }

  start ({ quiet = false } = {}) {
    if (this.phase !== 'idle') return
    this.quiet = quiet
    this.given = false
    this.phase = 'connecting'
    this.mode = 'connecting'
    this.status = L('connecting')
    this.items = []
    this.turn = 0
    this.taskTurn = {}
    this.utterance = ''
    this.choices = []
    this.question = ''
    this.problem = ''
    this.reconnecting = false
    this.writing = false
    this.rests = false
    this.hears = false
    this.startedAt = this.clock()
    this.sessionId = this.startedAt
    this.ui.show()
    this.voiceNote = ''
    if (!quiet && this.hello && this.mic) this.ui.chime()  // heard at once: the connection takes a second or two
    if (!this.brain.running()) this.brain.start()
    this.brain.send({ type: 'warm' })   // the connection to its model opens while the voice connects, as on the Mac
    if (quiet) {
      this.goLive()
    } else if (this.brainInfo) {
      this.startVoice()
    } else {
      this.voiceWaiting = true  // the voice chosen is known once the brain is ready
      this.watchConnecting(90000, L('brainTimeout'))   // Hermes starting cold can be slow, never this slow
    }
    this.changed()
  }

  /** Whatever happens on the way, a session never hangs in "connecting": Hermes's brain gets 90 s, then the voice its
   * own time (giveUpVoice). A newer watch replaces an older one. */
  watchConnecting (ms, message) {
    const mine = this.sessionId
    const watch = this.connectWatch = {}
    this.later(() => {
      if (this.phase === 'connecting' && this.sessionId === mine && this.connectWatch === watch) this.fail(message)
    }, ms)
  }

  startVoice () {
    this.voiceWaiting = false
    if (this.phase === 'idle' || this.quiet) return
    this.ticketAsked = null
    this.voiceTrying = true
    this.rules = []
    this.voiceWatch = {}
    this.voiceAttempt = (this.voiceAttempt || 0) + 1
    this.engine = ['gemini', 'turns', 'local'].includes(this.about.engine) ? this.about.engine : 'gpt-live'
    this.voice.use(this.engine)
    if (this.engine === 'local') {
      this.localGen = (this.localGen || 0) + 1
      this.localEpoch = 0
      this.localReadyAck = false
      this.localRef = ''
      this.localSpeakRef = ''
      this.localTake = null
      this.localDiscardPending = false
      this.localState = 'listening'
      this.localPushToTalk = this.about.local_hands_free !== true
      this.voiceTrying = false
      this.writing = false
      if (this.voice.localStart) {
        this.voice.localStart({ mic: this.mic, pushToTalk: this.localPushToTalk, gen: this.localGen })
      }
      if (this.phase === 'connecting') this.goLive()
      else if (!this.active) { this.mode = this.rest(); this.status = '' }
      this.changed()
      return
    }
    this.giveUpVoice(25000)
    if (this.engine === 'gpt-live') this.voice.start(this.mic)
    else if (this.engine === 'turns') this.openTurns()
    else this.openGemini('', this.voiceAttempt)
  }

  /** A key was put in Hermes since the brain said which voice: this session opens on the one of now. */
  moved (engine) {
    if (!['turns', 'gemini', 'gpt-live', 'local'].includes(engine) || engine === this.engine || !this.voiceTrying) return false
    Object.assign(this.about, { engine }, engine === 'gemini' && { gemini_key: true })
    this.voice.close()
    this.startVoice()
    return true
  }

  /** Still no voice after that long: in writing. Only this attempt, not a later one. */
  giveUpVoice (ms) {
    const mine = this.sessionId
    const watch = this.voiceWatch
    this.later(() => {
      if (this.voiceTrying && this.sessionId === mine && this.voiceWatch === watch) this.voiceFailed(L('voiceNoWay'))
    }, ms)
  }

  /** The voice cannot be there (a network that lets no call through, no microphone, its quota used up): the session
   * goes on in writing when the brain is there, else it ends on that error. */
  voiceFailed (reason, { quota = false } = {}) {
    if (this.phase === 'idle' || this.writing && !this.voiceTrying) return
    const again = this.writing  // the microphone button tried once more
    this.voiceTrying = false
    this.ticketAsked = null
    this.voiceAttempt = (this.voiceAttempt || 0) + 1
    // The voice and the brain on the same Hermes quota: neither answers.
    if (this.quiet || !this.brainInfo || (quota && this.about.provider === 'nous')) { this.fail(reason); return }
    this.writing = true
    this.reconnecting = false
    this.localPushToTalk = false
    this.voiceFor = {}  // that call will not say the answer under way
    this.calls = {}
    this.voice.close()
    this.endCall()
    if (this.phase === 'connecting') this.goLive()
    if (!this.active) { this.mode = this.rest(); this.status = '' }
    this.add('talaria', reason + (again ? '' : ' ' + L('writeMe')))
    this.changed()
  }

  /** The brain opened the voice's session, billed by the second: only the brain can close it. */
  endCall () {
    if (this.call !== 'open') return
    this.call = 'closing'
    this.brain.send({ type: 'rtc_close' })
  }

  /** What the session does when nothing runs. */
  rest () { return this.quiet || (this.mic && !this.rests && !this.writing) ? 'listening' : 'muted' }

  /** The voice's single-use ticket: from the brain, that runs already. From Hermes, that takes a second to start, when that brain
   * does not know how or says nothing. */
  ticket (handle) {
    const hermes = () => Promise.resolve(this.hermes.token(handle))
    if (!this.brainInfo || !this.brainInfo.tickets || !this.brain.running()) return hermes()
    return new Promise((resolve, reject) => {
      const mine = this.ticketAsked = { id: `ticket-${++this.tickets}`, resolve }
      this.brain.send({ type: 'token', id: mine.id, resume: handle || '' })
      this.later(() => {
        if (this.ticketAsked !== mine) return
        this.ticketAsked = null
        hermes().then(resolve, reject)
      }, TICKET_MS)
    })
  }

  openGemini (handle, attempt = this.voiceAttempt) {
    this.ticket(handle).then(ticket => {
      if (this.phase === 'idle' || this.engine !== 'gemini' || attempt !== this.voiceAttempt || (ticket && this.moved(ticket.engine))) return
      if (!ticket || !ticket.ok || !ticket.token) { this.voiceFailed('Gemini Live : ' + String((ticket && ticket.error) || 'token')); return }
      this.voice.gemini(ticket, this.mic)
    }, error => {
      if (this.phase === 'idle' || this.engine !== 'gemini' || attempt !== this.voiceAttempt) return
      this.voiceFailed('Gemini Live : ' + String((error && error.message) || error))
    })
  }

  /** In turns, nothing is to be connected: Hermes only says whether another voice was set since the brain started. */
  openTurns () {
    const open = ticket => {
      if (!this.voiceTrying || this.engine !== 'turns' || (ticket && this.moved(ticket.engine))) return
      if (ticket && 'accent' in ticket) this.about.accent = ticket.accent
      this.voiceNote = (ticket && ticket.note) || ''
      this.voice.start(this.mic)
    }
    this.ticket('').then(open, () => open(null))
  }

  goLive () {
    if (this.phase === 'idle') return
    this.phase = 'live'
    this.mode = this.rest()
    this.status = this.quiet ? '' : L(this.mode === 'muted' ? 'muted' : 'ready')
    this.doneAt = this.clock()
    this.watchForgotten()
    const words = this.waiting
    this.waiting = ''
    if (words) this.ask(words)
    this.changed()
  }

  /** A session nobody uses any more ends as when the user closes it; one on a locked computer too, where the system
   * does not say it (Linux). Looked at every 5 s, every second when something is about to be sent. */
  watchForgotten () {
    const watch = this.forgottenWatch = {}
    this.later(() => {
      if (this.phase !== 'live' || this.forgottenWatch !== watch) return
      const now = this.clock()
      if (this.held()) this.doneAt = now
      const silent = now - this.doneAt
      if (this.ui.locked() || silent >= FORGOTTEN_MAX_MS || (silent >= FORGOTTEN_MS && !this.awaits() && now - this.lastWords >= PAUSE_MS)) this.stop()
      else this.watchForgotten()
    }, this.countdown ? 1000 : 5000)
  }

  /** Something is under way. */
  held () {
    return Boolean(
      this.active || this.countdown || this.typing || this.writing ||
      (this.engine === 'local' && (this.localState === 'recording' || this.localState === 'transcribing'))
    ) || this.clock() < Math.max(this.agentUntil, this.speakingUntil)
  }

  /** Choices are on screen, their words are being written down, or the last request ended on a question and nothing was said since: five minutes to answer
   * instead of two. Not one the voice asks by itself (« Autre chose ? », « tu peux répéter ? » after a noise). */
  awaits () { return Boolean(this.choices.length) || this.hears || (isQuestion(this.lastSaid.text) && this.lastSaid.at > Math.max(this.lastWords, this.startedAt)) }

  /** Talaria's last words are a question: the capsule shows it until the answer. */
  asking () {
    const last = this.items[this.items.length - 1]
    return Boolean(last && last.kind === 'talaria' && isQuestion(last.text))
  }

  /** Any confirmation, choice list or unanswered question where local STT hints must stay off. */
  promptSuppressed () {
    return Boolean(this.asking() || this.countdown || this.choices.length || (this.awaits() && !this.active))
  }

  stop (reason = '') {
    if (this.phase === 'idle') return
    const wasQuiet = this.quiet
    this.phase = 'idle'
    this.waiting = ''
    this.mode = reason ? 'error' : 'idle'
    this.status = reason
    this.reconnecting = false
    if (this.active) this.cancelTask(this.active)
    for (const errand of Object.values(this.errands)) {  // else its conversation waits three minutes for nothing
      if (!errand.done) Object.assign(errand, { done: true, failed: true, text: reason || L('stopped') })
    }
    this.countdown = null
    this.plan.clear()
    this.choices = []
    this.question = ''
    this.ui.escape(false)
    this.voice.close()
    this.ticketAsked = null
    this.voiceAttempt = (this.voiceAttempt || 0) + 1
    this.localGen = (this.localGen || 0) + 1
    this.localEpoch = 0
    this.localReadyAck = false
    this.localRef = ''
    this.localSpeakRef = ''
    this.localTake = null
    this.localDiscardPending = false
    this.localPushToTalk = false
    this.localState = 'idle'
    this.voiceWaiting = false
    this.voiceTrying = false
    this.writing = false
    for (const id of Object.keys(this.calls)) delete this.calls[id]
    this.endCall()
    this.pendingOffer = null
    this.ui.overlay('clear_drawings', {})
    this.keep(!wasQuiet)
    this.quiet = false
    this.quietAt = -Infinity
    if (reason) {
      this.changed()  // the error stays, with its cross, until it is closed or a new session starts
      // On Linux the capsule cannot count on the mouse reaching its cross: the error closes by itself, as before 0.16.
      const mine = this.sessionId
      if (!this.folds) this.later(() => { if (this.sessionId === mine && this.phase === 'idle' && this.mode === 'error') { this.mode = 'idle'; this.status = ''; this.ui.hide(); this.changed() } }, 4000)
    } else {
      this.ui.hide()
      this.changed()
    }
  }

  fail (message) { this.stop(message) }

  /** In turns, when it only speaks: its voice is cut, and nothing else. */
  quiets () {
    if (this.speakingUntil !== Infinity || this.active) return false
    this.voice.cut()
    return true
  }

  pressEscape () { if (!this.quiets()) this.stopEverything() }

  /** The capsule's stop button: an error that ended the session is closed; its voice is cut and a running task is stopped, as
   * Esc does; otherwise the session ends, as the shortcut does. */
  pressStop () {
    if (this.phase === 'idle') {
      if (this.mode !== 'error') return
      this.mode = 'idle'
      this.status = ''
      this.ui.hide()
      this.changed()
    } else if (this.quiets()) {
      // the session goes on
    } else if (this.active || this.agentRuns) {
      this.stopEverything()
    } else {
      this.stop()
    }
  }

  /** The Stop button, Esc, « stop »: the task, and the Hermes agent at work in the background. It is told even when none is
   * known here: the task just stopped may have been starting one. */
  stopEverything () {
    this.cancelCurrent()
    this.stopAgent()
  }

  stopAgent () {
    if (!this.agentRuns && this.clock() - this.agentStopAt < AGREED_MS) return  // the same words, heard twice
    this.agentRuns = false
    this.agentStopAt = this.clock()
    this.brain.send({ type: 'stop_agent' })  // its end is announced, and said
    this.changed()
  }

  /** Words that stop an agent: any that name it while one works, a full stop while a task may be starting one. */
  stopsOne (words) { return this.agentRuns ? stopsAgent(words) : Boolean(this.active) && stopsAll(words) }

  /** « Stop », « arrête l'agent », while one works or was just stopped by the same words. */
  meansAgent (words) { return stopsAgent(words) && (this.agentRuns || this.clock() - this.agentStopAt < AGREED_MS) }

  /** Kept on this computer as it goes, in one file: a computer that shuts down loses nothing already done. */
  save () {
    if (!this.startedAt || !this.items.some(item => item.kind === 'you')) return ''
    const session = { id: String(this.sessionId), at: this.sessionId, ended_at: this.clock(), voice: this.engine,
      brain: this.about.model || '', items: this.items.map(item => ({ ...item })) }
    try { this.history.save(session); return session.id } catch (e) { return '' }
  }

  keep (journal) {
    const id = this.save()
    this.startedAt = null
    if (id && journal) this.hermes.journal(id)
  }

  toggleMic () {
    if (this.writing) {  // the button brings the voice back
      if (this.voiceTrying) return
      this.mic = true
      this.status = L('connecting')
      this.startVoice()
      this.changed()
      return
    }
    if (!this.quiet && this.engine === 'local' && this.localPushToTalk) {
      if (this.phase !== 'live' || !this.voice.localRecord || this.localState === 'transcribing') return
      const next = this.localState !== 'recording'
      this.localState = next ? 'recording' : 'transcribing'
      if (next) {
        this.localDiscardPending = false
        this.localSpeakRef = ''
        this.localTake = { ask: this.countdown ? (this.countdown.ask || null) : null, at: this.clock(), promptOff: this.promptSuppressed() }
        this.holdLocalCountdown()
      }
      this.voice.localRecord(next)
      this.changed()
      return
    }
    if (!this.rests) this.mic = !this.mic
    this.rests = false
    this.voice.cut()
    this.voice.mute(!this.mic)
    if (this.mic) this.voice.listen()
    if (this.phase === 'live' && (this.mode === 'listening' || this.mode === 'muted')) this.mode = this.rest()
    this.changed()
  }

  discardLocal () {
    if (this.engine !== 'local') return
    this.localEpoch = (this.localEpoch || 0) + 1
    this.localRef = ''
    this.localSpeakRef = ''
    this.localTake = null
    this.localHoldWatch = null
    if (this.localState === 'recording' || this.localState === 'transcribing') {
      this.localDiscardPending = true
    }
    if (this.phase === 'live') this.localState = 'listening'
    if (this.voice.localDiscard) this.voice.localDiscard(this.localEpoch)
  }

  holdLocalCountdown () {
    if (!this.countdown || this.engine !== 'local') return
    const watch = this.localHoldWatch = { started: this.clock() }
    const tick = () => {
      if (this.localHoldWatch !== watch || this.phase !== 'live' || !this.countdown) return
      if (this.localState !== 'recording' && this.localState !== 'transcribing') return
      if (this.clock() - watch.started > 15000) return
      this.brain.send({ type: 'hold' })
      this.later(tick, 1000)
    }
    tick()
  }

  speakLocal (text, delegation = null, exact = false) {
    if (this.engine === 'local') {
      this.localSpeakSeq = (this.localSpeakSeq || 0) + 1
      const ref = `sp-${this.localGen || 0}-${this.localSpeakSeq}`
      this.localSpeakRef = ref
      this.voice.speak(text, delegation, exact, ref)
      return
    }
    this.voice.speak(text, delegation, exact)
  }

  onLocalState (payload = {}) {
    if (this.engine !== 'local' || this.phase !== 'live') return
    if (payload.gen !== undefined && payload.gen !== null && payload.gen !== this.localGen) return
    if (payload.epoch !== undefined && payload.epoch !== null && Number(payload.epoch) < (this.localEpoch || 0)) return
    this.localReadyAck = true
    const next = String(payload.state || 'listening')
    this.localState = next
    if (next === 'listening' && !this.localRef) {
      this.localTake = null
    } else if (next === 'recording' && !this.localTake) {
      const now = this.clock()
      const onset = Number.isFinite(Number(payload.startedAt)) ? Math.min(now, Number(payload.startedAt)) : now
      this.localDiscardPending = false
      this.localSpeakRef = ''
      const ask = this.countdown && this.countdown.ask && onset >= (this.countdown.from || 0) ? this.countdown.ask : null
      this.localTake = { ask, at: onset, promptOff: this.promptSuppressed() }
      this.holdLocalCountdown()
    }
    this.changed()
  }

  onLocalAudio (payload = {}) {
    if (this.engine !== 'local' || this.phase !== 'live') return
    if (payload.gen !== undefined && payload.gen !== null && payload.gen !== this.localGen) return
    const hasEpoch = payload.epoch !== undefined && payload.epoch !== null
    if (hasEpoch) {
      if (Number(payload.epoch) < (this.localEpoch || 0)) {
        if (this.voice.localReady) this.voice.localReady()
        return
      }
      this.localDiscardPending = false
    } else if (this.localDiscardPending) {
      this.localDiscardPending = false
      if (this.voice.localReady) this.voice.localReady()
      return
    }
    const audio = String(payload.audio || '')
    if (!audio) { if (this.voice.localReady) this.voice.localReady(); return }
    const ref = `loc-${this.localGen}-${payload.take || Date.now()}`
    this.localRef = ref
    this.localState = 'transcribing'
    const now = this.clock()
    const onset = Number.isFinite(Number(payload.startedAt)) ? Math.min(now, Number(payload.startedAt)) : now
    if (!this.localTake) {
      const ask = this.countdown && this.countdown.ask && onset >= (this.countdown.from || 0) ? this.countdown.ask : null
      this.localTake = { ask, at: onset, promptOff: this.promptSuppressed() }
    } else if (Number.isFinite(Number(payload.startedAt))) {
      this.localTake.at = Math.min(this.localTake.at, onset)
      if (this.countdown && this.countdown.ask && this.localTake.at < (this.countdown.from || 0)) this.localTake.ask = null
    }
    this.holdLocalCountdown()
    const asking = Boolean(this.promptSuppressed() || (this.localTake && (this.localTake.ask || this.localTake.promptOff)))
    const handsFree = !this.localPushToTalk
    const selfExe = (typeof process !== 'undefined' && process && process.execPath) ? String(process.execPath) : ''
    this.brain.send({
      type: 'transcribe', ref, audio, lang: String(payload.lang || ''), asking, hands_free: handsFree,
      ...(selfExe ? { self_exe: selfExe } : {}),
      ...(this.id ? { session: this.id } : {}),
    })
    const mineGen = this.localGen
    this.later(() => {
      if (this.localGen === mineGen && this.localRef === ref) {
        this.localRef = ''
        this.localTake = null
        this.localState = 'listening'
        if (this.voice.localReady) this.voice.localReady()
        this.changed()
      }
    }, 35000)
  }

  onLocalError (message, gen) {
    if (this.engine !== 'local' || this.phase === 'idle') return
    if (gen !== undefined && gen !== null && gen !== this.localGen) return
    this.localRef = ''
    this.localSpeakRef = ''
    this.localTake = null
    this.localState = 'idle'
    this.voiceFailed(String(message || L('voiceNoWay')))
  }

  // ── Items (what the capsule and the page show; also the session's history) ──

  add (kind, text, turn = this.turn, ok = true) {
    const item = { id: this.nextItem++, turn, kind, text: String(text || ''), ok, at: this.clock() }
    this.items.push(item)
    if (this.items.length > MAX_ITEMS) this.items.splice(0, this.items.length - MAX_ITEMS)
    this.watchFold()
    return item
  }

  last (kind, turn) {
    for (let i = this.items.length - 1; i >= 0; i--) {
      const item = this.items[i]
      if (item.turn !== turn) return null
      if (item.kind === kind) return item
    }
    return null
  }

  /** The action behind one of the brain's calls. An id can come back in its next reply: the latest one counts. */
  actionOf (call) { return this.items.findLast(item => item.kind === 'action' && item.call === call) }

  // ── The voice ─────────────────────────────────────────────────────────────

  onOffer (sdp) {
    if (this.phase === 'idle') return
    if (this.brainInfo) this.offer(sdp)
    else this.pendingOffer = sdp
  }

  /** The call goes out: a voice that can come is there within 2 or 3 s. */
  offer (sdp) {
    this.call = 'open'
    this.brain.send({ type: 'rtc', sdp, rules: true })  // `instruct` and `endCall`: without them it opens nothing on Nous
    this.giveUpVoice(10000)
  }

  onVoiceReady () {
    this.voiceTrying = false
    if (this.rules.length && this.phase !== 'idle') this.voice.instruct(this.rules)  // before any word of ours
    this.rules = []
    const note = this.voiceNote
    this.voiceNote = ''
    if (this.writing) {  // back, with the microphone button
      this.writing = false
      if (note) this.add('talaria', note)
      if (!this.active) { this.mode = this.rest(); this.status = L('ready') }
      this.changed()
      return
    }
    if (this.phase !== 'connecting') return
    this.goLive()
    if (this.hello && this.engine !== 'turns') this.voice.speak([L('hello'), note].filter(Boolean).join(' '), null)
    else if (note) { this.add('talaria', note); this.changed() }
  }

  /** Is it theirs to speak, and about what? null: no. 0: yes, about anything. Else the question that waits for its answer. */
  yours () {
    if (this.phase !== 'live' || !this.mic || this.writing || this.quiet) return null
    if (this.countdown) return this.countdown.ask ? this.countdown : null
    return this.active ? null : 0
  }

  /** What the voice in turns is at: it listens, hears (their words are being written down), says, rests (nobody spoke) or waits. */
  onTurn (state) {
    const spoke = this.speakingUntil === Infinity
    this.rests = state === 'rests'
    this.hears = state === 'hears'
    if (state === 'says') this.speakingUntil = Infinity
    else if (spoke) this.speakingUntil = this.clock()
    if (this.phase !== 'live') return
    if (state === 'says' || spoke) this.ui.escape(state === 'says' || Boolean(this.active || this.choices.length))
    if (state === 'listens') this.doneAt = this.clock()
    this.status = this.active || this.hears ? L('working') : state === 'listens' ? L('ready') : this.rest() === 'muted' ? L('muted') : ''
    const turn = this.turnWatch = {}
    if (this.hears) this.later(() => { if (this.turnWatch === turn) { this.status = L('behindSlow'); this.changed() } }, SLOW_MS)
    if (this.mode !== 'confirm') this.mode = state === 'says' ? 'speaking' : this.hears || this.active ? 'acting' : this.rest()
    if (spoke && state !== 'says') this.save()   // with the answer, now that it is said
    this.changed()
  }

  /** A brief drop of the voice: « Reconnexion… » as long as it lasts, whatever ends meanwhile. */
  onVoiceReconnecting (on) {
    if (this.phase === 'idle') return
    this.reconnecting = Boolean(on)
    this.changed()
  }

  onVoiceClosed (message) {
    this.voiceFailed(message === 'mic-gone' ? L('micGone') : this.voiceTrying ? L('voiceNoWay') : message || L('voiceClosed'))
  }

  onVoiceError (message) {
    if (!this.voiceTrying) return
    if (message === 'no-route' && this.phase === 'connecting' && this.clock() - this.startedAt < RETRY_MS) {
      const mine = this.sessionId
      this.voice.close()
      this.later(() => { if (this.phase === 'connecting' && this.voiceTrying && this.sessionId === mine) this.startVoice() }, 1000)
      return
    }
    const known = { 'no-route': L('noRoute'), 'no-mic': L('noMic') }[message]  // the voice's page knows no language
    this.voiceFailed(known || (this.engine === 'gemini' ? 'Gemini Live: ' : 'GPT-Live: ') + message)
  }

  /** Gemini Live's session is ending (it lasts minutes): the same conversation goes on with a fresh token. */
  onGeminiRenew (handle) { if (this.phase !== 'idle' && this.engine === 'gemini') this.openGemini(handle || '') }

  /** Gemini Live handed a request to its hands (`do`) or asked to stop. Each call is answered with the outcome. */
  onGeminiCall (id, name, args = {}, opened = this.clock(), mine = this.sessionId) {
    if (this.phase !== 'live' || !id || this.engine === 'local' || mine !== this.sessionId) return
    if (name === 'stop' && !this.undoes(this.utterance)) {
      if (this.meansAgent(this.utterance)) this.stopAgent()
      this.cancelCurrent()
      this.voice.respond(id, name, this.refused('stopped'))
      return
    }
    // A question is up, or was just answered: only the user's own words count, and they come beside the call. The
    // request is the model's: it is never a yes.
    if (this.countdown && this.countdown.ask) {
      if (this.countdown.answer || this.clock() - opened < 1500) { this.later(() => this.onGeminiCall(id, name, args, opened, mine), 50); return }
      const { text, kind } = this.countdown  // all of its words here: the same send asked for again is no correction
      if (leavesQuestion(args.request, text, kind) || isYes(args.request, text, kind)) { this.voice.respond(id, name, 'Not yet: Talaria waits for the user to say yes. Say nothing.'); return }
    }
    if (this.active && this.agreedOnly(this.utterance)) {
      this.utterance = ''
      this.voice.respond(id, name, 'The user said yes: it is already under way. Say nothing and do not ask for it again.')
      return
    }
    if (this.clock() - this.refusedAt < REFUSED_MS && isBareRefusal(this.utterance)) {
      this.utterance = ''
      this.voice.respond(id, name, this.refused('okay'))
      return
    }
    const words = String(args.request || '').trim() || this.utterance.trim()
    if (this.meansAgent(this.utterance)) {
      this.utterance = ''
      this.stopAgent()
      this.voice.respond(id, name, L('okay'))
      return
    }
    const said = this.utterance.trim()  // the request is the model's own wording: only this is the user's
    this.utterance = ''
    if (!['do', 'stop'].includes(name) || !words) { this.voice.respond(id, name, L('unheard')); return }
    if (this.active) this.cancelTask(this.active)
    if (!this.last('you', this.turn)) { this.turn += 1; this.problem = ''; this.add('you', words) }
    this.calls[id] = name
    this.voiceFor[id] = id
    this.sendTask(id, this.answering(words).text, { said })
  }

  onUserText (delta) {
    if (!delta) return
    const now = this.clock()
    if (this.utterance && now - this.lastWords > 2500) this.utterance = ''  // small talk the voice answered itself
    if (!this.utterance.trim()) {
      this.turn += 1
      this.problem = ''
      this.add('you', '')
    }
    this.utterance += delta
    this.lastWords = now
    const item = this.last('you', this.turn)
    if (item) item.text = tidy(this.utterance)
    const c = this.countdown
    const stops = this.stopsOne(this.utterance)
    if (c) {  // something is about to leave, or waits for a yes: a refusal stops it at once
      c.said += delta
      if (isRefusal(c.said)) { this.refusedAt = now; this.cancelCurrent({ said: true }) }  // the words stay, for the voice to answer them
      else if (c.ask) { this.brain.send({ type: 'hold' }); this.answer(delta, now) }
      else if (!this.letsGo(c)) this.brain.send({ type: 'hold' })  // until they are understood
      else if (isYes(c.said, c.about)) this.agreed = { at: now, said: '', over: true, kind: '' }
    } else if (this.active) {
      if (!this.agreed.over) this.agreed.said += delta
      if (isStop(this.utterance)) this.cancelCurrent({ said: true })
      else if (!this.agreed.over && isRefusal(this.agreed.said)) { this.refusedAt = now; this.cancelCurrent({ said: true }) }
    }
    if (stops) {  // whole: « arrête » may go on with « la musique »
      this.later(() => { if (stopsAgent(this.utterance)) this.stopAgent() }, SETTLE_MS)
    }
    this.changed()
  }

  // ── A payment, a deletion, an access or a send waits for a yes ───────────────────────

  /** Said during the three seconds before a command, a site or a person, and nothing against it. */
  letsGo (c) { return isAcknowledgement(c.said) || isYes(c.said, c.about) }

  /** The voice reads the question, unless the thing's name holds a yes the microphone could take for the user's. */
  readQuestion (c) {
    c.reads = c.reads || holdsYes(c.text) ? L('look') : c.aloud || c.text
    Object.assign(c, { voiced: '', readAt: 0, from: this.clock(), early: 0, tooEarly: '' })
    this.speakLocal(c.reads, null, true)
  }

  /** Words said while a question is up. Those from before it was read answer nothing, nor does the end of their breath; a
   * yes among them, and nothing after it: the voice asks again, for the user to know. */
  answer (delta, now) {
    const c = this.countdown
    const open = c.readAt ? c.readAt + READ_MS : c.from + UNREAD_MS
    if (now < open || (c.early && now - c.early < READ_MS)) {
      c.tooEarly += delta
      if (c.early) return
      c.early = now
      const again = () => {
        if (this.countdown !== c || c.early !== now || !isYes(c.tooEarly, c.about, c.kind, c.to)) return
        if (this.clock() < this.speakingUntil) this.later(again, 300)
        else this.readQuestion(c)
      }
      this.later(again, AGAIN_MS)
      return
    }
    c.tooEarly = ''
    c.answer += delta
    const mark = c.mark = {}
    this.later(() => { if (this.countdown === c && c.mark === mark) this.judge() }, SETTLE_MS)
  }

  /** What those words, now settled, say to the question. */
  judge () {
    const c = this.countdown
    const words = c.answer
    c.answer = ''
    if (isYes(words, c.about, c.kind, c.to)) {
      this.utterance = ''
      if (holdsYes(c.voiced)) this.readQuestion(c)  // the voice said one itself: whose was it?
      else this.agree()
      return
    }
    const known = new Set(fold(`${c.reads || ''} ${c.voiced}`).split(' '))
    if (this.clock() < this.speakingUntil + ECHO_MS && fold(words).split(' ').every(w => known.has(w))) return  // the voice's own
    if (!this.leaves(words)) this.cancelCurrent({ said: true })  // what they ask for comes as usual
    else if (c.kind === 'send' && !isHum(words)) this.readQuestion(c)  // « parfait » is not a yes: they may think it left
  }

  leaves (words) { return leavesQuestion(words, this.countdown.about, this.countdown.kind, this.countdown.to) }

  /** The yes button, for the question it was shown for. */
  yes (ask) {
    const c = this.countdown
    if (c && c.ask && c.ask === ask && this.clock() - c.at >= CLICK_MS) this.agree()
  }

  /** Nothing said since a yes but that yes: what the voice hands over with it is no request of its own. */
  agreedOnly (words) { return this.clock() - this.agreed.at < AGREED_MS && (!fold(words) || isYes(words, '', this.agreed.kind, this.agreed.to)) }

  agree () {
    const { ask, kind, to } = this.countdown
    this.brain.send({ type: 'yes', ask })
    this.countdown = null
    if (this.engine === 'local') this.discardLocal()
    this.agreed = { at: this.clock(), said: '', over: false, kind, to }
    if (this.mode === 'confirm') this.mode = 'acting'
    this.changed()
  }

  onVoiceText (delta) {
    if (!delta) return
    const c = this.countdown
    if (c && c.ask) {
      c.voiced += delta
      // It may still be on its last sentence: the reading begins with a word of the question.
      if (!c.readAt && fold(c.voiced).split(' ').some(w => w.length > 3 && fold(c.reads).split(' ').includes(w))) c.readAt = this.clock()
    }
    const turn = this.turn
    const item = this.last('talaria', turn) || this.add('talaria', '', turn)
    const before = item.raw ?? (item.written ? '' : item.text)
    item.raw = before + spaced(before, delta)
    // An answer already written, now read aloud, stays as it is until the voice says something else.
    if (!item.written || !fold(item.written).startsWith(fold(item.raw))) item.text = clean(item.raw)
    if (!c) this.mode = 'speaking'  // a question or a countdown stays what is shown
    this.doneAt = this.clock()
    this.speakingUntil = this.clock() + 1200
    this.later(() => {
      if (this.mode === 'speaking' && this.clock() >= this.speakingUntil) {
        this.mode = this.active ? 'acting' : this.rest()
        this.save()  // with the answer, now that it is said
        this.changed()
      }
    }, 1300)
    this.changed()
  }

  /** GPT-Live decided the user asked for something: wait for the words to settle, then hand them to the brain. */
  onDelegation (delegation, opened = this.clock(), mine = this.sessionId) {
    if (this.phase !== 'live' || this.engine === 'local' || mine !== this.sessionId) return
    const quiet = this.clock() - this.lastWords
    const heard = this.utterance.trim().length > 0
    const waited = this.clock() - opened
    if (waited < DELEGATION_WAIT_MS && !(quiet >= SETTLE_MS && (heard || waited > 1500))) {
      this.later(() => this.onDelegation(delegation, opened, mine), 50)
      return
    }
    if (this.countdown && this.countdown.answer) this.judge()
    const words = this.utterance.trim()
    this.utterance = ''
    if (this.countdown && this.countdown.ask && this.leaves(words)) {
      this.voiceFor[this.active] = delegation
      if (opensWithYes(words) && !isYes(words, this.countdown.about, this.countdown.kind, this.countdown.to)) this.brain.send({ type: 'note', text: `[L'utilisateur a dit pendant la tâche : « ${words} »]` })
      return
    }
    if (this.meansAgent(words)) {
      if (isStop(words)) this.cancelCurrent()
      this.stopAgent()
      this.voice.speak(L('okay'), delegation)
      return
    }
    if (words && this.choices.length) {  // choices on screen: « aucun » puts them away, a clear pick answers them
      if (isNoChoice(words)) { this.dropChoices(); this.voice.speak(L('okay'), delegation); this.changed(); return }
      const answer = this.answering(words)
      if (answer.picked) {
        if (this.active) this.cancelTask(this.active)
        this.voiceFor[delegation] = delegation
        this.sendTask(delegation, answer.text)
        return
      }
    }
    if (this.active && this.agreedOnly(words)) { this.voiceFor[this.active] = delegation; return }
    if (this.active && !isStop(words) && keepsTask(words)) {  // a reaction, a filler or a question: it goes on
      this.voiceFor[this.active] = delegation
      // a question or a remark reaches the brain as a note, read at its next step
      if (!isFiller(words)) this.brain.send({ type: 'note', text: `[L'utilisateur a dit pendant la tâche : « ${words} »]` })
      return
    }
    if (!words) { this.voice.speak(L(this.clock() - this.agreed.at < AGREED_MS ? 'okay' : 'unheard'), delegation); return }
    const refused = this.clock() - this.refusedAt < REFUSED_MS && isBareRefusal(words)  // what it stopped is all it meant
    if ((isStop(words) || refused) && !this.undoes(words)) {
      this.cancelCurrent()
      if (stopsAll(words)) this.stopAgent()
      this.voice.speak(this.refused('okay'), delegation)
      return
    }
    const asked = !this.choices.length && isQuestion(this.lastSaid.text) && this.clock() - this.lastSaid.at < ANSWER_MS
    if (isAcknowledgement(words) && !asked) { this.voice.speak(L('okay'), delegation); return }
    if (this.active) this.cancelTask(this.active)
    this.voiceFor[delegation] = delegation
    this.sendTask(delegation, words)
  }

  // ── Requests ──────────────────────────────────────────────────────────────

  afterGesture () { return this.clock() - this.quietAt < GESTURE_MS }

  /** « Annule », just after a gesture: the brain puts the sound back. « Stop » is for Talaria, as ever. */
  undoes (words) { return this.afterGesture() && isStop(words) && !stopsAll(words) }

  /** `errand`: from the Hermes agent. The brain is told, and since when nobody has touched the computer. */
  sendTask (id, text, { typed = false, errand = false, said, window, before } = {}) {
    if (this.engine === 'local') {
      if (this.localRef || this.localState === 'recording' || this.localState === 'transcribing') this.discardLocal()
      else this.localSpeakRef = ''
    }
    this.plan.clear()
    this.dropChoices()  // Talaria starts on something: choices still shown were for something else, or just answered
    const words = said === undefined ? text : said
    const own = this.afterGesture() ? { own: isImperative(words) || isQuestion(words) } : {}  // or the end of that sentence (« ce soir »)
    this.quietAt = -Infinity  // « annule » is for this request now
    this.unsent = false
    this.active = id
    this.cut = ''
    this.problem = ''  // even one told while this request was being said
    if (typed) {
      this.turn += 1
      this.add('you', text)
    }
    this.taskTurn[id] = this.turn
    this.mode = 'acting'
    this.status = L('working')
    this.brain.send({ type: 'task', id, text, context: this.context(), session: this.sessionId, sends: true, ...(said === undefined ? {} : { said }), ...own, ...(errand ? { errand, idle: this.ui.idle() } : {}), ...(window ? { window } : {}), ...(before ? { before } : {}) })
    this.changed()
  }

  /** A yes in the bubble (behind.js): their words, done here in front, on the `window` they spoke of. `before`: its question they answered. */
  front (words, window, before) {
    if (this.phase !== 'idle') return
    this.start({ quiet: true })
    this.given = true
    this.typedCount += 1
    this.sendTask(`typed-${this.typedCount}`, words, { typed: true, window, before })
  }

  /** Their answer is awaited, and there is no voice to give it to: only the capsule takes it. */
  waitsHere () { return this.quiet && this.given && !this.active && this.awaits() }

  /** A quiet session closes a few seconds after its last answer, not while they write. After a yes in the bubble, once it was
   * read: a question waits for them, and so does their agent at work. */
  closeQuietSoon (text) {
    const watch = this.quietWatch = {}
    this.later(() => {
      if (this.quietWatch !== watch || !this.quiet || this.active || this.phase !== 'live') return
      if (this.typing || this.waitsHere() || (this.given && this.agentRuns)) this.closeQuietSoon(text)
      else this.stop()
    }, Math.max(QUIET_CLOSE_MS, this.given ? text.length / READ_CHARS_PER_S * 1000 : 0))
  }

  context () {
    const platform = process.platform === 'win32' ? 'Windows' : process.platform === 'darwin' ? 'macOS' : 'Linux'
    return `Ordinateur : ${platform}.`
  }

  /** `mine`: typed in the capsule by the user, begun while the question `ask` was up. Words from anywhere else (the
   * page in Hermes, the control link) are a request or a no, never a yes. */
  ask (text, { mine = false, ask = 0 } = {}) {
    const words = String(text || '').trim()
    if (words && this.phase === 'connecting') { this.waiting = words; this.changed(); return true }
    if (!words || this.phase !== 'live') return false
    this.voice.cut()
    if (this.stopsOne(words)) {
      if (isStop(words)) this.cancelCurrent()
      this.stopAgent()
      return true
    }
    const c = this.countdown
    if (c && (mine || c.ask)) {
      const yes = isYes(words, c.about, c.kind, c.to)
      if (yes && mine && c.ask && c.ask === ask) { this.agree(); return true }
      if (yes || this.leaves(words) && (c.ask || isFiller(words) || !opensWithYes(words))) return true
      if (isBareRefusal(words)) { this.cancelCurrent(); return true }
    }
    if (this.active) this.cancelTask(this.active)
    this.typedCount += 1
    this.sendTask(`typed-${this.typedCount}`, this.answering(words).text, { typed: true })
    return true
  }

  // ── Choices ───────────────────────────────────────────────────────────────

  /** Words said or typed while choices are on screen: one they clearly pick is named for the brain
   *  (« le deuxième » → « le deuxième (2. Brasparts) »). The choices go when the next task starts. */
  answering (words) {
    const n = this.choices.length ? pickChoice(words, this.choices) : 0
    return n ? { text: `${words} (${n}. ${this.choices[n - 1].title})`, picked: true } : { text: words, picked: false }
  }

  /** A choice clicked in the capsule: sent as the request « 2. Mont Saint-Michel de Brasparts ». */
  takeChoice (number) {
    const choice = this.choices[number - 1]
    if (!choice || this.phase !== 'live') return false
    this.dropChoices()
    return this.ask(`${number}. ${choice.title}`)
  }

  dropChoices () {
    if (this.choices.length && !this.active) this.ui.escape(false)
    this.choices = []
    this.question = ''
  }

  errand (text) {
    const words = String(text || '').trim()
    if (!words || words.length > 4000) return { ok: false, error: 'bad_text' }
    if (this.phase === 'connecting') return { ok: false, error: 'busy' }
    if (this.phase === 'idle') this.start({ quiet: true })
    this.errandCount += 1
    const id = `hermes-${this.errandCount}`
    this.errands[id] = { done: false, text: '', steps: [], planned: {} }
    if (this.active) this.cancelTask(this.active)
    this.sendTask(id, words, { typed: true, errand: true })
    return { ok: true, id }
  }

  errandResult (id) {
    const errand = this.errands[id]
    if (!errand) return { ok: false, error: 'unknown_errand' }
    const out = { ok: true, done: errand.done, steps: errand.steps.filter(item => item.started && this.items.includes(item)).map(stepText) }
    if (this.active === id && (this.cut || this.countdown && this.countdown.ask)) out.asking = true  // its clock stops
    if (errand.done) {
      out.text = errand.text
      if (errand.failed) out.failed = true
      if (errand.unanswered) out.ended = true  // not done: its text says why
      delete this.errands[id]
    }
    return out
  }

  cancelErrand (id) {
    if (this.active !== id) return
    this.cancelTask(id)
    this.finish(id, L('stopped'))
  }

  /** Cut short: what was planned and never started is not a step. */
  dropUnstarted (id) { this.items = this.items.filter(item => !item.call || item.started || item.turn !== this.taskTurn[id]) }

  cancelTask (id) {
    this.brain.send({ type: 'cancel', id })
    this.dropUnstarted(id)
    this.plan.clear()
    if (this.active === id) this.active = null
    this.countdown = null
    this.ui.escape(false)
  }

  /** `said`: stopped aloud. The voice answers it, and the user may still be speaking: nothing is written. A no to a send
   * is always told that nothing left. */
  cancelCurrent ({ said = false } = {}) {
    this.voice.cut()
    this.ui.overlay('clear_drawings', {})
    this.discardLocal()
    if (this.choices.length) { this.dropChoices(); this.changed() }
    if (!this.active) return
    const id = this.active
    const { ask, kind } = this.countdown || {}
    const send = Boolean(ask) && kind === 'send'
    if (ask && this.errands[id]) this.errands[id].unanswered = true
    this.cancelTask(id)
    const localSend = send && said && this.engine === 'local'
    this.unsent = send && said && !this.calls[id] && !localSend
    if (this.unsent) this.later(() => this.tellUnsent(), KEPT_MS)
    this.finish(id, L(send ? 'kept' : 'stopped'), { silent: (said && !localSend) || !send, said: said && !localSend })
  }

  /** What answers a refusal: `word`, or once, after a no to a send, that nothing left. */
  refused (word) {
    const due = this.unsent
    this.unsent = false
    return L(due ? 'kept' : word)
  }

  /** The voice was told to leave the question alone: it may never hand over that « non ». */
  tellUnsent () {
    if (this.phase !== 'live') this.unsent = false
    if (!this.unsent) return
    if (this.clock() - this.lastWords < KEPT_MS) { this.later(() => this.tellUnsent(), 300); return }
    if (isBareRefusal(this.utterance)) this.voice.speak(this.refused('okay'), null)
    else this.unsent = false  // they want something else
  }

  /** `mute`: a gesture whose effect is heard or seen. Its text is written and never said; a question that waited still waits.
   *  `reads`: what the voice is given of it, a card's number covered by the brain: a voice is a model elsewhere. */
  finish (id, text, { silent = false, said = false, mute = false, choices = [], reads = text } = {}) {
    const turn = this.taskTurn[id] !== undefined ? this.taskTurn[id] : this.turn
    const list = name => choices.map((c, i) => `${i + 1}. ${name(c)}`).join('\n'), whole = c => c.title + (c.detail ? ' — ' + c.detail : '')
    const listed = list(whole)
    if (choices.length) { this.choices = choices; this.question = clean(text); this.plan.clear() }
    if (this.plan.stages.length) {
      this.plan.finish()
      this.later(() => { if (this.plan.request === id && this.active !== id) { this.plan.clear(); this.changed() } }, PLAN_READ_MS)
    }
    if (mute) this.quietAt = this.clock(); else this.lastSaid = { text, at: this.clock() }
    this.doneAt = this.clock()
    if (this.active === id) this.active = null
    this.countdown = null
    this.ui.escape(this.choices.length > 0)  // Esc puts them away
    const delegation = this.voiceFor[id]
    delete this.voiceFor[id]
    if (this.errands[id]) { this.errands[id].done = true; this.errands[id].text = listed ? `${text}\n${listed}` : text }
    const call = this.calls[id]
    // The voice's own words come back as its transcript; what it does not say is written here.
    if (!said && (!delegation || mute || this.quiet || this.writing || (silent && !call))) this.add('talaria', clean(text), turn).written = text
    if (call) { delete this.calls[id]; this.voice.respond(id, call, mute ? 'Done. Say nothing.' : reads) }  // Gemini says it in its own words
    else if (!silent && !this.quiet && !this.writing) {
      // The voice reads only the question; the list is for it to know what « le deuxième » means.
      if (listed) this.voice.note(`Choices shown on screen, not said:\n${list(c => c.reads || whole(c))}\nThe user's answer is a request.`, delegation || null)
      if (mute) this.voice.note('Done. Say nothing.', delegation || null)
      else this.speakLocal(reads, delegation || null)
    }
    if (this.phase === 'live') { this.mode = this.speakingUntil === Infinity ? 'speaking' : this.rest(); this.status = '' }
    if (this.quiet && this.phase === 'live') this.closeQuietSoon(text)
    this.save()
    this.changed()
  }

  // ── The brain ─────────────────────────────────────────────────────────────

  onBrain (message) {
    const kind = message.type
    const id = String(message.id || '')
    switch (kind) {
      case 'token':
        if (this.ticketAsked && this.ticketAsked.id === id) {
          this.ticketAsked.resolve(message.ticket)
          this.ticketAsked = null
        }
        break
      case 'ready': {
        this.brainInfo = message
        this.agentRuns = false
        this.agentUntil = 0
        const keys = ['model', 'provider', 'engine', 'local_hands_free', 'gemini_key', 'effort', 'journal', 'journal_one', 'color', 'approvals', 'drive', 'heard', 'heard_start', 'voices', 'accent', 'rules', 'protected']
        this.about = Object.fromEntries(keys.filter(k => k in message).map(k => [k, message[k]]))
        this.ui.overlay('color', { value: this.about.color || '' })
        if (this.pendingOffer) { this.offer(this.pendingOffer); this.pendingOffer = null }
        if (this.voiceWaiting) this.startVoice()
        this.changed()
        break
      }
      case 'approvals':  // changed in Hermes since the brain started
        this.about.approvals = message.mode
        this.changed()
        break
      case 'rtc':
        if (!message.release_id) this.call = ''   // refused, or nothing to close
        if (!message.ok && this.moved(message.engine)) break
        if (!message.ok || !message.sdp) { this.voiceFailed(message.error || 'GPT-Live', { quota: Boolean(message.quota) }); break }
        if (this.phase === 'idle' || !this.voiceTrying) break  // given up meanwhile
        this.rules = message.instructions || []
        this.voiceNote = message.note || ''
        this.voice.answer(message.sdp)
        break
      case 'transcribed': {
        if (this.engine !== 'local' || !message.ref || message.ref !== this.localRef) break
        const take = this.localTake
        this.localRef = ''
        this.localTake = null
        this.localHoldWatch = null
        this.localState = 'listening'
        if (this.voice.localReady) this.voice.localReady()
        if (!message.ok) {
          this.problem = L('failed', String(message.error || 'erreur').replace(/\.$/, ''))
          this.add('talaria', this.problem, this.turn, false)
          this.changed()
          break
        }
        const words = String(message.text || '').trim()
        if (!words || this.phase !== 'live') break
        if (message.stop_only) {
          if (this.countdown || this.active) {
            if (this.stopsOne(words)) this.stopAgent()
            this.cancelCurrent({ said: true })
          }
          break
        }
        const c = this.countdown
        if (c) {
          if (isRefusal(words) || isStop(words)) {
            if (this.stopsOne(words)) this.stopAgent()
            this.cancelCurrent({ said: true })
            if (!isBareRefusal(words) && !isStop(words)) this.ask(words)
            break
          }
          const matchesYes = isYes(words, c.about, c.kind, c.to)
          if (c.ask) {
            // Bind yes strictly to the same question that was already shown when capture started.
            if (matchesYes) {
              if (take && take.ask === c.ask && take.at >= (c.from || 0)) this.agree()
              break
            }
            if (this.leaves(words)) break
            // Correction or new request spoken during a question cancels it and runs via ask().
          } else if (matchesYes || isAcknowledgement(words)) {
            this.agreed = { at: this.clock(), said: '', over: true, kind: '' }
            break
          }
        } else if (this.active && isStop(words)) {
          if (this.stopsOne(words)) this.stopAgent()
          this.cancelCurrent({ said: true })
          break
        }
        this.ask(words)
        break
      }
      case 'spoken':
        if (
          this.engine === 'local' && this.phase === 'live' &&
          message.ok && message.audio && message.ref && message.ref === this.localSpeakRef &&
          this.localState !== 'recording' && this.voice.localPlay
        ) {
          this.voice.localPlay(String(message.audio))
        }
        break
      case 'rtc_closed':
        if (this.call === 'closing') this.call = ''
        break
      case 'snap':
        Promise.resolve(this.ui.snap()).then(shot => this.brain.send({ type: 'snap', ...(shot || {}) }),
          () => this.brain.send({ type: 'snap' }))
        break
      case 'plan': {
        const items = Array.isArray(message.items) ? message.items.filter(x => typeof x === 'string' && x.trim()) : []
        if (id !== this.active) break
        if (!items.length) this.plan.clear()  // the request changed and needs none
        else if (items.length >= 3) this.plan.update(id, items, String(message.why || ''))
        this.changed()
        break
      }
      case 'action': {
        if (id !== this.active || !message.call) break
        const call = message.call
        const turn = this.taskTurn[id] !== undefined ? this.taskTurn[id] : this.turn
        const step = this.add('action', describe(call.name, call.args || {}), turn)
        step.call = call.call_id
        if (this.errands[id]) this.errands[id].steps.push(step)
        this.mode = 'acting'
        this.ui.escape(true)
        this.changed()
        break
      }
      case 'stage': {  // an action really starts: they are all told as they are written, before the first one runs
        if (id !== this.active || message.state !== 'start') break
        const item = this.actionOf(message.call_id)
        if (item) item.started = true
        if (message.part) this.plan.begins(message.part)
        this.changed()
        break
      }
      case 'result': {
        if (id !== this.active) break
        this.agreed.over = true
        if (this.countdown && this.countdown.ask) { this.countdown = null; this.mode = 'acting'; this.changed() }  // it ended without its yes
        if (message.part && !message.skipped) { this.plan.ended(message.proved === false ? null : message.ok !== false, message.ok !== false); this.changed() }
        const item = this.actionOf(message.call_id)
        if (!item) break
        if (message.skipped) this.items.splice(this.items.indexOf(item), 1)  // never run: not a step
        else item.started = item.ended = true
        if (message.ok !== false) break
        item.ok = false
        this.changed()
        break
      }
      case 'countdown': {
        if (!this.active) break  // on its way when the user stopped
        const total = Number(message.seconds) || 3
        const c = this.countdown = { text: String(message.text || ''), aloud: String(message.reads || ''), left: total, total, said: '' }
        c.about = String(message.about || c.text)  // of a message that leaves, not its own words nor its title: « Oui, mardi » corrects it
        if (message.ask) Object.assign(c, { ask: message.ask, kind: String(message.kind || ''), to: String(message.to || ''), control: String(message.control || ''), at: this.clock(), from: this.clock(), answer: '', voiced: '', readAt: 0 })
        this.mode = 'confirm'
        this.ui.escape(true)
        if (c.ask && !this.quiet && !this.writing) {
          this.readQuestion(c)
          this.voice.note('[Talaria] Talaria itself just asked the user a yes/no question and reads the answer. Do not answer it, do not delegate it.', null)
        }
        if (this.engine === 'local' && (this.localState === 'recording' || this.localState === 'transcribing')) {
          this.holdLocalCountdown()
        }
        if (this.localTake) this.localTake.promptOff = true
        const tick = () => {
          if (this.countdown !== c) return
          if (c.ask && this.speakingUntil === Infinity) { this.brain.send({ type: 'hold' }); this.later(tick, 1000); return }   // still being read
          const localHolding = Boolean(
            this.localHoldWatch &&
            (this.localState === 'recording' || this.localState === 'transcribing') &&
            (this.clock() - this.localHoldWatch.started <= 15000)
          )
          if (localHolding || (c.said && !this.letsGo(c) && this.clock() - this.lastWords < HOLD_MS)) { this.later(tick, 1000); return }
          c.left = Math.max(0, c.left - 1)
          if (c.left > 0) this.later(tick, 1000)
          else if (!c.ask) { this.countdown = null; if (this.mode === 'confirm') this.mode = 'acting' }  // a question ends with its step
          this.changed()
        }
        this.later(tick, 1000)
        this.watchForgotten()
        this.changed()
        break
      }
      case 'wait': {  // this computer has no network: the question to the model is asked again until it passes
        if (id !== this.active) break
        const aloud = this.voiceFor[id] && !this.calls[id] && !this.quiet && !this.writing ? this.voiceFor[id] : null
        if (aloud && message.text && !this.cut) this.voice.note('[Talaria] The computer\'s network dropped: this request waits and is tried again. The screen says so. Say nothing about it unless asked.', aloud)
        this.cut = String(message.text || '')
        const now = this.clock()
        if (aloud && message.say && now - this.lastWords > HOLD_MS && now > this.speakingUntil) this.voice.speak(String(message.say), aloud)
        this.changed()
        break
      }
      case 'notice':  // the driver, once: it works without a picture of the screen
        if (!this.active || !['unseen', 'titled'].includes(message.what)) break
        Object.assign(this.add('action', L(message.what)), { started: true, ended: true })
        this.changed()
        break
      case 'overlay':
        this.ui.overlay(String(message.name || ''), message.args || {})
        break
      case 'chosen': {  // a setting kept by the brain (saveChoice)
        const done = this.chooseWaiters && this.chooseWaiters.get(message.ref)
        if (done) { this.chooseWaiters.delete(message.ref); const { type, ref, ...rest } = message; done(rest) }
        break
      }
      case 'tool':
        if (message.name === 'ask_agent') { this.agentRuns = true; this.agentUntil = this.clock() + AGENT_MS; this.changed() }
        break
      case 'announce': {  // the Hermes agent finished a request handed to it (ask_agent)
        this.agentUntil = 0
        const text = String(message.text || '')
        this.agentRuns = false
        if (!text || this.phase !== 'live') break
        if (!message.failed) this.add('action', L('agentDone'))
        if (this.writing || this.quiet || this.engine === 'local') this.add('talaria', clean(text))
        if (!this.writing && !this.quiet) this.speakLocal(String(message.reads || text), null)
        if (this.given) this.closeQuietSoon(text)
        this.changed()
        break
      }
      case 'done':
      case 'error':
        if (id !== this.active) break
        if (kind === 'error') {
          this.dropUnstarted(id)
          this.problem = L('failed', String(message.error || 'erreur').replace(/\.$/, ''))  // stays until the next request
        }
        if (message.ended && this.errands[id]) this.errands[id].unanswered = true
        this.finish(id, kind === 'done' ? String(message.text || L('done')) : this.problem,
          { mute: kind === 'done' && message.quiet === true, reads: message.reads, choices: kind === 'done' ? cleanChoices(message.choices) : [] })
        break
      case 'fatal':
        this.brainInfo = null
        if (this.phase !== 'idle') this.fail(L('brainError', String(message.error || 'erreur')))
        else { this.status = L('brainError', String(message.error || 'erreur')); this.changed() }
        break
      default:
        break
    }
  }

  onBrainExit (message) {
    this.brainInfo = null
    this.ticketAsked = null
    this.agentRuns = false
    if (this.phase !== 'idle') this.fail(message || L('brainError', 'arrêt'))
  }

  // ── Settings chosen on the page ───────────────────────────────────────────

  /** Undefined once asked: the state says what became of it. Else why nothing was asked. */
  async choose (which, value) {
    const parts = String(value || '').split(' ')
    let args = null
    let input
    if (which === 'voice' && ['turns', 'gpt-live', 'gemini', 'local'].includes(value)) args = ['--voice', value]
    else if (which === 'brain' && parts.length === 2 && !parts[0].startsWith('-')) args = ['--provider=' + parts[0], '--model=' + parts[1]]
    else if (which === 'effort' && ['default', 'none', 'minimal', 'low', 'medium', 'high', 'xhigh'].includes(value)) args = ['--effort', value]
    else if (which === 'journal' && ['on', 'one', 'off'].includes(value)) args = ['--journal', value]
    else if (which === 'color' && (value === 'theme' || /^#[0-9a-fA-F]{6}$/.test(value))) args = ['--color', value]
    else if (['heard', 'rules', 'protect', 'unprotect'].includes(which)) {  // what a person typed is never an argument
      args = ['--stdin']
      input = JSON.stringify({ [which]: value })
    }
    if (!args) return 'unknown_choice'
    // A protection is added at any time, and nothing that holds during a session is taken away in the middle of it.
    if (this.phase !== 'idle' && (which === 'unprotect' || which === 'rules')) return 'in_session'
    if (which === 'color') return this.pickColor(value)
    if (this.choosing) return 'busy'
    this.choice = which
    this.choiceError = ''
    this.choosing = true
    this.changed()
    const fields = which === 'brain' ? { provider: parts[0], model: parts[1] } : { [which]: value }
    const answer = await this.saveChoice(fields, args, input)
    this.choosing = false
    if (!answer || !answer.ok) {
      this.choiceError = (answer && answer.error) || L('choiceLost')
    } else {
      const { ok, guard, ...chosen } = answer  // the rails whole are the Mac app's
      this.about = { ...this.about, ...chosen, ...(this.colorSaving ? { color: this.about.color } : {}) }   // the one just picked
      // The running brain takes a new model or effort itself; only the voice needs a fresh one.
      if (this.phase === 'idle' && which === 'voice') {
        this.brainInfo = null
        this.brain.stop()
        this.later(() => { if (this.phase === 'idle' && !this.brain.running()) this.brain.start() }, 2000)
      }
    }
    this.changed()
  }

  /** Keeps a setting through the brain already running (Hermes loaded: about 10 ms), else, or after 5 s without an
   * answer (a brain from before this version), through `hermes talaria choose`. */
  async saveChoice (fields, args, input) {
    const viaHermes = async () => { try { return await this.hermes.choose(...(input ? [args, input] : [args])) } catch (e) { return null } }
    if (!this.brainInfo || !this.brain.running()) return viaHermes()
    this.chooseRef = (this.chooseRef || 0) + 1
    const ref = this.chooseRef
    this.chooseWaiters = this.chooseWaiters || new Map()
    const answer = await new Promise(resolve => {
      this.chooseWaiters.set(ref, resolve)
      this.brain.send({ type: 'choose', ref, ...fields })
      this.later(() => { if (this.chooseWaiters.delete(ref)) resolve(undefined) }, 'protect' in fields ? 30000 : 5000)  // it may have to list the installed apps
    })
    return answer === undefined ? viaHermes() : answer
  }

  /** A colour shows at once; Hermes keeps it in the background, the last one picked winning. Refused, the one kept comes back. */
  async pickColor (value) {
    let kept = this.about.color || 'theme'
    this.colorError = ''
    this.showColor(value)
    this.colorWanted = value
    if (this.colorSaving) return
    this.colorSaving = true
    while (this.colorWanted) {
      const next = this.colorWanted
      this.colorWanted = null
      const answer = await this.saveChoice({ color: next }, ['--color', next])
      if (answer && answer.ok) kept = next
      else if (!this.colorWanted) {
        this.colorError = (answer && answer.error) || L('choiceLost')
        this.showColor(kept)
      }
    }
    this.colorSaving = false
  }

  showColor (value) {
    this.about = { ...this.about, color: value === 'theme' ? '' : value }
    this.ui.overlay('color', { value: this.about.color })
    this.changed()
  }

  // ── State for the page and the capsule ───────────────────────────────────

  snapshot () {
    const you = this.last('you', this.turn)
    const said = this.last('talaria', this.turn)
    const actions = this.items.filter(item => item.turn === this.turn && item.kind === 'action')
    const action = actions.findLast(item => item.started) || actions[0]
    const cut = this.active ? this.cut : '', mic = this.mic && !this.rests && !this.writing
    return {
      running: true, mode: this.mode, phase: this.phase, status: this.reconnecting ? L('reconnecting') : cut || this.status, mic,
      you: this.waiting || (you ? you.text : ''), said: said ? said.text : '', note: '', action: this.active && action ? action.text : '',
      model: 'gpt-live', engine: this.engine, local_state: this.localState || 'idle', local_push_to_talk: Boolean(!this.quiet && this.engine === 'local' && this.localPushToTalk),
      turn: this.turn, confirm_seconds: 3, version: this.version, platform: process.platform, shortcut: this.shortcut, behind_shortcut: this.behindShortcut,
      form: this.form(), writing: this.writing, quiet: this.quiet, busy: Boolean(this.active), speaks: this.speakingUntil === Infinity, agent: this.agentRuns, reconnecting: this.reconnecting, cut: Boolean(cut),
      problem: this.problem, hello: this.hello, keys: this.keys, behind_keys: this.behindKeys, shortcuts: this.shortcuts,
      items: this.items.slice(-120), brain: this.about, choosing: this.choosing, choice: this.choice, choice_error: this.choiceError, color_error: this.colorError,
      plan: this.plan.stages.map(s => ({ ...s })), why: this.plan.why, stage_names: L('stages'),
      choices: this.choices.map(c => ({ ...c })), question: this.question, choices_cards: asCards(this.choices), choice_hint: L(mic ? 'choiceHint' : 'choiceClick'),
      ...(this.startedAt ? { started_at: this.startedAt } : {}),
      ...(this.countdown ? { countdown: this.shownCountdown() } : {})
    }
  }

  shownCountdown () {
    const { text, left, total, ask, control } = this.countdown, long = (text + control).length > 80 || /\n/.test(control)   // the window grows
    return { text, left, total, ...(ask ? { ask, control, ...(long ? { long } : {}), yes: L('yes'), no: L('no') } : {}) }
  }

  /** 'sphere' when the session listens and there is nothing left to read; 'open' otherwise. */
  form () {
    if (!this.folds || this.phase !== 'live' || this.active || this.countdown || this.choices.length || this.problem || !this.mic || this.rests || this.writing) return 'open'
    if (this.engine === 'local' && (this.localState === 'recording' || this.localState === 'transcribing')) return 'open'
    if (this.reconnecting) return 'open'
    if (!this.items.length) return 'sphere'
    if (this.asking()) return 'open'
    return this.clock() - this.shownAt >= this.readMs() ? 'sphere' : 'open'
  }

  readMs () {
    const last = this.items[this.items.length - 1]
    const length = last ? last.text.length : 0
    return Math.min(READ_MAX_S, Math.max(READ_MIN_S, length / READ_CHARS_PER_S)) * 1000
  }

  /** The reading time starts again whenever the last words change (a new item, or words still coming), and when a
   * task, a confirmation or choices that held the capsule open go away, as whenQuiet does on the Mac. */
  watchFold () {
    const last = this.items[this.items.length - 1]
    const held = Boolean(this.active || this.countdown || this.choices.length)
    const seen = `${last ? last.id : 0}:${last ? last.text.length : 0}:${held}`
    if (seen === this.foldSeen) return
    this.foldSeen = seen
    this.shownAt = this.clock()
    const watch = this.foldWatch = {}
    this.later(() => { if (this.foldWatch === watch && this.form() === 'sphere') this.ui.changed() }, this.readMs() + 20)
  }

  changed () { this.watchFold(); this.ui.changed() }
}

module.exports = { Session, SETTLE_MS }
