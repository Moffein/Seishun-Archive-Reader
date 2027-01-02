// Run with node tests/scene-sounds.cjs. Uses a made-up scene and audio device, no library or browser required.
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const vm = require('node:vm')

const played = [], levels = []
let master
const gain = (value) => ({ value, setTargetAtTime: (to) => levels.push(to) })
class Node {
  constructor(_, options = {}) { Object.assign(this, options) }
  connect(next) { this.next = next; return next }
  disconnect() { this.gone = true }
}
class Source extends Node {
  start() { played.push(this) }
  stop() { this.stopped = true; this.onended?.() }
}
class Gain extends Node {
  constructor(_, { gain: value }) { super(); this.gain = gain(value) }
}
class Context {
  state = 'running'
  currentTime = 0
  destination = {}
  createGain() { return (master = new Gain(this, { gain: 1 })) }
  async decodeAudioData(file) { return file }
}
const timers = [], fetched = []
const window = {}
vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../viewer/web/sounds.js'), 'utf8'), {
  window, console, Math, AudioContext: Context, AudioBufferSourceNode: Source, GainNode: Gain, StereoPannerNode: Node,
  setTimeout: (run) => timers.push(run),
  fetch: async (url) => (fetched.push(url), { ok: !url.includes('gone'), arrayBuffer: async () => url.split('/').pop() }),
})
const settle = () => new Promise((done) => setImmediate(done))
const names = () => played.map(({ buffer }) => buffer)
const sound = (file, more) => ({ files: [file], volume: 0.5, ...more })

async function run() {
  const scene = window.liveSounds.start({
    ambient: sound('waves'),
    opening: [sound('splash', { at: 0 }), sound('chime', { at: 2, pan: 0.3 }), sound('gone', { at: 0 }), sound('late', { at: 9 })],
    clips: { rig: { Whale: [sound('whale', { at: 0 })], Steps: [sound('step', { at: 1 })] } },
  })
  await settle()
  // The place is heard at once, and repeats without a gap.
  assert.deepEqual(names(), ['waves'])
  assert.equal(played[0].loop, true)
  // The volume follows the setting, also while a dialog stops the scene.
  scene.tick(0, 0.3, [])
  scene.tick(0, 0.3, [])
  scene.tick(0, 0, [])
  assert.deepEqual(levels, [0.3, 0])
  // Without an opening none of its sounds come.
  for (let i = 0; i < 30; i++) scene.tick(0.1, 0, [])
  await settle()
  assert.equal(played.length, 1)
  // Each sound of the opening comes once, and a missing file does no harm.
  scene.open()
  for (let i = 0; i < 50; i++) scene.tick(0.1, 0, [])
  await settle()
  assert.deepEqual(names().slice(1), ['splash', 'chime'])
  // Skipping the opening ends its sounds, but not the place.
  scene.skip()
  for (let i = 0; i < 60; i++) scene.tick(0.1, 0, [])
  await settle()
  assert(played[1].stopped && played[2].stopped && !played[0].stopped)
  assert.equal(played.length, 3)
  // Animations: once each time they pass the moment, in every round of a loop.
  const whale = { animation: { name: 'Whale', duration: 5 }, trackTime: 0, loop: false }
  const steps = { animation: { name: 'Steps', duration: 2 }, trackTime: 0, loop: true }
  for (let i = 1; i <= 99; i++) {
    whale.trackTime = steps.trackTime = i / 10
    scene.tick(0.1, 0, [['rig', whale], ['rig', steps], ['other', { ...whale }]])
  }
  await settle()
  assert.equal(names().filter((name) => name === 'whale').length, 1)
  assert.equal(names().filter((name) => name === 'step').length, 5)
  // Leaving fades everything out.
  scene.stop()
  assert.equal(levels.at(-1), 0)
  timers.forEach((run) => run())
  assert(played[0].stopped && master.gone)
  // The next scene keeps what both use, and nothing else.
  fetched.length = 0
  window.liveSounds.start({ ambient: sound('waves') })
  window.liveSounds.start({ ambient: sound('whale') })
  assert.deepEqual(fetched, ['/live/whale'])
  console.log('Scene sound checks passed.')
}
run()
