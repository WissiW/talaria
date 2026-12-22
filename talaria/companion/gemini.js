'use strict'
// Gemini Live over a WebSocket, as in the Mac app: the microphone in (16 kHz PCM), the voice out (24 kHz PCM), the
// transcripts and the tool calls. The single-use token comes from Hermes (`hermes talaria token --hands brain`), with
// the whole setup locked on Google's side: this page never sees a key. Its hands are Talaria's brain.

const Gemini = (() => {
  let ws = null
  let ready = false
  let closing = false
  let seq = 0
  let mic = null
  let input = null
  let output = null
  let playAt = 0
  let playing = []
  let muted = false
  let handle = ''
  const send = (channel, payload) => window.talaria.send(channel, payload)
  const event = (type, extra) => send('voice:event', { type, ...(extra || {}) })

  function base64 (bytes) {
    let text = ''
    for (let i = 0; i < bytes.length; i += 0x8000) text += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000))
    return btoa(text)
  }

  function out (object) { if (ws && ws.readyState === 1) ws.send(JSON.stringify(object)) }

  function stopTracks (stream) {
    if (!stream) return
    for (const t of stream.getTracks()) {
      try { t.stop() } catch (e) {}
    }
  }

  async function openMic (mySeq) {
    if (mic) return true
    const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 } })
    if (closing || mySeq !== seq) { stopTracks(stream); return false }
    mic = stream
    mic.getAudioTracks().forEach(t => { t.onended = () => { if (mic === stream) send('voice:closed', 'mic-gone') } })  // the headset taken off
    input = new AudioContext({ sampleRate: 16000 })
    const source = input.createMediaStreamSource(mic)
    const tap = input.createScriptProcessor(2048, 1, 1)
    tap.onaudioprocess = e => {
      if (!ready || muted) return
      const samples = e.inputBuffer.getChannelData(0)
      const pcm = new Int16Array(samples.length)
      for (let i = 0; i < samples.length; i++) pcm[i] = Math.max(-1, Math.min(1, samples[i])) * 0x7fff
      out({ realtimeInput: { audio: { data: base64(new Uint8Array(pcm.buffer)), mimeType: 'audio/pcm;rate=16000' } } })
    }
    source.connect(tap)
    tap.connect(input.destination)
    return true
  }

  function play (b64) {
    if (!output) output = new AudioContext({ sampleRate: 24000 })
    const raw = atob(b64)
    const pcm = new Int16Array(raw.length >> 1)
    for (let i = 0; i < pcm.length; i++) pcm[i] = (raw.charCodeAt(2 * i) | (raw.charCodeAt(2 * i + 1) << 8)) << 16 >> 16
    const buffer = output.createBuffer(1, pcm.length, 24000)
    const channel = buffer.getChannelData(0)
    for (let i = 0; i < pcm.length; i++) channel[i] = pcm[i] / 0x8000
    const node = output.createBufferSource()
    node.buffer = buffer
    node.connect(output.destination)
    playAt = Math.max(playAt, output.currentTime + 0.02)
    node.start(playAt)
    playAt += buffer.duration
    playing.push(node)
    node.onended = () => { playing = playing.filter(n => n !== node) }
  }

  function silence () {
    for (const node of playing) { try { node.stop() } catch (e) {} }
    playing = []
    playAt = 0
  }

  function receive (data) {
    let frame = null
    try { frame = JSON.parse(typeof data === 'string' ? data : new TextDecoder().decode(data)) } catch (e) { return }
    if (frame.setupComplete !== undefined && !ready) { ready = true; event('session.started') }
    const update = frame.sessionResumptionUpdate
    if (update && update.resumable && update.newHandle) handle = update.newHandle
    if (frame.goAway) send('voice:event', { type: 'gemini.renew', handle })
    const calls = frame.toolCall && frame.toolCall.functionCalls
    if (calls) for (const call of calls) event('gemini.call', { id: call.id, name: call.name, args: call.args || {} })
    const content = frame.serverContent
    if (!content) return
    if (content.interrupted) silence()
    if (content.inputTranscription && content.inputTranscription.text) event('session.input_transcript.delta', { delta: content.inputTranscription.text })
    const parts = content.modelTurn && content.modelTurn.parts
    if (parts) for (const part of parts) {
      const inline = part.inlineData
      if (inline && String(inline.mimeType || '').startsWith('audio/pcm') && inline.data) play(inline.data)
    }
    if (content.outputTranscription && content.outputTranscription.text) event('session.output_transcript.delta', { delta: content.outputTranscription.text })
  }

  async function start ({ ticket, mic: withMic }) {
    const mySeq = ++seq
    closing = false
    ready = false
    muted = withMic === false
    try {
      if (ws) { const old = ws; ws = null; try { old.close() } catch (e) {} }
      if (!(await openMic(mySeq)) || closing || mySeq !== seq) return
      const socket = new WebSocket(`${ticket.ws_url}?access_token=${encodeURIComponent(ticket.token)}`)
      ws = socket
      socket.onopen = () => {
        if (socket !== ws || closing) return
        const model = String(ticket.model || '')
        socket.send(JSON.stringify({ setup: { model: model.startsWith('models/') ? model : `models/${model}` } }))
      }
      socket.onmessage = e => {
        if (socket !== ws) return
        if (e.data instanceof Blob) e.data.arrayBuffer().then(receive)
        else receive(e.data)
      }
      socket.onclose = e => {
        if (socket !== ws || closing) return
        ready = false
        send('voice:closed', e.reason ? `Gemini Live (${e.reason})` : '')
      }
    } catch (e) {
      if (!closing && mySeq === seq) send('voice:error', String((e && e.message) || e))
    }
  }

  function respond ({ id, name, text }) {
    out({ toolResponse: { functionResponses: [{ id, name, response: { result: String(text || '') } }] } })
  }

  /** Words for the voice to say: given as a note it reads aloud in its own words, or `exact` for a question to the user. */
  function speak ({ text, exact }) {
    const clean = String(text || '').trim()
    if (clean) out({ realtimeInput: { text: `(Talaria, not the user) ${exact ? 'Say exactly this, nothing else' : 'Tell the user, briefly'}: ${clean}` } })
  }

  function note ({ text }) {
    out({ clientContent: { turnComplete: false, turns: [{ role: 'user', parts: [{ text: String(text || '').slice(0, 900) }] }] } })
  }

  function mute (value) { muted = Boolean(value) }

  function close () {
    seq += 1
    closing = true
    ready = false
    silence()
    try { if (ws) ws.close() } catch (e) {}
    stopTracks(mic)
    try { if (input) input.close() } catch (e) {}
    ws = null; mic = null; input = null; handle = ''
  }

  return { start, respond, speak, note, mute, close }
})()

window.talaria.on('gemini:start', payload => Gemini.start(payload))
window.talaria.on('gemini:respond', payload => Gemini.respond(payload))
window.talaria.on('gemini:speak', payload => Gemini.speak(payload))
window.talaria.on('gemini:note', payload => Gemini.note(payload))
window.talaria.on('gemini:mute', muted => Gemini.mute(muted))
window.talaria.on('gemini:close', () => Gemini.close())
