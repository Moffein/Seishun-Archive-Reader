'use strict'

// Fonts and sizes for the selected language or pack. The stylesheet covers the
// official languages, so without a pack every override is removed again.
let storyFonts // Settles once the current choice has loaded or fallen back.
const packFaces = new Map()

function displayLocale() {
  const pack = fanPacks.get(prefs.fanPack)
  if (pack) {
    try {
      return Intl.getCanonicalLocales(pack.language.trim().replaceAll('_', '-'))[0] || storyLocale()
    } catch {
      // Older manifests may use a display name instead of a language tag.
    }
  }
  return storyLocale()
}

function gameFont(language) {
  const locale = new Intl.Locale(language)
  if (locale.language === 'zh') return 'zh-TW'
  return storyLanguages.known(locale.language) ? locale.language : 'en'
}

function loadPackFace(family, id, slot, weight) {
  const key = id + '/' + slot
  if (!packFaces.has(key)) {
    const face = new FontFace(family, 'url("/fan/' + id + '/fonts/' + slot + '")', { weight })
    packFaces.set(key, face.load().then(loaded => document.fonts.add(loaded)).catch(error => {
      // The next switch to this pack tries again. The file may only have been busy.
      packFaces.delete(key)
      console.warn('Using game font for ' + key, error)
    }))
  }
  return packFaces.get(key)
}

function selectStoryFonts() {
  const pack = fanPacks.get(prefs.fanPack)
  const language = displayLocale()
  const stage = $('stage')
  stage.lang = language
  $('library').lang = language
  const style = pack?.typography
  const primary = storyLanguages.known(style?.font) ? style.font : gameFont(language)
  const fonts = new Set([primary, storyLocale(), 'en'])
  const families = [...fonts].map(id => id === 'en' ? 'Archive Story' : 'Archive Story ' + id)
  const pending = families.flatMap(family => [
    document.fonts.load('400 32px "' + family + '"'),
    document.fonts.load('700 32px "' + family + '"'),
  ])
  if (pack?.regular) {
    const family = 'Archive Pack ' + pack.id
    families.unshift(family)
    pending.push(loadPackFace(family, pack.id, 'regular', '400'))
    if (pack.bold) pending.push(loadPackFace(family, pack.id, 'bold', '700'))
  }
  // Assign the stack synchronously. Late loads belong to their own pack family.
  const stack = families.map(name => '"' + name + '"').join(', ') + ', "DejaVu Sans", Arial, sans-serif'
  stage.style.fontFamily = document.body.style.fontFamily = pack ? stack : ''
  stage.style.setProperty('--dialogue-scale', style?.dialogueScale ?? 1)
  stage.style.setProperty('--caption-scale', style?.captionScale ?? 1)
  storyFonts = Promise.allSettled(pending)
}
