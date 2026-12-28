'use strict'
// « Chacun son tour »: the microphone for one sentence, how loud it is, and the sound of what is said. When it listens and when it
// speaks is decided by the app (lib/turns.js), never here.

const Turns = (() => {
  let wanted = ''        // the sentence whose sound is still wanted
  let recorder = null
  let ear = null         // how loud they are, while the microphone is open
  let mouth = null       // what is being said: { ctx, meter, at, last, line, unread }
  const send = (channel, payload) => window.talaria.send(channel, payload)

  function meterOf (ctx) {
    const meter = ctx.createAnalyser()
    meter.fftSize = 512
    return meter
  }

  /** As in voice.js. */
  function rms (meter) {
    if (!meter) return 0
    const d = new Float32Array(meter.fftSize)
    meter.getFloatTimeDomainData(d)
    let s = 0
    for (let i = 0; i < d.length; i += 2) s += d[i] * d[i]
    return Math.sqrt(s / (d.length / 2))
  }

  /** The microphone, as the bubble's (top.js), measured ten times a second. */
  async function listen (id) {
    shut(false)
    wanted = id
    let off = () => {}
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      off = () => stream.getTracks().forEach(track => track.stop())
      if (wanted !== id) return off()
      stream.getTracks().forEach(track => { track.onended = () => { if (wanted === id) send('voice:closed', 'mic-gone') } })   // the headset taken off
      const ctx = new AudioContext()
      const meter = ear = meterOf(ctx)
      ctx.createMediaStreamSource(stream).connect(meter)
      const beat = setInterval(() => send('turns:level', rms(meter)), 100)
      off = () => {
        clearInterval(beat)
        if (ear === meter) ear = null
        ctx.close()
        stream.getTracks().forEach(track => track.stop())
      }
      const parts = []
      recorder = new MediaRecorder(stream, { mimeType: 'audio/webm', audioBitsPerSecond: 32000 })
      recorder.ondataavailable = event => parts.push(event.data)
      recorder.onstop = () => {
        off()
        const reader = new FileReader()
        reader.onload = () => { if (wanted === id) send('turns:audio', { id, audio: reader.result.split(',')[1] || '' }) }
        reader.readAsDataURL(new Blob(parts))
      }
      recorder.start()
    } catch (e) {
      off()
      if (wanted === id) send('turns:error', id)
    }
  }

  /** `keep`: its sound goes to the brain. */
  function shut (keep) {
    const id = wanted
    if (!keep || !recorder) wanted = ''
    if (keep && !recorder) send('turns:audio', { id, audio: '' })   // the microphone had not opened yet
    if (recorder && recorder.state !== 'inactive') recorder.stop()
    recorder = null
  }

  function open () {
    const ctx = new AudioContext()
    const meter = meterOf(ctx)
    meter.connect(ctx.destination)
    return { ctx, meter, at: 0, last: null, line: Promise.resolve(), unread: false }
  }

  /** One after the other: a file takes a moment to be read. */
  function sound ({ rate, pcm, file }) {
    const mine = mouth = mouth || open()
    const bytes = Uint8Array.from(atob(file || pcm), c => c.charCodeAt(0))
    mine.line = mine.line.then(async () => {
      if (mouth !== mine) return
      const buffer = file ? await mine.ctx.decodeAudioData(bytes.buffer) : samples(mine.ctx, bytes, rate)
      if (mouth !== mine) return
      const node = mine.last = mine.ctx.createBufferSource()
      node.buffer = buffer
      node.connect(mine.meter)
      mine.at = Math.max(mine.at, mine.ctx.currentTime + 0.02)
      node.start(mine.at)
      mine.at += buffer.duration
    }).catch(() => { mine.unread = true })
  }

  function samples (ctx, bytes, rate) {
    const pcm = new Int16Array(bytes.buffer)
    const buffer = ctx.createBuffer(1, pcm.length, rate)
    const channel = buffer.getChannelData(0)
    for (let i = 0; i < pcm.length; i++) channel[i] = pcm[i] / 0x8000
    return buffer
  }

  /** Nothing more will come. Told once the last sound is over: 2 s late at most, for an output that is stuck or gone. */
  function end (id) {
    const mine = mouth = mouth || open()
    mine.line = mine.line.then(() => {
      const over = () => {
        if (mouth !== mine) return
        mouth = null
        setTimeout(() => mine.ctx.close(), 500)   // the speakers are a little behind
        send('turns:played', { id, ok: !mine.unread })
      }
      if (mine.ctx.currentTime >= mine.at) return over()
      mine.last.onended = over
      setTimeout(over, (mine.at - mine.ctx.currentTime) * 1000 + 2000)
    })
  }

  function hush () {
    if (!mouth) return
    mouth.meter.disconnect()
    mouth.ctx.close()
    mouth = null
  }

  /** The louder of the user and the voice, 0-1. */
  function level () { return Math.max(rms(ear), rms(mouth && mouth.meter)) }

  window.talaria.on('turns:listen', listen)
  window.talaria.on('turns:shut', shut)
  window.talaria.on('turns:sound', sound)
  window.talaria.on('turns:end', end)
  window.talaria.on('turns:hush', hush)

  return { level }
})()
