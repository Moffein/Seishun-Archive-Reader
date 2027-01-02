'use strict'

// Student Info, opened from the profile of a MomoTalk conversation. Its data comes from import/students.py.
let studentCatalog // Loaded with the first profile. Null in older libraries.
const loadStudents = () => (studentCatalog ??= loadOptional('scenes/students'))

const NEUTRAL_FACE = '01'

// The game's list of styles. Most students have none. For some it holds two versions of the student with a picture
// each, for others the two ways in which the Main Lobby shows the same version.
function studentStyles({ students }, id) {
  const { person, style, look } = students[id]
  if (style)
    return Object.keys(students).filter(other => students[other].person === person && students[other].style)
      .map(other => ({ id: other, face: NEUTRAL_FACE, picture: students[other].style }))
  return look ? [NEUTRAL_FACE, look].map(face => ({ id, face })) : []
}

// How far along its series an ID is. IDs rise with the release, but each role and rarity has a series of its own, such
// as 10xxx and 20xxx, which also grow at different speeds. The dates in the game's tables are often placeholders.
function releaseOrder({ students }, id) {
  const series = Object.keys(students).filter(other => Math.floor(other / 1000) === Math.floor(id / 1000))
  return (series.indexOf(id) + 1) / series.length
}

// The versions of the same person: the base outfit, whose ID all of them name, then the others by release. Of those that
// are styles of each other, only the first counts.
function studentOutfits(catalog, id) {
  const { students } = catalog
  const { person } = students[id]
  const place = other => Number(other) === person ? 0 : releaseOrder(catalog, other)
  return Object.keys(students).filter(other => students[other].person === person &&
    (!students[other].style || studentStyles(catalog, other)[0].id === other))
    .sort((a, b) => place(a) - place(b))
}

// The game has no pictures for the looks of the Main Lobby. They are cut out of the sprite, where the looks differ.
// Lengths are in units of the skeleton: a sprite shows 1664 from top to bottom. `height` is what the picture shows.
const STYLE_CROPS = {
  face: { upTo: 300, height: 330 }, // A mask over the mouth, glasses, a beard.
  head: { upTo: 500, height: 460 }, // A hat, a mask with ears.
  figure: { upTo: Infinity, height: 700 }, // Other clothes.
}
// For sprites where that does not work out, by file name: the name of another `crop`, and how far to move it to the
// `right` and `down`.
const STYLE_EXCEPTIONS = {}

// Where to cut for a difference of { left, right, top, bottom }.
function styleCrop(model, { left, right, top, bottom }) {
  const { crop, right: aside = 0, down = 0 } = STYLE_EXCEPTIONS[model] ?? {}
  const { height } = STYLE_CROPS[crop] ?? Object.values(STYLE_CROPS).find(({ upTo }) => bottom - top <= upTo)
  return { x: (left + right) / 2 + aside, y: Math.max(height / 2, (top + bottom) / 2 + down), height }
}

// Where two stills of a character differ. Leaves out a few stray pixels at the edges.
function stillDifference(stills) {
  const unit = 4, width = 4400 / unit, height = 1664 / unit // The widest stills are 4400.
  const [before, after] = stills.map(still => {
    const canvas = new OffscreenCanvas(width, height)
    const context = canvas.getContext('2d', { willReadFrequently: true })
    context.fillStyle = '#888'
    context.fillRect(0, 0, width, height)
    const wide = (still.naturalWidth / still.naturalHeight) * height
    context.drawImage(still, (width - wide) / 2, 0, wide, height)
    return context.getImageData(0, 0, width, height).data
  })
  const columns = [], rows = []
  for (let i = 0; i < before.length; i += 4)
    if ([0, 1, 2].some(channel => Math.abs(before[i + channel] - after[i + channel]) > 24)) {
      columns.push((i / 4) % width)
      rows.push(Math.floor(i / 4 / width))
    }
  if (!rows.length) return { left: -100, right: 100, top: 400, bottom: 600 } // About where a face is.
  columns.sort((a, b) => a - b)
  const edge = (list, share) => list[Math.floor((list.length - 1) * share)] * unit
  return {
    left: edge(columns, 0.02) - 2200, right: edge(columns, 0.98) - 2200, top: edge(rows, 0.02), bottom: edge(rows, 0.98),
  }
}

