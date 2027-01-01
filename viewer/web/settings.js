'use strict'

const prefs = {
  username: '',
  volume: 0.22,
  effects: 0.32,
  voice: 0.8,
  menuMusic: true,
  language: 'jp',
  textLanguage: 'en',
  fanPack: '',
  speed: 22,
  hideCrossoverContent: false,
  l2d: true, // In stories. Their voices stay without them.
  idle: true, // Characters breathe and blink.
  visuals: true, // Weather, shots, glitches. Filters of one colour always stay.
  motion: true, // Camera, characters going about, emotes, swipes, quick runs of pictures and the page itself.
}
// Settings are kept in UserAssets/settings.json. People may edit that file, so anything in it that makes no sense is
// left at its default.
const level = (v) => v >= 0 && v <= 1
const sensible = {
  username: (v) => v.length <= 24,
  volume: level,
  effects: level,
  voice: level,
  menuMusic: () => true,
  textLanguage: storyLanguages.known,
  fanPack: value => /^[a-z0-9_-]{0,64}$/.test(value),
  language: (v) => ['both', 'jp', 'kr', 'off'].includes(v),
  speed: (v) => [42, 22, 10, 0].includes(v),
  hideCrossoverContent: () => true,
  l2d: () => true,
  idle: () => true,
  visuals: () => true,
  motion: () => true,
}
function adopt(stored) {
  // Two of these used to be turned round, and before that, reduced motion did the work of all four.
  if (typeof stored?.reduce === 'boolean' && !('motion' in stored)) {
    const { reduce, disableL2d = reduce } = stored,
      whole = reduce && !('disableL2d' in stored)
    stored = { ...stored, motion: !reduce, l2d: disableL2d !== true, ...(whole && { idle: false, visuals: false }) }
  }
  for (const key of Object.keys(prefs)) {
    let value = stored?.[key]
    // Earlier versions stored numbers as text.
    if (typeof prefs[key] === 'number' && typeof value === 'string' && value.trim()) value = Number(value)
    if (typeof value === typeof prefs[key] && sensible[key](value)) prefs[key] = value
  }
}
// Whatever is wrong with the settings, the library must still open.
let browserPrefs = false
async function loadPrefs() {
  try {
    const answer = await fetch('/settings')
    const missing = answer.status === 204
    const stored = answer.ok && !missing ? await answer.json() : null
    if (stored) return adopt(stored)
    browserPrefs = !missing
    const kept = read('prefs', null)
    if (!kept) return
    // No file yet: take over what earlier versions kept in the browser, where "any" was only the default voice.
    if (missing && kept.language === 'both') delete kept.language
    adopt(kept)
    if (missing) await writePrefs()
  } catch (error) {
    console.warn('Settings could not be read', error)
  }
}
let writing = 0
async function writePrefs() {
  clearTimeout(writing)
  writing = 0
  if (browserPrefs) return save('prefs', prefs)
  const answer = await fetch('/settings', {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(prefs),
    keepalive: true,
  }).catch(() => null)
  // Preserve any existing browser settings as a fallback.
  if (!answer?.ok) save('prefs', prefs)
}
// Sliders change many times a second.
function savePrefs() {
  clearTimeout(writing)
  writing = setTimeout(writePrefs, 300)
}
window.addEventListener('pagehide', () => writing && writePrefs())

function settings() {
  bgm.volume = Number(prefs.volume)
  fx.volume = Number(prefs.effects)
  voice.volume = Number(prefs.voice)
  document.body.classList.toggle('reduce', !prefs.motion)
  syncMenuMusic()
}

$('noticesClose').onclick = () => $('notices').close()

async function openNotices() {
  const text = $('noticesText')
  $('notices').showModal()
  text.scrollTop = 0
  if (text.dataset.loaded) return
  text.textContent = 'Loading notices…'
  try {
    const response = await fetch('/notices.txt')
    if (!response.ok) throw new Error(response.status)
    text.textContent = await response.text()
    text.dataset.loaded = 'true'
  } catch {
    text.textContent = 'Unable to load the notices. See NOTICE in the Seishun Archive Reader folder.'
  }
}

const openSections = new Set() // As they were left, until the page is closed.
for (let b of document.querySelectorAll('.settings'))
  b.onclick = () => {
    const area = modal('Settings')
    area.append($('prefs').content.cloneNode(true))
    for (const section of area.querySelectorAll('.settings-section')) {
      const name = section.firstElementChild.textContent
      section.open = openSections.has(name)
      section.ontoggle = () => (section.open ? openSections.add(name) : openSections.delete(name))
    }
    for (let key of Object.keys(prefs)) {
      const input = $(key),
        attr = input.type === 'checkbox' ? 'checked' : 'value'
      if (key === 'fanPack') {
        for (const option of packOptions(fanPacks)) input.add(option)
        input.parentElement.hidden = !fanPacks.size
      }
      if (key === 'textLanguage') {
        storyLanguages.populate(input)
        if (!storyLanguages.hasTranslations())
          input.parentElement.after(element('small', 'Import story translations to enable other languages.'))
      }
      input[attr] = prefs[key]
      input.oninput = () => {
        prefs[key] = typeof prefs[key] === 'number' ? Number(input[attr]) : input[attr]
        savePrefs()
        settings()
        if (['l2d', 'idle', 'visuals'].includes(key)) changeMotion(key)
        if (key === 'language') voice.pause()
        if (key === 'fanPack') syncFallback()
        if (key === 'textLanguage' || key === 'fanPack') changeStoryLanguage()
        if (key === 'hideCrossoverContent') {
          applyContentFilter()
          if (memoSession) memoSession.refreshGrid = true
          else if (!current) renderLibrary(true)
        }
      }
    }
    function syncFallback() {
      $('textLanguage').disabled = fanPacks.has(prefs.fanPack)
      $('textLanguage').value = storyLocale()
    }
    syncFallback()
    $('openNotices').onclick = openNotices
    $('full').onclick = () =>
      document.fullscreenElement
        ? document.exitFullscreen()
        : document.documentElement.requestFullscreen()
  }
