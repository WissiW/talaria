'use strict'
// The Mac's voice page (the script inside GPTLive.swift), with a stand-in microphone: what is cut must stay cut.
const test = require('node:test')
const assert = require('node:assert')
const fs = require('node:fs')
const path = require('node:path')
const vm = require('node:vm')

function voicePage () {
  const source = fs.readFileSync(path.join(__dirname, '..', '..', 'app', 'Sources', 'TalariaLive', 'GPTLive.swift'), 'utf8')
  const track = { enabled: true, stop () {} }
  const sent = []   // what the track let through when it joined the call
  let grant
  class Call {
    constructor () { this.iceGatheringState = 'complete' }
    addTrack (t) { sent.push(t.enabled) }
    createDataChannel () { return {} }
    async createOffer () { return {} }
    async setLocalDescription () { this.localDescription = { sdp: '' } }
    close () {}
  }
  const page = vm.createContext({
    window: { webkit: { messageHandlers: { talaria: { postMessage () {} } } } },
    document: { getElementById: () => ({ play: async () => {} }) },
    navigator: { mediaDevices: { getUserMedia: () => new Promise(resolve => { grant = () => resolve({ getAudioTracks: () => [track], getTracks: () => [track] }) }) } },
    RTCPeerConnection: Call, MediaStream: class {}, setInterval () {}, setTimeout, clearTimeout
  })
  vm.runInContext(source.split('<script>')[1].split('</script>')[0], page)
  return { track, sent, run: js => vm.runInContext(js, page), open: async () => { grant(); await new Promise(resolve => setTimeout(resolve, 5)) } }
}

test('Mac: a microphone cut before the call opens never reaches it', async () => {
  const page = voicePage()
  page.run('setMuted(true); startCall(true, true)')
  await page.open()
  assert.deepStrictEqual([page.track.enabled, page.sent], [false, [false]])
  page.run('setMuted(false)')
  assert.strictEqual(page.track.enabled, true)
})

test('Mac: a microphone cut while macOS is still opening it stays cut', async () => {
  const page = voicePage()
  page.run('startCall(true, true); setMuted(true)')
  await page.open()
  assert.deepStrictEqual([page.track.enabled, page.sent], [false, [false]])
})

test('Mac: a microphone nobody cut is heard', async () => {
  const page = voicePage()
  page.run('setMuted(false); startCall(true, true)')
  await page.open()
  assert.deepStrictEqual([page.track.enabled, page.sent], [true, [true]])
})
