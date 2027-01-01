const assert = require('node:assert/strict')
const fs = require('node:fs')
const vm = require('node:vm')
const read = name => fs.readFileSync(__dirname + '/../viewer/web/' + name + '.js', 'utf8')
const stage = { style: { setProperty(key, value) { this[key] = value } } }
const library = {}
const prefs = { fanPack: 'sample' }
const sample = { id: 'sample', language: 'ru_RU', fallback: 'ja' }
const loaded = []
let broken = false
const warnings = []
const context = vm.createContext({
  console: { warn: message => warnings.push(message) },
  prefs, fanPacks: new Map([[sample.id, sample]]),
  storyLocale: () => prefs.fanPack ? sample.fallback : 'ko',
  $: id => id === 'stage' ? stage : library,
  document: { body: { style: {} }, fonts: { load: async () => [], add: face => loaded.push(face) } },
  FontFace: class {
    constructor(family, url) { this.url = url }
    async load() {
      if (broken) throw Error('busy')
      return this
    }
  },
})
vm.runInContext(read('localization') + '\n' + read('fonts'), context)
context.Option = class {
  constructor(text, value) { Object.assign(this, { text, value }) }
}
const options = vm.runInContext('packOptions', context)
const choices = new Map([
  ['current', { name: 'Demo', id: 'current', importFolder: 'Current Version' }],
  ['old', { name: 'Demo', id: 'old' }],
  ['other', { name: 'Other', id: 'other' }],
])
assert.deepEqual(Array.from(options(choices), o => [o.text, o.value]), [
  ['Demo (Current Version)', 'current'], ['Demo (old)', 'old'], ['Other', 'other'],
])
choices.delete('old')
assert.equal(options(choices)[0].text, 'Demo')

const select = () => vm.runInContext('selectStoryFonts(); storyFonts', context)

async function test() {
  await select()
  assert.equal(stage.lang, 'ru-RU')
  assert.equal(library.lang, 'ru-RU')
  assert.match(stage.style.fontFamily, /^"Archive Story", "Archive Story ja"/)
  sample.typography = { font: 'th', dialogueScale: 0.95, captionScale: 1.1 }
  sample.language = 'invalid language'
  sample.regular = sample.bold = true
  const pending = select()
  assert.equal(stage.lang, 'ja')
  assert.match(stage.style.fontFamily, /^"Archive Pack sample", "Archive Story th"/)
  assert.equal(stage.style['--dialogue-scale'], 0.95)
  assert.equal(stage.style['--caption-scale'], 1.1)
  prefs.fanPack = ''
  await Promise.all([select(), pending])
  assert.equal(loaded.length, 2)
  assert.equal(stage.lang, 'ko')
  assert.equal(stage.style.fontFamily, '')
  assert.equal(context.document.body.style.fontFamily, '')
  assert.equal(stage.style['--dialogue-scale'], 1)
  assert.equal(stage.style['--caption-scale'], 1)
  // A failure keeps the game font and is tried again on the next switch only.
  const other = { id: 'other', language: 'en', fallback: 'ja', regular: true }
  context.fanPacks.set(other.id, other)
  prefs.fanPack = 'other'
  broken = true
  await select()
  assert.equal(warnings.length, 1)
  assert.equal(loaded.length, 2)
  broken = false
  await select()
  await select()
  assert.equal(loaded.length, 3)
  assert.match(stage.style.fontFamily, /^"Archive Pack other"/)
  console.log('Fan font selection and reset passed')
}
test().catch(error => { console.error(error); process.exitCode = 1 })
