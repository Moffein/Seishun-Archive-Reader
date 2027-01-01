'use strict'

// Organize once, before filtering or rendering. Keep English titles for search
// and the reference guides. labelSources tell the viewer how to resolve
// display text when the language changes without regrouping the library.
async function organizeEvents(entries, { valentines, band, aliases, loadNpc, separatePatrol = false }) {
  // Resolve duplicate scenes before slicing the Main Story event ranges.
  const summer = groupBeachPatrol(entries, aliases)
  const unique = hideDuplicateArk(summer, aliases)
  // Move meetup records before pairing the remaining Patrol chapters.
  const grouped = await groupValentines(unique, valentines, loadNpc)
  const result = separatePatrol ? grouped : joinValentinePatrol(grouped)
  splitMinigames(result)
  groupBandStories(result, band)
  return result
}

function setChapterLabel(ep, key) {
  ep.chapter = key
  ep.labelSources = { ...ep.labelSources, chapter: { key } }
}

const valentineId = 'valentines'
const valentineBook = "Valentine's Day Promise"

// Story popup art includes the chocolate's frame and background. The first
// two meetup batches share the event01 artwork naming convention.
const chocolatePopupSeries = { 810: 'event01', 834: 'event01', 80000: 'event03', 80001: 'event04' }

async function groupValentines(entries, records, loadNpc) {
  const moved = new Set()
  if (records) {
    const students = new Map(entries.filter(ep => ep.kind === 'chat').map(e => [e.id, e]))
    const pending = []
    for (const ep of entries) {
      if (ep.category !== 'Events' || ep.groups.length !== 1) continue
      const group = ep.groups[0]
      const record = records[group]
      if (!record || !ep.id.startsWith('e' + record.event + '-')) continue
      const item = record.icon?.split('/').pop().toLowerCase()
      const person = students.get('t' + record.character)
      const series = chocolatePopupSeries[record.event]
      const key = item?.replace(/^event_vallentine_chocolate_/, '')
      const chocolate = item && (series ? 'images/' + series + '_' + key + '.png' : 'covers/' + item + '.webp')
      ep.meetup = { person, item: record.item, text: record.text, chocolate }
      if (!person) {
        const icon = item?.split('_').pop() || String(record.character)
        pending.push(loadNpc(group, icon).then(npc => { ep.meetup.person = npc }))
      }
      moved.add(ep)
    }
    await Promise.all(pending)
  } else {
    // Older imports have no meetup table. Preserve their existing shelf.
    entries.filter(e => e.id.startsWith('e810-')).slice(5).forEach(e => moved.add(e))
    entries.filter(e => /^e8000[01]-/.test(e.id)).forEach(e => moved.add(e))
  }
  if (!moved.size) return entries
  for (const ep of moved) {
    ep.bookId = ep.chapterId = valentineId
    ep.book = ep.chapter = valentineBook
    ep.labelSources = { book: { key: valentineBook }, chapter: { key: valentineBook } }
    ep.coverOverride = 'bg_cityoffice'
    ep.logoId = '80000'
    ep.art = ''
  }
  // Shelves follow insertion order, including when new events are imported.
  return entries.filter(e => !moved.has(e)).concat([...moved])
}

const minigameChapters = new Map([
  // EventContentSeason supplies the intro, MiniGameDefenseStage the other four.
  // Localize 2901335920 uses the same game name in all supported languages.
  ['e838', {
    title: 'Hi-Lo Ha-Lo',
    groups: new Set([10036120, 10036130, 10036140, 10036150, 10036160]),
  }],
  ['e860', {
    title: 'World Crab Martial Arts Tournament',
    groups: new Set([
      10055140, 10055150, 10055155, 10055160, 10055165, 10055170,
      10055175, 10055180, 10055185, 10055190, 10055195, 10055200,
    ]),
  }],
])

function splitMinigames(entries) {
  for (const ep of entries) {
    if (ep.category !== 'Events') continue
    const game = minigameChapters.get(ep.bookId)
    if (!game) continue
    if (ep.groups.some(id => game.groups.has(id))) {
      ep.minigame = true
      ep.chapterId = 'minigame'
      ep.chapterOrder = 1
      setChapterLabel(ep, game.title)
    } else if (ep.chapterId === 'default') {
      setChapterLabel(ep, 'Event Story')
    }
  }
}

