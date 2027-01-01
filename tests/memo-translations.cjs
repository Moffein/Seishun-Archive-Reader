// Run from the repository root with node tests/memo-translations.cjs
const assert = require('node:assert/strict')
const fs = require('node:fs')
const vm = require('node:vm')
const web = name => fs.readFileSync('viewer/web/' + name + '.js', 'utf8')
const timed = text => ({ parts: [{ text }, { wait: 300 }] })
const info = { model: 'test_home', episodeId: 'r1' }
const scene = [
  { bg: 'test_home.webp', anim: 'Idle_01', timed: timed('Intro'), music: 'song' },
  { bg: 'test_home.webp', anim: 'Talk_01_M', timed: timed('First'), wait: 50 },
  { timed: timed('Second') },
  { bg: 'test_home.webp', anim: 'Talk_02_M', timed: timed('Fallback') },
]
const fan = {
  0: { timed: timed('Opening'), text: 'Opening' },
  1: { timed: timed('Changed'), text: 'Changed' },
  2: { timed: timed('Later'), text: 'Later' },
}
let pack = '', pending, visible
const area = { querySelectorAll: () => [visible] }
const ctx = vm.createContext({
  document: new EventTarget(), window: new EventTarget(), setTimeout, clearTimeout,
  byId: new Map([['r1', { groups: [10] }]]), info, track: step => step.music,
  options: () => [], storyFonts: Promise.resolve(), console,
  $: id => { assert.equal(id, 'captions'); return area },
  caption: subtitle => ({
    dataset: { memoKey: subtitle.memoKey }, text: subtitle.parts[0].text,
    replaceWith(line) { visible = line },
  }),
  read: async key => {
    if (key === 'scenes/10') return structuredClone(scene)
    if (key === 'fan/slow/10') return new Promise(resolve => { pending = resolve })
    if (key === 'fan/test/10') return fan
    throw Error(key)
  },
  active: () => pack,
})
vm.runInContext(web('localization') + '\nconst loadScene = createLocalization(read, () => "en", active).scene', ctx)
vm.runInContext(web('memo'), ctx)

async function test() {
  const lines = ctx.memoLines(info)
  ctx.lines = lines
  vm.runInContext('memoSession = { lines, info, revision: 0 }', ctx)
  const actions = await lines
  const talk = actions.Talk_01_M
  visible = ctx.caption(talk[0].subtitle)
  pack = 'test'
  await ctx.refreshMemoText()
  assert.equal(visible.text, 'Changed')
  assert.equal(actions.Idle_01[0].song, 'song')
  assert.equal(actions.Idle_01[0].subtitle.parts[0].text, 'Opening')
  assert.equal(talk[0].wait, 50)
  assert.equal(talk[1].subtitle.parts[0].text, 'Later')
  assert.equal(talk[1].subtitle.parts[1].wait, 300)
  assert.equal(actions.Talk_02_M[0].subtitle.parts[0].text, 'Fallback')
  pack = 'slow'
  const late = ctx.refreshMemoText()
  pack = ''
  await ctx.refreshMemoText()
  pending(fan)
  await late
  assert.equal(visible.text, 'First')
  assert.equal(talk[1].subtitle.parts[0].text, 'Second')
  console.log('MemoLobby translation switch, timing, fallback and stale load checks passed')
}
test().catch(error => { console.error(error); process.exitCode = 1 })
