'use strict'
// The bubble at the top (lib/behind.js): what it says, and the microphone between the two presses.

const [bubble, said, text, yes, no, close] = ['bubble', 'said', 'text', 'yes', 'no', 'close'].map(id => document.getElementById(id))
const send = (channel, payload) => window.talaria.send(channel, payload)
let wanted = ''       // the request whose sound is still wanted
let recorder = null

async function listen (id) {
  shut(false)
  wanted = id
  let off = () => {}
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
    off = () => stream.getTracks().forEach(track => track.stop())
    if (wanted !== id) return off()
    const parts = []
    recorder = new MediaRecorder(stream, { mimeType: 'audio/webm', audioBitsPerSecond: 32000 })
    recorder.ondataavailable = event => parts.push(event.data)
    recorder.onstop = () => {
      off()
      const reader = new FileReader()
      reader.onload = () => { if (wanted === id) send('top:audio', { id, audio: reader.result.split(',')[1] || '' }) }
      reader.readAsDataURL(new Blob(parts))
    }
    recorder.start()
  } catch (e) {
    off()
    if (wanted === id) send('top:error', id)
  }
}

/** `keep`: its sound goes to the brain. */
function shut (keep) {
  const id = wanted
  if (!keep || !recorder) wanted = ''
  if (keep && !recorder) send('top:audio', { id, audio: '' })   // the microphone had not opened yet
  if (recorder && recorder.state !== 'inactive') recorder.stop()
  recorder = null
}

window.talaria.on('top:listen', listen)
window.talaria.on('top:shut', shut)
window.talaria.on('top:state', state => {
  bubble.dataset.phase = state.phase
  said.textContent = state.said
  text.textContent = state.text
  text.scrollTop = 0
  yes.textContent = state.yes
  no.textContent = state.no
  close.title = state.close
  close.setAttribute('aria-label', state.close)
  send('top:size', bubble.offsetHeight)
})

bubble.addEventListener('click', () => send('top:read'))   // a personal answer
yes.addEventListener('click', event => { if (event.detail) send('top:yes') })   // a real click, as in the capsule
no.addEventListener('click', () => send('top:close'))
close.addEventListener('click', () => send('top:close'))
