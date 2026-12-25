'use strict'
// The capsule's, the overlay's and the bubble's only way to the app: a few named messages, nothing else.
const { contextBridge, ipcRenderer } = require('electron')

const IN = new Set(['state', 'chime', 'voice:start', 'voice:answer', 'voice:instruct', 'voice:close', 'voice:speak', 'voice:note', 'voice:mute', 'overlay',
  'gemini:start', 'gemini:respond', 'gemini:speak', 'gemini:note', 'gemini:mute', 'gemini:close', 'turns:listen', 'turns:shut', 'turns:sound', 'turns:end', 'turns:hush', 'top:state', 'top:listen', 'top:shut',
  'local:start', 'local:record', 'local:play', 'local:ready', 'local:discard', 'local:mute', 'local:close'])
const OUT = new Set(['voice:offer', 'voice:event', 'voice:error', 'voice:closed', 'voice:reconnecting', 'ui:ask', 'ui:mic', 'ui:stop', 'ui:cancel', 'ui:yes', 'ui:keyboard', 'ui:hover', 'ui:choice',
  'turns:level', 'turns:audio', 'turns:error', 'turns:played', 'top:audio', 'top:error', 'top:size', 'top:read', 'top:yes', 'top:no', 'top:close', 'local:audio', 'local:state', 'local:error'])

contextBridge.exposeInMainWorld('talaria', {
  on: (channel, listener) => { if (IN.has(channel)) ipcRenderer.on(channel, (event, payload) => listener(payload)) },
  send: (channel, payload) => { if (OUT.has(channel)) ipcRenderer.send(channel, payload) }
})
