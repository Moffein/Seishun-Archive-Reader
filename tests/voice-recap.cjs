// Run with node --test tests/voice-recap.cjs. No game assets or server required.
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const test = require('node:test')
const vm = require('node:vm')

const settled = () => new Promise(setImmediate)
const both = { jp: 'jp/1.ogg', kr: 'kr/1.ogg' }

function recorder(language = 'both') {
  const clips = [], heard = []
  class Audio {
    constructor(file) {
      this.file = file
      this.playing = false
      clips.push(this)
    }
    play() {
      this.playing = true
      return Promise.resolve()
    }
    pause() {
      this.playing = false
    }
  }
  const viewer = vm.createContext({ Audio, prefs: { language, voice: 0.5 } })
  for (const name of ['lobbylines', 'voicerecap'])
    vm.runInContext(fs.readFileSync(path.join(__dirname, `../viewer/web/${name}.js`), 'utf8'), viewer, { filename: name + '.js' })
  return { ...viewer.recapPlayer(line => heard.push(line?.name ?? null)), clips, heard }
}

test('the recordings of a line play one after another', async () => {
  const { play, clips, heard } = recorder()
  play({ name: 'a', clips: [both, { jp: 'jp/2.ogg' }] })
  await settled()
  assert.deepEqual(clips.map(clip => clip.file), ['/jp/1.ogg'])
  clips[0].onended()
  await settled()
  assert.deepEqual(clips.map(clip => clip.file), ['/jp/1.ogg', '/jp/2.ogg'])
  assert.deepEqual(heard, ['a'])
  clips[1].onended()
  await settled()
  assert.deepEqual(heard, ['a', null])
})

test('another line takes over, and the same one stops', async () => {
  const { play, clips, heard } = recorder()
  const a = { name: 'a', clips: [both, both] }, b = { name: 'b', clips: [both] }
  play(a)
  play(b)
  await settled()
  assert.deepEqual(clips.map(clip => clip.playing), [false, true])
  clips[0].onended() // Too late to go on with the first line.
  await settled()
  assert.equal(clips.length, 2)
  play(b)
  assert.deepEqual(heard, ['a', null, 'b', null])
  assert.ok(clips.every(clip => !clip.playing))
})

test('a missing recording does not block the next one', async () => {
  const { play, clips, heard } = recorder()
  play({ name: 'a', clips: [both, both] })
  await settled()
  clips[0].onerror()
  await settled()
  clips[1].onerror()
  await settled()
  assert.deepEqual(heard, ['a', null])
})

test('Korean falls back to Japanese', async () => {
  const { play, clips } = recorder('kr')
  play({ name: 'a', clips: [both] })
  play({ name: 'b', clips: [{ jp: 'jp/2.ogg' }] })
  assert.deepEqual(clips.map(clip => clip.file), ['/kr/1.ogg', '/jp/2.ogg'])
})
