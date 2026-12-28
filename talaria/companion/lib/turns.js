'use strict'
// « Chacun son tour »: a voice for whoever has no live one. The microphone opens for one sentence, Hermes writes it down (`hear`)
// and says the answers (`say`), with what is set there. When it listens and when it speaks is decided here, as in Turns.swift with
// the same numbers; the capsule's page (turns.js) records, measures and plays. No Electron here, as in session.js.

const { L } = require('./words')

const LOOK_MS = 100
const OPENING_MS = 600   // the sound of a session opening
const AFTER_MS = 300     // the end of its own voice, or a click
const THEIRS_MS = 1000   // otherwise the microphone opens once it has been theirs to speak this long
const BEGIN_MS = 10000   // nobody speaks by then: the microphone rests
const PAUSE_MS = 1200    // their sentence is over
const MOST_MS = 60000
const SOUND_MS = 20000   // no sound by then: none will come
const FIRST_MS = 90000   // the first of a session: Hermes may be downloading what speaks
const ROOM_MS = 3000     // how loud the room is: the quietest of these
const QUIET = 0.015      // never a voice under it
const LOUD = 3           // a voice: this many times the room
const FAR = 4            // this many times lower than theirs: somebody else, further away

class Turns {
  constructor ({ brain, page, session, clock = Date.now, later = setTimeout }) {
    this.brain = brain       // { send(message) }
    this.page = page         // (channel, payload): to the capsule's page
    this.session = session   // yours(), and what a voice tells it: onVoiceReady, onTurn(state), onUserText, onDelegation, onVoiceText, voiceFailed
    this.clock = clock
    this.later = later
    this.open = false
    this.count = 0           // never back to 0: a late answer is not taken for another's
    this.doing = ''          // '' | listening | hearing (their sentence is being written down) | saying
    this.queue = []          // to be said
    this.muted = false
  }

  start (mic) {
    Object.assign(this, { open: true, muted: mic === false, doing: '', queue: [], told: false, since: 0, handedAt: 0, patience: FIRST_MS })
    this.soon(OPENING_MS)
    this.watch()
    this.session.onVoiceReady()
  }

  close () {
    this.cut()
    this.open = false
  }

  mute (muted) {
    if (muted && !this.muted) this.cut()
    this.muted = muted
  }

  /** The microphone button: it listens again. */
  listen () { if (this.open) this.soon(AFTER_MS) }

  /** The microphone is due, that long from now if it is theirs to speak. */
  soon (ms) {
    this.owed = true
    this.soonAt = this.clock() + ms
  }

  watch () {
    const watch = this.watching = {}
    this.later(() => {
      if (!this.open || this.watching !== watch) return
      this.look()
      this.watch()
    }, LOOK_MS)
  }

  look () {
    const now = this.clock()
    const about = this.session.yours()
    if (about === null) this.since = 0
    else if (!this.since) this.since = now
    const due = this.soonAt ? now >= this.soonAt : now - Math.max(this.since, this.handedAt) >= THEIRS_MS
    if (now >= this.soonAt) this.soonAt = 0
    if (this.doing === 'saying') {
      if (!this.whole && now - this.soundAt >= this.patience) this.failed()
    } else if (this.doing && about !== this.about) {   // a question came, or something started: these words were not for it
      this.drop()
      this.owed = true
      this.over()
    } else if (this.doing === 'listening') {
      if (this.begunAt) {
        if (now - this.loudAt >= PAUSE_MS || now - this.begunAt >= MOST_MS) this.write()
      } else if (now - this.openedAt >= BEGIN_MS) {
        this.drop()
        this.rest()
      }
    } else if (!this.doing && this.owed && !this.muted && about !== null && due) this.record(about)
  }

  /** What it was doing is over: what waits is said. */
  over (state = 'waits') {
    this.doing = ''
    if (this.queue.length) this.say()
    else this.session.onTurn(state)
  }

  /** Nobody spoke. */
  rest () {
    this.owed = false
    this.over('rests')
  }

  // ── Their sentence ────────────────────────────────────────────────────────

  /** `about`: the question it is for, 0 for none. `openedAt`: since when they are waited for. */
  record (about, openedAt = this.clock()) {
    Object.assign(this, { doing: 'listening', id: `hear-${++this.count}`, about, openedAt, begunAt: 0, loudAt: 0, loud: false, theirs: 0, room: [], sent: false })
    this.page('turns:listen', this.id)
    this.session.onTurn('listens')
  }

