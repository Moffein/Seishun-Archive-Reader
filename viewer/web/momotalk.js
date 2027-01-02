'use strict'

// Match the English profile dates, including dates without an ordinal suffix.
const monthDay = new Intl.DateTimeFormat('en-US', { month: 'long', day: 'numeric' })
function markBirthday(node, birthday) {
  node.dataset.birthday = (birthday || '').replace(/(\d)(st|nd|rd|th)$/i, '$1')
  node.classList.toggle('birthday-today', node.dataset.birthday === monthDay.format(new Date()))
}
let birthdayTimer
function refreshBirthdays() {
  clearTimeout(birthdayTimer)
  const now = new Date()
  const today = monthDay.format(now)
  for (const node of document.querySelectorAll('#books [data-birthday], #chatProfile[data-birthday]'))
    node.classList.toggle('birthday-today', node.dataset.birthday === today)
  const midnight = new Date(now.getFullYear(), now.getMonth(), now.getDate() + 1)
  birthdayTimer = setTimeout(refreshBirthdays, midnight - now + 100)
}
document.addEventListener('visibilitychange', refreshBirthdays)
window.addEventListener('focus', refreshBirthdays)
refreshBirthdays()

const isIncoming = m => !m.reply && !!(m.text || m.image)

function chatAttachment(file, sender) {
  return attachmentButton(image('images/' + file, 'attachment'), sender, 'attachment-button')
}

function showChatProfile(ep) {
  markBirthday($('chatProfile'), ep.birthday)
  const portrait = $('profilePortrait')
  portrait.replaceChildren()
  if (ep.icon) {
    const icon = image('covers/' + ep.icon, 'profile-icon', () => icon.remove())
    portrait.append(icon)
  }
  $('contact').textContent = labelFor(ep, 'book')
  $('profileStatus').textContent = labelFor(ep, 'momoStatus') || ''
  const birthday = labelFor(ep, 'birthday')
  $('birthdayText').textContent = birthday || ''
  $('profileBirthday').hidden = !birthday
  showStudentButton(ep)
}

// Follow the same reply branch for the sidebar and the open conversation.
function* chatBlocks(groups, answers, id = groups.keys().next().value) {
  const seen = new Set()
  let i = 0
  while (id && !seen.has(id) && groups.has(id)) {
    seen.add(id)
    const block = groups.get(id)
    const reply = block[0].reply
    if (reply && answers[i] === undefined) {
      yield { block, reply, i }
      return
    }
    const show = reply ? [block[answers[i++]] || block[0]] : block
    yield { id, block, reply, i, show }
    id = show.at(-1).next
  }
}

// Saved replies are one list for the whole chat. Each episode knows its part of the list.
// Every branch ends before the next episode, so another choice never changes a later one.
function chatEpisodes(groups, answers) {
  const episodes = []
  for (const part of chatBlocks(groups, answers)) {
    const first = part.block[0]
    if (!episodes.length || first.episodeStart)
      episodes.push({ id: first.group, from: part.show && part.reply ? part.i - 1 : part.i, count: 0, blocks: [] })
    const episode = episodes.at(-1)
    episode.blocks.push(part)
    if (part.show && part.reply) episode.count++
  }
  return episodes
}

// A restarted episode has replies of its own until it is finished again.
function restartedBlocks(groups, id, answers) {
  const blocks = []
  for (const part of chatBlocks(groups, answers, id)) {
    if (blocks.length && part.block[0].episodeStart) break
    blocks.push(part)
  }
  return blocks
}

// Restarted episodes by their first group, with the replies and messages since.
function readRestarts(id, groups) {
  return new Map(Object.entries(read('restart.' + id, null) ?? {})
    .map(([group, { answers, sent }]) => [Number(group), { answers, sent: new Set(sent) }])
    .filter(([group]) => groups.has(group)))
}

// An open choice in a restarted episode counts like one at the end of the chat.
function chatStatus(groups, answers, sent, restarts) {
  const summary = chatSummary(groups, answers, sent)
  return restarts.size ? { ...summary, unread: summary.unread || 1, started: true } : summary
}