async function drawStyles(model, pictures) {
  const stills = await Promise.all(pictures.map(async ({ face }) => {
    const still = new Image()
    still.src = portraitSource(model, face, 832 / devicePixelRatio)
    await still.decode()
    return still
  }))
  const { x, y, height } = styleCrop(model, stillDifference(stills))
  for (const [i, { canvas }] of pictures.entries()) {
    const unit = canvas.height / height, tall = 1664 * unit
    const wide = (stills[i].naturalWidth / stills[i].naturalHeight) * tall
    // Left of the middle, beside the number, like the game's own pictures.
    canvas.getContext('2d').drawImage(stills[i], canvas.width * 0.34 - x * unit - wide / 2, canvas.height / 2 - y * unit, wide, tall)
  }
}

// The character in the popup. The still is shown until the character can move, or for good without that setting.
function studentSprite(area) {
  const still = element('img'), canvas = element('canvas')
  still.alt = ''
  canvas.hidden = true
  area.append(still, canvas)
  const gl = prefs.idle && window.spine && canvas.getContext('webgl2', { premultipliedAlpha: true })
  const rigs = gl ? castRigs(canvas, gl) : null
  let model, face, rig, frame = 0, time = 0, last = 0

  function tick(now) {
    frame = requestAnimationFrame(tick)
    time += Math.min(Math.max(now - last, 0) / 1000, 0.1)
    last = now
    const files = rigs.modelOf(model)
    const ready = !!files.data && !files.failed
    canvas.hidden = !ready
    still.hidden = ready
    if (!ready) return
    if (rig?.model !== model) rig = rigs.create(model, time)
    const width = Math.round(area.clientWidth * devicePixelRatio), height = Math.round(area.clientHeight * devicePixelRatio)
    if (canvas.width !== width || canvas.height !== height) Object.assign(canvas, { width, height })
    try {
      rigs.draw(rig, face, time, width, height)
    } catch (error) {
      files.failed = true
      console.warn('Using still portrait for ' + model, error)
    }
  }

  return {
    show(nextModel, nextFace) {
      // The server takes its time to draw stills, so only ask for those that are seen.
      if (canvas.hidden || nextModel !== model) still.src = portraitSource(nextModel, nextFace, area.clientHeight)
      model = nextModel
      face = nextFace
      if (rigs && !frame) frame = requestAnimationFrame(tick)
    },
    stop() {
      cancelAnimationFrame(frame)
      rigs?.forget(new Set(), 0)
      // Browsers only allow so many at a time.
      if (gl) gl.getExtension('WEBGL_lose_context')?.loseContext()
    },
  }
}

// Labels keep their Localize ID as key, so a fan translation can replace each of them.
const studentLabel = ({ labels }, id) => localization.localized({ key: 'students.' + id, values: labels[id] }) || ''
const studentHeading = (catalog, name) => studentLabel(catalog, catalog.ui[name]) || name

async function showStudentButton(ep) {
  const entry = $('studentInfo')
  entry.hidden = true
  const id = isChat(ep) && ep.id.slice(1)
  const catalog = id && await loadStudents()
  if (!catalog?.students[id] || thread !== ep) return
  entry.querySelector('span').textContent = studentHeading(catalog, 'Student Intro')
  entry.onclick = () => openStudentInfo(catalog, id)
  entry.hidden = false
}

