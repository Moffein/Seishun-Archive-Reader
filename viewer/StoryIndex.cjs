'use strict'

// Offline English index. Use the viewer's content corrections without applying
// playback redirects, manual acts, user filters or translation preferences.
const fs = require('node:fs')
const path = require('node:path')
const { organizeEvents, orderedChapters, setChapterLabel } = require('./web/events.js')
const { groupFieldStories } = require('./web/field.js')

const order = new Intl.Collator('en', { numeric: true, sensitivity: 'base' })
const cell = value => String(value ?? '').replace(/\s+/g, ' ').trim()
  .replace(/([\\|*_[\]`<>])/g, '\\$1')
const code = id => '`' + id + '`'

function json(file, fallback) {
  if (fallback !== undefined && !fs.existsSync(file)) return fallback
  return JSON.parse(fs.readFileSync(file, 'utf8').replace(/^\uFEFF/, ''))
}

function save(folder, lines) {
  const file = path.join(folder, 'README.md')
  const content = lines.join('\n') + '\n'
  if (fs.existsSync(file) && fs.readFileSync(file, 'utf8') === content) return
  fs.mkdirSync(folder, { recursive: true })
  const temp = file + '.' + process.pid + '.tmp'
  fs.writeFileSync(temp, content)
  fs.renameSync(temp, file)
}

async function catalogue(assets) {
  const scenes = name => path.join(assets, 'scenes', name + '.json')
  const aliases = new Map()
  const labels = json(scenes('ui-labels'), {}).en || {}
  const english = key => labels[key]
  const entries = await organizeEvents(json(path.join(assets, 'library.json')), {
    aliases, separatePatrol: true, valentines: json(scenes('valentines'), null),
    band: json(scenes('band'), null),
    loadNpc: async (id, icon) => ({ book: json(scenes(id), []).find(line => line.name)?.name || icon }),
  })
  const expanded = groupFieldStories(entries, json(scenes('field-layout'), null), {
    aliases, english, read: () => null, labelChapter: setChapterLabel,
  })
  const regular = expanded.filter(e => !e.fieldNumber)
  const missions = Map.groupBy(expanded.filter(e => e.fieldNumber), e => e.sourceId)
  const result = []
  const categories = ['Main Story', 'Events', 'Group Stories', 'Mini Stories', 'MomoTalk', 'Task Stories']
  for (const category of new Set([...categories, ...regular.map(e => e.category)])) {
    const books = [...Map.groupBy(regular.filter(e => e.category === category), e => e.bookId).values()]
    if (category === 'MomoTalk') books.sort(([a], [b]) => order.compare(a.book, b.book))
    for (const book of books) {
      const act = book[0].bannerKey?.match(/(?:^|-)act(\d+)(?:-|$)/)?.[1] || 1
      const section = category === 'Main Story' ? category + ' · Act ' + act : category
      for (const chapterId of orderedChapters(book)) {
        const batch = book.filter(e => e.chapterId === chapterId)
        if (batch[0].meetup) batch.sort((a, b) => order.compare(a.meetup.person.book, b.meetup.person.book))
        const first = batch[0]
        const chapter = /^Event \d+$/.test(first.chapter) ? 'Event Story' : first.chapter
        const heading = first.book + (!chapter || chapter === first.book ? '' : ' — ' + chapter)
        const fields = []
        let n = 0
        for (const ep of batch) {
          const number = ep.kind === 'chat' ? '' : String(ep.episodeNumber || n + 1)
          if (ep.kind !== 'chat') n++
          const title = ep.meetup ? ep.meetup.person.book + ' — ' + ep.title : ep.title
          if (!ep.fieldBanners && (ep.groups.length || ep.kind === 'chat' || ep.battle))
            result.push({ section, heading, number, title, ep })
          const parts = missions.get(ep.id) || []
          if (ep.fieldBanners) parts.unshift(ep)
          const sceneNumbers = new Map()
          for (const part of parts) {
            const side = part.sideQuest
            const mission = part.fieldNumber || parts[1]?.fieldNumber || number
            const label = ep.fieldBanners ? ep.title : english(part.fieldHeading)
            const name = (side ? 'Side Mission ' : 'Mission ') + mission + (label ? ' — ' + label : '')
            const group = (chapter === 'Event Story' ? first.book : heading) + ' — Field Exploration'
            for (const id of part.groups) {
              const sceneNumber = (sceneNumbers.get(name) || 0) + 1
              sceneNumbers.set(name, sceneNumber)
              fields.push({
                section, heading: group, mission: name, number: String(sceneNumber),
                title: part === ep ? 'Opening' : part.title, ep: part, scene: id, side,
              })
            }
          }
        }
        // Keep side missions separate even when a stage unlocks both kinds.
        result.push(...fields.filter(e => !e.side), ...fields.filter(e => e.side))
      }
    }
  }
  return result
}

function table(intro, header, rows, render) {
  const lines = [...intro]
  let section, heading, mission
  for (const row of rows) {
    const cells = render(row)
    if (!cells.length) continue
    if (row.section !== section) {
      section = row.section
      lines.push('', '## ' + cell(section))
      heading = undefined
    }
    if (row.heading !== heading || row.mission !== mission) {
      if (row.heading !== heading) lines.push('', '### ' + cell(row.heading))
      heading = row.heading
      mission = row.mission
      if (mission) lines.push('', '#### ' + cell(mission))
      lines.push('', '| No. | Episode / objective | ' + header.join(' | ') + ' |', '|---|---|' + '---|'.repeat(header.length))
    }
    for (const extra of cells)
      lines.push('| ' + cell(row.number) + ' | ' + cell(row.title) + ' | ' + extra.join(' | ') + ' |')
  }
  return lines
}

function sceneVideos(assets) {
  const cache = new Map()
  return id => {
    if (!cache.has(id)) {
      const steps = json(path.join(assets, 'scenes', id + '.json'), [])
      const videos = steps.map(s => s.video).filter(Boolean)
      cache.set(id, videos)
    }
    return cache.get(id)
  }
}

const groups = row => row.scene ? [row.scene] : row.ep.groups

function videos(rows, assets, root) {
  const videosFor = sceneVideos(assets)
  const folder = name => path.join(root, name)
  const note = 'Use .webm or .mp4. Recordings are checked on playback. This guide is regenerated at startup.'
  save(folder('EpisodeVideos'), table([
    '# Episode videos', '', note, '',
    'Place files in Before or After, for example `Before/m10002.webm` or `After/m10002.mp4`.',
    'WebM takes priority. Resuming skips the opening video. After plays before episode completion.',
    'Use x followed by a script ID for a scene. For example `After/x11020.webm` plays before the battle in First Day at Abydos, and `Before/x11025.webm` plays after it.',
    'Episode Before plays first, then each scene’s Before and After in the order below, then episode After. Battle recordings still belong in BattleVideos.',
    'Field Exploration uses scene slots only. The next scene’s Before plays before its objective banner.',
    'A shared scene filename applies wherever that script plays. When episode and scene IDs match, one file plays once. Chat messages and MemoLobbies have no video slots.',
  ], ['Episode ID', 'Scene IDs in playback order'], rows, row => {
    if (row.ep.kind === 'chat') return []
    const sequence = groups(row).map(id => code('x' + id))
    if (row.ep.battle) sequence.splice(row.ep.battle.boundary ?? 0, 0, '*Battle*')
    return [[row.scene ? '—' : code(row.ep.id), sequence.join(' → ')]]
  }))
  save(folder('BattleVideos'), table([
    '# Battle video overrides', '', note, '',
    'Use one recording per battle, for example `m10002.mp4`. Its video and audio replace the battle and result screens.',
  ], ['File name'], rows, row => row.ep.battle && !row.scene ? [[code(row.ep.id)]] : []))
  const dir = folder('Cutscenes')
  const present = new Set((fs.existsSync(dir) ? fs.readdirSync(dir, { withFileTypes: true }) : [])
    .filter(f => f.isFile() && /\.(webm|mp4)$/i.test(f.name)).map(f => path.parse(f.name).name.toLowerCase()))
  const seen = new Set()
  save(dir, table([
    '# In-game cutscenes', '', note, '',
    'Use the listed name, for example `ScCutScene_13000_01.webm`. Status reflects the last startup.',
    'Record with the game’s music off, but keep sound effects and voices on. The reader plays the story’s music during cutscenes, so music in the recording would be heard twice.',
  ], ['File name', 'Recording'], rows, row => {
    const names = groups(row).flatMap(videosFor)
      .filter(v => /^sccutscene_/i.test(v)).map(v => path.parse(v).name.toLowerCase())
    const files = []
    for (const name of names) {
      if (seen.has(name)) continue
      seen.add(name)
      files.push([code(name) + (names.length > 1 ? ' (' + (files.length + 1) + ')' : ''), present.has(name) ? 'found' : 'missing'])
    }
    return files
  }))
}

if (require.main === module) {
  const [mode, assets, root] = process.argv.slice(2)
  catalogue(assets).then(rows => {
    if (mode === 'videos') videos(rows, assets, root)
    else throw Error('Expected videos')
  }).catch(error => { console.error(error); process.exitCode = 1 })
}
module.exports = { catalogue, videos }
