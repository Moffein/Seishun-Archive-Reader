'use strict'

const duplicateAliases = new Map()

// NPCs without a student profile introduce themselves as the first named
// speaker in their meetup. Keep the overlay names for language changes.
const meetupSpeakers = []

async function meetupNpc(group, icon) {
  const { scene, lines } = await localization.source(group, true).catch(() => ({ scene: [] }))
  const index = scene.findIndex(line => line.name)
  const person = {
    group, index,
    book: scene[index]?.name || icon,
    icon: 'npc_portrait_' + icon + '.webp',
    variants: lines?.[index],
  }
  if (index >= 0) meetupSpeakers.push(person)
  return person
}

function meetupName(ep) {
  const person = ep.meetup.person
  return person.fanName || localization.variant(person.variants)?.name || labelFor(person, 'book')
}

function showBandDetails(details, name) {
  const student = byId.get(details.memberId)
  const icon = student?.icon || details.icon
  if (icon) {
    const pic = image('covers/' + icon, student ? 'band-portrait' : 'band-stat', () => pic.remove())
    name.before(pic)
  }
  const heading = student ? labelFor(student, 'book') : localization.localized(details.heading)
  if (heading) name.prepend(element('strong', heading, 'band-label'))
  if (details.requirements.length) {
    const format = new Intl.NumberFormat(displayLocale())
    const line = element('span', '', 'band-requirements')
    for (const requirement of details.requirements) {
      const { amount } = requirement
      const label = localization.localized(requirement.label) || ''
      line.append(element('span', label + ' ≥ ' + format.format(amount)))
    }
    name.append(line)
  }
}

function fieldName(key) {
  return localization.ui(key)
}
function fieldCode(ep) {
  return 'F' + ep.fieldNumber + (ep.fieldPart ? '.' + ep.fieldPart : '')
}
function fieldTitle(number) {
  return libraryLabel('Field Exploration') + ' · ' + libraryLabel('Episode {0}', number)
}
function fieldBanner(key, episode) {
  const heading = fieldName(episode.fieldHeading) ||
    (episode.fieldNumber ? fieldTitle(episode.fieldNumber) : libraryLabel('Field Exploration'))
  return heading + ';' + localization.resolve(objectiveLabel(key, episode))
}
async function changeStoryLanguage() {
  selectStoryFonts()
  const libraryReady = loadLibraryText()
  // Independent, so a scene that cannot be read never leaves the library in the old language.
  await Promise.all([
    libraryReady.then(redrawLibrary),
    memoSession ? refreshMemoText() : current && refreshStoryText(libraryReady),
  ])
}

function redrawLibrary(changed) {
  if (!changed) return
  updateResume()
  // Drawing the library cancels a story that is about to open. It draws again on return.
  if (!current && !$('library').hidden && openingStory !== request) renderLibrary(true)
}

async function loadLibraryText() {
  return localization.loadLibrary(meetupSpeakers)
}

function loadScene(id) {
  return localization.scene(id)
}

// Where the game's screen puts characters: their five places, and how far left of those they stand. In units of
// which the stage is 2960 wide.
const PLACES = [-925, -435, 0, 435, 925],
  ASIDE = -33,
  TALL = 1.11044, // The height of their pictures, in stages.
  CLOSER = 1.4
function portraitSource(model, face, height) {
  const pixels = height * (window.devicePixelRatio || 1)
  const size = [832, 1248, 1664, 2496, 3328].find((n) => n + 1 >= pixels) || 3328
  return '/pose/' + model + '/' + face + '.webp?height=' + size + '&v=4'
}
function portrait(img, model, face, height) {
  img.dataset.model = model
  img.dataset.face = face
  const src = portraitSource(model, face, height)
  if (img.getAttribute('src') !== src) img.src = src
}
let resizeTimer
window.addEventListener('resize', () => {
  clearTimeout(resizeTimer)
  resizeTimer = setTimeout(() => {
    for (const img of document.querySelectorAll('#cast img, #lead:not([hidden])')) {
      if (img.dataset.model)
        portrait(img, img.dataset.model, img.dataset.face, img.getBoundingClientRect().height)
    }
  }, 150)
})

let current,
  thread,
  storyOrigin,
  chatView = 'messages',
  request = 0,
  steps = [],
  battleAt = -1,
  battleSteps = 0,
  history = [],
  state,
  auto = false,
  typing,
  timer,
  locationTimer,
  frameId = 0,
  presenting = false
const fx = new Audio(),
  bgm = new Audio(),
  voice = new Audio(),
  sound = new Audio()
bgm.loop = true

function modal(title, dismiss) {
  episodeSpaceAction = null
  $('close').onclick = dismiss || (() => $('modal').close())
  $('modal').oncancel = dismiss ? (event) => {
    event.preventDefault()
    dismiss()
  } : null
  stopTimer()
  $('modalTitle').textContent = title
  $('content').replaceChildren()
  $('modal').showModal()
  panning?.pause()
  return $('content')
}
$('modal').onclose = () => {
  if (memoSession && !memoEpisode(memoSession.info)) return leaveMemo()
  if (current && prefs.hideCrossoverContent && isCrossover(current)) return exit()
  if (panning?.playState === 'paused') panning.play()
  // A film that ended behind the dialog still has to move on.
  if (current && !$('film').hidden && $('film').ended) next(true)
  else if (current) schedule()
}

window.onunhandledrejection = (e) => (modal('Unable to open').textContent = e.reason.message)

function start(ep) {
  const parent = ep.fieldPart === 1 && byId.get(ep.fieldFolder)
  const opening = parent?.fieldHeader ? parent : ep
  const progress = read(ep.id, null)
  if (!progress?.at || progress.done) {
    openStory(opening)
    return
  }
  const area = modal('Continue reading?')
  area.append(
    element('p', labelFor(ep, 'title')),
    button('Continue', () => openStory(ep, true), 'gold'),
    button('Start over', () => openStory(opening)),
  )
}

// The camera showing a picture as usual; see aim.
const WHOLE = { x: 0, y: 0, width: 3160 }
// Apply commands up to a visible beat. Capture the stage at each stop for back/log.
const initial = () => ({
  at: -1,
  cast: {},
  leaving: {}, // Characters fading out on this beat.
  branch: 0,
  bg: 'bg_black.jpg',
  anim: '',
  music: '',
  popup: '',
  place: '',
  camera: WHOLE,
  weather: [], // Effects over the picture.
  marks: [], // Effects set off on this beat.
  emotes: [], // Emotes that pop up on this beat.
  captions: [], // Timed subtitles still on screen.
  cinema: false, // Within a passage that plays by itself.
})
// Whether a command places a character. A few do so without naming a face.
const places = (c) => !!(c.face || c.model)
function cue(c, scene = state) {
  let slot = c.slot || 0
  if (c.action === 'hide' && !slot) {
    scene.cast = {}
    scene.leaving = {}
    return
  }
  if (places(c) || c.action === 'hide') delete scene.leaving?.[slot]
  if (places(c)) {
    if (c.model) {
      const previous = scene.cast[slot]
      scene.cast[slot] = {
        model: c.model,
        face: c.face || (previous?.model === c.model && previous.face) || '01',
        radio: c.radio,
        action: (previous?.model === c.model && previous.action) || '',
        enters: previous?.model === c.model && previous.enters,
        depth: (previous?.model === c.model && previous.depth) || 0,
        position: previous?.model === c.model ? previous.position : slot,
      }
    } else delete scene.cast[slot]
  }
  const actor = scene.cast[slot]
  if (c.action === 'fx') {
    const mark = { effect: c.effect, slot, place: PLACES[(actor?.position ?? slot) - 1] ?? 0, x: c.x || 0, y: c.y || 0, key: `${scene.at}/${scene.marks.length}` }
    // This one flickers on until the script places the character anew or takes it away.
    if (c.effect !== 'p_glitch') scene.marks.push(mark)
    else if (actor) actor.mark = { ...mark, key: `${scene.at}/${slot}` }
    return
  }
  if (!actor) return
  if (c.action === 'em') {
    scene.emotes.push({ emote: c.effect, slot, key: `${scene.at}/${scene.emotes.length}` })
    return
  }
  if (['d', 'dl', 'dr', 'hide', 'falldownl', 'falldownr'].includes(c.action)) {
    if (c.action !== 'hide') (scene.leaving ??= {})[slot] = { ...actor, exit: c.action }
    delete scene.cast[slot]
  } else if (['a', 'al', 'ar'].includes(c.action)) actor.enters = c.action
  else if (/^m[1-5]$/.test(c.action)) {
    // Script slots identify actors throughout a scene. Movement only changes
    // their screen position. Later expressions still address the original slot.
    actor.position = Number(c.action[1])
  } else if (c.action === 'closeup') actor.close = true
  else if (c.action === 'black') actor.black = true
  else if (c.action === 'white') actor.white = true
  // On a call: the same look as characters whose name in the script says they are on the radio.
  else if (c.action === 'sig') actor.radio = true
  else if (['greeting', 'jump', 'hophop', 'shake', 'stiff'].includes(c.action)) actor.action = c.action
}
function direct(step, scene = state) {
  // Of several characters named together, the later ones stand in front. Being named alone changes nothing.
  const order = [...new Set((step.cues || []).filter(places).map((c) => c.slot || 0))]
  for (const command of step.cues || []) cue(command, scene)
  if (order.length > 1)
    order.forEach((slot, i) => {
      for (const group of [scene.cast, scene.leaving ?? {}]) if (group[slot]) group[slot].depth = i
    })
  light(step, scene)
}
// Who is lit and who stands back. As in the game: the speaker is lit, or without a line the character listed last, and
// whoever the script highlights. A voice from elsewhere darkens everyone. Rows that list nobody change nothing.
function light({ cues = [], speaker, name, text, type, timed }, scene) {
  const listed = cues.filter(places).map((c) => c.slot || 0),
    lit = cues.filter((c) => c.action === 'h').map((c) => c.slot || 0),
    // Narration and sounds have no name, and leave the characters as they are.
    elsewhere = !!text && !!name && !speaker && !type && !timed && !options(text).length
  const anew = listed.length > 0 || elsewhere
  if (speaker) lit.push(speaker)
  else if (listed.length && !elsewhere) lit.push(listed.at(-1))
  for (const [slot, actor] of [...Object.entries(scene.cast), ...Object.entries(scene.leaving ?? {})]) {
    if (lit.includes(Number(slot))) actor.dim = false
    else if (anew) actor.dim = true
  }
}
// The files of a film: picture and sound. In-game cutscenes are recordings that the reader has put in UserAssets/Cutscenes.
const recording = (folder, id) => folder + '/' + encodeURIComponent(id)
async function findRecording(folder, id) {
  const path = recording(folder, id)
  try {
    const response = await fetch('/' + path, { method: 'HEAD', cache: 'no-store' })
    if (response.status === 200) return path + '?play=' + Date.now()
    if (![204, 404].includes(response.status)) console.warn('Video lookup:', path, response.status)
  } catch (error) {
    console.warn('Video lookup:', path, error)
  }
  return null
}

function playFilm([path, audio]) {
  beginFilm()
  play($('film'), path)
  if (audio) {
    play(sound, audio)
    followSound($('film'))
  }
}

// Keep optional recordings outside the script, history and checkpoint offsets.
let boundaryFilm = null
// Scene IDs are shared across appearances of the same script. A Task Story
// already uses its scene ID as the episode filename, so reserve it only once.
function sceneSlots(episode, previous, next) {
  const slots = []
  for (const [when, group] of [['after', previous], ['before', next]]) {
    if (group == null) continue
    const id = 'x' + group
    if (episode.fieldBanners || id !== episode.id) slots.push([when, id])
  }
  return slots
}

function finalSlots(episode) {
  const last = episode.battle?.boundary === episode.groups.length ? null : episode.groups.at(-1)
  const slots = sceneSlots(episode, last, null)
  if (!episode.fieldBanners) slots.push(['after', episode.id])
  return slots
}

