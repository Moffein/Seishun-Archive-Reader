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
function* chatBlocks(groups, answers) {
  const seen = new Set()
  let id = groups.keys().next().value, i = 0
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
    const summary = chatSummary(Map.groupBy(messages, m => m.group), answers, sent)
    setChatPreview(line, summary)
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
  $('showMessages').disabled = $('showStories').disabled = $('restartChat').disabled = true
  let messages
  try {
    messages = isChat(ep) ? await loadScene(ep.id) : []
  } finally {
    if (ticket === request) $('chat').setAttribute('aria-busy', 'false')
  }
  if (ticket !== request) return
  const groups = Map.groupBy(messages, (m) => m.group)
  const chat = $('messages')
  let answers = read(ep.id, [])
  // Group and position are stable across translations, including stacked bubbles.
  const firstIncoming = messages.find(m => !m.reply && (m.text || m.image))
  const sentKey = 'sent.' + ep.id
  const sent = new Set(read(sentKey, []))
  const preview = $('preview-' + ep.id)
  let delivery, timeout
  const active = () => ticket === request && !chat.hidden && !$('chat').hidden && !$('library').hidden
  function advanceChat() {
    clearTimeout(timeout)
    if (!delivery || !active()) return
    if (document.hidden || document.querySelector('dialog[open]')) {
      timeout = setTimeout(advanceChat, 200)
      return
    }
    const before = [...sent].join()
    const result = delivery.next()
    if (preview) setChatPreview(preview, chatSummary(groups, answers, sent))
    if ([...sent].join() !== before) save(sentKey, [...sent])
    chat.scrollTop = chat.scrollHeight
    if (result.done) delivery = null
    else timeout = setTimeout(advanceChat, 1500)
  }
  function draw() {
    delivery = conversation()
    advanceChat()
  }
  $('chat').onclick = event => {
    if (!event.target.closest('button, a, input, select, textarea, [role="button"]')) advanceChat()
  }
  function* conversation() {
    chat.replaceChildren()
    $('reply').replaceChildren()
    let pending = false
    conversation: for (const { id, block, reply, i, show } of chatBlocks(groups, answers)) {
      // Closing messages belong to the previous story, even after its invitation.
      if (block[0].episodeStart && chat.childElementCount)
        chat.append(element('hr', '', 'chat-divider'))
      if (!show) {
        const panel = element('div', '', 'chat-replies')
        panel.append(element('strong', libraryLabel('Reply')))
        pending = true
        const row = element('div', '', 'reply-row')
        row.setAttribute('aria-live', 'polite')
        row.append(panel)
        chat.append(row)
        block.forEach((m, index) =>
          panel.append(
            button(display(m.text) || libraryLabel('Reply'), () => {
              answers[i] = index
              save(ep.id, answers)
              save('last', ep.id)
              updateResume()
              draw()
            }),
          ),
        )
        break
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
          chat.append(row)
        }
        const key = id + ':' + position
        const incoming = !reply && (m.text || m.image)
        // Anything before the latest reply was already shown, so only the messages
        // after it are recorded. The first visible incoming message is always immediate.
        if (incoming && m !== firstIncoming && i >= answers.length && !sent.has(key)) {
          const dots = element('p', '', 'chat-typing')
          dots.setAttribute('aria-label', 'Typing')
          dots.append(element('span'), element('span'), element('span'))
          body.append(dots)
          yield
          dots.remove()
        }
        if (m.text) body.append(element('p', display(m.text)))
        if (m.image) body.append(chatAttachment(m.image, reply ? 'Sensei' : labelFor(ep, 'book')))
        if (i < answers.length) sent.delete(key)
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
          chat.append(card)
          if (!progress?.done) {
            pending = true
            break conversation
          }
        }
      }
    }
    if (!pending) $('reply').textContent = 'End of conversation'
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
    $('restartChat').hidden = !reading
    if (reading) draw()
    else {
      clearTimeout(timeout)
      delivery = null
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
  $('restartChat').textContent = '↻ ' + libraryLabel('Restart')
  $('showMessages').textContent = libraryLabel('Messages')
  $('showStories').textContent = libraryLabel('Stories') + ' (' + stories.length + ')'
  $('showMessages').disabled = !isChat(ep)
  $('showStories').disabled = $('restartChat').disabled = false
  $('showMessages').onclick = () => showView('messages')
  $('showStories').onclick = () => showView('stories')
  $('restartChat').onclick = () => {
    answers = []
    sent.clear()
    save(sentKey, [])
    save(ep.id, answers)
    draw()
  }
  showView(isChat(ep) ? mode : 'stories')
}
