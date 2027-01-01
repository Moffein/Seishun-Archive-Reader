'use strict'

// Category names; must match Categories in LibraryModels.cs.
const MAIN_STORY = 'Main Story',
  EVENTS = 'Events',
  GROUP_STORIES = 'Group Stories',
  MINI_STORIES = 'Mini Stories',
  MOMOTALK = 'MomoTalk',
  MEMO_LOBBIES = 'MemoLobbies',
  TASK_STORIES = 'Task Stories',
  VIDEOS = 'Videos',
  CUSTOM = 'Custom'
const categories = [
  MAIN_STORY,
  EVENTS,
  GROUP_STORIES,
  MINI_STORIES,
  MOMOTALK,
  MEMO_LOBBIES,
  TASK_STORIES,
  VIDEOS,
  CUSTOM,
]
// No crossover flag in the tables. Add new student and event IDs here.
// Shokuhou Misaki, Saten Ruiko, Misaka Mikoto, Hatsune Miku.
const crossoverStudents = new Set(['t10080', 't26011', 't10079', 't20007'])
// Hatsune Miku Live and A Certain Scientific Record of Youth.
const crossoverEvents = new Set(['e807', 'e831'])
function isCrossover(ep) {
  return (ep.category === MOMOTALK && crossoverStudents.has(ep.bookId)) ||
    (ep.category === EVENTS && crossoverEvents.has(ep.bookId))
}
const eventBlocks = new Map(), eventParents = new Map(), expandedEvents = new Set()
function indexStoryEvents() {
  eventBlocks.clear()
  eventParents.clear()
  for (const { host, event, rows, from, split, music } of placedEvents(episodes)) {
    if (!eventBlocks.has(host)) eventBlocks.set(host, [])
    eventBlocks.get(host).push({ event, rows, from, split, music })
    for (const row of rows) eventParents.set(row, host)
    if (selection.category === EVENTS && selection.bookId === rows[0].bookId) {
      selection = { category: host.category, bookId: host.bookId, chapterId: host.chapterId, act: actNumber(host) }
      expandedEvents.add(rows[0].id)
    }
  }
}

function closeCompletedFolder(ep) {
  if (ep.fieldNumber) {
    if (ep.fieldFolder && !ep.lastInFieldFolder) return false
    if (ep.fieldFolder) expandedEvents.delete(ep.fieldFolder)
    return true
  }
  const host = eventParents.get(ep)
  if (!host) return false
  // Split events have a separate dropdown for each run of episodes.
  const block = eventBlocks.get(host).find(({ rows }) => rows.at(-1) === ep)
  if (block) expandedEvents.delete(block.rows[0].id)
  return !!block
}

function expandStoryEvent(ep) {
  if (ep.fieldHeader) expandedEvents.add(ep.id)
  if (ep.fieldFolder) expandedEvents.add(ep.fieldFolder)
  const host = eventParents.get(ep)
  if (!host) return ep
  const block = eventBlocks.get(host).find(({ rows }) => rows.includes(ep))
  expandedEvents.add(block.rows[0].id)
  return host
}

function applyContentFilter() {
  episodes = prefs.hideCrossoverContent ? allEpisodes.filter((ep) => !isCrossover(ep)) : allEpisodes
  byId = new Map(episodes.map((e) => [e.id, e]))
  indexStoryEvents()
  for (const [alias, ep] of duplicateAliases) byId.set(alias, ep)
  updateResume()
}
let allEpisodes = [],
  episodes = [],
  videos = {},
  byId,
  selection,
  list = []
const isChat = (ep) => ep?.kind === 'chat'
const isRelationship = (ep) => ep?.kind === 'relationship'

