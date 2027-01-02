// What stored settings become (viewer/web/settings.js).
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const test = require('node:test')
const vm = require('node:vm')

const source = fs.readFileSync(path.join(__dirname, '../viewer/web/settings.js'), 'utf8')
function adopted(stored) {
  const page = {
    $: (id) => id === 'noticesClose' ? {} : null,
    window: { addEventListener() {} }, document: { querySelectorAll: () => [] }, storyLanguages: { known: () => true },
  }
  return JSON.parse(vm.runInNewContext(source + `\n;adopt(${JSON.stringify(stored)}); JSON.stringify(prefs)`, page))
}
const choices = ({ l2d, idle, visuals, motion }) => ({ l2d, idle, visuals, motion })
const EVERYTHING = { l2d: true, idle: true, visuals: true, motion: true }
const NOTHING = { l2d: false, idle: false, visuals: false, motion: false }

test('everything is on unless told otherwise', () => {
  assert.deepEqual(choices(adopted(null)), EVERYTHING)
  assert.deepEqual(choices(adopted({ ...EVERYTHING, l2d: 'no' })), EVERYTHING)
  assert.deepEqual(choices(adopted({ ...EVERYTHING, motion: false })), { ...EVERYTHING, motion: false })
})
test('reduced motion from before the split turns all of it off', () => {
  assert.deepEqual(choices(adopted({ reduce: true })), NOTHING)
  assert.deepEqual(choices(adopted({ reduce: false })), EVERYTHING)
})
test('the two settings that were turned round keep their meaning', () => {
  const before = { idle: true, visuals: false }
  assert.deepEqual(choices(adopted({ ...before, disableL2d: false, reduce: true })), { ...before, l2d: true, motion: false })
  assert.deepEqual(choices(adopted({ ...before, disableL2d: true, reduce: false })), { ...before, l2d: false, motion: true })
})
test('only a day of the year is a birthday', () => {
  for (const birthday of ['', '01/31', '02/29', '12/05']) assert.equal(adopted({ birthday }).birthday, birthday)
  for (const birthday of ['1/31', '13/01', '01/32', '2000-01-31', 5]) assert.equal(adopted({ birthday }).birthday, '')
})
