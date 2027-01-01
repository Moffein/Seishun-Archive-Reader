// The rhythm in which characters blink (viewer/web/blinking.js).
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const test = require('node:test')
const vm = require('node:vm')

const page = { window: {} }
vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../viewer/web/blinking.js'), 'utf8'), { ...page, Math })
const { blinking } = page.window
// Random numbers in the order in which they are drawn: a wait, then once or twice, and so on.
const drawn = (...numbers) => () => numbers.shift() ?? 0
const near = (actual, expected) => assert.ok(Math.abs(actual - expected) < 1e-9, `${actual} is not ${expected}`)

test('a wait, two blinks in a row, and the next wait from the end of them', () => {
  const at = blinking(0.25, drawn(0, 0.9, 0.5, 0.1))
  assert.equal(at(0), null)
  assert.equal(at(2.49), null)
  near(at(2.5), 0)
  near(at(2.6), 0.1)
  near(at(2.85), 0.1) // The second one.
  assert.equal(at(3.01), null)
  assert.equal(at(6.49), null) // 3 + 3.5
  near(at(6.6), 0.1)
  assert.equal(at(6.76), null) // Only one this time.
})

test('waits stay between 2.5 and 4.5 seconds and about half of the blinks are double', () => {
  const at = blinking(0.25)
  const starts = [], ends = []
  let shut = false
  for (let frame = 0; frame < 60 * 7200; frame++) {
    const now = at(frame / 60) !== null
    if (now !== shut) (now ? starts : ends).push(frame / 60)
    shut = now
  }
  for (let i = 1; i < starts.length; i++) {
    const wait = starts[i] - ends[i - 1]
    assert.ok(wait > 2.45 && wait < 4.55, 'wait of ' + wait)
  }
  const double = ends.filter((end, i) => end - starts[i] > 0.4).length / ends.length
  assert.ok(double > 0.4 && double < 0.6, 'double: ' + double)
})
