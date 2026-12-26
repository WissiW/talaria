'use strict'
// Where the brain found something (Control.box, in driver.py), in the points this app draws in. No Electron here, as in session.js.

/** Eight at most, those that have a size. `toDip`: a rectangle of pixels in points (Windows, where each screen has its own scale).
 *  `reach`: the right edge of all the brain read; past the screen, Linux gives pixels (as extent_for, in driver.py). */
function onScreen (places, reach, { platform, toDip, display }) {
  const scale = platform === 'linux' && display.scaleFactor > 1 && reach > display.size.width * 1.05 ? display.scaleFactor : 1
  return (places || []).filter(p => p && [p.x, p.y, p.w, p.h].every(Number.isFinite) && p.w > 0 && p.h > 0).slice(0, 8).map(p => {
    const box = { x: Math.round(p.x / scale), y: Math.round(p.y / scale), width: Math.max(1, Math.round(p.w / scale)), height: Math.max(1, Math.round(p.h / scale)) }   // Electron takes no fractions
    const { x, y, width, height } = platform === 'win32' ? toDip(box) : box
    return { x, y, w: width, h: height, name: String(p.name || '') }
  })
}

module.exports = { onScreen }