  onLevel (level) {
    if (this.doing !== 'listening' || (!level && !this.room.length)) return   // exactly nothing: the microphone is starting
    const now = this.clock()
    if (this.room.length) this.theirs = Math.max(this.theirs, Math.min(level, this.room.at(-1)[1]))   // twice in a row, as below
    this.room = [...this.room.filter(([at]) => now - at < ROOM_MS), [now, level]]
    const loud = level > Math.max(QUIET, LOUD * Math.min(...this.room.map(([, heard]) => heard)), this.theirs / FAR)
    if (loud) this.loudAt = now
    if (loud && this.loud && !this.begunAt) this.begunAt = now   // twice in a row: not a knock
    this.loud = loud
  }

  onMicError (id) {
    if (id !== this.id || !['listening', 'hearing'].includes(this.doing)) return
    this.doing = ''
    this.session.voiceFailed(L('noMic'))
  }

  /** Their sentence is over: Hermes writes it down. */
  write () {
    this.doing = 'hearing'
    this.page('turns:shut', true)
    this.session.onTurn('hears')
  }

  /** Empty: the microphone had not opened yet. */
  onAudio ({ id, audio }) {
    if (this.doing !== 'hearing' || id !== this.id || this.sent) return
    if (!audio) return this.rest()
    this.sent = true
    this.brain.send({ type: 'hear', id, audio, mime: 'audio/webm' })
  }

  drop () {
    if (this.sent) this.brain.send({ type: 'cancel', id: this.id })
    else this.page('turns:shut', false)
  }

  heard (text) {
    if (this.session.yours() !== this.about) {
      this.owed = true
      return this.over()
    }
    if (!text) {   // a cough, a chair: they still have what is left of their ten seconds
      if (this.queue.length || this.clock() - this.openedAt >= BEGIN_MS) return this.rest()
      return this.record(this.about, this.openedAt)
    }
    this.doing = ''
    this.owed = true
    this.handedAt = this.clock()
    this.session.onTurn('waits')
    this.session.onUserText(text)
    this.session.onDelegation(this.id.replace('hear', 'turn'))
    if (!this.doing && this.queue.length) this.say()
  }

  // ── What it says ──────────────────────────────────────────────────────────

  /** On the screen at once; its sound follows if it can. Their sentence is let finish. */
  speak (text) {
    const words = String(text || '').trim()
    if (!this.open || !words) return
    this.session.onVoiceText(words + ' ')
    this.queue.push(words)
    if (this.doing === 'listening' && !this.begunAt) {
      this.drop()
      this.doing = ''
    }
    if (!this.doing) this.say()
    else if (this.doing === 'saying') this.session.onTurn('says')
  }

  say () {
    Object.assign(this, { doing: 'saying', id: `say-${++this.count}`, soundAt: this.clock(), whole: false })
    this.brain.send({ type: 'say', id: this.id, text: this.queue.shift() })
    this.session.onTurn('says')
  }

  /** The page has played all of it; `ok` false: it could not read a file. */
  onPlayed ({ id, ok }) {
    if (this.doing !== 'saying' || id !== this.id) return
    if (ok) this.said()
    else this.failed()
  }

  said () {
    this.soon(AFTER_MS)
    this.over()
  }

  /** No sound: told once, the answers are on the screen. */
  failed () {
    this.brain.send({ type: 'hush' })
    this.page('turns:hush')
    if (!this.told) this.session.onVoiceText(L('noSound') + ' ')
    this.told = true
    this.patience = SOUND_MS
    this.said()
  }

  /** Everything stops, the sound first: nothing waits for the brain. */
  cut () {
    if (!this.open) return
    this.page('turns:hush')
    const { doing } = this
    if (doing === 'saying') this.brain.send({ type: 'hush' })
    else if (doing) this.drop()
    if (doing === 'saying' || this.queue.length) this.owed = true
    Object.assign(this, { doing: '', queue: [], soonAt: 0 })
    if (doing) this.session.onTurn('waits')
  }

  /** True for what answers this voice: the conversation has no use for it. */
  onBrain ({ type, id = '', text, ok, error, ...sound }) {
    if (!/^(hear|say)-/.test(id)) return false
    if (!this.doing || id !== this.id) return true   // cut meanwhile
    if (type === 'heard') this.heard(String(text || '').trim())
    else if (type === 'error') {
      this.doing = ''
      this.session.voiceFailed(L('failed', String(error || '').replace(/\.$/, '')))
    } else if (type === 'sound') {
      this.soundAt = this.clock()
      this.patience = SOUND_MS
      this.page('turns:sound', { type, id, ...sound })
    } else if (type === 'said' && ok) {
      this.whole = true
      this.page('turns:end', id)
    } else if (type === 'said') this.failed()
    return true
  }
}

module.exports = { Turns }