// Event 836 puts the two Afterwords in the main scenario sequence and
// identifies them in the title cards instead of the usual Afterword flag.
const bandSections = ['Daily Stories', 'Training Events', 'Character Events', 'Endings']
const bandMembers = { Y: 't10092', K: 't10091', A: 't16015', N: 't10120' }

function groupBandStories(entries, bandData) {
  // Keep the ID even when multiple headings have identical official text.
  // Resolve at render time so switching packs updates the existing episode list.
  function bandLabel(id) {
    const values = bandData?.labels?.[id]
    if (values) return { key: 'band.' + id, values }
  }
  const band = entries.filter(ep => ep.bookId === 'e836')
  for (const ep of band) {
    const id = ep.groups[0]
    // The source title is a scenario tag (#Y-01, etc.). Read it once,
    // before any display title or translation is resolved.
    const member = /^#([YKAN])-0[1-4]$/.exec(ep.title)?.[1]
    let section = 0
    if (id === 10034090 || id === 10034100) section = 5
    else if (id >= 10034110 && id <= 10034190) section = 1
    else if (id === 11434010 || id === 11434020) section = 4
    else if (member) section = 3
    else if (bandData?.requirements?.[id] || /^11[0-3]340[36]0$/.test(String(id))) section = 2
    ep.chapterId = 'band:' + section
    ep.minigame = section > 0 && section < 5
    ep.chapterOrder = section
    if (section >= 2 && section <= 4) {
      const conditions = bandData?.requirements?.[id] || bandData?.endings?.[id] || []
      const stat = bandData?.stats?.[conditions[0]?.[0]]
      ep.bandDetails = {
        memberId: bandMembers[member],
        icon: section === 2 && stat?.icon ? stat.icon.toLowerCase() + '.webp' : null,
        heading: bandLabel(bandData?.replay?.[id]),
        requirements: conditions.map(([key, amount]) => ({
          label: bandLabel(bandData?.stats?.[key]?.label),
          amount,
        })),
      }
    }
    if (section === 0 || section === 5) {
      setChapterLabel(ep, section ? 'Afterword' : 'Event Story')
    } else {
      const title = 'Like No Tomorrow'
      const key = bandSections[section - 1]
      ep.chapter = title + ' — ' + key
      ep.labelSources = { chapter: { parts: [{ key: title }, { key }], separator: ' — ' } }
    }
  }
}

// EventContentChangeScenario pairs the entry and return for each of
// Wakamo's six encounters. Both the original and the rerun use these groups.
function joinValentinePatrol(entries) {
  const patrol = entries.filter(ep => ep.id.startsWith('e810-') && ep.bookId !== valentineId)
  const byGroup = new Map(entries.filter(ep => ep.id.startsWith('e811-')).map(ep => [ep.groups[0], ep]))
  const intro = patrol.filter(ep => [10009000, 10009005].includes(ep.groups[0]))
  const finale = patrol.find(ep => ep.groups[0] === 10009075)
  if (!intro.length || !finale || !byGroup.size) return entries
  const book = intro[0].book
  const encounters = []
  for (let n = 1; n <= 6; n++) {
    const entry = 10009000 + n * 10
    const pair = [byGroup.get(entry), byGroup.get(entry + 5)].filter(Boolean)
    for (const ep of pair) {
      ep.bookId = intro[0].bookId
      ep.chapterId = 'assault:' + n
      ep.originalBook = ep.book
      ep.book = book
      ep.chapter = n + ' · ' + pair[0].title
      ep.labelSources = {
        book: { id: ep.id, field: 'book', fallback: ep.originalBook },
        chapter: { id: pair[0].id, field: 'title', fallback: pair[0].title, prefix: n + ' · ' },
      }
      encounters.push(ep)
    }
  }
  if (!encounters.length) return entries
  for (const ep of intro) {
    ep.chapterId = 'prologue'
    setChapterLabel(ep, 'Prologue')
  }
  finale.chapterId = 'epilogue'
  setChapterLabel(finale, 'Epilogue')
  const ordered = [...intro, ...encounters, finale, ...patrol.filter(ep => ep !== finale && !intro.includes(ep))]
  const members = new Set(ordered)
  for (const [i, ep] of ordered.entries()) {
    ep.chapterArtwork = true
    // null ends this sequence and an absent nextId uses the normal episode list.
    ep.nextId = ordered[i + 1]?.id ?? null
  }
  const result = entries.filter(ep => !members.has(ep))
  result.splice(entries.findIndex(ep => members.has(ep)), 0, ...ordered)
  return result
}

