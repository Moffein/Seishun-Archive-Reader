'use strict'

// A field objective can also appear on an in-story banner. Keep its fallback
// numbering identical in both places.
function objectiveLabel(key, episode) {
  const number = episode.sideQuest ? episode.fieldNumber : episode.fieldPart || 1
  return { key, fallbackKey: 'Field Exploration', fallbackSuffix: ' ' + number }
}

// The compiler resolves stage gates and field dates. Missing or stale layouts
// leave the original scene rows available until the next import.
function groupFieldStories(entries, layout, { aliases, english, read, save, labelChapter = setChapterLabel }) {
  if (!layout?.missions?.length) return entries
  const lookup = new Map(entries.map(ep => [ep.id, ep]))
  const used = new Set(), before = new Map(), after = new Map()
  function consume(row, parent) {
    used.add(row)
    aliases.set(row.id, parent)
  }
  for (const merge of layout.merges) {
    const parent = lookup.get(merge.parent), tail = lookup.get(merge.tail)
    if (!parent || !tail || parent.bookId !== tail.bookId) continue
    parent.groups.push(...tail.groups)
    consume(tail, parent)
  }
  const eventBooks = new Set(), embeddedNumbers = new Map()
  for (const mission of layout.missions) {
    const anchor = lookup.get(mission.parent)
    if (!anchor) continue
    const rows = mission.groups.map(id => lookup.get('x' + id))
    if (!rows.length || rows.some(row => !row || used.has(row))) continue
    const embedded = !mission.id
    if (embedded && anchor.groups.length !== 2) continue
    const bucket = mission.before ? before : after
    if (!bucket.has(anchor)) bucket.set(anchor, [])
    const items = bucket.get(anchor)
    const objectives = []
    for (const id of mission.groups) {
      const key = 'field.' + (mission.side ? mission.id : Math.floor(id / mission.divisor))
      if (objectives.at(-1)?.key !== key) objectives.push({ key, groups: [] })
      objectives.at(-1).groups.push(id)
    }
    const legacy = embedded ? anchor.id : 'field-' + mission.id
    const folder = !mission.side && objectives.length > 1 ? legacy : undefined
    const previous = read(legacy, null)
    const oldGroups = embedded ? [anchor.groups[0], ...mission.groups, anchor.groups[1]] : mission.groups
    const completed = previous?.done && previous.fieldGroups === oldGroups.join(',')
    let number = mission.number
    if (embedded) {
      const chapter = JSON.stringify([anchor.bookId, anchor.chapterId])
      number = (embeddedNumbers.get(chapter) || 0) + 1
      embeddedNumbers.set(chapter, number)
      anchor.fieldBanners = {}
      // These Lore Pursuit openers contain only a title card. Keep their scene
      // and video slots in playback, but use the episode row as the folder.
      if (folder && ['m90101040', 'm90101060', 'm90101080'].includes(anchor.id))
        anchor.fieldHeader = true
      objectives.push({ ending: true, groups: anchor.groups.splice(1) })
    } else eventBooks.add(anchor.bookId)
    const chapter = mission.side ? english(mission.heading) || 'Field stories ' + mission.headingKey : anchor.chapter
    for (const [i, { key, groups, ending }] of objectives.entries()) {
      const split = objectives.length > 1
      const ep = {
        id: split ? 'field-' + groups[0] : legacy, category: anchor.category, book: anchor.book,
        bookId: anchor.bookId, chapterId: mission.side ? 'side:' + mission.headingKey : anchor.chapterId,
        chapter, art: anchor.art, icon: anchor.icon, bannerKey: anchor.bannerKey,
        groups, title: ending ? 'Ending' : english(key) || 'Field Episode ' + number,
        fieldNumber: number, fieldPart: split ? i + 1 : undefined,
        // The legacy ID identifies the mission even when search hides its first row.
        fieldFolder: folder, lastInFieldFolder: !!folder && i === objectives.length - 1,
        sourceId: anchor.id, fieldHeading: mission.heading, sideQuest: mission.side,
        fieldBanners: ending ? {} : { [groups[0]]: key },
      }
      ep.labelSources = { title: ending ? { key: 'Ending' } : objectiveLabel(key, ep) }
      if (mission.side)
        ep.labelSources.chapter = { key: mission.heading, fallbackKey: 'Field Exploration' }
      if (!embedded && split && !i && previous && !completed && previous.fieldGroups === oldGroups.join(',') && !read(ep.id, null))
        save(ep.id, previous)
      if (completed && split && !read(ep.id, null))
        save(ep.id, { done: true, fieldGroups: groups.join(',') })
      if (!embedded && split && !i) aliases.set(legacy, ep)
      items.push(ep)
      if (!ending) for (const id of groups) consume(lookup.get('x' + id), ep)
    }
  }
  const result = entries.filter(e => !used.has(e)).flatMap(e => [...(before.get(e) || []), e, ...(after.get(e) || [])])
  for (const e of result) {
    if (e.category !== 'Events' || !eventBooks.has(e.bookId) || e.chapterId !== 'default') continue
    labelChapter(e, 'Event Story')
  }
  return result
}

if (typeof module !== 'undefined') module.exports = { groupFieldStories }
