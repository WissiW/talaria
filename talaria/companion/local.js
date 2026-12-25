'use strict'
// 100% open-source local voice capture (16 kHz mono WAV in memory) and optional open-source WAV playback.
// Zero cloud voice connections, zero proprietary OS speechSynthesis, monotonic seq & generation teardown safety.
const LocalVoice = (() => {
  const TARGET_RATE = 16000
  const MAX_SECONDS = 30
  const VAD_THRESHOLD = 0.018
  const VAD_SILENCE_MS = 650
  const COOLDOWN_MS = 300

  let seq = 0
  let playSeq = 0
  let sessionGen = 0
  let captureEpoch = 0
  let takeSeq = 0
  let takeStartedAt = 0
  let closing = false
  let active = false
  let muted = false
  let state = 'idle'          // idle | listening | recording | transcribing | speaking | cooldown
  let pushToTalk = true
  let pinnedLang = ''
  let mic = null
  let ctx = null
  let analyser = null
  let levelBuf = null
  let workNode = null
  let playSource = null
  let chunks = []
  let totalSamples = 0
  let preRoll = []
  let speechSeen = false
  let silenceMs = 0
  let cooldownTimer = null

  const send = (channel, payload) => window.talaria.send(channel, payload)

  function stopTracks (stream) {
    if (!stream) return
    for (const t of stream.getTracks()) {
      try { t.stop() } catch (e) {}
    }
  }

  function setState (next, extra = null) {
    if (state === next && !extra) return
    state = next
    send('local:state', { state, gen: sessionGen, epoch: captureEpoch, ...(extra || {}) })
  }

  function downsampleTo16k (floatBuffers, total, inRate) {
    if (!total) return new Int16Array(0)
    const merged = new Float32Array(total)
    let offset = 0
    for (const buf of floatBuffers) { merged.set(buf, offset); offset += buf.length }
    if (inRate === TARGET_RATE) {
      const out = new Int16Array(merged.length)
      for (let i = 0; i < merged.length; i++) out[i] = Math.max(-1, Math.min(1, merged[i])) * 0x7fff
      return out
    }
    const ratio = inRate / TARGET_RATE
    const outLen = Math.max(1, Math.floor(merged.length / ratio))
    const out = new Int16Array(outLen)
    for (let i = 0; i < outLen; i++) {
      const pos = i * ratio
      const idx = Math.floor(pos)
      const frac = pos - idx
      const s0 = merged[idx] || 0
      const s1 = merged[Math.min(idx + 1, merged.length - 1)] || s0
      const sample = s0 + (s1 - s0) * frac
      out[i] = Math.max(-1, Math.min(1, sample)) * 0x7fff
    }
    return out
  }

  function encodeWavBase64 (pcm16) {
    const dataBytes = pcm16.length * 2
    const buf = new ArrayBuffer(44 + dataBytes)
    const view = new DataView(buf)
    const writeStr = (off, s) => { for (let i = 0; i < s.length; i++) view.setUint8(off + i, s.charCodeAt(i)) }
    writeStr(0, 'RIFF')
    view.setUint32(4, 36 + dataBytes, true)
    writeStr(8, 'WAVE')
    writeStr(12, 'fmt ')
    view.setUint32(16, 16, true)
    view.setUint16(20, 1, true)
    view.setUint16(22, 1, true)
    view.setUint32(24, TARGET_RATE, true)
    view.setUint32(28, TARGET_RATE * 2, true)
    view.setUint16(32, 2, true)
    view.setUint16(34, 16, true)
    writeStr(36, 'data')
    view.setUint32(40, dataBytes, true)
    for (let i = 0; i < pcm16.length; i++) view.setInt16(44 + i * 2, pcm16[i], true)
    const bytes = new Uint8Array(buf)
    let bin = ''
    for (let i = 0; i < bytes.length; i += 0x8000) {
      bin += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000))
    }
    return btoa(bin)
  }

  function resetCapture () {
    chunks = []
    totalSamples = 0
    preRoll = []
    speechSeen = false
    silenceMs = 0
    takeStartedAt = 0
  }

  function flushRecording (mySeq) {
    if (closing || mySeq !== seq) { resetCapture(); return }
    if (!totalSamples || (muted && !pushToTalk)) {
      resetCapture()
      if (state === 'recording') setState('listening')
      return
    }
    const rate = (ctx && ctx.sampleRate) || TARGET_RATE
    const startedAt = takeStartedAt || Math.max(0, Date.now() - Math.round((totalSamples * 1000) / rate))
    const epoch = captureEpoch
    const pcm = downsampleTo16k(chunks, totalSamples, rate)
    resetCapture()
    if (pcm.length < TARGET_RATE * 0.25) {
      setState('listening')
      return
    }
    setState('transcribing')
    send('local:audio', { audio: encodeWavBase64(pcm), lang: pinnedLang, gen: sessionGen, epoch, take: ++takeSeq, startedAt })
  }

  function stopPlayback () {
    playSeq += 1
    if (playSource) {
      const s = playSource
      playSource = null
      s.onended = null
      try { s.stop() } catch (e) {}
    }
    if (cooldownTimer) { clearTimeout(cooldownTimer); cooldownTimer = null }
  }

  function cleanupAudio () {
    try { if (workNode) workNode.disconnect() } catch (e) {}
    stopTracks(mic)
    try { if (ctx) ctx.close() } catch (e) {}
    mic = null; ctx = null; analyser = null; levelBuf = null; workNode = null
  }

  async function start (opts = {}) {
    const mySeq = ++seq
    sessionGen = Number(opts.gen || mySeq)
    captureEpoch = 0
    closing = false
    active = true
    muted = opts.mic === false
    pushToTalk = opts.pushToTalk !== false
    pinnedLang = String(opts.lang || '')
    resetCapture()
    stopPlayback()
    cleanupAudio()
    let acquired = null
    try {
      acquired = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 }
      })
      if (closing || mySeq !== seq) { stopTracks(acquired); return }
      mic = acquired
      mic.getAudioTracks().forEach(t => {
        t.enabled = pushToTalk ? true : !muted
        t.addEventListener('ended', () => {
          if (!closing && mySeq === seq && active) send('local:error', { error: 'microphone lost', gen: sessionGen })
        })
      })
      if (!ctx) ctx = new AudioContext()
      if (ctx.state === 'suspended') ctx.resume().catch(() => {})
      const source = ctx.createMediaStreamSource(mic)
      analyser = ctx.createAnalyser()
      analyser.fftSize = 512
      levelBuf = new Float32Array(analyser.fftSize)
      source.connect(analyser)
      workNode = ctx.createScriptProcessor(2048, 1, 1)
      const maxSamples = (ctx.sampleRate || 48000) * MAX_SECONDS
      workNode.onaudioprocess = e => {
        if (e.outputBuffer && e.outputBuffer.getChannelData) e.outputBuffer.getChannelData(0).fill(0)
        if (closing || mySeq !== seq || !active) return
        if (state === 'transcribing' || state === 'speaking' || state === 'cooldown') return
        if (pushToTalk) {
          if (state !== 'recording') return
          const input = e.inputBuffer.getChannelData(0)
          const copy = new Float32Array(input.length)
          copy.set(input)
          chunks.push(copy)
          totalSamples += copy.length
          if (totalSamples >= maxSamples) flushRecording(mySeq)
          return
        }
        if (muted) return
        const input = e.inputBuffer.getChannelData(0)
        const copy = new Float32Array(input.length)
        copy.set(input)
        let sum = 0
        for (let i = 0; i < copy.length; i++) sum += copy[i] * copy[i]
        const rms = Math.sqrt(sum / copy.length)
        const frameMs = (copy.length * 1000) / (ctx.sampleRate || 48000)
        if (!speechSeen) {
          preRoll.push(copy)
          if (preRoll.length > 8) preRoll.shift()
          if (rms >= VAD_THRESHOLD) {
            speechSeen = true
            silenceMs = 0
            chunks = preRoll.slice()
            preRoll = []
            totalSamples = chunks.reduce((a, b) => a + b.length, 0)
            const preRollMs = Math.round((totalSamples * 1000) / (ctx.sampleRate || 48000))
            takeStartedAt = Math.max(0, Date.now() - preRollMs)
            setState('recording', { startedAt: takeStartedAt })
          }
          return
        }
        chunks.push(copy)
        totalSamples += copy.length
        if (rms < VAD_THRESHOLD) silenceMs += frameMs
        else silenceMs = 0
        if (silenceMs >= VAD_SILENCE_MS || totalSamples >= maxSamples) flushRecording(mySeq)
      }
      source.connect(workNode)
      workNode.connect(ctx.destination)
      if (state !== 'recording') setState('listening')
    } catch (e) {
      if (acquired && acquired !== mic) stopTracks(acquired)
      if (closing || mySeq !== seq) return
      cleanupAudio()
      send('local:error', { error: String((e && e.message) || e), gen: sessionGen })
    }
  }

  function record (on) {
    if (!active || closing) return
    const mySeq = seq
    if (on) {
      if (state === 'transcribing') return
      stopPlayback()
      resetCapture()
      if (mic) mic.getAudioTracks().forEach(t => { t.enabled = true })
      takeStartedAt = Date.now()
      setState('recording', { startedAt: takeStartedAt })
    } else if (state === 'recording') {
      flushRecording(mySeq)
    }
  }

  function discard (epoch) {
    if (epoch !== undefined && epoch !== null && Number.isFinite(Number(epoch))) {
      captureEpoch = Math.max(captureEpoch, Number(epoch))
    } else {
      captureEpoch += 1
    }
    stopPlayback()
    resetCapture()
    if (active && !closing) setState('listening')
  }

  async function play (audioB64) {
    const mySeq = seq
    if (!audioB64 || !active || closing) return
    stopPlayback()
    resetCapture()
    const myPlay = playSeq
    setState('speaking')
    try {
      const bin = atob(audioB64)
      const bytes = new Uint8Array(bin.length)
      for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i)
      if (!ctx) ctx = new AudioContext()
      const myCtx = ctx
      if (myCtx.state === 'suspended') await myCtx.resume()
      if (closing || mySeq !== seq || myPlay !== playSeq || ctx !== myCtx) return
      const decoded = await myCtx.decodeAudioData(bytes.buffer)
      if (closing || mySeq !== seq || myPlay !== playSeq || ctx !== myCtx) return
      const src = myCtx.createBufferSource()
      src.buffer = decoded
      if (analyser) src.connect(analyser)
      src.connect(myCtx.destination)
      playSource = src
      src.onended = () => {
        if (playSource !== src || closing || mySeq !== seq || myPlay !== playSeq) return
        playSource = null
        setState('cooldown')
        cooldownTimer = setTimeout(() => {
          cooldownTimer = null
          if (!closing && mySeq === seq && myPlay === playSeq && state === 'cooldown') setState('listening')
        }, COOLDOWN_MS)
      }
      src.start(0)
    } catch (e) {
      if (!closing && mySeq === seq && myPlay === playSeq) setState('listening')
    }
  }

  function ready () {
    if (active && !closing && state === 'transcribing') setState('listening')
  }

  function mute (isMuted) {
    muted = Boolean(isMuted)
    if (mic) mic.getAudioTracks().forEach(t => { t.enabled = !muted })
    if (muted && !pushToTalk) {
      resetCapture()
      if (state === 'recording') setState('listening')
    }
  }

  function close () {
    seq += 1
    closing = true
    active = false
    muted = false
    stopPlayback()
    resetCapture()
    cleanupAudio()
    state = 'idle'
  }

  function level () {
    if (!analyser || !levelBuf || !active) return 0
    analyser.getFloatTimeDomainData(levelBuf)
    let sum = 0
    for (let i = 0; i < levelBuf.length; i++) sum += levelBuf[i] * levelBuf[i]
    return Math.min(1, Math.sqrt(sum / levelBuf.length) * 6)
  }

  window.talaria.on('local:start', opts => { void start(opts || {}) })
  window.talaria.on('local:record', on => record(Boolean(on)))
  window.talaria.on('local:play', audio => { void play(audio) })
  window.talaria.on('local:ready', () => ready())
  window.talaria.on('local:discard', epoch => discard(epoch))
  window.talaria.on('local:mute', on => mute(on))
  window.talaria.on('local:close', () => close())

  return { level, state: () => state }
})()
