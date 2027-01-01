// Run with node --test tests/events.cjs. No game assets or server required.
const test = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const vm = require('node:vm')

const viewer = vm.createContext({ EVENTS: 'Events', isChat: ep => ep.kind === 'chat' })
for (const file of ['localization.js', 'events.js', 'field.js']) {
  const source = fs.readFileSync(path.join(__dirname, '../viewer/web', file), 'utf8')
  vm.runInContext(source, viewer, { filename: file })
}

function episode(event, group, title = 'Example') {
  const bookId = 'e' + event
  return {
    category: 'Events', id: bookId + '-' + group, bookId, book: 'Event ' + event,
    chapterId: 'default', chapter: 'Event ' + event, groups: [group], title,
  }
}

test('Patrol, Wakamo and meetup records keep distinct labels and playback order', async () => {
  const intro = episode(810, 10009000)
  const finale = episode(810, 10009075)
  const first = episode(811, 10009010, 'Encounter')
  const second = episode(811, 10009015)
  const meetup = episode(810, 42)
  const entries = await viewer.organizeEvents([intro, meetup, finale, first, second], {
    aliases: new Map(),
    valentines: { 42: { character: 17, event: 810 } },
    loadNpc: async () => ({ book: 'NPC' }),
  })
  assert.deepEqual(Array.from(entries, ep => ep.id), [intro, first, second, finale, meetup].map(ep => ep.id))
  assert.equal(first.bookId, intro.bookId)
  assert.equal(second.nextId, finale.id)
  assert.equal(finale.nextId, null)
  assert.equal(meetup.coverOverride, 'bg_cityoffice')
  assert.equal(meetup.logoId, '80000')

  let language = 'en'
  const translated = { entries: { [first.id]: { title: 'Translated' }, [second.id]: { book: 'Other' } } }
  vm.runInContext("storyLanguages.configure(['ja'])", viewer)
  const labels = viewer.createLocalization(async () => translated, () => language)
  labels.configure({}, { ja: { Prologue: 'Opening', "Valentine's Day Promise": 'Meetups' } })
  assert.equal(labels.episode(second, 'chapter'), '1 · Encounter')
  assert.equal(labels.episode(second, 'book'), 'Event 811')
  language = 'ja'
  await labels.loadLibrary()
  assert.equal(labels.episode(second, 'chapter'), '1 · Translated')
  assert.equal(labels.episode(second, 'book'), 'Other')
  assert.equal(labels.episode(intro, 'chapter'), 'Opening')
  assert.equal(labels.episode(meetup, 'book'), 'Meetups')
  assert.equal(second.book, 'Event 810')
})

test('duplicate removal precedes both Steel Continent placements', async () => {
  const aliases = new Map()
  const original = episode(848, 10046100)
  const duplicate = episode(854, 10046100)
  const steel = Array.from({ length: 29 }, (_, i) => episode(854, i + 1))
  const entries = await viewer.organizeEvents([
    original, duplicate, ...steel, { id: 'm90002100' }, { id: 'm90002210' },
  ], { aliases, valentines: {} })
  assert.equal(aliases.get(duplicate.id), original)
  assert.equal(original.progressAlias, duplicate.id)
  const blocks = [...viewer.placedEvents(entries)]
  assert.deepEqual(blocks.map(block => Array.from(block.rows)), [steel.slice(0, 26), steel.slice(26)])
})

test('minigames follow Afterwords and the band event keeps its own order', async () => {
  const game = episode(860, 10055140)
  const afterword = { ...episode(860, 1), chapterId: 'afterword' }
  const band = [10034100, 11434010, 11034010, 10034110, 10034010, 11034030]
    .map(id => episode(836, id, id === 11034010 ? '#Y-01' : 'Title'))
  await viewer.organizeEvents([game, afterword, ...band], { aliases: new Map(), valentines: {} })
  assert.deepEqual([...viewer.orderedChapters([game, afterword])], ['afterword', 'minigame'])
  assert.deepEqual([...viewer.orderedChapters(band)], [0, 1, 2, 3, 4, 5].map(n => 'band:' + n))
  assert.equal(band[2].bandDetails.memberId, 't10092')
})

