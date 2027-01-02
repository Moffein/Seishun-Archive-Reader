// Run from the repository root with node tests/fan-translations.cjs
const assert = require('node:assert/strict')
const fs = require('node:fs')
const vm = require('node:vm')
const source = fs.readFileSync('viewer/web/localization.js', 'utf8')
const warnings = []
const console_ = { warn: message => warnings.push(message) }
const create = vm.runInNewContext(source + '\nstoryLanguages.configure(["ja"]); createLocalization', { console: console_ })
let pack = 'demo'
const files = {
  'scenes/t1': [{ group: 1, text: 'Hi' }, { group: 2, reply: true, next: 4, text: 'Yes' }],
  'fan/demo/t1': { 0: { text: 'Hello' }, 1: { text: 'Okay', next: 999 } },
  'scenes/12': [
    { text: '[s15]A[s16]B' }, { text: '[s15]A[s16]B' }, { text: '[s15]A[s16]B' },
    { text: 'Quiz[as1]A[as2]B' },
  ],
  'fan/demo/12': {
    0: { adaptedChoices: true, text: '[s15]Merged' },
    1: { adaptedChoices: true, text: '[s16]Second[s15]Extra[s15]First' },
    2: { adaptedChoices: true, text: '[s99]Unknown' },
    3: { adaptedChoices: true, text: '[as1]Incorrect' },
  },
  'scenes/11': Array.from({ length: 3 }, () => ({ text: '[s15]A[s16]B' })),
  'fan/demo/11': {
    0: { text: '[s16]First[s15]Second' },
    1: { text: '[s16]First[s16]Second' },
    2: { text: '[ns16]First[s15]Second' },
  },
  'scenes/10': [{ text: 'English', branch: 3 }, { text: 'Second' }, { text: '[s1]First' }],
  'scenes/text-10': { count: 3, lines: { 0: [{ text: 'JA', name: 'Student' }], 1: [{ text: 'Fallback' }] } },
  'scenes/library-ja': { labels: { 'Relationship Event': '絆イベント', Messages: 'チャット' } },
  'fan/demo/library': {
    entries: { sample: { title: 'Fan title', volumeDescription: 'Volume', chapterDescription: 'Chapter' }, t1: { book: 'Student (Dress)', momoStatus: 'Status' } },
    items: { 42: { name: 'Fan chocolate' }, 43: { description: 'Fan description' } },
    students: { profiles: { 7: { Hobby: 'Fan hobby' } }, items: { 46: { name: 'Fan item' } },
      lines: { '7-10-1': 'Fan line' } },
    labels: {
      'Relationship Event': 'Событие отношений',
      "To {0}'s Relationship Story": 'К истории отношений {0}',
      'Enter Student Name': 'Введите имя ученицы',
      'band.3717443816': 'Чувство',
      'field.42': 'Цель',
      'field.42.description': 'Описание',
    },
  },
  'fan/empty/library': { entries: {}, labels: {} },
  'fan/demo/10': { 0: { text: 'Edited', branch: 6, name: 'New speaker' }, 1: { club: 'Club' }, 2: { text: '[s2]Wrong' } },
}
const failing = new Set()
const reader = create(async (key, { optional = false } = {}) => {
  if (failing.has(key)) throw Error('Could not open ' + key)
  if (!(key in files) && optional) return null
  assert.ok(key in files, key + ' must be requested as optional')
  return structuredClone(files[key])
}, () => 'ja', () => pack)
async function test() {
  reader.configure({}, { en: { Afterword: 'Afterword' }, ja: { 'Enter Student Name': '生徒名', 'field.42': '目標' } })
  await reader.loadLibrary()
  assert.equal(reader.label('Relationship Event'), 'Событие отношений')
  assert.equal(reader.label("To {0}'s Relationship Story", 'Арис'), 'К истории отношений Арис')
  assert.equal(reader.searchPrompt(), 'Введите имя ученицы')
  const stat = { key: 'band.3717443816', values: { en: 'Sense', ja: 'センス' } }
  assert.equal(reader.localized(stat), 'Чувство')
  assert.equal(reader.localized({ ...stat, key: 'band.2' }), 'センス')
  assert.equal(reader.localized({ key: 'band.3', values: { en: 'Practice' } }), 'Practice')
  assert.equal(reader.localized(undefined), undefined)
  assert.equal(reader.ui('field.42'), 'Цель')
  assert.equal(reader.label('Messages'), 'チャット')
  assert.equal(reader.label('Afterword'), 'Afterword')
  assert.equal(reader.episode({ id: 'sample', title: 'Original' }, 'title'), 'Fan title')
  assert.equal(reader.ui('field.42.description'), 'Описание')
  assert.equal(reader.episode({ id: 'sample' }, 'volumeDescription'), 'Volume')
  assert.equal(reader.episode({ sourceId: 'sample' }, 'chapterDescription'), 'Chapter')
  const text = { ja: { name: 'Japanese' }, en: { name: 'English', description: 'Original' } }
  assert.equal(reader.valentineItem({ item: 42, text }).name, 'Fan chocolate')
  assert.equal(reader.valentineItem({ item: 42, text }).description, 'Original')
  assert.equal(reader.valentineItem({ item: 43, text }).name, 'Japanese')
  assert.equal(reader.valentineItem({ item: 43, text }).description, 'Fan description')
  assert.deepEqual((await reader.scene(11)).map(row => row.text),
    ['[s16]First[s15]Second', '[s15]A[s16]B', '[s15]A[s16]B'])
  assert.deepEqual((await reader.scene(12)).map(row => row.text), [
    '[s15]Merged', '[s16]Second[s15]Extra[s15]First', '[s15]A[s16]B', 'Quiz[as1]A[as2]B',
  ])
  const app = fs.readFileSync('viewer/web/app.js', 'utf8')
  const playback = vm.createContext({})
  for (const name of ['quizPrompt', 'options', 'findAnswer']) {
    const fn = app.match(new RegExp('^function ' + name + '\\([^]*?^\\}', 'm'))
    vm.runInContext(fn[0], playback)
  }
  const [merged, expanded] = await reader.scene(12)
  const labels = playback.options(expanded.text)
  assert.deepEqual(Array.from(labels, c => c.id), [16, 15, 15])
  assert.equal(playback.findAnswer(labels, 15, labels[2].occurrence).text, 'First')
  assert.equal(playback.findAnswer(playback.options(merged.text), 16, 0, merged.officialChoices).text, 'B')
  const hobby = { ja: '昼寝', en: 'Naps' }
  assert.equal(reader.student('profiles', 7, 'Hobby', hobby), 'Fan hobby')
  assert.equal(reader.student('profiles', 8, 'Hobby', hobby), '昼寝')
  assert.equal(reader.student('items', 46, 'name', hobby), 'Fan item')
  assert.equal(reader.student('items', 46, 'description', { en: 'Original' }), 'Original')
  assert.equal(reader.student('items', 46, 'description', undefined), undefined)
  assert.equal(reader.spoken({ id: '7-10-1', text: hobby }), 'Fan line')
  assert.equal(reader.spoken({ id: '7-20-1', text: hobby }), '昼寝')
  const rows = await reader.scene(10)
  assert.deepEqual(rows, [{ text: 'Edited', branch: 3, name: 'New speaker' },
    { text: 'Fallback', club: 'Club' }, { text: '[s1]First' }])
  assert.equal(reader.episode({ id: 't1' }, 'book'), 'Student (Dress)')
  assert.equal(reader.episode({ id: 't1' }, 'momoStatus'), 'Status')
  assert.deepEqual(await reader.scene('t1'), [
    { group: 1, text: 'Hello' }, { group: 2, reply: true, next: 4, text: 'Okay' },
  ])
  pack = 'empty'
  await reader.loadLibrary()
  assert.equal(reader.localized(stat), 'センス')
  assert.equal(reader.label('Relationship Event'), '絆イベント')
  assert.equal(reader.searchPrompt(), '生徒名')
  assert.equal(reader.ui('field.42'), '目標')
  assert.equal(reader.ui('field.42.description'), undefined)
  assert.equal(reader.valentineItem({ item: 42, text }).name, 'Japanese')
  assert.equal(reader.student('profiles', 7, 'Hobby', hobby), '昼寝')
  pack = ''
  await reader.loadLibrary()
  assert.equal(reader.episode({ id: 'sample', title: 'Original' }, 'title'), 'Original')
  assert.equal((await reader.scene(10))[0].text, 'JA')
  assert.equal((await reader.scene('t1'))[1].text, 'Yes')
  assert.equal(files['scenes/10'][0].text, 'English')
  // Absent files are normal. A pack rarely covers every scene.
  pack = 'missing'
  await reader.loadLibrary()
  assert.equal(reader.label('Relationship Event'), '絆イベント')
  assert.equal((await reader.scene(10))[0].text, 'JA')
  assert.deepEqual(warnings, [])
  // Everything else falls back in the same way, but is reported.
  pack = 'demo'
  for (const key of ['fan/demo/10', 'fan/demo/library', 'scenes/library-ja', 'scenes/text-10']) failing.add(key)
  await reader.loadLibrary()
  assert.equal(reader.label('Relationship Event'), 'Relationship Event')
  assert.equal((await reader.scene(10))[0].text, 'English')
  assert.deepEqual(warnings.toSorted(), [...failing].sort().map(key => 'Continuing without ' + key))
  // The scene itself is required.
  failing.add('scenes/10')
  await assert.rejects(reader.scene(10), /Could not open/)
  console.log('Fan translation fallback and choice tests passed')
}
test().catch(error => { console.error(error); process.exitCode = 1 })