// The first frame and restored frames are built quietly. Collect every
// intervening boundary, including scripts with no visible stopping point.
function openingSlots(episode, sequence, views, resume) {
  const byIndex = new Map()
  if (!episode.fieldBanners) byIndex.set(0, [['before', episode.id]])
  let start = 0
  const count = resume ? views.length : Math.min(1, views.length)
  for (let index = 0; index < count; index++) {
    const end = views[index].at
    for (let i = start; i <= end; i++) {
      const slots = sequence[i].videoSlots
      if (!slots?.length) continue
      if (!byIndex.has(index)) byIndex.set(index, [])
      byIndex.get(index).push(...slots)
    }
    start = end + 1
  }
  return byIndex
}

// Record clips immediately before each history entry without shifting save offsets.
const videoHistory = new Map()
let activeVideo = null, heldObjective = null, fieldFading = false
async function locateVideos(stamp, index, ...slots) {
  const paths = (await Promise.all(slots.filter(Boolean).map(([when, id]) =>
    findRecording('episodevideos/' + when, id)))).filter(Boolean)
  if (!current || stamp !== frameId) return null
  // Several boundaries can lead to one history entry. Back traverses all
  // recordings there, but forward playback starts at the newly found clips.
  const previous = videoHistory.get(index) || []
  const combined = previous.concat(paths)
  if (paths.length) videoHistory.set(index, combined)
  return { paths: combined, position: previous.length }
}
async function episodeVideos(stamp, index, ...slots) {
  const found = await locateVideos(stamp, index, ...slots)
  return found && playRecordings(stamp, index, found.paths, found.position)
}
async function playRecordings(stamp, index, paths, position = 0) {
  for (; position < paths.length; position++) {
    const path = paths[position]
    stopMedia()
    music('')
    $('stage').classList.add('episode-video')
    $('dialogue').hidden = $('choices').hidden = $('location').hidden = true
    presentationReady()
    const proceed = await new Promise(resolve => {
      activeVideo = { index, position }
      $('back').disabled = !previousTarget()
      boundaryFilm = resolve
      playFilm([path])
    })
    if (!proceed || !current || stamp !== frameId) return false
    if (proceed === 'previous') position -= 2
    if (proceed === 'error') {
      paths.splice(position--, 1)
      if (!paths.length) videoHistory.delete(index)
    }
  }
  return true
}
function closeEpisodeVideo(continueStory) {
  const resolve = boundaryFilm
  if (!resolve) return
  boundaryFilm = null
  activeVideo = null
  $('stage').classList.remove('episode-video', 'clean')
  $('film').pause()
  $('film').hidden = $('skipFilm').hidden = true
  blockSpaceUntilRelease = spaceHeld
  resolve(continueStory)
}

const isCutscene = (s) => /^sccutscene_/.test(s.video ?? '')
const footage = (s) =>
  isCutscene(s)
    ? [recording('cutscenes', s.video)]
    : s.battleVideo
      ? [s.battleVideo]
      : filmFiles(s.video)?.map((name) => name && 'video/' + name)
async function advance(choice, quiet = false, hurry = false) {
  if (presenting && !quiet) return
  if (state.at >= steps.length) return
  // A wrong quiz answer leads back to its question. Forget the attempt, so that Back,
  // the dialogue log and the checkpoint stay as they were before it.
  const retry = steps[state.at]?.retry
  if (retry) {
    const question = history.findLastIndex((view) => view.at === state.at - retry && view.answer)
    if (question >= 0) {
      history.length = question + 1
      for (const key of videoHistory.keys()) if (key > question) videoHistory.delete(key)
      delete history[question].answer
      state = structuredClone(history[question])
      if (!quiet) render()
      return
    }
  }
  if (choice !== undefined) {
    state.branch = choice.id
    history.at(-1).answer = choice
  }
  // What a pause without a line has shown, moved or sounded goes on into the next beat.
  const before = history.at(-1),
    passing = !!before && silent(before)
  // Keep the final close-up through the brief pause before the overlay.
  let following = state.at + 1
  while (steps[following] && !steps[following].text && (steps[following].clear || steps[following].wait)) following++
  const keepShot = ['ending', 'continued'].includes(steps[following]?.type)
  for (const a of Object.values(state.cast)) {
    a.action = ''
    a.goes = passing
    a.enters = false
    if (!passing && !keepShot) a.close = false
  }
  if (!passing) state.leaving = {}
  for (const a of Object.values(state.leaving ?? {})) a.goes = true
  if (!passing) state.popup = ''
  state.shake = false
  delete state.timeline
  delete state.pan
  delete state.view
  const moving = state.anim
  let fade = null,
    first = null
  const onward = before && (before.timeline || (before.cinema && passing))
  // Only the fades of ordinary backgrounds can be cut short.
  let fieldBreak = false, crossingField = false
  const present = () => {
    // Match the long black fades in the field scripts, after joining their opening cuts.
    if (fieldBreak) fade = fieldFade(fade)
    return render(fade && { ...fade, crossingField, brief: !crossingField && !moving && !state.anim && !(state.cinema && state.timeline) },
      onward && (state.cinema || state.timeline), passing, state.timeline ? null : first)
  }
  state.effect = ''
  state.marks = []
  state.emotes = []
  if (steps[state.at]?.battleVideo && steps[state.at + 1]?.result) state.at++
  while (++state.at < steps.length) {
    const s = steps[state.at]
    // Quiet advancement reconstructs history on resume. It must stay synchronous.
    if (!quiet && s.videoSlots?.length) {
      stopTimer()
      presenting = true
      if (!(await episodeVideos(frameId, history.length, ...s.videoSlots))) return
      presentationReady()
    }
    if (s.reset) {
      crossingField ||= s.previousFieldGroup != null
      fieldBreak = s.fieldBreak
      state.cast = {}
      state.leaving = {}
      state.branch = 0
      state.place = ''
      state.camera = WHOLE
      state.weather = []
      state.captions = []
      state.cinema = false
      delete state.said
      continue
    }
    if (s.branch && s.branch !== state.branch) continue
    if (s.battle || s.battleVideo) {
      Object.assign(state, { cast: {}, leaving: {}, place: '', anim: '', camera: WHOLE, weather: [], captions: [], cinema: false, rolling: false })
      delete state.said
    }
    if (hurry) state.leaving = {}
    if (s.fade) [fade, first] = [joined(fade, s.fade), null]
    else if (fade && !first && (s.cues || s.sound || s.shake)) first = opening()
    if (s.menu) state.cinema = s.menu === 'hide'
    if (s.clear || s.menu === 'show') state.captions = []
    // The last line stays in its box during a pause, until the script clears it or the picture changes.
    if (s.clear || s.menu || s.bg || s.fade || s.video || s.battleVideo || s.boxless) delete state.said
    if (s.camera) turn(s.camera)
    if (s.shake) state.shake = true
    if (s.weather) state.weather = s.weather
    if (s.bg) {
      state.leaving = {}
      state.bg = s.bg
      state.anim = s.anim || ''
      state.zoom = s.zoom || 1
      state.place = ''
    }
    if (s.music !== undefined) state.music = track(s)
    if (s.sound) state.effect = s.sound
    if (s.popup) state.popup = s.popup
    if (s.type === 'next') {
      state.cast = {}
      state.leaving = {}
    }
    direct(s)
    if (startsTimed(state.at) || flickers(state.at)) {
      delete state.said
      collectTimeline()
      history.push(structuredClone(state))
      if (!quiet) present()
      state.place = ''
      return
    }
    if (s.type === 'place') {
      state.place = state.at
      continue
    }
    if (
      s.text ||
      footage(s) ||
      // A click ends all pauses up to the next picture or move of the camera.
      s.touch || s.retry ||
      (pauses(state.at, state) && !(hurry && !s.bg && !(s.camera?.time > CUT)))
    ) {
      if (s.text && !s.timed) state.rolling = false
      if (s.text) state.said = s.type || s.battle || s.timed || options(s.text).length ? undefined : state.at
      if (s.text) state.captions = []
      history.push(structuredClone(state))
      if (!quiet) present()
      state.place = ''
      return
    }
  }
  if (quiet) return
  if (fade && !fade.cross && state.bg === 'bg_black.jpg') fadeOut(fade)
  else finish()
}
// What a fade reveals. As in the game, whatever the script does in the rows after it waits until it is over.
function opening() {
  const { cast, leaving, marks, emotes, shake, effect } = structuredClone(state)
  for (const actor of [...Object.values(state.cast), ...Object.values(state.leaving ?? {})])
    Object.assign(actor, { goes: true, enters: false, action: '' })
  return { cast, leaving, marks, emotes, shake, effect }
}
// The song for the chosen voices: a few have a Korean version.
const track = (s) => (prefs.language === 'kr' && s.musicKorean) || s.music
// Whether the story rests at this step although nobody speaks: for every pause of the script, as in the game.
const pauses = (at, scene) => steps[at].wait > 0 || passes(at, scene)
// How long a picture stays before another one takes its place, or null if something is said over it first.
function hold(at, scene) {
  let ms = steps[at].wait || 0
  if (steps[at].text) return null
  for (let i = at + 1; i < steps.length; i++) {
    const s = steps[i]
    if (s.branch && s.branch !== scene.branch) continue
    if (s.bg) return s.bg === steps[at].bg ? null : { ms, next: s }
    // Longer pauses on a picture without characters and moves of the camera are beats of their own.
    const alone = steps[at].bg !== 'bg_black.jpg' && !Object.keys(scene.cast).length
    if (s.touch || s.retry || s.reset || s.text || s.video || (s.camera?.time > CUT && s.wait) || (alone && s.wait >= 750)) return null
    ms += s.wait || 0
  }
  return null
}
// A picture without a pause that fades in only to give way to the next.
function passes(at, scene) {
  const { bg, anim, fade } = steps[at]
  if (!bg || anim || bg === 'bg_black.jpg' || bg === 'bg_white.jpg') return false
  const held = hold(at, scene)
  if (!held || held.ms) return false
  return !!held.next.fade?.cross || (fade ? (fade.cross ? fade.out : fade.in) >= 100 : false)
}
// Pictures that flash by one after another. They are played as one sequence, which keeps better time.
function flickers(at) {
  const held = !state.anim && steps[at].bg && hold(at, state)
  return !!held && held.ms > 0 && held.ms < 750 && !held.next.fade && !held.next.anim && !held.next.text
}
// Point the camera somewhere else. A move is drawn by the beat it belongs to; scripts set where it starts by a move of 10 ms.
const CUT = 10
function turn({ x = 0, y = 0, width, time = 0 }) {
  if (time > CUT) state.pan = { from: state.camera, time }
  else delete state.pan
  state.camera = { x, y, width }
}
// The last picture of a story fades away before the reader is asked what to do next.
async function fadeOut(fade) {
  stopMedia(false, false, fade)
  const ticket = ++frameId
  presenting = true
  if (!(await veil(true, { ...fade, brief: true }, fade.out, ticket))) return
  window.live?.hide()
  calm()
  commitCast([])
  $('background').style.backgroundImage = 'none'
  $('dialogue').hidden = $('popup').hidden = true
  finish()
}
// Passing several backgrounds at once also joins their fades into one.
function joined(before, after) {
  if (!before) return after
  // Black or white, then melting into the next picture: the same as fading back in.
  if (after.cross && !before.cross) return { ...before, in: after.out }
  if (before.cross && !after.cross) return after
  return { ...after, out: Math.max(before.out, after.out) }
}
// Animated scenes with timed subtitles play by themselves, as in the game.
function startsTimed(from) {
  if (!state.anim) {
    // Over ordinary pictures each picture, and each fade, is a sequence of its own.
    for (let i = from; i < steps.length; i++) {
      const s = steps[i]
      if (s.branch && s.branch !== state.branch) continue
      if (s.touch) return false
      if (s.timed && (s.text || state.cinema)) return true
      if (s.reset || s.text || s.video || (i > from && (s.bg || s.fade || s.menu))) return false
    }
    return false
  }
  for (let i = from; i < steps.length; i++) {
    const s = steps[i]
    if (s.reset) return false
    if (s.branch && s.branch !== state.branch) continue
    if (s.touch) return false
    if (s.timed) return true
    if (s.text || s.video || (s.bg && !s.anim)) return false
  }
  return false
}
const RESTING = 'Talk_Rest'
let flashes = new Map() // The pictures of a sequence of flashes, ready to be shown.
function paintBackground(picture) {
  const { style, dataset } = $('background')
  style.backgroundImage = 'url("' + picture.src + '")'
  $('background').picture = picture
  // Stills of animated scenes fill the stage, see aim.
  dataset.shape = picture.src.endsWith('.webp') ? Infinity : picture.naturalWidth / picture.naturalHeight
}
// White silhouettes are mixed with what is behind them in linear light in the game, but not by the browser. Their opacity
// makes up for that, for the shade that most of the picture behind them has.
function blendWhite() {
  const canvas = element('canvas'),
    size = 32
  canvas.width = canvas.height = size
  const context = canvas.getContext('2d', { willReadFrequently: true })
  let shade = 0
  if ($('background').picture) {
    context.drawImage($('background').picture, 0, 0, size, size)
    const { data } = context.getImageData(0, 0, size, size)
    const shades = Array.from({ length: size * size }, (_, i) => (data[4 * i] + data[4 * i + 1] + data[4 * i + 2]) / 765)
    shade = Math.min(shades.sort((a, b) => a - b)[shades.length >> 1], 0.9)
  }
  const light = (c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4)
  const screen = (c) => (c <= 0.0031308 ? c * 12.92 : 1.055 * c ** (1 / 2.4) - 0.055)
  const table = Array.from({ length: 256 }, (_, i) => (screen(i / 255 + (1 - i / 255) * light(shade)) - shade) / (1 - shade))
  $('linear').dataset.shade = shade
  const curve = document.querySelector('#linear feFuncA')
  curve.setAttribute('type', 'table')
  curve.setAttribute('tableValues', table.map((v) => Math.max(0, v).toFixed(4)).join(' '))
}
// Whether an animation starts before the next timed subtitle.
function animatesFirst(from) {
  for (let i = from; i < steps.length; i++) {
    const s = steps[i]
    if (s.branch && s.branch !== state.branch) continue
    if (s.anim) return true
    if (s.reset || s.timed) return false
  }
  return false
}
// In "Never Letting Go Part 2" the English names run into the club beside them, in the game too. Later episodes have
// six spaces before the club in the same place, so do the same here, unless the game's text has gained its own.
function clubSpacing(subtitle, at) {
  while (at > 0 && !steps[at].reset) at--
  const [first, ...rest] = subtitle.parts
  if (steps[at].group !== 12195 || subtitle.x !== -900 || first?.text !== 'Foreclosure Task Force') return subtitle
  return { ...subtitle, parts: [{ ...first, text: '      ' + first.text }, ...rest] }
}
// Gather the whole automatic sequence into one beat, so that Back, the log and
// saved progress treat it as a unit.
function collectTimeline() {
  const timeline = { anim: state.anim, music: state.music, actions: [], captions: state.captions, bg: state.bg }
  // Where the camera is when it begins; state.camera ends up where it is at the end.
  const { pan } = state
  state.view = state.camera
  timeline.weather = state.weather
  state.rolling = true
  const add = (action) => timeline.actions.push(action)
  // After a choice the line before it is over, so do not play it again: rest until the next one.
  // No animation has this name, which leaves the scene in its idle loop.
  if (!steps[state.at].bg && animatesFirst(state.at)) timeline.anim = RESTING
  let flashing = flickers(state.at) // Whether the picture on screen gives way to the next one within this sequence.
  for (let i = state.at; i < steps.length; i++) {
    const s = steps[i]
    if (i > state.at) {
      if (s.reset) break
      if (s.branch && s.branch !== state.branch) continue
      const flash = flashing && s.bg && !s.anim && !s.fade && !s.cues && !!hold(i, state)
      if (s.touch || (s.text && !s.timed) || s.video || (s.bg && !flash && (s.bg !== state.bg || !s.anim))) break
      if (!state.anim && (s.fade || s.menu)) break
      if (flash) {
        state.bg = s.bg
        flashing = flickers(i)
        add({ picture: s.bg, camera: state.camera, brief: flashing })
      }
      if (s.camera) {
        turn(s.camera)
        add({ camera: state.camera, pan: state.pan })
        delete state.pan
      }
      if (s.shake) add({ shake: true })
      if (s.weather) add({ weather: (state.weather = s.weather) })
      direct(s)
      if (s.anim && s.anim !== state.anim) add({ anim: (state.anim = s.anim) })
      if (s.music !== undefined) add({ music: (state.music = track(s)) })
      if (s.sound) add({ sound: s.sound })
    }
    if (s.clear) {
      add({ clear: true })
      state.captions = []
    }
    if (s.timed) {
      const subtitle = { sourceAt: i }
      add({ subtitle, voice: spoken(s) })
      state.captions = [...state.captions, subtitle]
    }
    if (s.wait) add({ wait: s.wait })
    state.at = i
  }
  timeline.brief = flashing
  state.timeline = timeline
  if (pan) state.pan = pan
}
const CANVAS = 2973 // Width of the game's subtitle canvas, measured from four recordings; it is 16:9.
const SURFACING = 2000 // How long the game takes over a line that fades in, before it goes on.
const typeDelay = 40 // Milliseconds per character, on top of the script's pauses. Measured from two recordings.
let playing = 0
// Count only time the animation also advances: not while a dialog is open, and
// at most 100 ms per frame, so a hidden tab pauses both together.
// A pause ends on a frame, a little late. The next one makes up for it, so long scenes keep time with their music.
let late = 0
function sleep(ms, ticket, progress) {
  return new Promise((resolve) => {
    const whole = ms
    let last = performance.now()
    ms -= late
    late = 0
    const tick = (now) => {
      if (ticket !== frameId) return resolve(false)
      if (!$('modal').open) ms -= Math.min(Math.max(now - last, 0), 100)
      last = now
      progress?.(whole - ms)
      if (ms <= 0) {
        late = -ms
        resolve(true)
      }
      else requestAnimationFrame(tick)
    }
    requestAnimationFrame(tick)
  })
}
// Show the part of the picture that the camera points at. Measured from recordings: the game shows 0.936 of the width
// the script asks for, and a move goes evenly, in place as well as in size.
const VISIBLE = 0.93613
let panning = null,
  shaking = null