function updateResume() {
  const last = byId.get(read('last', ''))
  $('resume').hidden = !last
  if (!last) {
    $('resume').title = ''
    $('resume').onclick = null
  }
  if (last) {
    $('resume').title = labelFor(last, 'title')
    $('resume').onclick = async () => {
      const origin = read(last.id, null)?.origin
      if (isRelationship(last) && isChat(byId.get(origin?.id))) {
        const conversation = byId.get(origin.id)
        await select({
          ...conversation,
          chapterId: origin.view,
        })
      } else await select(last)
      if (!isChat(last)) await openStory(last, true)
    }
  }
}
function select(ep) {
  ep = expandStoryEvent(ep)
  $('query').value = ''
  selection = { category: ep.category, bookId: ep.bookId, chapterId: ep.chapterId, act: actNumber(ep) }
  return renderLibrary(true)
}
const actNumber = (episode) => {
  const keyedAct = episode.bannerKey?.match(/(?:^|-)act(\d+)(?:-|$)/)?.[1]
  return Number(keyedAct || (episode.category === MAIN_STORY ? 1 : 0)) || null
}
const shelfId = (episode) => `${episode.category}|${actNumber(episode) || ''}|${episode.bookId}`
const volumeTitle = (book) => book.replace(/^Act \d+ · /, '')
function chapterTitle(episode) {
  const chapter = labelFor(episode, 'chapter')
  return episode.labelSources?.chapter ? chapter
    : chapter.replace(/^Chapter ([0-9]+)/, (_, n) => libraryLabel('Chapter {0}', n))
}
// Manually curated Act 1.5 list. Omit chapters to include every chapter in that volume.
const manualActs = [
  {
    act: 1.5,
    entries: [
      { bannerKey: 'act1-volume4', chapters: ['2'] },
      { bannerKey: 'act1-volume5' },
      { bannerKey: 'act1-volume1', chapters: ['3'] },
      { bannerKey: 'act1-volume6' },
      {
        bannerKey: 'special-operation-act1-volume1',
        excludeEpisodes: { chapter: '1', from: 1, through: 12 },
        placeAct1After: 'act1-volume4',
      },
    ],
  },
]
// Volume-list image overrides, keyed by act then bannerKey. Values are bg_* names from Assets/images or .webp files from Assets/covers.
const volumeCovers = {
  1: { 'special-operation-act1-volume1': 'digest_1_9.webp' },
  1.5: {
    'act1-volume4': 'bg_cs_rabbit_12',
    'act1-volume1': 'bg_cs_abydos_18',
  },
}
// Volume and chapter covers share the kind, series and volume stem.
function mainChapterCover(ep) {
  const chapter = ep.chapterId
  const volume = /^(.+)_volume_(.+)\.webp$/i.exec(ep.art)
  return chapter && volume ? volume[1] + '_chapter_' + volume[2] + '_' + chapter + '.webp' : ep.art
}
const bannerUrl = (asset) =>
  asset.startsWith('covers/')
    ? '/' + asset
    : asset.toLowerCase().endsWith('.webp')
      ? '/covers/' + asset
      : '/images/' + asset + '.jpg'
function eventTitlePath(event) {
  const language = storyLanguages.get(storyLocale()).art
  return 'covers/event_' + event + '_' + language + '.webp'
}

function eventTitleId(ep) {
  return ep.logoId ?? (ep.art?.match(/^event_image_(\d+)\./) || ep.id.match(/^e(\d+)-/))?.[1]
}

// The background of the event's lobby. Without one, the picture of the Replay Menu.
let eventLobbies = {}
function eventCover(ep) {
  return eventLobbies[eventTitleId(ep)] || ep.art
}

function showEventTitle(ep) {
  const id = eventTitleId(ep)
  if (!id) return
  const path = eventTitlePath(id)
  const title = labelFor(ep, 'book')
  const logo = image(path, 'event-title', () => logo.replaceWith(title))
  logo.alt = title
  $('book').replaceChildren(logo)
}

