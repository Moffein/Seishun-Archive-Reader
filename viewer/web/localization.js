'use strict'

// The menu order is independent of the variant order in scenes/languages.json.
// English lives in the original rows. Japanese uses English event artwork.
const storyLanguages = (() => {
  const definitions = [
    { id: 'en', name: 'English', art: 'en' },
    { id: 'ko', name: '한국어', art: 'kr', dense: true },
    { id: 'ja', name: '日本語', art: 'en', dense: true },
    { id: 'th', name: 'ไทย', art: 'th' },
    { id: 'zh-TW', name: '繁體中文', art: 'tw', dense: true },
  ]
  const byId = new Map(definitions.map(language => [language.id, language]))
  let imported = []

  function configure(ids) {
    imported = Array.isArray(ids) ? ids : []
  }

  function variant(id) {
    return id === 'en' ? -1 : imported.indexOf(id)
  }

  function available(id) {
    return byId.has(id) && (id === 'en' || variant(id) >= 0)
  }

  function populate(select) {
    for (const { id, name } of definitions) {
      const option = new Option(name, id)
      option.disabled = !available(id)
      select.add(option)
    }
  }

  return {
    configure, available, populate, variant,
    known: id => byId.has(id),
    get: id => byId.get(id) || byId.get('en'),
    hasTranslations: () => definitions.some(({ id }) => variant(id) >= 0),
  }
})()

// Packs can share a display name. Add the import folder, and the ID if that is shared too.
function packOptions(packs) {
  const counts = new Map()
  for (const { name } of packs.values()) counts.set(name, (counts.get(name) || 0) + 1)
  return Array.from(packs.values(), ({ name, id, importFolder }) => {
    if (counts.get(name) === 1) return new Option(name, id)
    const sharedFolder = importFolder && Array.from(packs.values()).some(other =>
      other.id !== id && other.name === name && (other.importFolder || other.id) === importFolder)
    const suffix = sharedFolder ? importFolder + ' / ' + id : importFolder || id
    return new Option(name + ' (' + suffix + ')', id)
  })
}

// Data the page can do without. Absent files are normal, such as a scene that a
// pack does not cover. Anything else is reported, and never stops the page.
function optionalLoader(load) {
  return async (path, fallback = null) => {
    try {
      return await load(path, { optional: true }) ?? fallback
    } catch (error) {
      console.warn('Continuing without ' + path, error)
      return fallback
    }
  }
}

// Keep imported English records intact. Only display lookups use the selected
// language. No translated name is used as a progress key.
function createLocalization(load, selected, pack = () => '') {
  const loadOptional = optionalLoader(load)
  let labels = {}
  let library
  let fanLibrary
  let studentSearch
  let revision = 0

  function configure(ui, translations) {
    labels = translations || {}
    studentSearch = ui?.studentSearch || 'Enter Student Name'
  }

  // Compare before and after loading. Text for another choice is out of date.
  function choice() {
    return selected() + '/' + pack()
  }

  async function loadLibrary(speakers = []) {
    const language = selected()
    const active = pack()
    const ticket = ++revision
    const started = choice()
    const [next, overrides, names] = await Promise.all([
      storyLanguages.variant(language) >= 0 ? loadOptional('scenes/library-' + language) : null,
      active ? loadOptional('fan/' + active + '/library') : null,
      // NPCs have no student entry. Use the same digest-checked overlay as their dialogue.
      Promise.all(speakers.map(async ({ group, index }) => {
        if (!active) return
        const lines = await loadOptional('fan/' + active + '/' + group)
        return lines?.[index]?.name
      })),
    ])
    if (ticket !== revision || started !== choice()) return false
    speakers.forEach((person, i) => { person.fanName = names[i] })
    fanLibrary = overrides
    library = next
    return true
  }

  function english(key) {
    return labels.en?.[key]
  }

  function ui(key) {
    return fanLibrary?.labels?.[key] || labels[selected()]?.[key] || library?.labels?.[key] || english(key)
  }

  function label(key, value) {
    const text = ui(key) || key
    return value === undefined ? text : text.replace('{0}', () => value)
  }

  function searchPrompt() {
    return fanLibrary?.labels?.['Enter Student Name'] || labels[selected()]?.['Enter Student Name'] || library?.studentSearch || studentSearch
  }

  function entry(id, field, fallback) {
    return fanLibrary?.entries?.[id]?.[field] || library?.entries?.[id]?.[field] || fallback
  }

  // A derived record can refer to a UI string, another episode field,
  // or an explicit display string without exposing its grouping rules here.
  function resolve(ref) {
    if (ref.parts) return ref.parts.map(resolve).join(ref.separator)
    if (ref.fallbackKey && !ui(ref.key))
      return label(ref.fallbackKey) + (ref.fallbackSuffix || '')
    const text = ref.key ? label(ref.key, ref.value) : entry(ref.id, ref.field, ref.fallback)
    return (ref.prefix || '') + text
  }

  function episode(ep, field) {
    const ref = ep?.labelSources?.[field]
    if (ref) return resolve(ref)
    const text = entry(ep?.sourceId ?? ep?.id, field, ep?.[field])
    if (field === 'title' && /^Episode [0-9]+$/.test(text))
      return label('Episode {0}', text.slice(8))
    return text
  }

  function localized(ref) {
    return fanLibrary?.labels?.[ref?.key] || ref?.values?.[selected()] || ref?.values?.en
  }

  // Text of the Student Info popup. `table` is profiles or items.
  function student(table, id, field, values) {
    return fanLibrary?.students?.[table]?.[id]?.[field] || localized({ values })
  }

  // What a student says in the lobby.
  function spoken({ id, text }) {
    return fanLibrary?.students?.lines?.[id] || localized({ values: text })
  }

  function valentineItem({ item, text }) {
    const fan = fanLibrary?.items?.[item]
    const official = text?.[selected()]
    const name = fan?.name || official?.name || text?.en?.name
    const description = fan?.description || official?.description || text?.en?.description
    return name || description ? { name: name || '', description: description || '' } : undefined
  }

  function variant(values) {
    return values?.[storyLanguages.variant(selected())]
  }

  // Meetup portraits retain all variants for later language switches.
  async function source(id, withTranslations) {
    const [scene, overlay] = await Promise.all([
      load('scenes/' + id),
      withTranslations ? loadOptional('scenes/text-' + id) : null,
    ])
    const lines = overlay?.count === scene.length ? overlay.lines : null
    return { scene, lines }
  }

  async function scene(id) {
    const index = storyLanguages.variant(selected())
    const active = pack()
    const [{ scene: rows, lines }, overrides] = await Promise.all([
      source(id, index >= 0),
      active ? loadOptional('fan/' + active + '/' + id) : null,
    ])
    for (const [position, row] of rows.entries()) {
      const line = lines?.[position]?.[index]
      if (line?.text && compatibleChoices(row.text, line.text))
        applyText(row, line, { partial: true })
      const replacement = overrides?.[position]
      if (replacement?.name) row.name = replacement.name
      if (replacement?.club) row.club = replacement.club
      if (replacement?.text && compatibleChoices(row.text, replacement.text, true, replacement.adaptedChoices)) {
        // An older save can point at a choice omitted by this pack.
        if (replacement.adaptedChoices) row.officialChoices = row.text
        row.text = replacement.text
        if (replacement.timed) row.timed = replacement.timed
      }
      restoreCaptionCommand(row)
    }
    return rows
  }

  return { configure, choice, loadLibrary, english, ui, label, searchPrompt, episode, resolve, localized, student, spoken, valentineItem, variant, source, scene }
}