function aim(camera, pan) {
  const picture = $('background')
  panning?.cancel()
  panning = null
  const shape = Number(picture.dataset.shape)
  // Very wide pictures simply fill the stage. So do stills of animated scenes, as close as the game shows the scene:
  // 2782 units wide, of the 3072 / 0.94 in the still.
  if (!(shape < 16 / 9)) {
    const closer = /(?:_home|\/sc[\d_]+)\.webp$/.test(picture.picture?.src) ? `scale(${3072 / 0.94 / 2782})` : 'none'
    picture.style.cssText += ';inset:0;width:auto;height:auto;transform:' + closer
    return
  }
  const place = ({ x, y, width }) =>
    `translate(-50%, -50%) scale(${WHOLE.width / width}) translate(${(-x / WHOLE.width) * 100}%, ${(y / WHOLE.width) * shape * 100}%)`
  picture.style.inset = '50% auto auto 50%'
  picture.style.width = 100 / VISIBLE + '%'
  picture.style.height = ((100 / VISIBLE) * 16) / 9 / shape + '%'
  picture.style.transform = place(camera)
  if (pan && prefs.motion)
    panning = picture.animate([{ transform: place(pan.from) }, { transform: place(camera) }], { duration: pan.time })
}
// The picture shakes sideways, less and less: the curve set in the game's own screen, 60 values a second, in units of
// the whole picture, which is 3160 wide.
function shake() {
  shaking?.cancel()
  if (!prefs.motion) return
  const swings = [
    0, 18.4, 58.2, 95, 104.3, 78.6, 35, -7.6, -30.3, -18.6, 15.2, 49, 61.8, 56.1, 41.7, 23.1, 4.8, -8.8, -13.4, -10.4,
    -3.7, 4.7, 13, 19.4, 21.9, 20.4, 16.4, 11, 5.5, 1.1, -1.3, -3, -4.2, -4.7, -4.3, -2.9, 0,
  ]
  shaking = $('scenery').animate(
    { translate: swings.map((way) => way / 31.6 + 'cqw 0') },
    { duration: 600 },
  )
}
// Close or lift the veil the way the game does: slowly at first when closing, slowly at last when lifting. The
// game mixes it in linear light, so the opacity is bent to look the same in screen colours.
let hurried = false // The reader has clicked during a fade that may be cut short.
async function veil(closing, { white, brief, swipe }, ms, ticket) {
  if (!prefs.motion) swipe = 0 // An ordinary fade to black instead.
  const { style } = $('veil')
  style.background = white ? 'white' : swipe ? SHEET : 'black'
  $('veil').classList.toggle('sheet', !!swipe)
  let gone = late,
    last = performance.now()
  late = 0
  while (gone < ms) {
    const now = await new Promise(requestAnimationFrame)
    if (ticket !== frameId) return false
    if (hurried && brief) break
    if (!$('modal').open) gone += Math.min(Math.max(now - last, 0), 100)
    last = now
    const share = Math.min(gone / ms, 1)
    if (swipe) {
      // Half the time it moves and half the time it waits, covering everything.
      const moved = Math.min(Math.max(share * 2 - (closing ? 0 : 1), 0), 1),
        along = moved * moved * (3 - 2 * moved) - (closing ? 1 : 0)
      style.transform = `translateX(${along * swipe * 100}%)`
      style.opacity = 1
      continue
    }
    const strength = closing ? share ** 2 : (1 - share) ** 2
    style.opacity = white ? strength ** 0.68 : 1 - (1 - strength) ** (1 / 2.2)
  }
  style.transform = ''
  style.opacity = closing ? 1 : 0
  late = Math.max(gone - ms, 0)
  return true
}

