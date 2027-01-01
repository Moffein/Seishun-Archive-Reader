'use strict'

const MENU_SONG = 'theme_12.ogg'
// Main Story volumes with a song of their own, by bannerKey. Add others here.
const volumeSongs = new Map([
  ['act1-final', 'theme_152.ogg'], // Final: Where All Miracles Begin
])
// Events without an entry in the game's table. Steel Continent changes songs as it goes on, see storyEventSlots.
const eventSongs = new Map([
  ['807', 'bluenewworld_lobby.ogg'],
  ['854', 'theme_330.ogg'],
])
// From the game's tables, see import/menu_music.py.
let importedSongs = {}
let menuSong = ''

function eventSong(ep) {
  // Valentine meetups of several events share one shelf, which logoId names.
  const event = ep.logoId ?? ep.id.match(/^e(\d+)-/)?.[1] ?? ep.bookId.match(/^e(\d+)$/)?.[1]
  return (ep.minigame && importedSongs.minigames?.[event]) || importedSongs.events?.[event] ||
    eventSongs.get(event) || MENU_SONG
}

// `opened` is the event that is open inside a Main Story chapter, if any.
function songFor(ep, opened) {
  if (opened) return opened.music || eventSong(opened.rows[0])
  if (ep?.category === EVENTS) return eventSong(ep)
  return (ep?.category === MAIN_STORY && volumeSongs.get(ep.bannerKey)) || MENU_SONG
}

// Call with the episodes of the open chapter, or with nothing in places without a song of their own.
function chooseMenuMusic(chapter = [], searching = false) {
  // A search opens every event by itself, which should not change the song.
  const blocks = searching ? [] : chapter.flatMap(ep => eventBlocks.get(ep) || [])
  const last = [...expandedEvents].findLast(id => blocks.some(({ rows }) => rows[0].id === id))
  menuSong = songFor(chapter[0], blocks.find(({ rows }) => rows[0].id === last))
  syncMenuMusic()
}

function syncMenuMusic() {
  if (!current && !memoSession && !$('theater').open) music(prefs.menuMusic ? menuSong : '')
}
document.addEventListener('pointerdown', syncMenuMusic, { once: true })
