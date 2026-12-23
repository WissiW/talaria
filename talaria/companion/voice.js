'use strict'
// GPT-Live over WebRTC, as in the Mac app and in Hermes's own desktop app: the microphone in and the voice out
// (with Chromium's echo cancellation), the `oai-events` data channel for the session's events. Hermes opens the
// session on the user's account; this page only ever holds the WebRTC answer.

const Voice = (() => {
  let pc = null
  let dc = null
  let mic = null
  let closing = false
  let seq = 0
  let count = 0
  let ctx = null
  let micMeter = null
  let voiceMeter = null
  let drops = 0       // brief drops of the connection: each gets its own 5 s

  /** An analyser on a stream: how loud it is, for the sphere. */
  function meter (stream) {
    try {
      if (!ctx) ctx = new AudioContext()
      if (ctx.state !== 'running') ctx.resume().catch(() => {})
      const a = ctx.createAnalyser()
      a.fftSize = 512
      ctx.createMediaStreamSource(stream).connect(a)
      return a
    } catch (e) { return null }
  }

  function rms (a) {
    if (!a) return 0
    const d = new Float32Array(a.fftSize)
    a.getFloatTimeDomainData(d)
    let s = 0
    for (let i = 0; i < d.length; i += 2) s += d[i] * d[i]
    return Math.sqrt(s / (d.length / 2))
  }

  /** The louder of the user and the voice, 0-1. */
  function level () { return pc ? Math.max(rms(micMeter), rms(voiceMeter)) : 0 }

  const send = (channel, payload) => window.talaria.send(channel, payload)

  function stopTracks (stream) {
    if (!stream) return
    for (const t of stream.getTracks()) {
      try { t.stop() } catch (e) {}
    }
  }

  async function start (withMic) {
    const mySeq = ++seq
    closing = false
    let mine = null
    const stale = () => closing || mySeq !== seq || pc !== mine
    try {
      mine = new RTCPeerConnection()
      pc = mine
      dc = null
      mic = null
      micMeter = null
      const audio = document.getElementById('voice')
      mine.ontrack = e => {
        if (stale()) return
        const stream = new MediaStream([e.track])
        audio.srcObject = stream
        audio.play().catch(() => {})
        voiceMeter = meter(stream)
      }
      mine.onconnectionstatechange = () => {
        if (closing || pc !== mine) return
        if (mine.connectionState === 'failed') { send('voice:closed', ''); return }
        // A brief drop (Wi-Fi changing) often comes back by itself: « Reconnexion… », and 5 s from this very drop
        // before ending the session (a second drop starts its own 5 s).
        if (mine.connectionState === 'disconnected') {
          const drop = ++drops
          send('voice:reconnecting', true)
          setTimeout(() => {
            if (!closing && pc === mine && drop === drops && mine.connectionState !== 'connected') send('voice:closed', '')
          }, 5000)
        }
        if (mine.connectionState === 'connected' && drops) send('voice:reconnecting', false)
      }
      const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } })
      if (stale()) { stopTracks(stream); return }
      mic = stream
      mic.getAudioTracks().forEach(t => {
        t.enabled = withMic !== false
        t.onended = () => { if (!stale()) send('voice:closed', 'mic-gone') }  // the headset taken off; never after our own stop()
        mine.addTrack(t, mic)
      })
      micMeter = meter(mic)
      dc = mine.createDataChannel('oai-events')
      dc.onmessage = e => {
        let event = null
        try { event = JSON.parse(String(e.data)) } catch (err) { return }
        if (event && event.type === 'error') {
          const error = event.error || {}
          if (error.code !== 'context_injection_incomplete') send('voice:error', error.message || 'GPT-Live error')
          return
        }
        if (event && typeof event.type === 'string') send('voice:event', event)
      }
      const channel = dc
      dc.onclose = () => { if (!closing && dc === channel) send('voice:closed', '') }   // an old session's channel says nothing
      const offer = await mine.createOffer()
      if (stale()) return
      await mine.setLocalDescription(offer)
      if (stale()) return
      await new Promise(resolve => {
        if (mine.iceGatheringState === 'complete') return resolve()
        const t = setTimeout(resolve, 3000)
        mine.addEventListener('icegatheringstatechange', () => { if (mine.iceGatheringState === 'complete') { clearTimeout(t); resolve() } })
      })
      if (stale()) return
      if (!mine.localDescription.sdp.includes('a=candidate:')) {
        send('voice:error', 'no-route')
        return
      }
      send('voice:offer', mine.localDescription.sdp)
    } catch (e) {
      if (!stale()) send('voice:error', /^Not(Allowed|Found|Readable)Error$/.test((e && e.name) || '') ? 'no-mic' : String((e && e.message) || e))
    }
  }

  async function answer (sdp) {
    try { await pc.setRemoteDescription({ type: 'answer', sdp }) } catch (e) { send('voice:error', String((e && e.message) || e)) }
  }

  function event (body) {
    if (dc && dc.readyState === 'open') { dc.send(JSON.stringify(body)); return true }
    return false
  }

  function chunks (text, limit) {
    if (text.length <= limit) return [text]
    const pieces = []
    let current = ''
    for (const word of text.split(' ')) {
      if (current.length + word.length + 1 > limit && current) { pieces.push(current); current = '' }
      current += (current ? ' ' : '') + word
    }
    if (current) pieces.push(current)
    return pieces
  }

  function speak ({ text, delegation }) {
    const clean = String(text || '').trim()
    if (!clean) return
    for (const chunk of chunks(clean, 900)) {
      count += 1
      event({ type: 'session.commentary.append', content: chunk, delegation_id: delegation || null, event_id: `talaria_say_${count}` })
    }
  }

  function note ({ text, delegation }) {
    count += 1
    event({ type: 'session.thinking.append', content: String(text || '').slice(0, 900), delegation_id: delegation || null, event_id: `talaria_think_${count}` })
  }

  /** Said to the voice before anything else: it started with Hermes's own instructions. */
  function instruct (parts) {
    for (const content of parts) {
      count += 1
      event({ type: 'session.instructions.append', content, delegation_id: null, event_id: `talaria_rules_${count}` })
    }
  }

  function mute (muted) { if (mic) mic.getAudioTracks().forEach(t => { t.enabled = !muted }) }

  function close () {
    seq += 1
    if (!pc) return
    closing = true
    event({ type: 'session.close' })
    // What this session opened is closed a moment later (its last words leave first); a session started meanwhile
    // keeps its own.
    const old = { pc, mic, ctx }
    setTimeout(() => {
      stopTracks(old.mic)
      try { if (old.pc) old.pc.close() } catch (e) {}
      if (pc !== old.pc) return
      try { if (old.ctx) old.ctx.close() } catch (e) {}
      pc = null; dc = null; mic = null; ctx = null; micMeter = null; voiceMeter = null
    }, 1200)
  }

  return { start, answer, instruct, speak, note, mute, close, level }
})()

window.talaria.on('voice:start', ({ mic }) => Voice.start(mic))
window.talaria.on('voice:answer', sdp => Voice.answer(sdp))
window.talaria.on('voice:instruct', parts => Voice.instruct(parts))
window.talaria.on('voice:speak', payload => Voice.speak(payload))
window.talaria.on('voice:note', payload => Voice.note(payload))
window.talaria.on('voice:mute', muted => Voice.mute(muted))
window.talaria.on('voice:close', () => Voice.close())
