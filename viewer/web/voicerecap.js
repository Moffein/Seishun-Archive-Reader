'use strict'

// The Voice Recap of the game, a tab of Student Info. The data comes from import/student_voices.py.
let recapCatalog // Loaded with the first popup. Null in older libraries.
const loadVoiceRecap = () => (recapCatalog ??= loadOptional('scenes/student-voices'))

// Labels keep their Localize ID as key, so a fan translation can replace each of them.
const recapLabel = ({ labels }, id) => localization.localized({ key: 'student-voices.' + id, values: labels[id] }) || ''
const recapHeading = (catalog, name) => recapLabel(catalog, catalog.ui[name]) || name

// Plays one line at a time. `changed` hears which one, or null. Playing the same line again stops it.
function recapPlayer(changed) {
  let clip, playing = null

  function stop() {
    clip?.pause()
    clip = null
    if (!playing) return
    playing = null
    changed(null)
  }

  async function play(line) {
    const again = playing === line
    stop()
    if (again) return
    playing = line
    changed(line)
    // A few lines have several recordings. Those of crossover students only exist in Japanese.
    for (const { jp, kr } of line.clips) {
      const mine = clip = new Audio('/' + (prefs.language === 'kr' ? kr || jp : jp || kr))
      mine.volume = prefs.voice
      await playThrough(mine)
      if (clip !== mine) return
    }
    stop()
  }

  return { play, stop }
}

// Lists the lines of a tab in `area`. Returns a function that marks the line that is playing.
function drawRecap(area, catalog, lines, play) {
  const rows = new Map(lines.map(line => {
    const name = recapLabel(catalog, line.title)
    const row = element('li', '', 'recap-line')
    const copy = element('div')
    copy.append(element('strong', name),
      element('p', line.parts.map(part => localization.spoken(part)).join('\n').replaceAll('\r', '')))
    const bars = element('span', '', 'recap-bars')
    bars.setAttribute('aria-hidden', 'true')
    bars.append(element('i'), element('i'), element('i'), element('i'))
    const listen = button('', () => play(line), 'recap-play')
    listen.innerHTML = '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" ' +
      'stroke-linecap="round"><path fill="currentColor" stroke-linejoin="round" d="M4 9v6h4l5 4V5L8 9Z"/>' +
      '<path d="M16.5 9a4.5 4.5 0 0 1 0 6M19 6.5a8 8 0 0 1 0 11"/></svg>'
    listen.setAttribute('aria-label', name)
    listen.setAttribute('aria-pressed', 'false')
    listen.disabled = prefs.language === 'off'
    row.append(copy, bars, listen)
    return [line, row]
  }))
  const list = element('ul', '', 'recap-lines')
  list.append(...rows.values())
  area.append(list)
  return playing => {
    for (const [line, row] of rows) {
      row.classList.toggle('playing', line === playing)
      row.querySelector('button').setAttribute('aria-pressed', String(line === playing))
    }
  }
}