function updateBanner(first) {
  const banner = $('banner')
  $('hero').classList.toggle('main-story', first.category === MAIN_STORY)
  let cover
  if (first.category === MAIN_STORY) cover = mainChapterCover(first)
  else if (first.category === EVENTS) cover = eventCover(first)
  // Older imports could pair a replay cover with a different section's banner.
  else if (first.category === TASK_STORIES && /^replay_contents_.+\.webp$/.test(first.art) &&
      first.bannerKey?.endsWith('_episodeselect.webp'))
    cover = first.art.replace(/\.webp$/, '_episodeselect.webp')
  else if ([TASK_STORIES, GROUP_STORIES, MINI_STORIES].includes(first.category) && first.bannerKey?.endsWith('.webp'))
    cover = first.bannerKey
  const background = cover ? 'covers/' + cover : 'bg_view_schale'
  banner.style.backgroundImage = 'url("' + bannerUrl(background) + '")'
  if (first.category === MAIN_STORY && cover && cover !== first.art) {
    // Fall back to the volume cover without overwriting a later chapter selection.
    const requested = banner.style.backgroundImage
    image(background, '', () => {
      if (banner.style.backgroundImage === requested)
        banner.style.backgroundImage = 'url("' + bannerUrl(first.art) + '")'
    })
  }
  const heading = $('heading')
  heading.querySelector('.chapter-info')?.remove()
  if (first.category === MAIN_STORY) {
    const info = element('div', '', 'chapter-info')
    const name = (labelFor(first, 'chapter') || first.chapter).replace(/^Chapter \d+(?:\s*[\u00b7?]\s*|$)/, '')
    if (name) info.append(element('div', name, 'chapter-name'))
    const description = labelFor(first, 'chapterDescription')
    if (description) info.append(element('div', description, 'chapter-description'))
    heading.append(info)
  } else if ([GROUP_STORIES, MINI_STORIES, TASK_STORIES].includes(first.category)) {
    const description = labelFor(first, 'volumeDescription')
    if (description) {
      const info = element('div', '', 'chapter-info')
      info.append(element('div', description, 'chapter-description'))
      heading.append(info)
    }
  }
  heading.scrollTop = 0
  const lead = $('lead')
  const cast = first.icon
    ? first.icon.replace(/^(student|npc)_portrait_/, '').replace('.webp', '')
    : ''
  lead.hidden = !cast
  lead.onerror = () => (lead.hidden = true)
  if (cast) portrait(lead, cast + '_spr', '01', lead.getBoundingClientRect().height)
}
const collapsedStudents = new Set(['done'])

function groupStudents(side) {
  const rows = [...side.querySelectorAll('.student')]
  for (const [key, title] of [['active', 'In-Progress'], ['unread', 'Unread'], ['done', 'Completed']]) {
    const section = element('details', '', 'student-section')
    section.dataset.section = key
    section.dataset.title = title
    section.append(element('summary', title), element('div', '', 'student-rows'))
    section.ontoggle = () => {
      if (!section.isConnected || $('listQuery').value.trim()) return
      if (section.open) collapsedStudents.delete(key)
      else collapsedStudents.add(key)
    }
    side.append(section)
  }
  const pending = []
  rows.forEach((row, index) => {
    row.dataset.order = index
    const line = row.querySelector('.student-preview')
    const id = line?.dataset.chat
    const answered = id && read(id, []).length > 0
    const hasHistory = answered || (id && read('sent.' + id, []).length > 0)
    const key = hasHistory ? chatSections.get(id) || (answered ? 'active' : 'unread') : 'unread'
    side.querySelector('[data-section="' + key + '"] .student-rows').append(row)
    if (hasHistory && !chatSections.has(id)) pending.push(line)
    else if (line) chatPreviews.observe(line)
  })
  // A finished chat may be offscreen or collapsed. Resolve saved conversations
  // once per session, limiting concurrent requests on large libraries.
  async function restore() {
    while (pending.length) {
      const line = pending.shift()
      if (!line.isConnected) return
      await loadChatPreview(line)
    }
  }
  for (let i = 0; i < 4; i++) restore()
}

function placeStudent(row, key) {
  if (row.parentElement.closest('.student-section')?.dataset.section === key) return
  const list = $('books').querySelector('[data-section="' + key + '"] .student-rows')
  const next = [...list.children].find(other => Number(other.dataset.order) > Number(row.dataset.order))
  list.insertBefore(row, next || null)
  updateStudentCounts()
  // Restoring other students' saved chats must not shift the reader's focus.
  if (!row.classList.contains('selected') || row.hidden) return
  list.closest('.student-section').open = true
  if (!$('listQuery').value.trim()) collapsedStudents.delete(key)
  row.scrollIntoView({ block: 'nearest', inline: 'nearest', container: 'nearest' })
}

