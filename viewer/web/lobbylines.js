'use strict'

// What students say when they are clicked in Student Info, as in the Main Lobby. The data comes from import/student_lines.py.
let lobbyCatalog // Loaded with the first popup. Empty in older libraries.
const loadLobbyLines = () => (lobbyCatalog ??= loadOptional('scenes/student-lines', {}))

// Days are written like those of the game's table, such as 01/03.
const dayOf = date => String(date.getMonth() + 1).padStart(2, '0') + '/' + String(date.getDate()).padStart(2, '0')

// From the English profile, such as January 20th.
function birthdayDate(text) {
  const [, month, day] = /^([A-Z][a-z]+ )(\d+)/.exec(text) ?? [] // Some students have none, which is a dash.
  return month ? dayOf(new Date(month + day + ', 2024')) : ''
}

// Chooses what is said next. Lines for the day come first, each once. Then all others in random order, before any repeats.
function createLineDeck(random = Math.random) {
  const said = new Set(), piles = new Map()
  let last

  function shuffled(lines) {
    const pile = [...lines]
    for (let i = pile.length - 1; i > 0; i--) {
      const other = Math.floor(random() * (i + 1));
      [pile[i], pile[other]] = [pile[other], pile[i]]
    }
    // Lines are taken from the end. The last one of the former round does not come again at once.
    if (pile.length > 1 && pile.at(-1) === last) pile.unshift(pile.pop())
    return pile
  }

  // `who` is the same for all styles of a student, which have the same lines for a day. `birthdays` has the days of the
  // student and the player, if they are known.
  return function next(who, lines, today, birthdays) {
    const seen = {}
    for (const line of lines) {
      const occasion = line.birthday || line.days?.[0]
      if (!occasion) continue
      const key = [who, occasion, seen[occasion] = (seen[occasion] ?? 0) + 1].join()
      const now = line.birthday ? birthdays[line.birthday] === today : line.days[0] <= today && today <= line.days[1]
      if (!now || said.has(key)) continue
      said.add(key)
      return line
    }
    if (!piles.get(lines)?.length) piles.set(lines, shuffled(lines.filter(line => !line.birthday && !line.days)))
    return (last = piles.get(lines).pop())
  }
}

// Resolves with whether the recording was heard to its end. Stays open if it is paused.
function playThrough(clip) {
  const played = new Promise(done => {
    clip.onended = () => done(true)
    clip.onerror = () => done(false)
  })
  return Promise.race([played, clip.play().then(() => played, () => false)])
}

// Says a line in `area`. `act` shows the expression and motion of each part.
function lobbySpeaker(area, act) {
  const FADE = 200, REST = 650 // Milliseconds, measured from a recording. The bubble stays for a moment after the voice.
  const wait = time => new Promise(done => setTimeout(done, time))
  let turn = 0, clip, bubble

  function hide() {
    const old = bubble
    bubble = null
    if (old) old.animate([{ opacity: 1 }, { opacity: 0 }], { duration: FADE, fill: 'forwards' }).onfinish = () => old.remove()
  }

  function show(part) {
    hide()
    bubble = element('p', localization.spoken(part), part.thought ? 'student-bubble thought' : 'student-bubble')
    area.append(bubble)
    bubble.animate([{ opacity: 0 }, { opacity: 1 }], { duration: FADE })
  }

  // Without voices the recording plays muted, which keeps the pace.
  function speak(file) {
    clip = new Audio('/' + file)
    clip.volume = prefs.voice
    clip.muted = prefs.language === 'off'
    return playThrough(clip)
  }

  function stop() {
    turn++
    clip?.pause()
    hide()
  }

  // Resolves with false if something else came in between.
  async function say(line) {
    stop()
    const mine = turn
    let speech, korean = false
    for (const part of line.parts) {
      const { jp, kr } = part.voices ?? {}
      const file = prefs.language === 'kr' ? kr || jp : jp || kr
      if (file) {
        await speech // The times of earlier parts can add up to a little less than their recording.
        if (mine !== turn) return false
        korean = file === kr
      }
      show(part)
      act(part)
      if (file) speech = speak(file)
      // Parts either have a time of their own, or last as long as their recording.
      const time = part.time?.[korean ? 1 : 0]
      if (time) await wait(time)
      else {
        const heard = file && await speech
        if (mine !== turn) return false
        await wait(heard ? REST : Math.max(2000, bubble.textContent.length * 60))
      }
      if (mine !== turn) return false
    }
    await speech
    if (mine !== turn) return false
    hide()
    return true
  }

  return { say, stop }
}