// The sheet that swipes draw across the screen: black, with the game's soft edges. How much of the light it blocks every
// 8/512 of its width, from either end.
const SHEET = (() => {
  const edge = [0, 0.039, 0.078, 0.133, 0.204, 0.29, 0.392, 0.498, 0.612, 0.725, 0.831, 0.925, 1].map(
    (blocks, i) => [1 - (1 - blocks) ** (1 / 2.2), ((i * 8 + 4) / 512) * 100],
  )
  const stops = [...edge, ...edge.map(([a, at]) => [a, 100 - at]).reverse()]
  return `linear-gradient(90deg, ${stops.map(([a, at]) => `rgb(0 0 0 / ${a.toFixed(3)}) ${at.toFixed(2)}%`).join(', ')})`
})()
// Let the picture before melt into the one that is there now.
async function melt({ brief }, ms, ticket) {
  const { style } = $('former')
  let gone = late,
    last = performance.now()
  late = 0
  while (gone < ms && !(hurried && brief)) {
    const now = await new Promise(requestAnimationFrame)
    if (ticket !== frameId) return false
    if (!$('modal').open) gone += Math.min(Math.max(now - last, 0), 100)
    last = now
    style.opacity = 1 - Math.min(gone / ms, 1)
  }
  style.opacity = 0
  late = Math.max(gone - ms, 0)
  return true
}
// Milliseconds the current talk still needs. In story cutscenes talks are padded to 20 seconds or so, and the game
// goes on by the script's pauses alone.
const talking = () => (state.bg.startsWith('sc') ? 0 : window.live?.remaining() || 0)
async function finishTalk(ticket) {
  while (talking() > 50) if (!(await sleep(50, ticket))) return false
  return true
}
// The recording of a line for the chosen voices.
const spoken = (s) => ({ kr: s.korean, jp: s.japanese, both: s.japanese || s.korean })[prefs.language]
// An empty subtitle in its place. With complete, one that has been there for a while.
function resolveSubtitle(source) {
  const at = source.sourceAt
  return at == null ? source : clubSpacing(steps[at].timed, at)
}
function caption(source, complete = false) {
  const { x = 0, y = 0, size = 60, parts, align = '', style } = resolveSubtitle(source)
  const line = element('p', '', align)
  if (source.sourceAt != null) line.dataset.sourceAt = source.sourceAt
  if (source.memoKey) line.dataset.memoKey = source.memoKey
  const across = (x / CANVAS) * 100
  if (align === 'right') line.style.right = 50 - across + '%'
  else line.style.left = 50 + across + '%'
  line.style.top = 50 - ((y / CANVAS) * 1600) / 9 + '%'
  line.style.fontSize = 'calc(' + (size / CANVAS) * 100 + 'cqw * var(--caption-scale, 1))'
  if (complete) line.append(...parts.map((part) => captionPiece(named(part.text), part)))
  else line.classList.toggle('smooth', style === 'smooth')
  return line
}
function captionPiece(text, { colour, bold, italic }) {
  const piece = element('span', text)
  if (colour) piece.style.color = colour
  if (bold) piece.style.fontWeight = '700'
  if (italic) {
    // The game font ships without an italic face. Allow only these spans to slant.
    piece.style.fontSynthesis = 'style'
    piece.style.fontStyle = 'italic'
  }
  return piece
}
// Write a subtitle on the screen at the script's own pace. False if something else has begun in the meantime.
async function write(subtitle, ticket) {
  const line = caption(subtitle)
  subtitle = resolveSubtitle(subtitle)
  $('captions').append(line)
  for (const part of subtitle.parts) {
    if (part.wait && !(await sleep(part.wait, ticket))) return false
    const text = named(part.text), // Spaces next to a pause stay.
      piece = captionPiece('', part)
    line.append(piece)
    if (subtitle.style) {
      piece.textContent = text
      continue
    }
    const type = (gone) => (piece.textContent = text.slice(0, gone / typeDelay))
    if (text && !(await sleep(text.length * typeDelay, ticket, type))) return false
  }
  return subtitle.style !== 'smooth' || sleep(SURFACING, ticket)
}
async function playTimeline(timeline, ticket) {
  const area = $('captions'),
    scene = state.bg,
    options = liveOptions
  playing = ticket
  for (const action of timeline.actions) {
    if (action.anim) {
      if (!(await finishTalk(ticket))) return
      await window.live?.show(scene, action.anim, options)
    }
    if (ticket !== frameId) return
    if (action.music !== undefined) music(action.music)
    if (action.sound && prefs.effects > 0) play(fx, 'effects/' + action.sound)
    // Without quick changes, the first picture stays until the last one comes.
    if (action.brief && !prefs.motion) continue
    if (action.picture) paintBackground(flashes.get(action.picture))
    if (action.camera) aim(action.camera, action.pan)
    if (action.shake) shake()
    if (action.weather) blow(action.weather)
    if (action.clear) area.replaceChildren()
    if (action.subtitle) {
      if (action.voice) play(voice, action.voice)
      if (!(await write(action.subtitle, ticket))) return
    }
    if (action.wait && !(await sleep(action.wait, ticket))) return
  }
  if (!(await finishTalk(ticket))) return
  playing = 0
  advance()
}
// What the effects over a picture need to know. They grow with it when the camera comes closer, but always about the
// middle of the screen. Measured from a recording.
const blowing = () => {
  const picture = $('background')
  const zoom =
    picture.dataset.shape < 16 / 9
      ? (picture.getBoundingClientRect().width / $('scenery').getBoundingClientRect().width) * VISIBLE
      : 1
  return { volume: Number(prefs.effects), zoom: zoom || 1, idle: prefs.idle, steady: !prefs.visuals }
}
let sky = [] // The effects that the script asks for now.
function blow(names) {
  sky = names
  // Colour filters do not move, and scenes look wrong without them.
  window.weather?.show(prefs.visuals ? names : names.filter((name) => name.startsWith('shader_')), blowing, onAir())
}
// One of the settings for what moves has changed, perhaps in the middle of a story.
function changeMotion(key) {
  window.weather?.refresh()
  if (!current || !state) return
  if (key === 'visuals') {
    blow(sky)
    window.weather?.burst(setOff(), blowing, !prefs.visuals || !!state.anim)
  }
  // live.js stops drawing by itself.
  if (key === 'l2d' && prefs.l2d && state.anim) window.live?.rejoin(state.bg, RESTING, liveOptions)
}
// What is set off at the characters or in the middle of the screen, such as shots.
const setOff = (view = state) =>
  !prefs.visuals || state.anim ? [] : [...Object.values(view.cast).flatMap(({ mark }) => mark ?? []), ...(view.marks ?? [])]
// Where the characters stand, for their emotes.
const spots = (view = state) =>
  Object.fromEntries(
    [...Object.entries(view.leaving ?? {}), ...Object.entries(view.cast)].map(([slot, { model, face, position = Number(slot), close, enters, exit, goes, action }]) => [
      slot,
      {
        model,
        face,
        place: PLACES[position - 1] ?? 0,
        scale: close ? CLOSER : 1,
        from: SLIDES[enters]?.[slot - 1],
        to: goes ? undefined : SLIDES[exit]?.[slot - 1],
        motion: goes && exit ? '' : window.motions.has(exit) ? exit : action,
      },
    ]),
  )
// Nothing over the picture any more.
function calm() {
  window.emotes?.clear()
  sky = []
  window.weather?.show([])
  window.weather?.burst([], undefined, true)
}
const onAir = () => !state.anim && [state.cast, state.leaving ?? {}].some((group) => Object.values(group).some((actor) => actor.radio))
let zoom = 1 // How much closer the animated scene on screen is shown.
const liveOptions = () => ({
  zoom,
  language: prefs.language,
  volume: Number(prefs.voice),
  effects: Number(prefs.effects),
  unseen: !prefs.l2d,
  // A line with its own recording takes priority over the scene's voice.
  muted: !voice.paused,
})
// Answer IDs select branches. The first answer in display order can have any ID.
function quizPrompt(text) {
  const start = text?.search(/\[as\d+\]/i)
  return start >= 0 ? text.slice(0, start).trim() : undefined
}
function options(text) {
  if (!/^\s*\[n?s\d*\]/i.test(text) && quizPrompt(text) === undefined) return []
  const counts = new Map()
  return [...text.matchAll(/\[[na]?s(\d*)\]\s*([\s\S]*?)(?=\[[na]?s\d*\]|$)/gi)].map(m => {
    const id = Number(m[1])
    const occurrence = counts.get(id) || 0
    counts.set(id, occurrence + 1)
    return { id, text: m[2].trim(), ...(occurrence ? { occurrence } : {}) }
  })
}

// Several translated labels can take the same branch. The occurrence
// distinguishes them for the log, but never selects a different branch.
function findAnswer(choices, id, occurrence = 0, official) {
  const matching = choices.filter(choice => choice.id === id)
  const answer = matching[occurrence] ?? matching[0] ?? options(official).find(choice => choice.id === id)
  // Preserve the occurrence across language switches even if a pack only
  // has one label for this ID.
  return answer && occurrence ? { ...answer, occurrence } : answer
}
// Adjacent objectives share one script and Back history. Checkpoints are
// relative to each entry so it can also be launched directly from the list.
let fieldRun = []
let returnEpisode
function fieldEntries(ep) {
  if (!ep.fieldBanners) return []
  const run = []
  for (let i = allEpisodes.indexOf(ep); i >= 0 && i < allEpisodes.length; i++) {
    const item = allEpisodes[i]
    if (!item.fieldBanners || item.bookId !== ep.bookId || item.chapterId !== ep.chapterId ||
        item.category !== ep.category || (item !== ep && !item.fieldNumber)) break
    run.push({ item })
  }
  return run
}
function activeField() {
  return fieldRun.findLast(part => part.start <= state.at)
}
function syncField() {
  if (!fieldRun.length) return
  const next = activeField()
  if (!next || current === next.item) return
  const start = fieldRun.findIndex(p => p.item === current)
  const end = fieldRun.indexOf(next)
  for (let i = start; i >= 0 && i < end; i++) {
    const ep = fieldRun[i].item
    save(ep.id, { done: true, fieldGroups: ep.groups.join(',') })
    closeCompletedFolder(ep)
  }
  current = next.item
  returnEpisode = current
}
function snapshot() {
  const part = activeField()
  const answered = history.filter(x => x.answer && (!part || x.at >= part.start))
  save(current.id, {
    fieldGroups: current.fieldBanners ? current.groups.join(',') : undefined,
    at: state.at - (part?.start ?? 0),
    battleAt: battleAt >= 0 ? battleAt : undefined,
    battleSteps: battleSteps || undefined,
    done: !!read(current.id, null)?.done,
    answers: answered.map(x => x.answer.id),
    answerOccurrences: answered.some(x => x.answer.occurrence)
      ? answered.map(x => x.answer.occurrence || 0) : undefined,
    origin: storyOrigin,
  })
  save('last', current.id)
}
function storySteps(groups, episode, previousGroup) {
  const { battle, groups: ids, fieldBanners } = episode
  const sequence = []
  battleAt = -1
  battleSteps = 0
  for (let i = 0; i <= groups.length; i++) {
    // Attach slots to existing steps to keep checkpoint and translation indices stable.
    const previous = i ? ids[i - 1] : previousGroup
    const combat = battle && i === (battle.boundary ?? 0)
    if (combat) {
      battleAt = sequence.length
      battleSteps = 2
      const message = battle.opponent
        ? 'Your students fought ' + battle.opponent + '.'
        : 'Your students engaged the enemy.'
      sequence.push(
        { battle: true, text: message, sound: battle.sound, wait: 2700, videoSlots: sceneSlots(episode, previous, null) },
        { battle: true, result: true, text: battle.defeat ? 'Defeat' : 'Victory', wait: 3800 },
      )
    }
    if (i < groups.length) {
      const objective = fieldBanners?.[ids[i]]
      const fieldBreak = !!fieldBanners && !objective && i > 0
      sequence.push({ reset: true, group: Number(ids[i]), fieldBreak: !!fieldBreak,
        videoSlots: sceneSlots(episode, combat ? null : previous, ids[i]),
        previousFieldGroup: fieldBanners ? previous : undefined })
      if (objective) sequence.push({ type: 'title', objective, text: fieldBanner(objective, episode) })
      sequence.push(...groups[i])
    }
  }
  // The burst on a touch command belongs to the confirmation, after the reader taps.
  // Leave the prompt sound on its original row and keep all save indices intact.
  for (let i = 0; i < sequence.length - 1; i++) {
    const step = sequence[i], after = sequence[i + 1]
    if (!step.touch || !after.wait) continue
    const effects = step.cues?.filter(c => c.action === 'fx')
    if (!effects?.length) continue
    sequence[i] = { ...step, cues: step.cues.filter(c => c.action !== 'fx') }
    sequence[i + 1] = { ...after, cues: [...effects, ...(after.cues ?? [])] }
  }
  return sequence
}

let openingStory // Request number of the story whose text is still loading.