function updateStudentCounts() {
  const searching = !!$('listQuery').value.trim()
  for (const section of $('books').querySelectorAll('.student-section')) {
    const count = section.querySelectorAll('.student:not([hidden])').length
    section.querySelector('summary').textContent = section.dataset.title + ' (' + count + ')'
    section.hidden = searching && !count
  }
}

// Tabs whose list can be searched by name, and what it holds.
const searchableLists = new Map([
  [EVENTS, 'events'],
  [GROUP_STORIES, 'group stories'],
  [MINI_STORIES, 'mini stories'],
  [MOMOTALK, 'students'],
  [TASK_STORIES, 'task stories'],
])

// Every typed word has to appear, so that symbols in between do not matter.
function matchesList(names) {
  return $('listQuery').value.toLowerCase().trim().split(/\s+/).every(word => names.includes(word))
}

// Events that share a card keep their own names for searching.
function bookNames(ep) {
  return [labelFor(ep, 'book'), ep.book, ep.originalBook].filter(Boolean).join('\n').toLowerCase()
}

function filterList() {
  const query = $('listQuery').value.trim()
  let matches = 0
  for (const row of $('books').querySelectorAll('.book')) {
    row.hidden = !matchesList(row.dataset.name)
    if (!row.hidden) matches++
  }
  for (const section of $('books').querySelectorAll('.student-section')) {
    section.open = !!query || !collapsedStudents.has(section.dataset.section)
  }
  updateStudentCounts()
  $('noMatches').hidden = matches > 0
}
$('listQuery').oninput = () => {
  filterList()
  $('books').scrollTo(0, 0)
}
function libraryShelves(all, cat, q) {
  const shelves = Map.groupBy(all, shelfId)
  if (!q && cat === MAIN_STORY) {
    const remaining = new Map(shelves)
    for (const section of manualActs) {
      for (const entry of section.entries) {
        const source = [...remaining.values()]
          .flat()
          .filter((episode) => episode.bannerKey === entry.bannerKey)
        if (!source.length) continue
        const items = source.filter((episode) => {
          const chapter = episode.chapterId
          if (entry.chapters && !entry.chapters.includes(chapter)) return false
          const excluded = entry.excludeEpisodes
          return !(
            excluded &&
            chapter === excluded.chapter &&
            episode.episodeNumber >= (excluded.from ?? 1) &&
            episode.episodeNumber <= excluded.through
          )
        })
        if (!items.length) continue
        const assigned = new Set(items.map((episode) => episode.id))
        for (const [id, group] of remaining) {
          if (!group.some((episode) => assigned.has(episode.id))) continue
          const rest = group.filter((episode) => !assigned.has(episode.id))
          if (rest.length) {
            remaining.set(id, rest)
            shelves.set(id, rest)
          } else {
            remaining.delete(id)
            shelves.delete(id)
          }
        }
        shelves.set(`${cat}|${section.act}|${items[0].bookId}`, items)
      }
    }
  }
  return shelves
}
function orderedShelves(shelves, cat) {
  const shelfEntries = [...shelves]
  if (cat === MOMOTALK) {
    const order = new Intl.Collator(displayLocale(), { sensitivity: 'base', numeric: true })
    shelfEntries.sort((a, b) => order.compare(labelFor(a[1][0], 'book'), labelFor(b[1][0], 'book')))
  }
  if (cat === MAIN_STORY)
    shelfEntries.sort(([a], [b]) => Number(a.split('|')[1] || 99) - Number(b.split('|')[1] || 99))
  if (cat === MAIN_STORY) {
    for (const entry of manualActs.flatMap((section) => section.entries)) {
      if (!entry.placeAct1After) continue
      const moving = shelfEntries.findIndex(
        ([id, items]) => Number(id.split('|')[1]) === 1 && items.some((episode) => episode.bannerKey === entry.bannerKey),
      )
      const anchor = shelfEntries.findIndex(
        ([id, items]) => Number(id.split('|')[1]) === 1 && items.some((episode) => episode.bannerKey === entry.placeAct1After),
      )
      if (moving < 0 || anchor < 0 || moving === anchor + 1) continue
      const [volume] = shelfEntries.splice(moving, 1)
      const newAnchor = shelfEntries.findIndex(
        ([id, items]) => Number(id.split('|')[1]) === 1 && items.some((episode) => episode.bannerKey === entry.placeAct1After),
      )
      shelfEntries.splice(newAnchor + 1, 0, volume)
    }
  }
  return shelfEntries
}
function episodeNumber(e, i, act) {
  return act === 1.5 && e.bannerKey === 'special-operation-act1-volume1' &&
      e.chapterId === '1'
        ? e.episodeNumber
        : i + 1
}

