'use strict'
// The plan of the request under way, as the user reads it: its stages and where each one stands. The same rules as
// the Mac app (Plan.swift). A stage is ticked only when its latest actions worked; « unsure » when the request went on
// with nothing to prove it.

const KEPT = 8  // stages shown at most, the oldest go first

const key = text => text.trim().replace(/\s+/g, ' ').toLowerCase()

class Plan {
  constructor () { this.clear() }

  clear () {
    this.request = ''
    this.stages = []     // { text, state: 'todo' | 'doing' | 'done' | 'skipped' | 'unsure' | 'failed', tried: an action ran for it }
    this.why = ''        // under the stage it came with, gone when the next one starts
    this.reason = ''     // the same, before an action has started that stage
    this.numbered = []   // the stage behind each number the brain uses
    this.current = null
    this.worked = null   // the latest action of the current stage: true, false, or null when none ended or nothing proves it
    this.went = false    // it ended, with nothing to prove it
    this.fresh = true    // no action yet since the plan came
  }

  /** The plan as the brain now sees it. Stages already done stay, even reworded or left out. */
  update (request, items, why = '') {
    if (request !== this.request) { this.clear(); this.request = request }
    const wanted = items.map(key)
    if (this.current && this.current.state === 'doing' && !wanted.includes(key(this.current.text))) this.settle()
    const settled = stage => stage && ['done', 'skipped', 'unsure'].includes(stage.state)
    const taken = new Set()
    const next = items.map((text, i) => {
      let stage = this.stages.find(s => !taken.has(s) && key(s.text) === wanted[i])
      const before = this.numbered[i]
      // Reworded, not left out: only when the plan is at least as long as the one before.
      if (!stage && items.length >= this.numbered.length && settled(before) && !taken.has(before) && !wanted.includes(key(before.text))) stage = before
      stage = stage || { text: text.trim().replace(/\s+/g, ' '), state: 'todo' }
      taken.add(stage)
      return stage
    })
    this.stages = [...this.stages.filter(s => settled(s) && !taken.has(s)), ...next].slice(-KEPT)
    this.numbered = next
    this.why = ''
    this.reason = why
    this.fresh = true
  }

  /** An action for this stage (numbered from 1) starts. */
  begins (part) {
    const stage = this.numbered[part - 1]
    if (!stage) return
    if (this.fresh) { this.skipBefore(stage); this.why = this.reason } else if (this.current !== stage) this.why = ''
    this.fresh = false
    if (this.current !== stage) this.settle()
    this.current = stage
    this.worked = null
    this.went = false
    stage.state = 'doing'
    stage.tried = true
  }

  /** It ended: true, false, or null when the user stopped it; null and `went` when it ran and nothing proves it: the brain
   * looks at the screen, the stage is still under way. */
  ended (ok, went = false) {
    const stage = this.current
    if (!stage || stage.state !== 'doing') return
    this.worked = ok
    if (ok === false) stage.state = 'failed'
    if (ok === null) { this.went = went; if (!went) stage.state = 'todo' }
  }

  finish () {
    this.settle()
    if (this.current) this.skipBefore(this.current)
    this.why = ''
  }

  settle () {
    if (this.current && this.current.state === 'doing') this.current.state = this.worked ? 'done' : this.went ? 'unsure' : 'todo'
  }

  skipBefore (stage) {
    for (const s of this.stages) {
      if (s === stage) break
      if (s.state === 'todo') s.state = s.tried ? 'unsure' : 'skipped'
    }
  }
}

module.exports = { Plan }