test('the band event shows imported conditions, headings and icons', async () => {
  const [training, character, ending] = [11034030, 11034010, 11434010]
    .map(id => episode(836, id, id === 11034010 ? '#Y-01' : 'Title'))
  await viewer.organizeEvents([training, character, ending], {
    aliases: new Map(), valentines: {},
    // Object keys are strings, as in band.json.
    band: {
      stats: { 1: { label: 71, icon: 'Dream_Icon_Vocal' }, 2: { label: 72, icon: '' } },
      requirements: { 11034030: [[1, 30], [2, 5]], 11034010: [[2, 10]] },
      endings: { 11434010: [[1, 100]] },
      replay: { 11034030: 73 },
      labels: { 71: { en: 'Vocal' }, 72: { en: 'Trust' }, 73: { en: 'Practice' } },
    },
  })
  const plain = value => JSON.parse(JSON.stringify(value))
  assert.deepEqual(plain(training.bandDetails), {
    icon: 'dream_icon_vocal.webp', heading: { key: 'band.73', values: { en: 'Practice' } },
    requirements: [{ label: { key: 'band.71', values: { en: 'Vocal' } }, amount: 30 }, { label: { key: 'band.72', values: { en: 'Trust' } }, amount: 5 }],
  })
  assert.deepEqual(plain(character.bandDetails), {
    memberId: 't10092', icon: null, requirements: [{ label: { key: 'band.72', values: { en: 'Trust' } }, amount: 10 }],
  })
  assert.deepEqual(plain(ending.bandDetails.requirements), [{ label: { key: 'band.71', values: { en: 'Vocal' } }, amount: 100 }])
})

test('field titles use objective text or a localized numbered fallback', () => {
  const anchor = episode(833, 1)
  const mission = { id: '83300', parent: anchor.id, groups: [101, 201], divisor: 100, number: 1 }
  const records = [anchor, { id: 'x101' }, { id: 'x201' }]
  const [, first, second] = viewer.groupFieldStories(records, { merges: [], missions: [mission] }, {
    aliases: new Map(), read: () => null, english: () => undefined,
  })
  const labels = viewer.createLocalization(null, () => 'ja')
  labels.configure({}, { ja: { 'field.1': 'Objective', 'Field Exploration': 'Explore', 'Event Story': 'Story' } })
  assert.equal(labels.episode(first, 'title'), 'Objective')
  assert.equal(labels.episode(second, 'title'), 'Explore 2')
  assert.equal(labels.episode(second, 'chapter'), 'Story')
  assert.equal(second.sourceId, anchor.id)
})

test('event headings resolve each part independently when changing packs', async () => {
  const [first, patrol, training, hiLo] = [
    episode(848, 10046010), episode(848, 10046100), episode(836, 11034030), episode(838, 10036120),
  ]
  await viewer.organizeEvents([first, patrol, training, hiLo], { aliases: new Map(), valentines: {} })
  let pack = 'demo'
  const labels = {
    'Chapter {0}': 'Part {0}', "The Justice Task Force's Perpetual Summer Vacation": 'Summer',
    'Like No Tomorrow': 'Band', 'Training Events': 'Practice', 'Hi-Lo Ha-Lo': 'Game',
  }
  const reader = viewer.createLocalization(async () => ({ labels }), () => 'en', () => pack)
  const chapter = ep => reader.episode(ep, 'chapter')
  await reader.loadLibrary()
  assert.equal(chapter(first), 'Part 1')
  assert.equal(chapter(patrol), 'Part 2 · Summer')
  assert.equal(chapter(training), 'Band — Practice')
  assert.equal(chapter(hiLo), 'Game')
  pack = ''
  await reader.loadLibrary()
  assert.equal(chapter(training), 'Like No Tomorrow — Training Events')
  assert.equal(chapter(patrol), patrol.chapter)
})

test('meetup speakers follow the active pack even when an earlier request finishes late', async () => {
  let pack = 'slow'
  let finish
  const delayed = new Promise(resolve => { finish = resolve })
  const reader = viewer.createLocalization(async path => {
    if (path === 'fan/slow/42') return delayed
    if (path === 'fan/new/42') return { 0: { name: 'Wrong' }, 4: { name: 'New' } }
    return null
  }, () => 'en', () => pack)
  const person = { group: 42, index: 4, book: 'Original' }
  const earlier = reader.loadLibrary([person])
  pack = 'new'
  await reader.loadLibrary([person])
  finish({ 4: { name: 'Old' } })
  assert.equal(await earlier, false)
  assert.equal(person.fanName, 'New')
  for (pack of ['missing', 'new', '']) {
    await reader.loadLibrary([person])
    assert.equal(person.fanName, pack === 'new' ? 'New' : undefined)
    assert.equal(person.book, 'Original')
  }
})