async function renderLibrary(scroll = false) {
  const q = $('query').value.toLowerCase().trim()
  const hasCustom = episodes.some((e) => e.category === CUSTOM)
  if (!hasCustom && selection.category === CUSTOM) selection = { ...selection, category: MAIN_STORY }
  const cat = selection.category
  $('tabs').replaceChildren(
    ...categories.filter((c) => c !== CUSTOM || hasCustom).map((c) =>
      button(
        libraryLabel(c),
        () => {
          $('query').value = ''
          selection = { category: c }
          $('books').scrollTop = 0
          renderLibrary(true)
        },
        c === cat && (!q || cat === MEMO_LOBBIES) ? 'selected' : '',
      ),
    ),
  )
  const studentList = cat === MOMOTALK && !q
  const searched = !q && searchableLists.get(cat)
  const listQuery = $('listQuery')
  $('listSearch').hidden = !searched
  $('noMatches').hidden = true
  $('noMatches').textContent = 'No matching ' + searched + '.'
  listQuery.placeholder = studentList ? localization.searchPrompt() : 'Search ' + searched
  listQuery.setAttribute('aria-label', 'Search ' + searched + (studentList ? ' by name or outfit' : ' by name'))
  // Selecting an entry keeps the search. Another tab starts without one.
  if (listQuery.dataset.category !== cat || q) listQuery.value = ''
  listQuery.dataset.category = cat
  const gallery = cat === MEMO_LOBBIES
  // Searching from here looks through the stories, like everywhere else.
  const films = cat === VIDEOS && !q
  $('shelves').hidden = gallery || films
  $('videos').hidden = !films
  $('memo').hidden = !gallery
  // Move the existing search only on tab changes so typing keeps focus.
  const search = $('query').closest('.search')
  if (gallery && search.parentElement !== $('memo')) $('memoGrid').before(search)
  if (!gallery && search.parentElement === $('memo')) $('resume').after(search)
  $('query').placeholder = gallery ? localization.searchPrompt() : 'Search all stories'
  $('query').setAttribute('aria-label', $('query').placeholder)
  if (gallery) {
    chooseMenuMusic()
    thread = null
    save('shelf', selection)
    return renderMemos(q, ++request)
  }
  if (films) {
    chooseMenuMusic()
    ++request
    thread = null
    save('shelf', selection)
    return renderVideos()
  }
  const matches = e => [e.meetup && meetupName(e), e.meetup?.person.book, e.originalBook, e.book, e.chapter, e.title, labelFor(e, 'book'), labelFor(e, 'chapter'), labelFor(e, 'title'), e.id, e.groups.join(' ')].join(' ').toLowerCase().includes(q)
  const all = episodes.filter(e => !eventParents.has(e) && (q
    ? matches(e) || (e.fieldFolder && byId.get(e.fieldFolder)?.fieldHeader && matches(byId.get(e.fieldFolder))) ||
      eventBlocks.get(e)?.some(({ rows }) => rows.some(matches))
    : e.category === cat))
  const shelves = libraryShelves(all, cat, q)
  let key = `${cat}|${selection.act ?? (cat === MAIN_STORY ? 1 : '')}|${selection.bookId}`
  // Resume may point to a chapter moved to a curated act (e.g. Decagrammaton).
  if (!q && cat === MAIN_STORY && selection.chapterId &&
      !shelves.get(key)?.some(e => e.chapterId === selection.chapterId)) {
    const match = [...shelves].find(([, items]) =>
      items.some(e => e.bookId === selection.bookId && e.chapterId === selection.chapterId))
    if (match) key = match[0]
  }
  if (!shelves.has(key)) key = shelves.keys().next().value
  const side = $('books')
  chatPreviews.disconnect()
  side.replaceChildren()
  if (!key) {
    chooseMenuMusic()
    ++request
    thread = null
    side.textContent = !q && cat === CUSTOM ? 'No custom stories yet.' : 'No matching stories.'
    $('details').hidden = $('chat').hidden = true
    return
  }
  const group = shelves.get(key),
    first = group[0]
  selection.category = first.category
  selection.bookId = first.bookId
  selection.act = Number(key.split('|')[1]) || actNumber(first)
  const chapters = orderedChapters(group)
  if (first.category === MOMOTALK) {
    if (!['messages', 'stories'].includes(selection.chapterId)) selection.chapterId = 'messages'
  } else if (!chapters.includes(selection.chapterId)) selection.chapterId = chapters[0]
  if (!q) save('shelf', selection)
  const active = group.find(ep => ep.chapterId === selection.chapterId) || first
  const shelfEntries = orderedShelves(shelves, cat)
  let shownAct = null
  for (const [id, items] of shelfEntries) {
    const e = id === key && active.chapterArtwork ? active : items[0],
      student = e.category === MOMOTALK,
      act = cat === MAIN_STORY ? Number(id.split('|')[1]) || actNumber(e) : null
    if (act && act !== shownAct) {
      side.append(element('div', `Act ${act}`, 'act-heading'))
      shownAct = act
    }
    const b = button(
      '',
      () => {
        selection = { category: e.category, bookId: e.bookId, act }
        // Open the event that was searched for, if another one comes first on its card.
        if (searched && !studentList && !matchesList(bookNames(items[0])))
          selection.chapterId = items.find(ep => matchesList(bookNames(ep)))?.chapterId
        renderLibrary()
      },
      'book' + (id === key ? ' selected' : '') + (student ? ' student' : ''),
    )
    const shelfAct = id.split('|')[1]
    const lobby = e.category === EVENTS && eventLobbies[eventTitleId(e)]
    const override = (lobby ? null : e.coverOverride) ?? volumeCovers[shelfAct]?.[e.bannerKey]
    const thumb = override || (e.category === EVENTS ? eventCover(e) : e.art) || e.icon
    const pic = thumb
      ? image(
          override ? bannerUrl(override).slice(1) : 'covers/' + thumb,
          null,
          override ? () => console.error('Volume-list cover override failed to load: ' + override) : undefined,
        )
      : element('div', e.book[0], 'placeholder')
    pic.loading = 'lazy'
    const title = element('span', volumeTitle(labelFor(e, 'book')))
    b.append(pic, title)
    const logo = e.category === EVENTS && eventTitleId(e)
    if (logo) {
      const art = image(eventTitlePath(logo), 'event-logo', () => art.remove())
      art.loading = 'lazy'
      pic.after(art)
    }
    if (searched) b.dataset.name = [...new Set(items.map(bookNames))].join('\n')
    if (studentList) {
      const chat = items.find(isChat)
      markBirthday(b, chat?.birthday)
      if (chat) {
        const line = element('em', '', 'student-preview')
        line.id = 'preview-' + chat.id
        title.append(line)
        const badge = element('strong', '', 'student-unread')
        badge.hidden = true
        b.append(badge)
        line.dataset.chat = chat.id
      }
    }
    if (!student || q)
      title.prepend(element('small', q ? e.category.toUpperCase() : items.length + ' EPISODES'))
    if (cat === MAIN_STORY && id === key) {
      const description = labelFor(items.find((episode) => labelFor(episode, 'volumeDescription')), 'volumeDescription')
      if (description) title.append(element('em', description, 'volume-description'))
    }
    side.append(b)
    if (scroll && id === key)
      requestAnimationFrame(() => b.scrollIntoView({ block: 'nearest', inline: 'nearest' }))
  }
  if (studentList) groupStudents(side)
  if (searched) filterList()
  const chat = first.category === MOMOTALK
  ++request
  $('details').hidden = chat
  $('chat').hidden = !chat
  if (chat) {
    chooseMenuMusic()
    const conversation = byId.get(first.bookId)
    const stories = episodes.filter((e) => isRelationship(e) && e.bookId === first.bookId)
    const mode =
      selection.chapterId === 'stories' || (q && group.every((e) => !isChat(e)))
        ? 'stories'
        : 'messages'
    return openChat(conversation || first, stories, mode, q ? new Set(group.map((e) => e.id)) : null)
  }
  thread = null
  $('book').textContent = labelFor(active.chapterArtwork ? active : first, 'book')
  $('book').style.fontSize = $('book').textContent.length > 50 ? 'clamp(16px,1.8vw,28px)' : ''
  $('kind').textContent = first.category
  if (first.category === EVENTS) showEventTitle(active.chapterArtwork ? active : episodes.find(e => e.category === EVENTS && e.bookId === first.bookId) || first)
  updateBanner(active)
  $('chapter').replaceChildren(...chapters.map(id => {
    return new Option(chapterTitle(group.find(e => e.chapterId === id)), id, false, id === selection.chapterId)
  }))
  showFruLinkButton(!q && first.category === MAIN_STORY && selection.act === 2)
  $('chapter').hidden = [EVENTS, GROUP_STORIES, MINI_STORIES, TASK_STORIES].includes(first.category) && chapters.length < 2
  $('chapter').onchange = () => {
    selection.chapterId = $('chapter').value
    if (first.chapterArtwork) return renderLibrary()
    if (!q) save('shelf', selection)
    updateBanner(group.find((e) => e.chapterId === selection.chapterId) || first)
    showEpisodes(group, q)
  }
  showEpisodes(group, q)
}
const valentineSearch = element('input')
valentineSearch.type = 'search'
valentineSearch.id = 'valentineSearch'
valentineSearch.hidden = true
$('episodes').before(valentineSearch)