async function openStory(ep, resume = false) {
  expandStoryEvent(ep)
  const origin =
    isRelationship(ep) && thread?.bookId === ep.bookId ? { id: thread.id, view: chatView } : null
  $('modal').close()
  stopPreloading()
  stopMedia()
  ++frameId
  presenting = true
  $('stage').setAttribute('aria-busy', 'true')
  const ticket = openingStory = ++request
  const run = fieldEntries(ep)
  const ids = run.length ? run.flatMap(p => p.item.groups) : ep.groups
  const started = localization.choice()
  let parts, wanted
  try {
    // The reader can pick another language or pack before the text arrives.
    do {
      wanted = localization.choice()
      parts = await Promise.all(ids.map(loadScene))
      if (ticket !== request) return
    } while (wanted !== localization.choice())
  } catch (error) {
    if (ticket === request) {
      openingStory = undefined
      presentationReady()
      if (!current && started !== localization.choice()) renderLibrary(true)
    }
    throw error
  }
  openingStory = undefined
  window.live?.hide()
  calm()
  window.emotes?.load()
  $('background').style.backgroundImage = 'none' // Not the picture the last story ended on.
  fieldRun = run
  if (run.length) {
    steps = []
    let offset = 0
    for (const part of run) {
      part.start = steps.length
      const end = offset + part.item.groups.length
      steps.push(...storySteps(parts.slice(offset, end), part.item, ids[offset - 1]))
      part.end = steps.length
      offset = end
    }
  } else steps = storySteps(parts, ep)
  current = ep
  returnEpisode = origin ? null : ep
  storyOrigin = origin
  $('exit').textContent = origin ? '‹ MomoTalk' : '‹ Library'
  auto = false
  $('auto').classList.remove('on')
  $('reader').hidden = false
  $('library').hidden = true
  $('stage').classList.remove('clean')
  state = initial()
  history = []
  videoHistory.clear()
  heldObjective = null
  let saved = resume ? read(ep.id, null) : null
  // A finished story has no position, and opens from the beginning.
  if (saved?.at === undefined) saved = null
  // Step offsets from a different field layout can land on an unrelated scene.
  // A pre-split checkpoint still has the same step offsets when the entire run matches.
  if (saved && saved.fieldGroups !== (ep.fieldBanners ? ep.groups.join(',') : undefined) &&
      !(run.length && saved.fieldGroups === ids.join(','))) saved = null
  // Keep old saves on the same line across imports that add or move a battle.
  const savedBattleSteps = saved?.battleSteps ?? (saved?.battleAt >= 0 ? 2 : 0)
  if (saved && (saved.battleAt !== battleAt || savedBattleSteps !== battleSteps)) {
    const inBattle = saved.battleAt >= 0 &&
      saved.at >= saved.battleAt && saved.at < saved.battleAt + savedBattleSteps
    if (saved.battleAt >= 0 && saved.at >= saved.battleAt + savedBattleSteps)
      saved.at -= savedBattleSteps
    else if (inBattle) saved.at = saved.battleAt
    if (battleAt >= 0 && saved.at >= battleAt && !(inBattle && saved.at === battleAt))
      saved.at += battleSteps
  }
  advance(undefined, true)
  let choice = 0
  // Saves from before kept every wrong quiz answer. Replay those attempts to reach the current one.
  let retries = saved?.retries || 0
  while (saved && state.at < steps.length && (state.at < saved.at || retries > 0)) {
    const choices = options(steps[state.at].text)
    const choosing = choices.length > 0
    // Saves of earlier versions also hold the text.
    const occurrence = saved.answerOccurrences?.[choice]
    let previous = choosing ? saved.answers?.[choice++] : undefined
    previous = previous?.id ?? previous
    if (choosing && previous == null) break
    const answer = choosing ? findAnswer(choices, previous, occurrence, steps[state.at].officialChoices)
      ?? { id: previous } : undefined
    const from = state.at
    advance(answer, true)
    if (state.at < from) retries--
  }
  if (state.at >= steps.length) return finish()
  // As in the game, an animated scene cannot be resumed partway: go back to where it begins.
  const start = sceneStart(history.length - 1)
  if (start < history.length - 1) {
    history.length = start + 1
    delete history[start].answer
    state = structuredClone(history[start])
  }
  const intro = openingSlots(ep, steps, history, !!saved)
  if (saved) {
    // Rebuild Back targets without replaying any clips on resume.
    const stamp = frameId
    await Promise.all([...intro].map(([index, slots]) => locateVideos(stamp, index, ...slots)))
    if (!current || stamp !== frameId) return
  } else if (intro.has(0) && !(await episodeVideos(frameId, 0, ...intro.get(0)))) return
  await render()
}
function presentationReady() {
  fieldFading = false
  presenting = false
  $('stage').setAttribute('aria-busy', 'false')
}
function stopTimer() {
  clearTimeout(timer)
}
// Going on within a passage that plays by itself keeps its subtitles and voice until something replaces them.
// Extracted movies have separate picture and sound. A background tab can
// suspend just the picture, so follow the soundtrack even without animation frames.
let filmSync
function followSound(video) {
  filmSync?.abort()
  filmSync = new AbortController()
  const options = { signal: filmSync.signal }
  let retryAt = 0
  let silentSince
  // Some movies continue for several seconds after the soundtrack ends.
  function position() {
    if (!sound.ended) return sound.currentTime
    silentSince ??= performance.now()
    return sound.currentTime + (performance.now() - silentSince) / 1000
  }
  function sync() {
    if (video.hidden || video.ended || video.error || sound.error || (sound.paused && !sound.ended)) return
    const time = position()
    if (Number.isFinite(video.duration) && !video.seeking && Math.abs(video.currentTime - time) > 0.1)
      video.currentTime = Math.min(time, video.duration)
    if (video.paused && performance.now() >= retryAt) {
      // Limit retries if the browser enforces a background playback restriction.
      retryAt = performance.now() + 1000
      video.play().catch(() => {})
    }
  }
  function resume() {
    retryAt = 0
    sync()
  }
  sound.addEventListener('playing', sync, options)
  sound.addEventListener('timeupdate', sync, options)
  sound.addEventListener('ended', () => {
    sync()
    const timer = setInterval(sync, 250)
    options.signal.addEventListener('abort', () => clearInterval(timer), { once: true })
  }, options)
  video.addEventListener('ended', () => filmSync.abort(), options)
  video.addEventListener('pause', sync, options)
  video.addEventListener('loadedmetadata', sync, options)
  document.addEventListener('visibilitychange', resume, options)
  window.addEventListener('focus', resume, options)
  window.addEventListener('pageshow', resume, options)
}
function stopMedia(keep = false, passing = false, fade = null) {
  closeEpisodeVideo(false)
  stopTimer()
  $('stage').querySelector('.episode-title')?.remove()
  $('touchTarget')?.remove()
  $('stage').querySelector('.story-card')?.remove()
  playing = 0
  if (!keep) late = 0
  // Leave outgoing captions under the closing veil until render swaps the scene or finish clears it.
  const closing = fade && !fade.cross && fade.out > 0
  if (!keep && !closing) $('captions').replaceChildren()
  $('veil').style.opacity = $('former').style.opacity = 0
  hurried = false
  clearInterval(typing)
  typing = null
  if (!passing) clearTimeout(locationTimer)
  voice.onended = null
  if (!passing) fx.pause()
  if (!keep) voice.pause()
  filmSync?.abort()
  sound.pause()
  if (!$('film').hidden) $('stage').classList.remove('clean')
  $('film').pause()
  $('skipFilm').hidden = $('film').hidden = $('cutscene').hidden = true
}
function play(audio, path) {
  audio.src = '/' + path
  audio.play().catch(() => {
    if (audio === bgm && !current && prefs.menuMusic && bgm.dataset.track === menuSong)
      delete bgm.dataset.track
  })
}
function music(path) {
  if (bgm.dataset.track === path) return
  bgm.dataset.track = path
  bgm.pause()
  if (path && path !== 'mute.ogg') play(bgm, 'music/' + path)
}
// Whether the next beat would cut off the animation that is speaking now.
function leavesAnimation() {
  for (let i = state.at + 1; i < steps.length; i++) {
    const s = steps[i]
    if (s.reset) break
    if (s.branch && s.branch !== state.branch) continue
    if (s.bg) return s.bg !== state.bg || (s.anim || '') !== state.anim
    if (s.text) return false
  }
  return true
}
// Use the script's #title beat, including its localized episode label.
function showEpisodeTitle(text, objective) {
  const banner = element('div', '', 'episode-title')
  if (objective) banner.classList.add('objective-title')
  if (objective && heldObjective === history.at(-1)) banner.style.animation = 'none'
  const band = element('div', '', 'episode-band')
  banner.append(band)
  setTitleText(band, text, objective)
  $('stage').append(banner)
}
function objectiveDescription(key) {
  return key ? fieldName(key + '.description')?.trim() || '' : ''
}
function titleDuration(key) {
  const description = objectiveDescription(key)
  if (!description) return 3300
  const dense = storyLanguages.get(gameFont(displayLocale())).dense
  return 3300 + Math.min(17000, description.length * (dense ? 125 : 60))
}
function setTitleText(band, text, objective) {
  band.replaceChildren()
  const split = text.indexOf(';')
  if (split > 0) band.append(element('b', text.slice(0, split).trim()))
  band.append(element('strong', text.slice(split + 1).trim()))
  const description = objectiveDescription(objective)
  if (description) band.append(element('p', description, 'objective-description'))
  if (objective) band.parentElement.style.animationDelay = (titleDuration(objective) - 3300) + 'ms'
}
function schedule() {
  stopTimer()
  if (current && (steps[state.at]?.touch || isEndCard(steps[state.at]))) return
  if (!current || presenting || state.timeline || $('modal').open || typing || !$('choices').hidden || !$('film').hidden)
    return
  const s = steps[state.at]
  if (!s) return
  if (s.type === 'title') {
    if (s.objective && heldObjective === history.at(-1)) return
    // Restart the fade clock on resume, including after a language change.
    const banner = $('stage').querySelector('.objective-title')
    if (banner) for (const animation of banner.getAnimations()) animation.currentTime = 0
    timer = setTimeout(() => next(true), titleDuration(s.objective))
    return
  }
  if (s.battle) {
    timer = setTimeout(() => {
      // Keep playing with hidden controls, then restore the dialogue UI.
      if (s.result) $('stage').classList.remove('clean')
      advance()
    }, s.wait)
    return
  }
  // The card in place of a cutscene stays until the reader goes on.
  if (isCutscene(s)) {
    if (auto) timer = setTimeout(() => next(true), 3000)
    return
  }
  // A line on a plain picture that continues a scene playing by itself does not wait for the reader either.
  const rolling = state.rolling && s.timed
  if (!s.text || auto || rolling) {
    const proceed = () => {
      if (voice.paused || voice.ended || (state.cinema && !s.text)) next(true)
      else
        voice.onended = () => {
          if ((auto || rolling) && !$('modal').open) next(true)
        }
    }
    timer = setTimeout(
      () => {
        const left = auto && leavesAnimation() ? talking() : 0
        if (left > 0) timer = setTimeout(proceed, left)
        else proceed()
      },
      !s.text
        ? resting(state)
        : Math.max(1450, display(s.text).length * 27, rolling ? Math.max(1900, pauseAfter(state.at)) : 0),
    )
  }
}
// Characters appear out of black and leave into it, evenly in linear light.
const FADING = 700
function fadeActor(img, leaves, from = 0) {
  if (img.classList.contains('black') && !leaves) return
  const white = img.classList.contains('white')
  const own = img.classList.contains('black') ? 0 : img.classList.contains('dim') && !white ? DIMMED : 1
  const shades = Array.from({ length: 21 }, (_, i) => {
    const light = (1 - Math.cos((Math.PI * i) / 20)) / 2
    const shade = light <= 0.0031308 ? light * 12.92 : 1.055 * light ** (1 / 2.4) - 0.055
    const left = (own * shade).toFixed(4)
    return { filter: white ? `brightness(0) invert(${left}) url('#linear')` : `brightness(${left})` }
  })
  const fading = img.animate(leaves ? shades.reverse() : shades, { duration: FADING, id: 'fade', fill: leaves ? 'forwards' : 'none' })
  fading.currentTime = from
  if (leaves) fading.onfinish = () => img.remove()
}
// Or they slide in from the side and out to it. Where that begins and ends for each place is set in the game's own
// screen, as are the time and the easing, which moves from place to place share (see #cast img in style.css).
const SLIDES = {
  al: [3500, 3200, 2331, 3000, 3000],
  ar: [-2500, -2333, -3000, -3000, -3000],
  dl: [-3000, -3000, -3000, -3000, -3000],
  dr: [3500, 3200, 3000, 3200, 3200],
}
const across = (x) => 50 + (x + ASIDE) / 29.6 + '%'
function slideActor(img, way, leaves) {
  const left = across(SLIDES[way][img.dataset.slot - 1] ?? 0)
  const sliding = img.animate(leaves ? { left: [getComputedStyle(img).left, left] } : { left: [left, img.style.left] }, {
    duration: 600,
    easing: 'cubic-bezier(0.3333, 0.6667, 0.6667, 1)',
    id: 'slide',
    fill: leaves ? 'forwards' : 'none',
  })
  if (leaves) sliding.onfinish = () => img.remove()
}
const DIMMED = 2 / 3 // As in style.css.
function commitCast(actors) {
  const cast = $('cast')
  const keep = new Set()
  for (const fresh of actors) {
    const previous = [...cast.children].find(
      (img) => img.dataset.slot === fresh.dataset.slot && img.dataset.model === fresh.dataset.model,
    )
    // Already gone by the end of a pause.
    if (fresh.dataset.leaves && fresh.dataset.goes && !previous?.dataset.leaves) continue
    const img = previous?.src === fresh.src ? previous : fresh
    const target = fresh.style.left
    const running = (kind) => previous?.getAnimations().find(({ id, playState }) => id === kind && playState === 'running')
    const under = running('fade'),
      moving = running('motion')
    if (img === previous) {
      if (!fresh.dataset.goes) under?.cancel()
      img.className = fresh.className
      img.style.cssText = fresh.style.cssText
    } else if (previous) {
      // A new expression can arrive on the same beat as a move. Decode first,
      // then start its transition from the actor's current on-screen position.
      fresh.style.left = getComputedStyle(previous).left
      cast.replaceChild(fresh, previous)
      fresh.getBoundingClientRect()
      fresh.style.left = target
    } else cast.append(img)
    const { leaves, enters, goes, motion } = fresh.dataset
    if (motion) {
      moving?.cancel()
      window.motions.play(img, motion)
      img.dataset.motion = motion
    } else if (moving && img !== previous) {
      // A new expression does not cut a motion short.
      window.motions.play(img, previous.dataset.motion, { from: moving.currentTime })
      img.dataset.motion = previous.dataset.motion
    }
    // With reduced motion they fade instead of sliding or falling.
    const slides = (way) => prefs.motion && SLIDES[way]
    if (leaves) {
      if (!img.dataset.leaves || !goes) {
        if (slides(leaves)) slideActor(img, leaves, true)
        else if (prefs.motion && window.motions.has(leaves)) window.motions.play(img, leaves, { keep: true }).onfinish = () => img.remove()
        else fadeActor(img, true)
      }
      img.dataset.leaves = leaves
    } else if (enters) slides(enters) ? slideActor(img, enters, false) : fadeActor(img, false)
    else if (under && img !== previous && fresh.dataset.goes) fadeActor(img, false, under.currentTime)
    keep.add(img)
  }
  for (const img of [...cast.children]) if (!keep.has(img)) img.remove()
}
let preloadController
const preloaded = new Map()
let preloadedPixels = 0
function stopPreloading() {
  preloadController?.abort()
}
function upcomingAssets() {
  if (options(steps[state.at]?.text).length || steps[state.at]?.video) return []
  const preview = structuredClone(state)
  preview.popup = ''
  for (const actor of Object.values(preview.cast)) actor.close = false
  const assets = new Set()
  let count = 0
  const height = $('stage').clientHeight * TALL
  for (let i = state.at + 1; i < steps.length && count < 3; i++) {
    const step = steps[i]
    if (step.reset) {
      preview.cast = {}
      preview.branch = 0
      continue
    }
    if (step.branch && step.branch !== preview.branch) continue
    if (step.video) break
    if (step.battle) {
      if (current.battle.badge) assets.add('/images/' + current.battle.badge)
      count++
      continue
    }
    if (step.bg) {
      preview.bg = step.bg
    }
    if (step.popup) preview.popup = step.popup
    direct(step, preview)
    if (step.type === 'place') continue
    if (!step.text && !pauses(i, preview)) continue
    assets.add('/images/' + preview.bg)
    if (preview.popup) assets.add('/images/' + preview.popup)
    for (const actor of Object.values(preview.cast)) {
      const face = /^[a-zA-Z0-9_-]+$/.test(actor.face) ? actor.face : '01'
      assets.add(portraitSource(actor.model, face, height * (actor.close ? CLOSER : 1)))
      actor.close = false
    }
    if (step.text || step.bg) count++
    preview.popup = ''
    // Future commands depend on the response. Continue warming after it is chosen.
    if (options(step.text).length) break
  }
  return [...assets].map((path) => new URL(path, location.href).href)
}
function preloadNext(stamp) {
  stopPreloading()
  const controller = (preloadController = new AbortController())
  const assets = upcomingAssets()
  setTimeout(async () => {
    // Load in reading order, one at a time. Advancing invalidates the remaining
    // work so speculative renders cannot queue ahead of the visible line.
    for (const url of assets) {
      if (stamp !== frameId || !current || controller.signal.aborted) return
      if (preloaded.has(url)) continue
      const img = new Image()
      img.fetchPriority = 'low'
      const cancel = () => img.removeAttribute('src')
      controller.signal.addEventListener('abort', cancel, { once: true })
      try {
        img.src = url
        await img.decode()
        if (controller.signal.aborted) return
        preloaded.set(url, img)
        preloadedPixels += img.naturalWidth * img.naturalHeight
        // Keep decoded images around for fast swaps with a bounded memory cost.
        while (preloadedPixels > 32000000 && preloaded.size > 1) {
          const oldest = preloaded.keys().next().value
          const image = preloaded.get(oldest)
          preloadedPixels -= image.naturalWidth * image.naturalHeight
          preloaded.delete(oldest)
        }
      } catch {
      } finally {
        controller.signal.removeEventListener('abort', cancel)
      }
    }
  }, 0)
}
// The pictures of the characters on screen.
function figures({ cast, leaving }) {
  const gone = leaving ?? {}
  return [...Object.entries(gone), ...Object.entries(cast)].map(([slot, a]) => {
    const face = /^[a-zA-Z0-9_-]+$/.test(a.face) ? a.face : '01'
    const img = element('img')
    img.alt = ''
    img.dataset.slot = slot
    if (a.action && prefs.motion) img.dataset.motion = a.action
    portrait(img, a.model, face, $('stage').clientHeight * TALL * (a.close ? CLOSER : 1))
    const place = (a.position ?? Number(slot)) - 1
    img.style.left = across(PLACES[place])
    // Whoever was named later in the script stands in front, or else whoever is nearer to the middle.
    img.style.zIndex = String((a.depth || 0) * 10 + ([1, 3, 5, 4, 2][place] ?? 1))
    img.classList.toggle('dim', !!a.dim)
    img.classList.toggle('black', !!a.black)
    img.classList.toggle('white', !!a.white)
    img.classList.toggle('radio', !!a.radio)
    img.classList.toggle('closeup', !!a.close)
    if (a.goes) img.dataset.goes = 1
    if (gone[slot] === a) img.dataset.leaves = a.exit
    else if (a.enters) img.dataset.enters = a.enters
    return img
  })
}
// The artwork already marks the fingertip. Use the same centred, y-up canvas as the effect.
function showTouchTarget({ x = 0, y = 0, width, height }, ticket) {
  const target = button('', () => {
    if (ticket !== frameId || !current || presenting || $('modal').open || !target.isConnected) return
    target.remove()
    advance()
  })
  target.id = 'touchTarget'
  target.setAttribute('aria-label', 'Touch the marked fingertip')
  target.setAttribute('aria-keyshortcuts', 'Space')
  target.style.left = 50 + (x - width / 2) * 100 / CANVAS + '%'
  target.style.top = 50 - (y + height / 2) * 1600 / (9 * CANVAS) + '%'
  target.style.width = width * 100 / CANVAS + '%'
  target.style.height = height * 1600 / (9 * CANVAS) + '%'
  $('stage').append(target)
}

