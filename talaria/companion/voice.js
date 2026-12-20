'use strict'
// GPT-Live over WebRTC, as in the Mac app and in Hermes's own desktop app: the microphone in and the voice out
// (with Chromium's echo cancellation), the `oai-events` data channel for the session's events. Hermes opens the
// session on the user's account; this page only ever holds the WebRTC answer.

const Voice = (() => {
  let pc = null
  let dc = null
  let mic = null
  let closing = false
  let count = 0
  const send = (channel, payload) => window.talaria.send(channel, payload)

  async function start (withMic) {
    closing = false
    try {
      pc = new RTCPeerConnection()
      const audio = document.getElementById('voice')
      pc.ontrack = e => { audio.srcObject = new MediaStream([e.track]); audio.play().catch(() => {}) }
      pc.onconnectionstatechange = () => {
        if (!closing && pc && (pc.connectionState === 'failed' || pc.connectionState === 'disconnected')) send('voice:closed', '')
      }
      mic = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } })
      mic.getAudioTracks().forEach(t => { t.enabled = withMic !== false; pc.addTrack(t, mic) })
      dc = pc.createDataChannel('oai-events')
      dc.onmessage = e => {
        let event = null
        try { event = JSON.parse(String(e.data)) } catch (err) { return }
        if (event && event.type === 'error') {
          const error = event.error || {}
          if (error.code !== 'context_injection_incomplete') send('voice:error', error.message || 'Erreur GPT-Live')
          return
        }
        if (event && typeof event.type === 'string') send('voice:event', event)
      }
      dc.onclose = () => { if (!closing) send('voice:closed', '') }
      const offer = await pc.createOffer()
      await pc.setLocalDescription(offer)
      await new Promise(resolve => {
        if (pc.iceGatheringState === 'complete') return resolve()
        const t = setTimeout(resolve, 3000)
        pc.addEventListener('icegatheringstatechange', () => { if (pc.iceGatheringState === 'complete') { clearTimeout(t); resolve() } })
      })
      if (!pc.localDescription.sdp.includes('a=candidate:')) {
        send('voice:error', 'Aucune route réseau pour la voix.')
        return
      }
      send('voice:offer', pc.localDescription.sdp)
    } catch (e) {
      send('voice:error', String((e && e.message) || e))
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

  function mute (muted) { if (mic) mic.getAudioTracks().forEach(t => { t.enabled = !muted }) }

  function close () {
    if (!pc) return
    closing = true
    event({ type: 'session.close' })
    setTimeout(() => {
      try { if (mic) mic.getTracks().forEach(t => t.stop()); if (pc) pc.close() } catch (e) {}
      pc = null; dc = null; mic = null
    }, 1200)
  }

  return { start, answer, speak, note, mute, close }
})()

window.talaria.on('voice:start', ({ mic }) => Voice.start(mic))
window.talaria.on('voice:answer', sdp => Voice.answer(sdp))
window.talaria.on('voice:speak', payload => Voice.speak(payload))
window.talaria.on('voice:note', payload => Voice.note(payload))
window.talaria.on('voice:mute', muted => Voice.mute(muted))
window.talaria.on('voice:close', () => Voice.close())
