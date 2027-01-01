const test = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const os = require('node:os')
const { catalogue, videos } = require('../viewer/StoryIndex.cjs')

test('video guides list original episodes, ordered scripts and separate field scenes', async t => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'story-guide-'))
  t.after(() => fs.rmSync(root, { recursive: true, force: true }))
  function write(name, data) {
    const file = path.join(root, name)
    fs.mkdirSync(path.dirname(file), { recursive: true })
    fs.writeFileSync(file, JSON.stringify(data))
  }
  const main = { category: 'Main Story', book: 'Rabbit', bookId: 'v4', bannerKey: 'act1-volume4',
    chapter: 'Chapter 2', chapterId: '2', title: 'Test', id: 'm103150', groups: [30, 20, 10], battle: { boundary: 2 } }
  const event = { category: 'Events', book: 'Ark', bookId: 'e822', chapter: 'Event 822',
    chapterId: 'default', title: 'Encounter', id: 'e822-1', groups: [40] }
  write('library.json', [main, event, { ...event, id: 'e50822-1' },
    ...[101, 102].map(id => ({ ...event, id: 'x' + id, groups: [id] }))])
  write('scenes/field-layout.json', { merges: [], missions: [
    { parent: event.id, id: '82201', number: 1, groups: [101, 102], divisor: 100 },
  ] })
  write('scenes/ui-labels.json', { en: { 'field.1': 'Objective' } })
  write('scenes/20.json', [{ video: 'sccutscene_demo' }])
  write('Cutscenes/ScCutscene_demo.mp4', '')
  const rows = await catalogue(root)
  assert.deepEqual(rows.map(r => r.scene || r.ep.id), ['m103150', 'e822-1', 101, 102])
  assert.equal(rows[0].section, 'Main Story · Act 1')
  assert.equal(rows[1].section, 'Events')
  videos(rows, root, root)
  const guide = dir => fs.readFileSync(path.join(root, dir, 'README.md'), 'utf8')
  assert.match(guide('EpisodeVideos'), /`m103150` .*?`x30` → `x20` → [*]Battle[*] → `x10`/)
  assert.match(guide('BattleVideos'), /m103150/)
  assert.match(guide('Cutscenes'), /sccutscene_demo.*found/)
  assert.match(guide('Cutscenes'), /music off/)
  assert.match(guide('EpisodeVideos'), /Mission 1.*Objective.*x101.*Objective.*x102/s)
})