const isEndCard = (s) => ['continued', 'ending', 'next'].includes(s?.type)

function setTeaserText(label, title) {
  label.replaceChildren()
  const [heading, ...rest] = title.split(';')
  if (rest.length) label.append(element('span', heading.trim()))
  label.append(element('strong', rest.length ? rest.join(';').trim() : title))
  // Long translated subtitles should wrap inside the band, not cover the frame.
  const text = label.lastElementChild
  for (let size = 3.8; label.scrollHeight > label.clientHeight + 1 && size >= 2; size -= 0.1)
    text.style.fontSize = size + 'cqw'
}
// Play over the last shot. The next script beat can be another card, a film or dialogue.
// Use the story clock so the menu pauses the sequence and a seek cancels it.
async function playEndCard(step, ticket) {
  const teaser = step.type === 'next', ending = step.type === 'ending'
  const card = element('div', '', 'story-card ' + step.type)
  const shade = element('div', '', 'card-shade')
  const label = element('div', '', 'card-label')
  const curtain = element('div', '', 'card-curtain')
  const title = display(step.text)
  let stamp
  if (teaser) {
    shade.append(element('div', '', 'card-frame'))
  } else {
    label.textContent = title
    if (ending) {
      stamp = element('div', '完', 'card-seal')
      label.append(stamp)
    }
  }
  card.append(shade, label, curtain)
  $('stage').append(card)
  if (teaser) setTeaserText(label, title)
  const duration = teaser ? 2700 : ending ? 3200 : 2200
  let struck = false
  const draw = (ms) => {
    const ramp = (start, length) => Math.min(1, Math.max(0, (ms - start) / length))
    const reduced = !prefs.motion
    const closing = reduced ? 0 : ramp(duration - 350, 280)
    const opening = teaser && !reduced ? 1 - ramp(0, 300) : 0
    curtain.style.setProperty('--cover', 50 * Math.max(opening, closing) + '%')
    shade.style.opacity = reduced ? 1 : ramp(teaser ? 200 : 0, 400)
    const appear = reduced ? 1 : ramp(teaser ? 300 : 380, 280)
    label.style.opacity = appear * (reduced ? 1 : 1 - ramp(duration - 590, 270))
    if (teaser) {
      label.style.transform = 'scaleY(' + (0.55 + 0.45 * appear) + ')'
      for (const child of label.children) child.style.opacity = reduced ? 1 : ramp(560, 280)
    }
    if (stamp) {
      const drop = ramp(1130, 220)
      stamp.style.opacity = reduced ? 1 : drop
      stamp.style.transform = 'translateY(-50%) rotate(-13deg) scale(' + (reduced ? 1 : 1 + 2 * (1 - drop)) + ')'
      if (!struck && ms >= 1350) {
        struck = true
        if (prefs.effects > 0) play(fx, 'effects/se_knock_heavy_02.wav')
      }
    }
  }
  draw(0)
  if (await sleep(duration, ticket, draw)) {
    $('stage').classList.add('card-black')
    advance()
  }
}


// Translate in place. Running render() here would replay audio, motions and scripted actions.
async function refreshStoryText(libraryReady = true) {
  const episode = current, sequence = steps, choice = localization.choice()
  const ids = fieldRun.length ? fieldRun.flatMap(p => p.item.groups) : episode.groups
  // Objective titles and descriptions come from the library, which can arrive
  // after the dialogue. Never redraw a field banner with the previous pack.
  const [groups, ready] = await Promise.all([Promise.all(ids.map(loadScene)), libraryReady, storyFonts])
  if (!ready) return
  if (episode !== current || sequence !== steps || choice !== localization.choice()) return
  const rows = groups.flat()
  const targets = sequence.filter(step => !step.reset && !step.battle && !step.objective)
  if (rows.length !== targets.length) return
  targets.forEach((step, index) => applyText(step, rows[index]))
  for (const { item, start } of fieldRun) {
    const banner = sequence[start + 1]
    if (banner?.objective) banner.text = fieldBanner(banner.objective, item)
  }
  for (const view of history) {
    if (!view.answer) continue
    const step = steps[view.at]
    const choice = findAnswer(options(display(step.text)), view.answer.id, view.answer.occurrence,
      step.officialChoices && display(step.officialChoices))
    if (choice) view.answer = choice
  }
  const step = steps[state.at]
  if (!step || presenting) return
  const place = history.at(-1)?.place
  if (place && !$('location').hidden) $('location').textContent = display(steps[place].text)
  // Replace only captions already visible. The timeline retains its clock and
  // resolves later subtitles from their source rows when their turn arrives.
  for (const line of $('captions').querySelectorAll('[data-source-at]'))
    line.replaceWith(caption({ sourceAt: Number(line.dataset.sourceAt) }, true))
  const band = $('stage').querySelector('.episode-band')
  if (band && step.type === 'title') setTitleText(band, display(step.text), step.objective)
  const label = $('stage').querySelector('.story-card .card-label')
  if (label && step.type === 'next') setTeaserText(label, display(step.text))
  else if (label && isEndCard(step) && label.firstChild?.nodeType === Node.TEXT_NODE)
    label.firstChild.textContent = display(step.text)
  if (!$('dialogue').hidden || !$('choices').hidden) {
    clearInterval(typing)
    typing = null
    drawStoryText(state.timeline ? {} : step, false)
    if (!$('modal').open) schedule()
  }
}

