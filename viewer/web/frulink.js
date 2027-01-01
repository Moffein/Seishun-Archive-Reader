'use strict'

// The message board of Act 2. Its data comes from import/frulink.py, or is null in older libraries.
let frulink = null

// Some episodes are a folder of parts in the library. Their own entry only holds the title card.
function episodeFinished(id) {
  const parts = byId.get(id)?.fieldHeader ? episodes.filter(episode => episode.fieldFolder === id) : []
  return parts.length ? parts.every(part => read(part.id, null)?.done) : !!read(id, null)?.done
}

// A post appears once its episode is finished and the post it replies to has appeared.
function visiblePosts() {
  // Posts without a story belong to chapters that are not out yet, unless the import found no links at all.
  const linked = frulink.posts.some(post => post.story)
  const finished = new Map()
  const appeared = [] // The latest post of each level. Replies directly follow the post above them.
  return frulink.posts.filter(({ story, level = 0 }) => {
    if (story && !finished.has(story)) finished.set(story, episodeFinished('m' + story))
    appeared[level] = (story ? finished.get(story) : !linked) && (!level || appeared[level - 1])
    return appeared[level]
  })
}

// Episodes can be read in any order, which adds posts between older ones. Remember every post that was read.
function readPosts() {
  const saved = read('frulink', [])
  return new Set(Array.isArray(saved) ? saved : [])
}

// Texts keep their Localize ID as key, so a fan translation can replace each of them.
function boardText(id) {
  return localization.localized({ key: 'frulink.' + id, values: frulink.labels[id] }) || ''
}

function showFruLinkButton(visible) {
  const entry = $('frulinkButton')
  entry.hidden = !visible || !frulink
  if (entry.hidden) return
  const name = boardText(frulink.info.name)
  const seen = readPosts()
  const unread = visiblePosts().filter(post => !seen.has(post.id)).length
  entry.replaceChildren(image('covers/sns_mainstory_01.webp'), element('span', name))
  if (unread) entry.append(element('strong', unread > 99 ? '99+' : String(unread), 'frulink-unread'))
  entry.setAttribute('aria-label', unread ? `${name}, ${unread} new messages` : name)
  entry.onclick = openFruLink
}

// Name the chapter of the story that gives out a post.
function postChapter(post) {
  const episode = byId.get('m' + post.story)
  return episode && [volumeTitle(labelFor(episode, 'book')), chapterTitle(episode)].join(' · ')
}

function postElement(post) {
  const profile = frulink.profiles[post.profile]
  const name = boardText(profile.name)
  const row = element('article', '', 'frulink-post')
  row.style.setProperty('--level', Math.min(post.level || 0, 4))
  row.classList.toggle('frulink-reply', !!post.level)
  if (post.repostedBy) {
    const by = element('small', boardText(frulink.profiles[post.repostedBy].name), 'frulink-reposted')
    by.title = 'Reposted'
    row.append(by)
  }
  const author = element('div', '', 'frulink-author')
  author.append(element('strong', name))
  if (profile.verified) author.append(image('covers/sns_icon_admin.webp', 'frulink-verified'))
  author.append(element('small', boardText(profile.handle)))
  row.append(image('covers/' + profile.icon + '.webp', 'frulink-icon'), author, element('p', boardText(post.text)))
  for (const picture of post.images || []) {
    const version = frulink.versions[picture]?.[storyLocale()] || picture
    const thumbnail = image('covers/' + version + '.webp', '', () => trigger.remove())
    thumbnail.loading = 'lazy'
    const trigger = attachmentButton(thumbnail, name, 'frulink-picture')
    row.append(trigger)
  }
  const counts = element('footer')
  for (const [kind, label] of [['reposts', 'Reposts'], ['likes', 'Likes']]) {
    const count = element('span', String(post[kind] || 0), 'frulink-' + kind)
    count.title = label
    counts.append(count)
  }
  row.append(counts)
  return row
}

function openFruLink() {
  const board = element('dialog', '', 'frulink')
  board.lang = $('library').lang // Selects the letter shapes of the language.
  const { name, status, title, description } = frulink.info
  board.setAttribute('aria-label', boardText(name))
  const bar = element('div', '', 'frulink-bar')
  const close = button('×', () => board.close())
  close.setAttribute('aria-label', 'Close')
  bar.append(image('covers/sns_icon_title.webp'), image('covers/sns_imgfont_title.webp'), close)
  const about = element('div', '', 'frulink-about')
  const copy = element('div')
  copy.append(element('strong', boardText(title)), element('p', boardText(description)))
  about.append(element('span', boardText(status), 'frulink-status'), copy)

  const area = element('div', '', 'frulink-posts')
  area.tabIndex = 0
  const posts = visiblePosts()
  const seen = readPosts()
  const rows = []
  let chapter, wasNew = false
  for (const post of posts) {
    const heading = postChapter(post)
    if (heading && heading !== chapter) area.append(element('div', heading, 'frulink-chapter'))
    chapter = heading || chapter
    const isNew = !seen.has(post.id)
    if (isNew && !wasNew) area.append(element('div', 'New messages', 'frulink-new'))
    wasNew = isNew
    const row = postElement(post)
    row.classList.toggle('frulink-unseen', isNew)
    rows.push(row)
    area.append(row)
  }
  if (!posts.length) area.append(element('p', 'No posts yet. They appear as you finish episodes of Act 2.', 'frulink-empty'))
  board.append(bar, about, area)
  document.body.append(board)
  board.showModal()
  area.focus({ preventScroll: true })

  // Start at the message above the first new one, or at the end without new ones.
  const first = posts.findIndex(post => !seen.has(post.id))
  if (first > 0) area.scrollTop = rows[first - 1].offsetTop - 10
  else if (first < 0) area.scrollTop = area.scrollHeight
  // A message counts as read once its end was visible. That includes those above it.
  const update = () => {
    if (!board.open) return // A last scroll event can follow the closing, without a layout.
    const bottom = area.scrollTop + area.clientHeight + 1
    const end = rows.findLastIndex(row => row.offsetTop + row.offsetHeight <= bottom) + 1
    const before = seen.size
    for (const post of posts.slice(0, end)) seen.add(post.id)
    if (seen.size > before) save('frulink', [...seen].sort((a, b) => a - b))
  }
  area.onscroll = update
  update()

  let outside = false
  board.onpointerdown = e => { outside = e.target === board }
  board.onclick = e => { if (outside && e.target === board) board.close() }
  board.onclose = () => {
    board.remove()
    showFruLinkButton(!$('frulinkButton').hidden)
    $('frulinkButton').focus({ preventScroll: true })
  }
}