// EventContentScenario lists the same patrol scripts under 848 and 854.
// Only suppress a Steel Continent entry when its Summer counterpart exists.
function groupBeachPatrol(entries, aliases) {
  const summer = entries.filter(ep => ep.id.startsWith('e848-'))
  const patrol = new Map()
  for (const ep of summer) {
    const [group] = ep.groups
    if (ep.groups.length !== 1 || group < 10046100 || group > 10046280 || group % 10 !== 0) continue
    patrol.set(group, ep)
    ep.patrolNumber = (group - 10046100) / 10 + 1
  }
  if (!patrol.size) return entries
  for (const ep of summer) {
    ep.chapterId = ep.patrolNumber ? 'patrol' : 'story'
    ep.minigame = !!ep.patrolNumber // The card game plays these scenes.
    const subtitle = "The Justice Task Force's Perpetual Summer Vacation"
    const number = { key: 'Chapter {0}', value: ep.patrolNumber ? 2 : 1 }
    ep.chapter = ep.patrolNumber ? 'Chapter 2 · ' + subtitle : 'Chapter 1'
    ep.labelSources = { chapter: ep.patrolNumber
      ? { parts: [number, { key: subtitle }], separator: ' · ' }
      : number }
    if (ep.patrolNumber > 1) {
      ep.title = 'Episode ' + ep.patrolNumber
      ep.labelSources.title = { key: 'Episode {0}', value: ep.patrolNumber }
    }
  }
  return entries.filter(ep => {
    if (!ep.id.startsWith('e854-') || ep.groups.length !== 1) return true
    const original = patrol.get(ep.groups[0])
    if (!original) return true
    aliases.set(ep.id, original)
    original.progressAlias = ep.id
    return false
  })
}

// Ark Conquest (50822) repeats the Volume F event. Keep any future unique scenes.
function hideDuplicateArk(entries, aliases) {
  const originals = new Map(entries.filter(ep => ep.id.startsWith('e822-'))
    .map(ep => [ep.groups.join(','), ep]))
  return entries.filter(ep => {
    if (!ep.id.startsWith('e50822-') || !ep.groups.length) return true
    const original = originals.get(ep.groups.join(','))
    if (!original) return true
    aliases.set(ep.id, original)
    original.progressAlias = ep.id
    return false
  })
}

// Insert events after stable story IDs. Optional ranges are one-based and inclusive
// in cleaned library order. Unassigned rows stay accessible in Events.
// music replaces the event's own song.
const storyEventSlots = [
  { after: 'm102200', event: 821 }, // Act 1, Volume F, Chapter 2, Episode 20
  { after: 'm103150', event: 822 }, // The Ark of Atrahasis Conquest
  { after: 'm104060', event: 823 }, // Phrenapates Showdown
  { after: 'm90002100', event: 854, from: 1, through: 26 }, // Steel Continent
  { after: 'm90002210', event: 854, from: 27, through: 29, music: 'theme_328.ogg' },
]
function* placedEvents(entries) {
  const hosts = new Map(entries.map(ep => [ep.id, ep]))
  for (const { after, event, from = 1, through, music } of storyEventSlots) {
    const host = hosts.get(after)
    if (!host) continue
    const source = entries.filter(e => e.category === EVENTS && e.id.startsWith('e' + event + '-'))
    const rows = source.slice(from - 1, through)
    if (rows.length) yield { host, event, rows, from, split: rows.length !== source.length, music }
  }
}

// A stable sort keeps the import order for ordinary chapters, moves
// minigames after Afterwords, and orders the band sections explicitly.
function orderedChapters(group) {
  const order = new Map(group.map(ep => [ep.chapterId, ep.chapterOrder ?? 0]))
  return [...order.keys()].sort((a, b) => order.get(a) - order.get(b))
}

if (typeof module !== 'undefined') module.exports = { organizeEvents, orderedChapters, setChapterLabel }