function drawStoryText(s, animate) {
  const said = !s.text && state.said !== undefined ? steps[state.said] : null
  const text = display((said ?? s).text)
  const choices = options(text)
  $('choices').hidden = !choices.length
  const fontSize = (said ?? s).fontSize
  const scriptedSize = fontSize > 0 ? 'calc(' + fontSize + ' * var(--game-unit) * var(--dialogue-scale, 1))' : ''
  $('choices').replaceChildren(...choices.map((c) => {
    const choice = button(c.text, () => advance(c))
    if (scriptedSize) choice.style.fontSize = scriptedSize
    return choice
  }))
  const prompt = quizPrompt(text)
  if (prompt) $('choices').prepend(element('strong', prompt))
  $('dialogue').hidden = !!choices.length || !text
  const centered = s.type === 'caption' && !state.bg.endsWith('.webp')
  $('dialogue').classList.toggle('center', centered)
  $('dialogue').dataset.type = s.type || ''
  $('dialogue').classList.toggle('smooth', centered && s.timed?.style === 'smooth')
  $('speaker').textContent = display((said ?? s).name)
  $('club').textContent = display((said ?? s).club)
  const line = $('line'),
    full = text
  line.style.fontSize = scriptedSize
  line.textContent = full
  if (centered && s.timed?.parts.some((part) => part.colour || part.bold || part.italic))
    line.replaceChildren(...s.timed.parts.map((part) => captionPiece(named(part.text), part)))
  if (!centered && !choices.length && text) {
    const style = getComputedStyle(line)
    const limit = parseFloat(style.maxHeight)
    const baseSize = parseFloat(style.fontSize)
    let size = baseSize
    // Big scripted lines can need more shrinking than the normal dialogue font.
    const minimum = scriptedSize ? Math.min(baseSize, (32 * $('stage').clientWidth) / 2560) : baseSize * 0.55
    while (line.scrollHeight > limit + 1 && size > minimum) {
      size = Math.max(minimum, size - baseSize * 0.03)
      line.style.fontSize = (size / $('stage').clientWidth) * 100 + 'cqw'
    }
  }
  if (animate && !centered && !choices.length && text && !said && Number(prefs.speed) > 0) {
    let n = 0
    line.textContent = ''
    typing = setInterval(() => {
      line.textContent = full.slice(0, ++n)
      if (n >= full.length) {
        clearInterval(typing)
        typing = null
        schedule()
      }
    }, Number(prefs.speed))
  }
}

async function render(fade = null, onward = false, passing = false, first = null) {
  stopMedia(onward, passing, fade)
  const stamp = ++frameId
  // A timed sequence shows no dialogue box; playTimeline draws its subtitles.
  const s = state.timeline ? {} : steps[state.at],
    view = history.at(-1)
  if (!s) return
  presenting = true
  $('stage').setAttribute('aria-busy', 'true')
  if (!fade) fade = first = null
  fieldFading = !!fade?.crossingField
  // Quick pictures with characters are beats of their own. Without quick changes, the first stays until the last one comes.
  const held = !prefs.motion && state.timeline?.brief && history.at(-2)?.timeline?.brief && !!$('background').picture
  const actors = figures(state),
    before = first && figures(first)
  const background = image('images/' + (state.timeline?.bg ?? state.bg))
  flashes = new Map(
    (state.timeline?.actions ?? []).flatMap(({ picture }) => (picture ? [[picture, image('images/' + picture)]] : [])),
  )
  const popup = state.popup ? image('images/' + state.popup) : null
  const badge = s.result && current.battle.badge ? image('images/' + current.battle.badge) : null
  const loaded = Promise.allSettled([
    storyFonts,
    badge?.decode(),
    ...[...actors, ...(before ?? []), background, ...flashes.values(), ...(popup ? [popup] : [])].map((img) => img.decode()),
  ])
  // Music changes as soon as the fade begins.
  if (fade && (isCutscene(s) || !footage(s))) music(state.timeline?.music ?? state.music)
  if (fade && !fade.cross && !(await veil(true, fade, fade.out, stamp))) return
  await loaded
  if (stamp !== frameId || !current || state.at !== view.at) return
  if (s.battle && !s.result && !s.battleVideoFailed) {
    s.battleVideo = await findRecording('battlevideos', current.id)
    if (stamp !== frameId || !current || state.at !== view.at) return
  }
  // Commit the prepared visuals, motion, audio and text in one browser frame.
  // Image rendering or asset loading can delay the beat, never its
  // character update relative to dialogue that has already started.
  $('stage').classList.remove('card-black')
  if (!held) commitCast(before ?? actors)
  if (!fade) presentationReady()
  syncField()
  snapshot()
  $('back').disabled = !previousTarget()
  const part = activeField()
  $('progress').value = part ? (state.at - part.start + 1) / (part.end - part.start) : (state.at + 1) / steps.length
  $('battle').hidden = !s.battle
  if (s.battle) {
    // Nothing of the scene before it stays, and the curtain it may have ended on lifts at once.
    window.live?.hide()
    calm()
    $('veil').style.opacity = $('former').style.opacity = 0
    presentationReady()
    $('dialogue').hidden = $('choices').hidden = $('popup').hidden = $('location').hidden = true
    if (s.battleVideo) {
      $('battle').hidden = true
      music('')
      playFilm(footage(s))
      return
    }
    $('battleText').textContent = steps[battleAt].text
    $('battleResult').replaceChildren()
    music(s.result ? current.battle.music || '' : '')
    if (s.result) {
      if (badge?.naturalWidth) {
        badge.alt = s.text
        $('battleResult').append(badge)
      } else $('battleResult').textContent = s.text
    } else if (s.sound && prefs.effects > 0) play(fx, 'effects/' + s.sound)
    schedule()
    preloadNext(stamp)
    return
  }
  if (fade?.cross) {
    // As it was, wherever the camera had got to.
    const old = $('background'),
      image = $('former').firstElementChild
    image.style.cssText = old.style.cssText
    image.style.transform = getComputedStyle(old).transform
    image.picture = old.picture
    $('former').style.opacity = 1
  }
  if (!held) paintBackground(background)
  if (actors.some((img) => img.classList.contains('white'))) blendWhite()
  aim(state.view ?? state.camera, state.pan)
  const opened = first ?? state
  if (opened.shake) shake()
  blow(state.timeline?.weather ?? state.weather ?? [])
  const react = (view) => {
    window.weather?.burst(setOff(view), blowing, !prefs.visuals || !!state.anim)
    window.emotes?.show(view.emotes ?? [], spots(view), { volume: Number(prefs.effects), still: !prefs.motion })
  }
  react(opened)
  $('captions').replaceChildren(...(state.timeline?.captions ?? state.captions).map((line) => caption(line, true)))
  if (state.timeline && state.timeline.anim !== RESTING) window.live?.restart()
  zoom = state.zoom || 1
  const shown = window.live?.show(state.bg, state.timeline?.anim ?? state.anim, liveOptions)
  $('popup').hidden = !state.popup
  if (state.popup) $('popup').src = '/images/' + state.popup
  if (view.place || !passing) {
    clearTimeout(locationTimer)
    $('location').hidden = !view.place
    $('location').textContent = display(steps[view.place]?.text)
    locationTimer = setTimeout(() => ($('location').hidden = true), 2600)
  }
  const film = footage(s)
  const roll = () => playFilm(film)
  // Films have music of their own. The story's goes on through cutscenes.
  music(film && !isCutscene(s) ? '' : (state.timeline?.music ?? state.music))
  // A cutscene begins once the fade before it is over.
  if (film && !(fade && isCutscene(s))) roll()
  if (opened.effect && prefs.effects > 0) play(fx, 'effects/' + opened.effect)
  if (fade) {
    // Text and pauses begin only once the new picture is fully there.
    $('dialogue').hidden = $('choices').hidden = true
    await Promise.resolve(shown).catch(() => {})
    if (stamp !== frameId) return
    if (!(await (fade.cross ? melt(fade, fade.out, stamp) : veil(false, fade, fade.in, stamp)))) return
    if (first) {
      commitCast(actors)
      react(state)
      if (state.shake && !first.shake) shake()
      if (state.effect && state.effect !== first.effect && prefs.effects > 0) play(fx, 'effects/' + state.effect)
    }
    if (film && isCutscene(s)) roll()
    presentationReady()
  }
  if (s.touch) {
    $('dialogue').hidden = $('choices').hidden = $('location').hidden = true
    showTouchTarget(s.touch, stamp)
    preloadNext(stamp)
    return
  }
  if (isEndCard(s)) {
    $('dialogue').hidden = $('choices').hidden = $('location').hidden = true
    preloadNext(stamp)
    return playEndCard(s, stamp)
  }
  if (s.type === 'title') {
    $('dialogue').hidden = $('choices').hidden = $('location').hidden = true
    showEpisodeTitle(display(s.text), s.objective)
    schedule()
    preloadNext(stamp)
    return
  }
  const clip = spoken(s)
  if (clip) {
    window.live?.hush()
    play(voice, clip)
  }
  drawStoryText(s, true)
  schedule()
  preloadNext(stamp)
  if (state.timeline) {
    const timeline = state.timeline
    // Start the clock only once the rig is on screen.
    await Promise.resolve(shown).catch((error) => console.warn('Animated scene unavailable', error))
    if (stamp === frameId && current) playTimeline(timeline, stamp)
  }
}
// Whether this passes by itself, without a line.
const silent = (view) => !view.timeline && !steps[view.at].touch && !steps[view.at].text && !steps[view.at].video && !steps[view.at].battleVideo
// The same within an animated scene, where the reader cannot hurry it either.
const moment = (view) => !!view.anim && prefs.l2d && silent(view)
// How long a silent beat stays. Scripts also fade from white to white, or from black to black, to stay there longer.
// If a line or a pause follows, that beat draws the fade itself.
function resting(view) {
  const { wait = 0 } = steps[view.at]
  let ms = 0
  if (!['bg_white.jpg', 'bg_black.jpg'].includes(view.bg)) return wait
  for (let i = view.at + 1; i < steps.length; i++) {
    const s = steps[i]
    if (s.branch && s.branch !== view.branch) continue
    if (s.bg && s.bg !== view.bg) return wait + ms
    if (s.reset || s.text || s.video || s.wait) return wait
    if (s.bg && s.fade) ms += s.fade.out + s.fade.in
  }
  return wait
}
// The script's pauses between a line and whatever comes next.
function pauseAfter(at) {
  let sum = 0
  for (const part of steps[at].timed?.parts || []) sum += part.wait || 0
  for (let i = at + 1; i < steps.length; i++) {
    const s = steps[i]
    if (s.branch && s.branch !== state.branch) continue
    if (s.reset || s.text || s.bg || s.video) break
    sum += s.wait || 0
  }
  return sum
}
function next(due = false) {
  if (boundaryFilm) {
    if (due) closeEpisodeVideo(true)
    return
  }
  // Only the target accepts input here. A double tap must not skip the confirmation.
  if (current && (steps[state.at]?.touch || (!due && steps[state.at - 1]?.touch && steps[state.at]?.wait))) return
  if (presenting && !fieldFading) hurried = true
  if (!current || presenting || $('modal').open || state.at >= steps.length) return
  if (steps[state.at]?.type === 'title') return advance()
  if ($('stage').classList.contains('clean')) {
    $('stage').classList.remove('clean')
    return
  }
  if (typing) {
    clearInterval(typing)
    typing = null
    $('line').textContent = display(steps[state.at].text)
    schedule()
    return
  }
  // Animated scenes and films move on by themselves, and must not be skipped while they load either.
  if (state.timeline ? state.anim || state.cinema : !due && moment(state)) return
  if ($('choices').hidden) advance(undefined, false, !due && silent(state))
}
// Where the animated scene around this point of the history begins.
function sceneStart(index) {
  const { bg, anim } = history[index]
  while (index > 0 && anim && history[index - 1].anim && history[index - 1].bg === bg) index--
  return index
}
function fieldFade(fade) {
  return { out: Math.max(2000, fade?.out || 0), in: Math.max(2000, fade?.in || 0), crossingField: true, brief: false }
}
function seek(index, fromVideo = false) {
  if (fieldFading || index < 0) return
  // Scenes that play by themselves start over, opening included. Others go back line by line.
  const start = sceneStart(index)
  if (history[start].anim && history[start].timeline) {
    index = start
    window.live?.hide()
    if (prefs.l2d) window.live?.cover()
  }
  window.emotes?.clear()
  history.length = index + 1
  for (const key of videoHistory.keys()) if (key > index) videoHistory.delete(key)
  heldObjective = steps[history[index].at].objective ? history[index] : null
  delete history.at(-1).answer
  state = structuredClone(history.at(-1))
  $('modal').close()
  const crossing = fromVideo && index > 0 &&
    steps.slice(history[index - 1].at + 1, state.at + 1).some(step => step.fieldBreak)
  render(crossing ? fieldFade() : null)
  state.place = ''
}
function previousTarget() {
  if (activeVideo?.position) return { clip: true }
  for (let i = activeVideo?.index ?? history.length - 1; i >= 0; i--) {
    if (i !== activeVideo?.index && videoHistory.has(i)) return { video: i }
    if (!i) break
    const view = history[i - 1], step = steps[view.at]
    if (step.objective || (step.type !== 'title' && (!silent(view) || i === 1))) return { line: i - 1 }
  }
  return null
}
async function replayVideos(index) {
  const paths = videoHistory.get(index)
  const stamp = ++frameId
  $('modal').close()
  if (!(await playRecordings(stamp, index, paths, paths.length - 1))) return
  if (index === history.length) return finish(true)
  seek(index, true)
}
function back() {
  if (fieldFading) return
  const target = previousTarget()
  if (!target) return
  if (target.clip) return closeEpisodeVideo('previous')
  if (target.video != null) return replayVideos(target.video)
  seek(target.line)
}
async function exit() {
  const origin = storyOrigin
  const completed = current && read(current.id, null)?.done
  stopMedia()
  stopPreloading()
  music('')
  current = null
  storyOrigin = null
  window.live?.hide()
  zoom = 1 // The MemoLobbies tab draws with it too.
  calm()
  ++frameId
  ++request
  presentationReady()
  $('stage').classList.remove('card-black')
  $('reader').hidden = true
  $('library').hidden = false
  $('modal').close()
  if (origin && byId.has(origin.id)) {
    if (completed) save('last', origin.id)
    const conversation = byId.get(origin.id)
    selection = {
      category: MOMOTALK,
      bookId: conversation.bookId,
      chapterId: origin.view,
    }
  }
  updateResume()
  const pos = $('episodes').scrollTop
  await renderLibrary()
  $('episodes').scrollTop = pos
  if (returnEpisode) revealEpisode(returnEpisode)
  returnEpisode = null
}
function nextEpisode() {
  if (storyOrigin || current.bookId === valentineId || !list.includes(current)) return
  return current.nextId !== undefined && !$('query').value.trim()
    ? byId.get(current.nextId)
    : list[list.indexOf(current) + 1]
}
async function finish(replayed = false) {
  window.emotes?.clear()
  stopMedia()
  stopPreloading()
  const stamp = ++frameId
  presenting = true
  music('')
  syncField()
  if (!replayed && !(await episodeVideos(stamp, history.length, ...finalSlots(current)))) return
  presentationReady()
  // Do not carry the advance key into the dialog or the returning chat.
  blockSpaceUntilRelease = spaceHeld
  const following = nextEpisode()
  save(current.id, finishedStory(current.fieldBanners ? current.groups.join(',') : undefined))
  closeCompletedFolder(current)
  returnEpisode = following
  // Continue moves on like Next does. Without a next episode it has nothing to offer.
  save('last', following?.id ?? '')
  if (storyOrigin || current.bookId === valentineId) {
    exit()
    return
  }
  // Closing a finished episode must leave the reader. Next and Replay
  // close the dialog programmatically and start their own story instead.
  const area = modal('Episode complete', exit)
  $('modalTitle').tabIndex = -1
  $('modalTitle').focus()
  $('modalTitle').removeAttribute('tabindex')
  area.append(element('p', labelFor(current, 'title')))
  episodeSpaceAction = following ? () => {
    if (following.nextId !== undefined && following.chapterId !== current.chapterId) select(following)
    return openStory(following)
  } : exit
  if (following)
    area.append(button(libraryLabel('Next') + '  ›  ' + labelFor(following, 'title'), episodeSpaceAction, 'gold'))
  if (videoHistory.has(history.length))
    area.append(button('◀ Replay video', () => replayVideos(history.length)))
  area.append(
    button(libraryLabel('Replay'), () => openStory(current)),
    button('Back to library', exit),
  )
}
function beginFilm() {
  $('skipFilm').hidden = true
  $('stage').classList.add('clean')
  $('film').hidden = false
}
function revealFilmSkip() {
  const film = $('film')
  if (!current || film.hidden || film.ended || $('modal').open) return
  $('stage').classList.remove('clean')
  $('skipFilm').hidden = false
  if (film.paused && !film.error) film.play().catch(() => {})
}
$('skipFilm').onclick = () => {
  if ($('skipFilm').hidden || $('film').hidden || $('film').ended || presenting || $('modal').open) return
  $('skipFilm').hidden = true
  next(true)
}
$('film').onended = () => {
  $('skipFilm').hidden = true
  filmSync?.abort()
  // Hidden controls would hold the story up here.
  if (!$('modal').open) $('stage').classList.remove('clean')
  next(true)
}
// No recording of this cutscene, or one that the browser cannot play.
$('film').onerror = () => {
  if (boundaryFilm) return closeEpisodeVideo('error')
  $('skipFilm').hidden = true
  const s = current && steps[state.at]
  if (!s || $('film').hidden) return
  $('stage').classList.remove('clean')
  if (s.battleVideo) {
    console.error('User-provided battle video could not be played:', s.battleVideo)
    delete s.battleVideo
    s.battleVideoFailed = true
    render()
    return
  }
  if (!isCutscene(s)) return
  $('film').hidden = true
  $('cutscene').hidden = false
  schedule()
}
$('stage').onclick = (e) => {
  if (e.target.closest('button')) return
  if (!$('film').hidden) revealFilmSkip()
  else if (current && (isCutscene(steps[state.at]) || steps[state.at]?.battleVideo)) next(true)
  else next()
}
$('exit').onclick = exit
$('back').onclick = back
$('hide').onclick = () => $('stage').classList.toggle('clean')
$('auto').onclick = () => {
  auto = !auto
  $('auto').classList.toggle('on', auto)
  schedule()
}
// Each tagged line can have a different speaker. Untagged runs retain their original grouping.
function storyLogEntries(view) {
  const step = steps[view.at]
  if (!view.timeline) {
    if (step.timed?.log) return step.timed.log
    return step.text ? [{ name: step.name, text: view.answer?.text ?? quizPrompt(step.text) ?? step.text }] : []
  }
  const entries = [], lines = []
  const flush = () => {
    if (lines.length) entries.push({ text: lines.join('\n') })
    lines.length = 0
  }
  for (const action of view.timeline.actions) {
    if (!action.subtitle) continue
    const subtitle = resolveSubtitle(action.subtitle)
    if (subtitle.log) {
      flush()
      entries.push(...subtitle.log)
    } else lines.push(subtitle.parts.map(part => part.text || '').join(''))
  }
  flush()
  return entries
}