function openStudentInfo(catalog, opened) {
  const { students, profiles } = catalog
  const tidy = text => (text || '').replaceAll('\r', '').trim()
  const text = values => tidy(localization.localized({ values }))
  const title = name => studentHeading(catalog, name)
  const nameOf = id => {
    // A second style has no conversation of its own. It shares the name of the first.
    const chat = byId.get('t' + (studentStyles(catalog, id)[0]?.id ?? id))
    return chat ? labelFor(chat, 'book') : text(students[id].name)
  }

  const popup = element('dialog', '', 'student-info')
  popup.lang = $('library').lang // Selects the letter shapes of the language.
  popup.setAttribute('aria-label', title('Student Intro'))
  const bar = element('div', '', 'pink')
  const close = button('×', () => popup.close())
  close.setAttribute('aria-label', 'Close')
  bar.append(element('strong', title('Student Intro')), close)
  const stage = element('div', '', 'student-stage')
  const copy = element('div', '', 'student-copy')
  copy.tabIndex = 0
  const page = element('div', '', 'student-page')
  const side = element('div', '', 'student-side')
  side.append(copy)
  page.append(stage, side)
  popup.append(bar, page)
  document.body.append(popup)
  popup.showModal()
  // Motions are measured in parts of the game's screen, which the figure stands for.
  const figure = element('div', '', 'student-figure')
  const body = element('div', '', 'student-body')
  figure.append(body)
  const touch = button('', () => talk(), 'student-touch')
  touch.hidden = true
  const styleList = element('div', '', 'student-styles')
  stage.append(figure, touch, styleList)
  const sprite = studentSprite(body)
  const nextLine = createLineDeck()
  const speaker = lobbySpeaker(stage, ({ face, motion }) => {
    sprite.show(students[shown.id].rig, face || shown.face)
    if (motion && prefs.motion && motions.has(motion)) motions.play(body, motion)
  })
  let talking = false, lobbyLines = {}
  let recap, recapOpen = false, recapTab, markLine = () => {}
  const recorder = recapPlayer(line => markLine(line))

  let shown = { id: opened, face: NEUTRAL_FACE }
  let later = null // Whether the profile after the story was chosen. Until then, that depends on the story.

  // Buttons of which one is selected. Choosing one draws the popup again, so the new one takes the focus.
  function choices(area, cls, list) {
    const group = element('div', '', cls)
    group.setAttribute('role', 'group')
    for (const { content, selected, choose, hint } of list) {
      const entry = button('', () => {
        const index = [...group.children].indexOf(entry)
        choose()
        popup.querySelector('.' + cls)?.children[index]?.focus({ preventScroll: true })
      })
      entry.append(...content)
      entry.setAttribute('aria-pressed', String(selected))
      if (hint) entry.title = hint
      group.append(entry)
    }
    area.append(group)
  }

  function section(name) {
    const area = element('section')
    if (name) area.append(element('h3', title(name)))
    copy.append(area)
    return area
  }

  const spokenLines = () => lobbyLines[shown.id]?.[shown.face === NEUTRAL_FACE ? 'UILobby' : 'UILobby2']

  // A line cannot be interrupted, other than by another outfit or style.
  async function talk() {
    if (talking) return
    recorder.stop()
    talking = true
    const { id, face } = shown
    const line = nextLine(studentStyles(catalog, id)[0]?.id ?? id, spokenLines(), dayOf(new Date()),
      { student: birthdayDate(profiles[id].Birthday?.en), player: prefs.birthday })
    if (!line || await speaker.say(line)) {
      talking = false
      sprite.show(students[id].rig, face)
    }
  }

  // The voices of the recap and of the lobby never speak at once.
  function quiet() {
    recorder.stop()
    speaker.stop()
    talking = false
    sprite.show(students[shown.id].rig, shown.face)
  }

  function drawStyleList() {
    const styles = studentStyles(catalog, shown.id)
    styleList.hidden = !styles.length
    if (!styles.length) return
    const cuts = []
    styleList.replaceChildren(element('strong', title('Style')))
    choices(styleList, 'student-style-choices', styles.map(({ id, face, picture }, i) => {
      const art = picture ? image('covers/' + picture) : element('canvas')
      if (!picture) {
        Object.assign(art, { width: 480, height: 174 })
        cuts.push({ face, canvas: art })
      }
      return {
        content: [art, element('span', 'No. ' + (i + 1))], selected: id === shown.id && face === shown.face,
        choose: () => show({ id, face }),
      }
    }))
    if (cuts.length)
      drawStyles(students[shown.id].rig, cuts).catch(error => console.warn('No pictures of the styles', error))
  }

  function drawOutfits() {
    const outfits = studentOutfits(catalog, shown.id)
    const own = studentStyles(catalog, shown.id)[0]?.id ?? shown.id
    if (outfits.length > 1)
      choices(copy, 'student-outfits', outfits.map(other => ({
        content: [nameOf(other)], selected: other === own, choose: () => show({ id: other, face: NEUTRAL_FACE }),
      })))
  }

  // Older libraries have no recap, and then there are no tabs.
  function drawSide() {
    recorder.stop()
    side.querySelector('.student-tabs')?.remove()
    if (recap) {
      choices(side, 'student-tabs', ['Basic Info', 'Voice Recap'].map((name, i) => ({
        content: [recapHeading(recap, name)], selected: recapOpen === !!i,
        choose: () => {
          if (recapOpen === !!i) return
          recapOpen = !!i
          copy.scrollTop = 0
          drawSide()
        },
      })))
      side.prepend(side.lastElementChild)
    }
    if (recap && recapOpen) drawRecapTab()
    else drawCopy()
  }

  function drawRecapTab() {
    const tabs = recap.students[shown.id] ?? {}
    copy.replaceChildren()
    drawOutfits()
    const names = Object.keys(tabs)
    const open = names.includes(recapTab) ? recapTab : names[0]
    if (!open) return
    choices(copy, 'recap-tabs', names.map(name => ({
      content: [recapHeading(recap, name)], selected: name === open,
      choose: () => {
        recorder.stop()
        recapTab = name
        copy.scrollTop = 0
        drawRecapTab()
      },
    })))
    markLine = drawRecap(copy, recap, tabs[open], line => {
      if (talking) quiet()
      recorder.play(line)
    })
  }

  function drawCopy() {
    const { id } = shown
    const { school, change, weapon, item } = students[id]
    const after = change && (later ?? episodeFinished('m' + change.story))
    const source = after ? change.profile : id
    const profile = profiles[source]
    const shownText = field => tidy(localization.student('profiles', source, field, profile[field]))
    const itemText = field => item && tidy(localization.student('items', item.id, field, item[field]))
    copy.replaceChildren()

    const heading = element('div', '', 'student-heading')
    const year = shownText('SchoolYear'), club = shownText('Club')
    // Guests from elsewhere have neither.
    const place = year || club ? [studentLabel(catalog, school), year, club].filter(Boolean).join(' · ') : ''
    if (place) heading.append(element('small', place))
    heading.append(element('h2', nameOf(id)), element('p', shownText('FullName')))
    copy.append(heading)

    drawOutfits()

    const intro = section() // The popup is named after it.
    if (change) {
      const episode = byId.get('m' + change.story)
      const hint = episode && [postChapter(change), labelFor(episode, 'title')].join(' · ')
      choices(intro, 'student-versions', ['1', '2'].map((number, i) => ({
        content: [number], selected: !!after === !!i, hint,
        choose: () => {
          later = !!i
          drawCopy()
        },
      })))
    }
    intro.append(element('p', shownText('ProfileIntroduction')))

    const voice = prefs.language === 'kr' && text(profile.KoreanVoice) || text(profile.CharacterVoice)
    const facts = element('dl')
    for (const [name, value] of [
      [title('Age'), shownText('CharacterAge')], [title('Birthday'), shownText('Birthday')],
      [title('Height'), shownText('Height')], [title('Hobbies'), shownText('Hobby')],
      [title('Design'), text(profile.Designer)], [title('Artist'), text(profile.Illustrator)], ['CV', voice],
    ]) {
      if (!value || value === '-') continue
      const row = element('div')
      row.append(element('dt', name), element('dd', value))
      facts.append(row)
    }
    intro.append(facts)

    for (const [name, picture, called, about] of [
      ['Exclusive Weapon', weapon, shownText('WeaponName'), shownText('WeaponDesc')],
      ['Unique Item', item?.picture, itemText('name'), itemText('description')],
    ]) {
      if (!called) continue
      const area = section(name)
      area.className = name === 'Unique Item' ? 'student-item' : 'student-weapon'
      if (picture) area.append(image('covers/' + picture))
      area.append(element('strong', called), element('p', about))
    }
  }

  function show(next) {
    const { rig, background } = students[next.id]
    if (next.id !== shown.id) copy.scrollTop = 0
    shown = next
    speaker.stop()
    talking = false
    touch.hidden = !spokenLines()
    touch.setAttribute('aria-label', nameOf(next.id))
    stage.style.backgroundImage = background ? `url("/covers/${background}")` : ''
    sprite.show(rig, next.face)
    drawStyleList()
    drawSide()
  }
  show(shown)
  copy.focus({ preventScroll: true })
  loadLobbyLines().then(lines => {
    lobbyLines = lines
    touch.hidden = !spokenLines()
  })
  loadVoiceRecap().then(voices => {
    recap = voices
    if (recap) drawSide()
  })

  let outside = false
  popup.onpointerdown = e => { outside = e.target === popup }
  popup.onclick = e => { if (outside && e.target === popup) popup.close() }
  popup.onclose = () => {
    recorder.stop()
    speaker.stop()
    sprite.stop()
    popup.remove()
    $('studentInfo').focus({ preventScroll: true })
  }
}