// Fan packs can reorder distinct numbered branches. Preserve the supplied
// order for display and the marker IDs for playback and saved answers.
function compatibleChoices(original, translated, allowReorder = false, adapted = false) {
  if (typeof translated !== 'string') return false
  const markers = text => text?.toLowerCase().match(/\[[na]?s\d*\]/g) || []
  const expected = markers(original)
  const actual = markers(translated)
  if (expected.join('') === actual.join('')) return true
  if (!allowReorder) return false
  if (expected.length !== actual.length) {
    // Only compiler-adapted prompts may omit or reuse installed branches.
    return adapted === true && /^\s*\[n?s\d*\]/i.test(original) && /^\s*\[n?s\d*\]/i.test(translated) &&
      expected.every(marker => !marker.startsWith('[as')) && actual.every(marker => expected.includes(marker))
  }
  const ids = expected.map(marker => marker.match(/^\[[na]?s([1-9]\d*)\]$/)?.[1])
  return !ids.includes(undefined) && new Set(ids).size === ids.length &&
    expected.sort().join('') === actual.sort().join('')
}

// An overlay supplies only translated fields. A refreshed row has already
// been resolved against English, so clear any fields left by the last locale.
function applyText(target, source, { partial = false } = {}) {
  for (const key of ['text', 'name', 'club', 'timed', 'officialChoices']) {
    if (partial && !source[key]) continue
    if (Object.hasOwn(source, key)) target[key] = source[key]
    else delete target[key]
  }
  // A localized #wait is decoded from text, never taken from the overlay.
  if (!partial) {
    if ('wait' in source) target.wait = source.wait
    else delete target.wait
  }
}

// Localized text can override the original layout or reading time.
function restoreCaptionCommand(step) {
  const wait = /^\s*#wait;(\d+)\s*$/i.exec(step?.text)
  if (wait && !step.timed) {
    step.wait = Number(wait[1])
    delete step.text
    return
  }
  const timed = step?.timed
  const first = timed?.parts?.[0]
  const header = /^\s*#st(m?);\[(-?\d+),(-?\d+)\];(serial|smooth|instant);(\d+);/i
  const command = header.exec(first?.text)
  if (!command) return
  const [prefix, middle, x, y, style, size] = command
  first.text = first.text.slice(prefix.length)
  if (step.text) step.text = step.text.replace(header, '')
  timed.x = Number(x)
  timed.y = Number(y)
  timed.size = Number(size)
  if (middle) timed.align = 'middle'
  else delete timed.align
  // Serial uses the default character-by-character writer.
  if (style.toLowerCase() === 'serial') delete timed.style
  else timed.style = style.toLowerCase()
}