$('log').onclick = () => {
  const area = modal('Story log')
  history.forEach((view, i) => {
    for (const { text, name } of storyLogEntries(view)) {
      const line = display(text)
      if (!line) continue
      const item = button(line, () => seek(i), 'history')
      if (name) item.prepend(element('b', name + '  '))
      area.append(item)
    }
  })
  area.scrollTop = area.scrollHeight
}
// A held Space may advance into the prompt, but only a fresh press can accept it.
let spaceHeld = false, blockSpaceUntilRelease = false
let episodeSpaceAction = null
document.addEventListener('keyup', (e) => {
  if (e.key !== ' ') return
  if (blockSpaceUntilRelease) e.preventDefault()
  spaceHeld = blockSpaceUntilRelease = false
})
window.addEventListener('blur', () => { spaceHeld = blockSpaceUntilRelease = false })
document.addEventListener('keydown', (e) => {
  if (e.key === 'ArrowLeft' && $('modal').open && episodeSpaceAction && videoHistory.has(history.length)) {
    e.preventDefault()
    return replayVideos(history.length)
  }
  const freshSpace = e.key === ' ' && !spaceHeld && !e.repeat
  if (e.key === ' ') {
    spaceHeld = true
    if (blockSpaceUntilRelease || ($('modal').open && !freshSpace)) {
      e.preventDefault()
      return
    }
    if ($('modal').open && episodeSpaceAction) {
      e.preventDefault()
      blockSpaceUntilRelease = true
      episodeSpaceAction()
      return
    }
  }
  if (!current || $('modal').open) return
  // A held dialogue advance must never reveal or confirm Skip.
  if (!$('film').hidden && [' ', 'Enter', 'ArrowRight'].includes(e.key)) {
    e.preventDefault()
    if (e.key === ' ' && !freshSpace || e.repeat) return
    const skip = $('skipFilm')
    if (!skip.hidden && !$('stage').classList.contains('clean') &&
        (freshSpace || (e.key === 'Enter' && e.target === skip))) skip.click()
    else revealFilmSkip()
    return
  }
  if (boundaryFilm) {
    if (e.key === 'ArrowLeft') back()
    if (e.key === 'Escape') exit()
    return
  }
  if (steps[state.at]?.touch) {
    if (e.key === ' ') {
      e.preventDefault()
      if (freshSpace) $('touchTarget')?.click()
      return
    }
    if (e.key === 'Enter' && e.target === $('touchTarget')) return
  }
  if (!$('choices').hidden) {
    if (['1', '2', '3', '4'].includes(e.key))
      $('choices').querySelectorAll('button')[Number(e.key) - 1]?.click()
    if (['Enter', ' '].includes(e.key) && e.target.closest('#choices')) return
  }
  if ([' ', 'ArrowRight', 'Enter'].includes(e.key)) {
    e.preventDefault()
    // Holding the key runs through ordinary text, but not through an animated scene.
    if (!(e.repeat && state.anim)) next()
  }
  if (e.key === 'ArrowLeft') back()
  if (e.key === 'Escape') exit()
  if (e.key.toLowerCase() === 'h') $('hide').click()
})
Promise.all([
  load('library'),
  load('video/index'),
  loadOptional('video/gallery'),
  loadOptional('music-videos'),
  loadOptional('ui', {}),
  loadOptional('scenes/languages', []),
  loadOptional('scenes/valentines'),
  loadOptional('scenes/band'),
  loadOptional('scenes/ui-labels', {}),
  loadOptional('scenes/field-layout'),
  loadOptional('scenes/menu-music', {}),
  loadOptional('scenes/frulink'),
  loadOptional('scenes/event-lobbies', {}),
  loadOptional('fan', []),
  loadPrefs(),
  loadProgress(),
]).then(async ([data, films, gallery, songs, ui, languages, valentines, band, labels, fields, menuSongs, board, lobbies, packs]) => {
  tidyProgress()
  localization.configure(ui, labels)
  storyLanguages.configure(languages)
  for (const pack of packs || [])
    if (storyLanguages.available(pack.fallback)) fanPacks.set(pack.id, pack)
  if (!fanPacks.has(prefs.fanPack)) prefs.fanPack = ''
  // An older import may be missing the previously selected language.
  if (!storyLanguages.available(prefs.textLanguage)) prefs.textLanguage = 'en'
  selectStoryFonts()
  const saved = read('shelf', null)
  selection = saved?.bookId || [MEMO_LOBBIES, VIDEOS].includes(saved?.category)
    ? saved : { category: MAIN_STORY, bookId: 'Main:1', act: 1 }
  if (data.some(ep => !ep.bookId || !ep.chapterId))
    throw Error('This library needs content IDs. Run the importer with --scripts-only and then --interactions-only.')
  const organized = await organizeEvents(data, { valentines, band, aliases: duplicateAliases, loadNpc: meetupNpc })
  await loadLibraryText()
  settings()
  allEpisodes = groupFieldStories(organized, fields, {
    aliases: duplicateAliases, english: localization.english, read, save,
  })
  videos = films
  eventLobbies = lobbies
  filmGallery = gallery
  musicVideos = songs
  importedSongs = menuSongs
  frulink = board
  applyContentFilter()
  renderLibrary(true)
})
