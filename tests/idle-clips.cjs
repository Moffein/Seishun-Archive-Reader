// Run with node tests/idle-clips.cjs. Uses made-up clips, no library or browser required.
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')

const source = fs.readFileSync(path.join(__dirname, '../viewer/web/live.js'), 'utf8').replaceAll('\r\n', '\n')
const from = source.indexOf("  // Start a rig's resting animations.")
const to = source.indexOf('  // Some scenes use talks without a voice')
assert(from > 0 && to > from)
const { rest, takeTurns, stage } = new Function(`
  let rigs = [], opening = -1, touched = false
  ${source.slice(from, to)}
  return { rest, takeTurns, stage: (rig, hand) => { rigs = [rig]; touched = hand } }`)()

const lengths = { Idle_01: 8, Start_Idle_01: 5, Eye_Close_01: 0.4, Idle_01_R: 7, Cloud: 10, Star: 2, First: 3, Next: 4, Empty: 0, Talk_01_M: 9 }
const clip = (name, wait, more) => ({ name, wait, first: 0, mix: [0, 0], with: [], next: null, ...more })

function scene(clips, opens = true) {
  const tracks = {}, log = []
  let time = 0
  const entry = (track, name, loop) => {
    if (name) log.push([name, time])
    return (tracks[track] = { animation: { name: name || '<empty>', duration: lengths[name] ?? 0 }, loop, trackTime: 0 })
  }
  const state = {
    setAnimation: entry,
    addAnimation: (track, name, loop) => (track ? entry(track, name, loop) : undefined),
    setEmptyAnimation: (track) => entry(track, ''),
    getCurrent: (track) => tracks[track],
  }
  const data = { animations: [{ name: 'Idle_01' }], findAnimation: (name) => (name in lengths ? { duration: lengths[name] } : null) }
  const rig = { state, data, toggles: new Map(), opening: opens ? 'Start_Idle_01' : undefined, clips }
  stage(rig, false)
  rest(rig)
  return {
    rig, state,
    run(seconds) {
      for (let i = 0; i < seconds * 20; i++) {
        takeTurns(rig, 0.05)
        time += 0.05
        for (const track of Object.values(tracks)) track.trackTime += 0.05
      }
    },
    starts: (name) => log.filter(([n]) => n === name).map(([, at]) => at),
    now: () => time,
  }
}
const gaps = (starts, length) => starts.slice(1).map((at, i) => at - starts[i] - length)
const within = (values, least, most) => values.forEach((v) => assert(v > least - 0.11 && v < most + 0.11, `${v} is not in ${least}-${most}`))

// Nothing comes before the opening is over. Then the first wait has a fixed part, the others do not.
{
  const s = scene([clip('Star', [8, 15], { first: 6 }), clip('Empty', [0, 0])])
  s.run(60)
  assert.deepEqual(s.starts('Star'), [])
  s.state.setAnimation(0, 'Idle_01', true)
  s.run(600)
  const starts = s.starts('Star')
  within([starts[0] - 60], 14, 21)
  assert(starts.length > 30)
  within(gaps(starts, lengths.Star), 8, 15)
  assert.deepEqual(s.starts('Empty'), [])
}
// A background without a wait is started once and goes round.
{
  const s = scene([clip('Cloud', [0, 0])], false)
  s.run(100)
  assert.equal(s.starts('Cloud').length, 1)
  assert.equal(s.state.getCurrent(4).loop, true)
}
// One clip hands over to the next, which then repeats.
{
  const s = scene([clip('First', [3, 4], { once: true, next: 'Next' }), clip('Next', [3, 4], { linked: true })], false)
  s.run(200)
  within(s.starts('First'), 0, 0)
  assert.equal(s.starts('First').length, 1)
  within([s.starts('Next')[0] - s.starts('First')[0] - lengths.First], 3, 4)
  within(gaps(s.starts('Next'), lengths.Next), 3, 4)
}
// A blink misses its turn during a movement, a talk or a touch. Backgrounds go on.
{
  const s = scene([clip('Star', [8, 15]), clip('Eye_Close_01', [8, 15], { random: true, more: 1 }),
                   clip('Idle_01_R', [25, 30], { random: true, blocks: true })], false)
  s.run(1200)
  const blinks = s.starts('Eye_Close_01'), moves = s.starts('Idle_01_R')
  assert(blinks.length > 50 && moves.length > 25)
  for (const at of moves) assert(!blinks.some((b) => b > at && b < at + lengths.Idle_01_R))
  within(gaps(moves, lengths.Idle_01_R), 25, 30)
  const calm = s.now()
  s.state.setAnimation(1, 'Talk_01_M')
  s.run(100)
  s.state.setEmptyAnimation(1)
  stage(s.rig, true)
  s.run(100)
  assert(!s.starts('Eye_Close_01').some((at) => at > calm + 0.1))
  assert(s.starts('Star').filter((at) => at > calm).length > 10)
}
console.log('Idle clip checks passed.')
