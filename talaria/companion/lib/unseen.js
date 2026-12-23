'use strict'
// Linux has no way to keep a window out of a screenshot: the capsule's content is hidden for the time of the picture,
// or the plan it shows would be read as part of the user's screen.

const HIDE = `new Promise(done => { document.documentElement.style.opacity = 0
  requestAnimationFrame(() => requestAnimationFrame(() => setTimeout(done, 40))) })`  // drawn, then on the screen
const SHOW = "document.documentElement.style.opacity = ''; 0"

let pictures = 0  // two at once: the content comes back after the last one

/** `run(script)` runs in the capsule; one that does not answer (hidden, closed) holds the picture up `patience` ms at most. */
async function unseen (run, take, patience = 300) {
  const ask = script => Promise.resolve().then(() => run(script)).catch(() => {})
  let timer
  pictures++
  try {
    await Promise.race([ask(HIDE), new Promise(resolve => { timer = setTimeout(resolve, patience) })])
    return await take()
  } finally {
    clearTimeout(timer)
    if (--pictures === 0) ask(SHOW)
  }
}

module.exports = { unseen }