// Count only the current batch. A pending action keeps one badge until resolved.
function chatSummary(groups, answers, sent) {
  let message, unread = 0, started = answers.length > 0
  for (const { id, block, reply, i, show } of chatBlocks(groups, answers)) {
    if (unread && block[0].episodeStart) break
    if (!show) return { message, unread: unread || 1, started }
    for (const [position, m] of show.entries()) {
      if (!reply && (m.text || m.image)) {
        // Earlier batches are implicit in saved replies. Unopened chats preview
        // the first message but still count it until it appears in the reader.
        const delivered = i < answers.length || sent.has(id + ':' + position)
        if (delivered || !message) message = m
        if (!delivered) unread++
      }
      const story = m.story && byId.get('r' + m.story)
      // An invitation counts only after all messages leading to it are visible.
      if (story && !unread) started = true
      if (story && (unread || !read(story.id, null)?.done))
        return { message, unread: unread || 1, started }
    }
  }
  return { message, unread, started }
}

const chatSections = new Map()

function setChatPreview(line, { message, unread, started }) {
  const section = !unread ? 'done' : started ? 'active' : 'unread'
  chatSections.set(line.dataset.chat, section)
  placeStudent(line.closest('.student'), section)
  const badge = line.closest('.student').querySelector('.student-unread')
  badge.hidden = !unread
  badge.textContent = String(unread)
  const text = message?.text ? display(message.text) : message?.image ? '\u{1f5bc}' : ''
  line.textContent = line.title = text
}

async function loadChatPreview(line) {
  const id = line.dataset.chat
  try {
    const messages = await loadScene(id)
    if (!line.isConnected || line.textContent) return
    const answers = read(id, [])
    const sent = new Set(read('sent.' + id, []))
    const groups = Map.groupBy(messages, m => m.group)
    setChatPreview(line, chatStatus(groups, answers, sent, readRestarts(id, groups)))
  } catch (error) {
    console.warn('Could not load MomoTalk preview', id, error)
  }
}

const chatPreviews = new IntersectionObserver(entries => {
  for (const { target, isIntersecting } of entries) {
    if (!isIntersecting || !target.isConnected) continue
    chatPreviews.unobserve(target)
    loadChatPreview(target)
  }
}, { rootMargin: '160px' })

