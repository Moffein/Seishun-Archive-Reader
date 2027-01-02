// Run with node --test tests/lobby-lines.cjs. No game assets or server required.
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const test = require('node:test')
const vm = require('node:vm')

const viewer = vm.createContext({})
vm.runInContext(fs.readFileSync(path.join(__dirname, '../viewer/web/lobbylines.js'), 'utf8'), viewer, { filename: 'lobbylines.js' })
const { createLineDeck, birthdayDate } = viewer

const general = ['a', 'b', 'c', 'd'].map(name => ({ name }))
const halloween = { name: 'halloween', days: ['10/30', '10/31'] }
const christmas = { name: 'christmas', days: ['12/24', '12/25'] }
const player = { name: 'player', birthday: 'player' }, student = { name: 'student', birthday: 'student' }
const lines = [general[0], player, halloween, christmas, ...general.slice(1), student]
const names = (next, count, ...rest) => Array.from({ length: count }, () => next('7', lines, ...rest).name)

test('every line is used before any repeats, and none twice in a row', () => {
  for (let run = 0; run < 200; run++) {
    const said = names(createLineDeck(), 12, '06/01', { student: '01/02', player: '' })
    for (const round of [0, 4, 8]) assert.deepEqual(said.slice(round, round + 4).sort(), ['a', 'b', 'c', 'd'])
    assert.ok(said.every((name, i) => name !== said[i - 1]), said.join())
  }
})

test('lines for the day come first, one for each click and only once', () => {
  const next = createLineDeck()
  const birthdays = { student: '10/31', player: '10/31' }
  assert.deepEqual(names(next, 3, '10/31', birthdays).sort(), ['halloween', 'player', 'student'])
  assert.deepEqual(names(next, 4, '10/31', birthdays).sort(), ['a', 'b', 'c', 'd'])
  // Another popup starts over.
  assert.equal(names(createLineDeck(), 1, '10/31', { student: '', player: '' })[0], 'halloween')
})

test('the first and last day count, and others do not', () => {
  const first = day => names(createLineDeck(), 1, day, { student: '', player: '' })[0]
  for (const day of ['10/30', '10/31']) assert.equal(first(day), 'halloween')
  for (const day of ['12/24', '12/25']) assert.equal(first(day), 'christmas')
  for (const day of ['10/29', '11/01', '12/23', '12/26']) assert.equal(first(day).length, 1)
})

test('without a birthday in the settings its line is never said', () => {
  assert.ok(!names(createLineDeck(), 20, '06/01', { student: '', player: '' }).includes('player'))
})

test('two looks of a student share the lines for a day', () => {
  const next = createLineDeck()
  const other = [{ ...christmas, name: 'again' }, { name: 'other' }]
  assert.equal(next('7', lines, '12/24', {}).name, 'christmas')
  assert.equal(next('7', other, '12/24', {}).name, 'other')
  assert.equal(next('8', other, '12/24', {}).name, 'again')
})

test('birthdays of the English profiles', () => {
  assert.deepEqual(['January 2nd', 'January 20th', 'March 3rd', 'May 31', '-', undefined].map(birthdayDate),
    ['01/02', '01/20', '03/03', '05/31', '', ''])
})