function revealEpisode(ep) {
  const row = $('episodes').querySelector('[data-episode-id="' + CSS.escape(ep.id) + '"]')
  if (!row) return
  const closed = row.closest('details:not([open])')
  const target = closed ? closed.querySelector('summary') : row
  target.scrollIntoView({ block: 'nearest', inline: 'nearest', container: 'nearest' })
}

function showEpisodes(group, q) {
  function episodePanel(id) {
    const panel = element('details', '', 'story-event')
    panel.open = !!q || expandedEvents.has(id)
    panel.ontoggle = () => {
      if (!q && panel.isConnected) {
        if (panel.open) expandedEvents.add(id)
        else expandedEvents.delete(id)
        chooseMenuMusic(chapter)
      }
    }
    return panel
  }

  function episodeButton(e, i) {
    const progress = read(e.id, null)
    const el = button('', () => start(e), 'ep')
    el.dataset.episodeId = e.id
    const name = element('span', labelFor(e, 'title'))
    if (progress?.at > 0 && !progress.done) name.prepend(element('small', libraryLabel('IN PROGRESS')))
    const number = episodeNumber(e, i, selection.act)
    el.append(
      element('b', q ? '›' : String(number).padStart(2, '0')),
      name,
      element('em', progress?.done ? '✓' : '▶'),
    )
    if (e.fieldNumber || e.fieldBanners) {
      el.classList.add('field-mission')
      if (e.fieldNumber && !e.sideQuest) {
        el.classList.add('field-substory')
        if (!q) el.querySelector('b').textContent = fieldCode(e)
      }
      if (!e.fieldNumber) name.prepend(element('small', libraryLabel('Field Exploration')))
    }
    if (e.bandDetails) showBandDetails(e.bandDetails, name)
    if (e.meetup) {
      const student = meetupName(e)
      const portrait = image('covers/' + e.meetup.person.icon, 'valentine-portrait')
      portrait.loading = 'lazy'
      name.before(portrait)
      name.prepend(element('strong', student))
      const row = element('div', '', 'valentine-row')
      row.append(el)
      if (progress?.done && e.meetup.chocolate) {
        const chocolate = image(e.meetup.chocolate, '', () => row.classList.add('missing-chocolate'))
        chocolate.loading = 'lazy'
        const item = localization.valentineItem(e.meetup)
        const inspect = attachmentButton(chocolate, student, 'valentine-chocolate', { item, scale: 0.375 })
        inspect.setAttribute('aria-label', 'Enlarge chocolate from ' + student)
        row.append(inspect)
      }
      return row
    }
    return el
  }
  // Playback order is independent of whether the event rows are visible.
  list = []
  const container = $('episodes')
  container.replaceChildren()
  const chapter = group.filter(e => e.chapterId === selection.chapterId)
  chooseMenuMusic(chapter, !!q)
  valentineSearch.hidden = !chapter[0]?.meetup
  if (valentineSearch.hidden) {
    valentineSearch.value = ''
    valentineSearch.oninput = null
  } else {
    valentineSearch.placeholder = localization.searchPrompt()
    valentineSearch.setAttribute('aria-label', valentineSearch.placeholder)
    const order = new Intl.Collator(displayLocale(), { sensitivity: 'base', numeric: true })
    chapter.sort((a, b) => order.compare(meetupName(a), meetupName(b)))
  }
  let rowNumber = 0
  const folders = Map.groupBy(chapter.filter(ep => ep.fieldFolder), ep => ep.fieldFolder)
  chapter.forEach(ep => {
    if (ep.fieldHeader) {
      // Keep Next Episode and the original episode numbering intact.
      list.push(ep)
      rowNumber++
      return
    }
    if (ep.fieldFolder) {
      const rows = folders.get(ep.fieldFolder)
      if (ep !== rows[0]) return
      const panel = episodePanel(ep.fieldFolder)
      panel.classList.add('field-folder')
      const parent = byId.get(ep.fieldFolder)
      const summary = element('summary')
      if (parent?.fieldHeader) {
        summary.dataset.episodeId = parent.id
        panel.classList.add('field-episode')
        summary.append(element('b', String(parent.episodeNumber).padStart(2, '0')),
          element('span', labelFor(parent, 'title')))
      } else summary.append(element('span', fieldName(ep.fieldHeading) || fieldTitle(ep.fieldNumber)))
      if (!q) {
        const done = rows.filter(row => read(row.id, null)?.done).length
        summary.append(element('small', done + ' / ' + rows.length))
      }
      panel.append(summary, ...rows.map(row => episodeButton(row, row.fieldNumber - 1)))
      container.append(panel)
      list.push(...rows)
      return
    }
    list.push(ep)
    const heading = !q && !ep.sideQuest && (!ep.fieldPart || ep.fieldPart === 1) && fieldName(ep.fieldHeading)
    if (heading) container.append(element('div', heading, 'field-heading'))
    container.append(episodeButton(ep, ep.fieldNumber ? ep.fieldNumber - 1 : rowNumber++))
    for (const { event, rows, from, split } of eventBlocks.get(ep) || []) {
      const first = rows[0]
      const panel = episodePanel(first.id)
      const title = labelFor(first, 'book')
      const summary = element('summary')
      const logo = image(eventTitlePath(event), 'story-event-logo',
        () => logo.replaceWith(element('span', title)))
      logo.alt = title
      summary.append(logo)
      if (split) summary.append(element('span', from + '–' + (from + rows.length - 1), 'story-event-range'))
      // Nisir's Summit looks better with the picture of the Replay Menu.
      const cover = event === 821 ? first.art : eventCover(first)
      if (cover) summary.style.backgroundImage = 'url("' + bannerUrl('covers/' + cover) + '")'
      panel.append(summary, ...rows.map((row, i) => episodeButton(row, from - 1 + i)))
      container.append(panel)
      list.push(...rows)
    }
  })
  function updateCount() {
    $('amount').textContent = list.length + (list.length === 1 ? ' episode' : ' episodes')
    container.scrollTop = 0
  }
  if (!valentineSearch.hidden) {
    valentineSearch.oninput = () => {
      const term = valentineSearch.value.trim().toLowerCase()
      list = chapter.filter((ep, i) => {
        const match = meetupName(ep).toLowerCase().includes(term)
        container.children[i].hidden = !match
        return match
      })
      updateCount()
    }
    valentineSearch.oninput()
  } else updateCount()
}
$('query').oninput = () => renderLibrary(true)