async function openChat(ep, stories, mode = 'messages', matches = null) {
  const ticket = ++request
  thread = isChat(ep) ? ep : null
  chatView = mode
  showChatProfile(ep)
  $('chat').setAttribute('aria-busy', 'true')
  $('messages').textContent = 'Loading conversation…'
  $('reply').replaceChildren()
  $('relationshipStories').replaceChildren()
  $('showMessages').disabled = $('showStories').disabled = true
  let messages
  try {
    messages = isChat(ep) ? await loadScene(ep.id) : []
  } finally {
    if (ticket === request) $('chat').setAttribute('aria-busy', 'false')
  }
  if (ticket !== request) return
  const groups = Map.groupBy(messages, (m) => m.group)
  const chat = $('messages')
  const answers = read(ep.id, [])
  const sentKey = 'sent.' + ep.id
  const sent = new Set(read(sentKey, []))
  const restarts = readRestarts(ep.id, groups)
  const preview = $('preview-' + ep.id)
  const active = () => ticket === request && !chat.hidden && !$('chat').hidden && !$('library').hidden
  const saveRestarts = () => save('restart.' + ep.id, restarts.size ? Object.fromEntries(
    [...restarts].map(([id, { answers, sent }]) => [id, { answers, sent: [...sent] }])) : null)

  // The chat and each restarted episode deliver their messages on their own, restarted ones first.
  let deliveries = [], timeout, ended = false
  function step(delivery) {
    const { messages, panel, sent: own } = delivery
    const before = [...own].join()
    delivery.started = true
    if (messages.next().done) deliveries = deliveries.filter(other => other !== delivery)
    if ([...own].join() !== before) {
      if (own === sent) save(sentKey, [...sent])
      else saveRestarts()
    }
    if (preview) setChatPreview(preview, chatStatus(groups, answers, sent, restarts))
    $('reply').textContent = ended && !restarts.size ? 'End of conversation' : ''
    if (panel) panel.lastElementChild?.scrollIntoView({ block: 'nearest', inline: 'nearest', container: 'nearest' })
    else chat.scrollTop = chat.scrollHeight
  }
  function advanceChat() {
    clearTimeout(timeout)
    if (!deliveries.length || !active()) return
    if (document.hidden || document.querySelector('dialog[open]')) {
      timeout = setTimeout(advanceChat, 200)
      return
    }
    const fresh = () => deliveries.find(delivery => !delivery.started)
    if (!fresh()) step(deliveries[0])
    while (fresh()) step(fresh())
    if (deliveries.length) timeout = setTimeout(advanceChat, 1500)
  }
  function draw() {
    chat.replaceChildren()
    $('reply').replaceChildren()
    ended = false
    deliveries = [{ messages: conversation(), sent }]
    advanceChat()
  }
  $('chat').onclick = event => {
    if (!event.target.closest('button, a, input, select, textarea, [role="button"]')) advanceChat()
  }

  function* conversation() {
    for (const { id, blocks } of chatEpisodes(groups, answers)) {
      const box = element('section', '', 'chat-episode')
      const panel = element('div', '', 'chat-messages')
      box.append(panel)
      if (chat.childElementCount) addDivider(box)
      chat.append(box)
      if (restarts.has(id)) {
        addDivider(box)
        replay(id, panel)
        continue
      }
      const finished = yield* deliver(panel, blocks, answers, sent, () => {
        save(ep.id, answers)
        draw()
        chat.scrollTop = chat.scrollHeight
      }, messages.find(isIncoming))
      if (!finished) return
      offerRestart(id, blocks, panel)
    }
    ended = true
  }
  function addDivider(box) {
    if (!box.querySelector('.chat-divider')) box.prepend(element('div', '', 'chat-divider'))
  }
  // Only an episode with a choice can turn out differently.
  function offerRestart(id, blocks, panel) {
    if (!blocks.some(({ block, reply }) => reply && block.length > 1)) return
    addDivider(panel.parentElement)
    const restart = button('↻ ' + libraryLabel('Restart'), () => {
      restart.remove()
      restarts.set(id, { answers: [], sent: new Set() })
      saveRestarts()
      replay(id, panel)
      advanceChat()
    })
    const story = blocks.flatMap(({ show }) => show).map(m => byId.get('r' + m.story)).find(Boolean)
    if (story) restart.title = labelFor(story, 'title')
    panel.parentElement.querySelector('.chat-divider').append(restart)
  }
  // The earlier replies stay saved until the episode is finished again.
  function replay(id, panel) {
    const { answers, sent } = restarts.get(id)
    const again = () => {
      saveRestarts()
      replay(id, panel)
      advanceChat()
    }
    deliveries = deliveries.filter(delivery => delivery.panel !== panel)
    deliveries.unshift({ messages: replayed(id, panel, answers, sent, again), panel, sent })
  }
  function* replayed(id, panel, replies, shown, again) {
    panel.replaceChildren()
    const blocks = restartedBlocks(groups, id, replies)
    // It starts like the chat, with a message that is there at once.
    const opening = blocks.flatMap(({ block }) => block).find(isIncoming)
    if (!(yield* deliver(panel, blocks, replies, shown, again, opening))) return
    const { from, count } = chatEpisodes(groups, answers).find(episode => episode.id === id)
    // Only messages after the last reply of the chat are recorded.
    if (from + count === answers.length) for (const key of shown) sent.add(key)
    answers.splice(from, count, ...replies)
    restarts.delete(id)
    save(ep.id, answers)
    save(sentKey, [...sent])
    saveRestarts()
    offerRestart(id, blocks, panel)
  }

  // Show messages up to the next one that is not delivered yet. Returns whether all were shown.
  function* deliver(panel, blocks, answers, sent, answered, opening) {
    for (const { id, block, reply, i, show } of blocks) {
      if (!show) {
        const choices = element('div', '', 'chat-replies')
        choices.append(element('strong', libraryLabel('Reply')))
        const row = element('div', '', 'reply-row')
        row.setAttribute('aria-live', 'polite')
        row.append(choices)
        panel.append(row)
        block.forEach((m, index) =>
          choices.append(
            button(display(m.text) || libraryLabel('Reply'), () => {
              answers.push(index)
              save('last', ep.id)
              updateResume()
              answered()
            }),
          ),
        )
        return false
      }
      // The extracted group defines one portrait and a stack of separate bubbles.
      let body
      for (const [position, m] of show.entries()) {
        if (!body && (m.text || m.image)) {
          const row = element('div', '', reply ? 'bubble mine' : 'bubble')
          if (!reply && ep.icon) row.append(image('covers/' + ep.icon, 'avatar'))
          body = element('div')
          if (!reply) body.append(element('b', labelFor(ep, 'book')))
          row.append(body)
          panel.append(row)
        }
        const key = id + ':' + position
        const incoming = isIncoming(m)
        const past = i < answers.length
        // Anything before the latest reply was already shown, so only the messages
        // after it are recorded.
        if (incoming && m !== opening && !past && !sent.has(key)) {
          const dots = element('p', '', 'chat-typing')
          dots.setAttribute('aria-label', 'Typing')
          dots.append(element('span'), element('span'), element('span'))
          body.append(dots)
          yield
          dots.remove()
        }
        if (m.text) body.append(element('p', display(m.text)))
        if (m.image) body.append(chatAttachment(m.image, reply ? 'Sensei' : labelFor(ep, 'book')))
        if (past) sent.delete(key)
        else if (incoming) sent.add(key)
        const story = byId.get('r' + m.story)
        if (story) {
          body = null
          const progress = read(story.id, null)
          const card = element('div', '', 'relationship-event')
          const label = progress?.done ? libraryLabel('Replay') + ' ' + labelFor(story, 'title')
            : libraryLabel("To {0}'s Relationship Story", labelFor(ep, 'book'))
          const invitation = button(label, () => start(story), 'invite')
          invitation.title = labelFor(story, 'title')
          invitation.dataset.storyId = story.id
          card.append(element('strong', libraryLabel('Relationship Event')), invitation)
          panel.append(card)
          if (!progress?.done) return false
        }
      }
    }
    return true
  }
  const foundStories = matches && stories.some((story) => matches.has(story.id))
  $('relationshipStories').replaceChildren(
    ...stories
      .filter((story) => !foundStories || matches.has(story.id))
      .map((story, i) => {
        const progress = read(story.id, null)
        const entry = button('', () => start(story), 'story-entry')
        entry.dataset.storyId = story.id
        const title = element('span', labelFor(story, 'title'))
        if (progress?.at > 0 && !progress.done) title.prepend(element('small', libraryLabel('IN PROGRESS')))
        entry.append(
          element('b', String(i + 1).padStart(2, '0')),
          title,
          element('em', progress?.done ? '✓' : '▶'),
        )
        return entry
      }),
  )
  if (!stories.length) $('relationshipStories').textContent = 'No relationship stories available.'
  const showView = (view) => {
    chatView = view
    const reading = view === 'messages'
    $('messages').hidden = $('reply').hidden = !reading
    $('relationshipStories').hidden = reading
    if (reading) draw()
    else {
      clearTimeout(timeout)
      deliveries = []
    }
    for (const [id, active] of [
      ['showMessages', reading],
      ['showStories', !reading],
    ]) {
      $(id).classList.toggle('selected', active)
      $(id).setAttribute('aria-selected', String(active))
    }
    selection.chapterId = reading ? 'messages' : 'stories'
    if (!$('query').value.trim()) save('shelf', selection)
  }
  $('showMessages').textContent = libraryLabel('Messages')
  $('showStories').textContent = libraryLabel('Stories') + ' (' + stories.length + ')'
  $('showMessages').disabled = !isChat(ep)
  $('showStories').disabled = false
  $('showMessages').onclick = () => showView('messages')
  $('showStories').onclick = () => showView('stories')
  showView(isChat(ep) ? mode : 'stories')
}
