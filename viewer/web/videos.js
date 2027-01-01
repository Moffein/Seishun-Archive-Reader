'use strict'

// The Videos tab: films from the stories and the game's promotional videos. video/gallery.json also lists the
// Main Story recaps ("recaps"), which are not shown yet.
let filmGallery = null
// Story films left out of the tab. Main Story "Afterword 2" is the same film as the 4.5th PV.
const unlistedFilms = new Set(['11002'])
// The game neither marks nor names its music videos. UserAssets/music-videos.json lists them by ID, with a title that
// is the same in every language. Other films are listed under their story's category. Null if the file is unusable.
let musicVideos = null

// A film's picture and sound for the chosen text and voice. Without a picture in that language it is the English one,
// or any other if setup did not import English.
function filmFiles(id) {
  const film = filmGallery?.films[id]
  if (!film) return videos[id]
  const { video, sound } = (prefs.language === 'kr' && film.korean) || film
  return [video[storyLocale()] || video.en || Object.values(video)[0], sound]
}

// The films that the listed episodes play, by ID, which is the order of their release. Two in one episode are numbered.
function storyFilms() {
  const players = new Map()
  for (const episode of episodes)
    for (const group of episode.groups) if (!players.has(group)) players.set(group, episode)
  const films = new Map()
  for (const [group, film] of filmGallery.scenes) {
    const episode = players.get(group)
    if (episode && !unlistedFilms.has(film)) films.set(episode, [...(films.get(episode) ?? []), film])
  }
  // The acts of the Main Story tab, which moves some chapters to Act 1.5.
  const acts = new Map()
  for (const [id, items] of libraryShelves(episodes.filter((e) => e.category === MAIN_STORY), MAIN_STORY, ''))
    for (const episode of items) acts.set(episode, 'Act ' + (id.split('|')[1] || actNumber(episode)))
  return [...films].flatMap(([episode, found]) =>
    found.map((film, i) => {
      const music = Object.hasOwn(musicVideos ?? {}, film)
      const title = labelFor(episode, 'title') + (found.length > 1 ? ' (' + (i + 1) + ')' : '')
      // Numbered as in the library, where folders of field stories do not count.
      const chapter = episodes.filter((e) => e.category === episode.category && e.bookId === episode.bookId &&
        e.chapterId === episode.chapterId && !isChat(e) && !e.fieldFolder)
      const place = [episode.category === MAIN_STORY && libraryLabel('Chapter {0}', episode.chapterId),
        libraryLabel('Episode {0}', episode.episodeNumber || chapter.indexOf(episode) + 1)]
      return {
        film,
        section: music ? 'MV' : episode.category,
        title: (music && musicVideos[film]) || title,
        hint: title + ' · ID ' + film,
        book: [acts.get(episode), volumeTitle(labelFor(episode, 'book'))].filter(Boolean).join(' · '),
        place: place.filter(Boolean).join(' · '),
      }
    }),
  ).sort((a, b) => a.film - b.film)
}

function renderVideos() {
  const grid = $('videoGrid')
  $('videoCount').textContent = ''
  grid.replaceChildren()
  if (!filmGallery) {
    grid.append(element('p', 'Run the installer with --videos-only and your game folder to import the videos.'))
    return
  }
  if (!musicVideos) grid.append(element('p', 'Music videos are listed under their stories, because UserAssets/music-videos.json is missing or is not valid JSON.'))
  const shelves = Map.groupBy(storyFilms(), (entry) => entry.section)
  shelves.set('PV', filmGallery.promotions)
  // Any other category comes last, and empty ones are left out.
  const sections = [...new Set(['PV', 'MV', EVENTS, MAIN_STORY, ...categories])]
    .filter((name) => shelves.get(name)?.length).map((name) => [libraryLabel(name), shelves.get(name)])
  for (const [heading, entries] of sections) {
    grid.append(element('h2', heading))
    for (const entry of entries) {
      const card = button('', () => openTheater(entry), 'video-card')
      card.dataset.film = entry.film
      if (entry.hint) card.title = entry.hint
      const poster = element('div', '', 'video-poster')
      card.append(poster, element('strong', entry.title))
      if (entry.book) card.append(element('span', entry.book), element('small', entry.place))
      grid.append(card)
      posterSight.observe(poster)
    }
  }
  const total = sections.reduce((sum, [, entries]) => sum + entries.length, 0)
  $('videoCount').textContent = total + (total === 1 ? ' video' : ' videos')
}

