'use strict'

const $ = (id) => document.getElementById(id)
const load = async (path, { optional = false } = {}) => {
  const r = await fetch('/' + path + '.json')
  // The viewer answers 204 when a pack has no valid text for a scene.
  if (optional && [204, 404].includes(r.status)) return null
  if (!r.ok) throw Error('Could not open ' + path)
  return r.json()
}
const loadOptional = optionalLoader(load)
const fanPacks = new Map()
const storyLocale = () => fanPacks.get(prefs.fanPack)?.fallback || prefs.textLanguage
const localization = createLocalization(load, storyLocale, () => prefs.fanPack)

const libraryLabel = localization.label
const labelFor = localization.episode

const named = (s) => (s || '').replace(/\[USERNAME\]\s*/gi, prefs.username ? prefs.username + ' ' : '')
const display = (s) => named(s).trim()
const element = (tag, text, cls) => {
  const el = document.createElement(tag)
  if (text) el.textContent = text
  if (cls) el.className = cls
  return el
}
const button = (text, action, cls) => {
  const b = element('button', text, cls)
  b.onclick = action
  return b
}
function image(path, cls, onError) {
  let img = element('img', '', cls)
  img.alt = ''
  if (onError) img.addEventListener('error', onError, { once: true })
  img.src = '/' + path
  return img
}
