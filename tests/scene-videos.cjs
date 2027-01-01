const test = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const vm = require('node:vm')
const path = require('node:path')
const source = fs.readFileSync(path.join(__dirname, '../viewer/web/app.js'), 'utf8')
const section = (start, end) => source.slice(source.indexOf(start), source.indexOf(end, source.indexOf(start)))

function player() {
  const played = []
  const context = vm.createContext({
    structuredClone, WHOLE: {}, history: [], presenting: false, stopTimer() {},
    silent: () => false, options: () => [], direct() {}, startsTimed: () => false, flickers: () => false,
    render() { played.push('render') },
    current: {}, frameId: 1, battleAt: -1, battleSteps: 0, fieldBanner: key => key,
    $: () => ({ classList: { add() {} } }), stopMedia() {}, music() {}, presentationReady() {},
    previousTarget: () => null,
    findRecording: async (folder, id) => id === 'missing' ? null : folder.split('/')[1] + '/' + id,
    playFilm: ([url]) => {
      played.push(url)
      vm.runInContext('boundaryFilm(true)', context)
    },
  })
  vm.runInContext(section('let boundaryFilm', 'function closeEpisodeVideo') +
    section('function storySteps(', 'async function openStory') +
    section('const initial =', '// Whether a command places') +
    section('async function advance(', '// What a fade reveals') + '\nstate = initial()', context)
  const build = (ep, previous) => context.storySteps(ep.groups.map(id => [{ text: String(id) }]), ep, previous)
  return { context, build, played }
}

const slots = pairs => Array.from(pairs, pair => pair.join('/'))

test('episode and scene slots wrap battles without inserting script steps', () => {
  const { context, build } = player()
  const ep = { id: 'm11020', groups: [11020, 11025], battle: { boundary: 1 } }
  const steps = build(ep)
  assert.equal(steps.length, 6)
  assert.equal(context.battleAt, 2)
  const history = [1, 2, 3, 5].map(at => ({ at }))
  const fresh = context.openingSlots(ep, steps, history, false)
  assert.equal(fresh.size, 1)
  assert.deepEqual(slots(fresh.get(0)), ['before/m11020', 'before/x11020'])
  const restored = context.openingSlots(ep, steps, history, true)
  assert.deepEqual(slots(restored.get(1)), ['after/x11020'])
  assert.ok(!restored.has(2))
  assert.deepEqual(slots(restored.get(3)), ['before/x11025'])
  assert.deepEqual(slots(context.finalSlots(ep)), ['after/x11025', 'after/m11020'])
})

test('leading and trailing battles, task aliases and field runs', () => {
  const { context, build } = player()
  const ep = { id: 'm1', groups: [10], battle: {} }
  const first = build(ep)
  assert.deepEqual(slots(first[0].videoSlots), [])
  assert.deepEqual(slots(first[2].videoSlots), ['before/x10'])
  ep.battle.boundary = 1
  assert.deepEqual(slots(build(ep)[2].videoSlots), ['after/x10'])
  assert.deepEqual(slots(context.finalSlots(ep)), ['after/m1'])
  const task = { id: 'x100', groups: [100] }
  assert.deepEqual(slots(context.openingSlots(task, build(task), [{ at: 1 }], false).get(0)), ['before/x100'])
  assert.deepEqual(slots(context.finalSlots(task)), ['after/x100'])
  const field = { id: 'field-10', groups: [10, 11], fieldBanners: { 10: 'objective' } }
  const sequence = build(field, 9)
  assert.deepEqual(slots(sequence[0].videoSlots), ['after/x9', 'before/x10'])
  assert.equal(sequence[1].objective, 'objective')
  assert.deepEqual(slots(sequence[3].videoSlots), ['after/x10', 'before/x11'])
  assert.deepEqual(slots(context.finalSlots(field)), ['after/x11'])
})

test('adjacent clips remain ordered and replayable across an empty scene', async () => {
  const { context, build, played } = player()
  const ep = { id: 'm2', groups: [30, 20, 10] }
  const steps = build(ep)
  const expected = ['after/x30', 'before/x20', 'after/x20', 'before/x10']
  const resume = context.openingSlots(ep, steps, [{ at: 1 }, { at: 5 }], true)
  assert.deepEqual(slots(resume.get(1)), expected)
  await context.episodeVideos(1, 1, ...steps[2].videoSlots)
  await context.episodeVideos(1, 1, ['before', 'missing'], ...steps[4].videoSlots)
  assert.deepEqual(played, expected)
  assert.deepEqual(Array.from(vm.runInContext('videoHistory.get(1)', context)), expected)
  assert.equal(await context.locateVideos(0, 2, ['after', 'x10']), null)
})
test('forward playback surrounds combat and quiet reconstruction never plays a clip', async () => {
  const { context, build, played } = player()
  context.steps = build({ id: 'm1', groups: [30, 10], battle: { boundary: 1 } })
  await context.advance(undefined, true)
  assert.deepEqual(played, [])
  await context.advance()
  assert.deepEqual(played, ['after/x30', 'render'])
  context.presenting = false
  context.steps[2].battleVideo = 'replacement'
  await context.advance()
  assert.deepEqual(played, ['after/x30', 'render', 'before/x10', 'render'])
})
