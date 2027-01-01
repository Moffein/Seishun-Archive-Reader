'use strict'

// null selects browser storage (older servers). The file uses the same
// keys and values as the original archive.* entries, without the prefix.
let progress = null
const pendingProgress = new Map()
let savingProgress = false, backup = null
function read(key, fallback) {
  // Keep saves made through the duplicate listing usable until the first new save.
  if (typeof key === 'string' && key.startsWith('e')) {
    const alias = byId?.get(key)?.progressAlias
    if (alias && alias !== key) fallback = read(alias, fallback)
  }
  if (key !== 'prefs' && progress) return structuredClone(progress[key] ?? fallback)
  return JSON.parse(localStorage.getItem('archive.' + key) ?? 'null') ?? fallback
}
function save(key, value) {
  if (key === 'prefs' || !progress) {
    localStorage.setItem('archive.' + key, JSON.stringify(value))
    return
  }
  // The reader mutates the selection and MomoTalk reply arrays in place.
  progress[key] = structuredClone(value)
  pendingProgress.set(key, progress[key])
  queueMicrotask(flushProgress)
}
// All that is worth keeping of a finished story. Field stories also record their
// layout, so that a later import can tell which parts were read.
function finishedStory(fieldGroups) {
  return fieldGroups ? { done: true, fieldGroups } : { done: true }
}
// Earlier versions kept the position and choices of finished stories, and the text of every choice.
function tidyProgress() {
  const last = read('last', '')
  const keys = progress ? Object.keys(progress)
    : Object.keys(localStorage).filter(key => key.startsWith('archive.')).map(key => key.slice(8))
  for (const key of keys) {
    if (['prefs', 'pendingProgress', 'shelf', 'last'].includes(key)) continue
    const story = progress ? progress[key] : read(key, null)
    // Chats and their messages are plain lists.
    if (!story || typeof story !== 'object' || Array.isArray(story)) continue
    // Continue can still lead into the middle of a story that is being read again.
    if (story.done && key !== last) {
      if (story.at !== undefined) save(key, finishedStory(story.fieldGroups))
    } else if (story.answers?.some(answer => typeof answer === 'object'))
      save(key, { ...story, answers: story.answers.map(answer => answer?.id ?? answer) })
  }
}
function putProgress(entries, initial = false) {
  const body = JSON.stringify(entries)
  const headers = { 'Content-Type': 'application/json' }
  if (initial) headers['If-None-Match'] = '*'
  return fetch('/progress', {
    method: 'PUT', headers, body,
    keepalive: !initial && new Blob([body]).size < 60000,
  })
}
async function flushProgress() {
  if (savingProgress || !pendingProgress.size) return
  savingProgress = true
  const batch = Object.fromEntries(pendingProgress)
  pendingProgress.clear()
  try {
    const response = await putProgress(batch)
    if (!response.ok) throw Error('Progress save failed: ' + response.status)
  } catch (error) {
    console.warn('Keeping unsaved progress in this browser', error)
    for (const [key, value] of Object.entries(batch))
      if (!pendingProgress.has(key)) pendingProgress.set(key, value)
    savingProgress = false
    backupProgress()
    return
  }
  savingProgress = false
  if (backup && !pendingProgress.size && localStorage.getItem('archive.pendingProgress') === backup) {
    localStorage.removeItem('archive.pendingProgress')
    backup = null
  }
  flushProgress()
}
function backupProgress() {
  if (!pendingProgress.size) return
  backup = JSON.stringify(Object.fromEntries(pendingProgress))
  localStorage.setItem('archive.pendingProgress', backup)
}
window.addEventListener('pagehide', backupProgress)
async function loadProgress() {
  try {
    const response = await fetch('/progress', { cache: 'no-store' })
    if (!response.ok) return
    if (response.status === 204) {
      const legacy = Object.create(null)
      for (const key of Object.keys(localStorage)) {
        if (!key.startsWith('archive.') || key === 'archive.prefs' || key === 'archive.pendingProgress') continue
        try { legacy[key.slice(8)] = JSON.parse(localStorage.getItem(key)) } catch { /* Ignore malformed entries. */ }
      }
      const created = await putProgress(legacy, true)
      if (created.status === 412) return loadProgress()
      if (!created.ok) return
      progress = legacy
    } else {
      const stored = await response.json()
      if (!stored) return
      progress = Object.assign(Object.create(null), stored)
    }
    const pending = localStorage.getItem('archive.pendingProgress')
    if (pending) {
      backup = pending
      for (const [key, value] of Object.entries(JSON.parse(pending))) save(key, value)
    }
  } catch (error) {
    console.warn('Could not load progress', error)
  }
}