// Cards show a frame of their film, taken by the browser once the card is in view. One at a time, since some films
// are in 4K. The canvas itself is shown, because the viewer's content policy allows no data URLs.
const posters = new Map()
let posterQueue = Promise.resolve()
const posterSight = new IntersectionObserver((entries) => {
  for (const { isIntersecting, target } of entries) {
    if (!isIntersecting) continue
    posterSight.unobserve(target)
    const path = 'video/' + filmFiles(target.parentElement.dataset.film)[0]
    posterQueue = posterQueue.then(async () => {
      // The cards were drawn again, or another tab was opened.
      if (!target.isConnected || $('videos').hidden) return
      if ($('theater').open) await new Promise((done) => $('theater').addEventListener('close', done, { once: true }))
      if (!posters.has(path)) posters.set(path, await filmFrame(path).catch(() => null))
      const frame = posters.get(path)
      if (frame) target.append(frame)
    })
  }
}, { rootMargin: '200px' })

async function filmFrame(path) {
  const film = element('video')
  const event = (name) => new Promise((done, fail) => {
    const limit = setTimeout(() => fail(Error('No picture from ' + path)), 15000)
    film.addEventListener(name, () => { clearTimeout(limit); done() }, { once: true })
    film.addEventListener('error', () => { clearTimeout(limit); fail(film.error) }, { once: true })
  })
  film.muted = true
  film.preload = 'auto'
  film.src = '/' + path
  try {
    await event('loadeddata')
    const canvas = element('canvas')
    canvas.width = 480
    canvas.height = Math.round(480 * film.videoHeight / film.videoWidth)
    const context = canvas.getContext('2d', { willReadFrequently: true })
    // Films fade to black and white. Look further if this moment shows next to nothing.
    for (const moment of [0.35, 0.5, 0.65, 0.2]) {
      film.currentTime = film.duration * moment
      await event('seeked')
      context.drawImage(film, 0, 0, canvas.width, canvas.height)
      const { data } = context.getImageData(0, 0, canvas.width, canvas.height)
      let low = 255, high = 0
      for (let i = 1; i < data.length; i += 4 * 97) {
        low = Math.min(low, data[i])
        high = Math.max(high, data[i])
      }
      if (high - low > 120) break
    }
    return canvas
  } finally {
    film.removeAttribute('src')
    film.load()
  }
}

// Picture and sound are separate files. Here the reader steers the picture and the sound follows it. In stories the
// picture follows the sound instead (followSound).
const theaterSound = new Audio()
{
  const film = $('theaterFilm')
  // In a hidden tab the browser stops a picture that has no sound of its own. The sound goes on alone.
  let away = false
  const align = () => {
    if (Math.abs(theaterSound.currentTime - film.currentTime) > 0.15) theaterSound.currentTime = film.currentTime
  }
  const follow = () => {
    if (away) return
    align()
    // Some pictures go on after their sound.
    if (!film.paused && !film.seeking && !(theaterSound.duration <= film.currentTime)) theaterSound.play().catch(() => {})
  }
  const hush = () => away || theaterSound.pause()
  for (const event of ['playing', 'seeked']) film.addEventListener(event, follow)
  for (const event of ['pause', 'waiting', 'seeking', 'ended', 'emptied']) film.addEventListener(event, hush)
  theaterSound.addEventListener('canplay', () => film.readyState > 2 && follow())
  film.addEventListener('timeupdate', () => away || theaterSound.paused || align())
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) away ||= $('theater').open && !theaterSound.paused
    else if (away) rejoin()
  })
  // Back in view, the picture catches up. Finding the place takes time, so aim a second time that much further on.
  const rejoin = (lag = 0) => {
    film.currentTime = theaterSound.currentTime + lag
    film.addEventListener('seeked', () => {
      if (!away || document.hidden) return
      const behind = theaterSound.currentTime - film.currentTime
      if (!lag && !theaterSound.paused && behind > 0.1) return rejoin(behind)
      away = false
      // The browser starts the picture again by itself, even if the sound was paused in the meantime.
      if (theaterSound.paused && !theaterSound.ended) film.pause()
      else if (film.currentTime < film.duration) film.play().catch(() => {})
    }, { once: true })
  }
  film.addEventListener('ratechange', () => (theaterSound.playbackRate = film.playbackRate))
  film.addEventListener('error', () => {
    if (!film.hasAttribute('src')) return
    hush()
    film.hidden = true
    $('theaterError').hidden = false
  })
  $('theaterVolume').oninput = () => (theaterSound.volume = Number($('theaterVolume').value))
  $('theaterClose').onclick = () => $('theater').close()
  $('theater').addEventListener('close', () => {
    away = false
    for (const media of [film, theaterSound]) {
      media.pause()
      media.removeAttribute('src')
      media.load()
    }
    syncMenuMusic()
  })
}

function openTheater({ film: id, title }) {
  const [picture, track] = filmFiles(id)
  const film = $('theaterFilm')
  $('theaterTitle').textContent = title
  $('theaterError').hidden = true
  film.hidden = false
  $('theater').showModal()
  music('')
  if (track) theaterSound.src = '/video/' + track
  film.focus()
  play(film, 'video/' + picture)
}
