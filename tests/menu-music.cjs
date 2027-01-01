// Run with node --test tests/menu-music.cjs. No game assets or server required.
const test = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const vm = require('node:vm')

const viewer = vm.createContext({
  EVENTS: 'Events', MAIN_STORY: 'Main Story', isChat: () => false,
  document: { addEventListener() {} }, $: () => ({ open: false }),
  current: null, memoSession: null, prefs: { menuMusic: true }, played: [],
  eventBlocks: new Map(), expandedEvents: new Set(),
})
vm.runInContext('function music(song) { if (song !== played.at(-1)) played.push(song) }', viewer)
for (const file of ['localization.js', 'events.js', 'menumusic.js']) {
  const source = fs.readFileSync(path.join(__dirname, '../viewer/web', file), 'utf8')
  vm.runInContext(source, viewer, { filename: file })
}
vm.runInContext(`importedSongs = {
  events: { 810: 'patrol', 811: 'wakamo', 836: 'band', 838: 'sheside', 848: 'summer', 860: 'ship',
    80000: 'valentine', 821: 'nisir', 822: 'ark' },
  minigames: { 836: 'tomorrow', 848: 'cards', 860: 'crab' },
}`, viewer)

const event = (number, group, more) => ({
  category: 'Events', id: 'e' + number + '-' + group, bookId: 'e' + number, book: '', title: '',
  chapterId: 'default', chapter: '', groups: [group], ...more,
})
const story = (id, bannerKey) => ({ category: 'Main Story', id, bookId: 'Main', bannerKey })
const play = (...chapter) => {
  viewer.chooseMenuMusic(chapter)
  return viewer.played.at(-1)
}

test('events and their minigames', async () => {
  const entries = [
    event(810, 10009000), event(810, 42), event(810, 10009075), event(811, 10009010), event(836, 10034010),
    event(836, 10034110), event(836, 11434010), event(836, 10034090), event(838, 10036120), event(848, 1),
    event(848, 10046100), event(860, 1), event(860, 10055140), event(807, 1), event(999, 1),
  ]
  const order = [...entries]
  await viewer.organizeEvents(entries, {
    aliases: new Map(), valentines: { 42: { character: 17, event: 810 } }, loadNpc: async () => ({ book: '' }),
  })
  assert.deepEqual(order.map(ep => play(ep)), [
    'patrol', 'valentine', 'patrol', 'wakamo', 'band',
    'tomorrow', 'tomorrow', 'band', 'sheside', 'summer',
    'cards', 'ship', 'crab', 'bluenewworld_lobby.ogg', 'theme_12.ogg',
  ])
})

test('volumes and the events inside them', () => {
  const entries = [
    story('m102200', 'act1-final'), story('m103150', 'act1-final'), story('m90002100', 'special'),
    story('m90002210', 'special'), event(821, 1), event(822, 1),
    ...Array.from({ length: 29 }, (_, i) => event(854, i + 1)),
  ]
  for (const block of viewer.placedEvents(entries)) viewer.eventBlocks.set(block.host, [block])
  const [first, second, steel, ending] = entries
  const { expandedEvents } = viewer
  assert.equal(play(), 'theme_12.ogg')
  assert.equal(play(story('m1', 'act1-volume1')), 'theme_12.ogg')
  const volumeSong = play(first, second)
  expandedEvents.add('e821-1')
  assert.equal(play(first, second), 'nisir')
  expandedEvents.add('e822-1')
  assert.equal(play(first, second), 'ark')
  assert.equal(play(first), 'nisir', 'an event open in another chapter does not count')
  viewer.chooseMenuMusic([first, second], true)
  assert.equal(viewer.played.at(-1), volumeSong, 'searching opens events by itself')
  expandedEvents.delete('e822-1')
  assert.equal(play(first, second), 'nisir')
  expandedEvents.clear()
  assert.equal(play(first, second), volumeSong)
  expandedEvents.add('e854-1')
  assert.equal(play(steel, ending), 'theme_330.ogg')
  expandedEvents.add('e854-27')
  assert.equal(play(steel, ending), 'theme_328.ogg')
})

test('a library without imported songs', () => {
  vm.runInContext('importedSongs = {}', viewer)
  assert.equal(play(event(801, 1)), 'theme_12.ogg')
  viewer.prefs.menuMusic = false
  assert.equal(play(event(801, 1)), '')
})
