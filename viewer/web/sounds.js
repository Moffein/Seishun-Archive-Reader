// What is heard in an animated scene besides the voices: the place around her, the opening, and single animations.
// The data comes from the game (sounds in scene_fx.py). An audio element leaves a gap each time it repeats, so these
// are played from memory.
window.liveSounds = (() => {
  const FADE = 0.5 // Seconds in which one place gives way to the next, as in the game.
  const buffers = new Map() // By file. Only those of the last scene are kept.
  let context

  const buffer = (file) => {
    if (!buffers.has(file))
      buffers.set(file, fetch('/live/' + file)
        .then((r) => { if (!r.ok) throw Error('Missing ' + file); return r.arrayBuffer() })
        .then((data) => context.decodeAudioData(data))
        .catch((error) => (console.warn('Scene sound unavailable', error), null)))
    return buffers.get(file)
  }

  // The sounds of one scene. Call tick on every frame.
  function start({ ambient, opening = [], clips = {} }) {
    context ||= new AudioContext()
    if (context.state === 'suspended') context.resume().catch(() => {})
    const all = context.createGain()
    all.gain.value = 0
    all.connect(context.destination)
    const running = new Set(), heard = new WeakMap()
    let since = Infinity, // Seconds into the opening, while it plays.
      loudness = 0,
      stopped = false
    const singles = [...opening, ...Object.values(clips).flatMap((rig) => Object.values(rig).flat())]
    const needed = new Set([...(ambient ? [ambient] : []), ...singles].flatMap(({ files }) => files))
    for (const file of buffers.keys()) if (!needed.has(file)) buffers.delete(file)
    needed.forEach(buffer)

    async function play({ files, volume, pan }, { loop = false, early = false } = {}) {
      const sound = await buffer(files[Math.floor(Math.random() * files.length)])
      if (!sound || stopped || (early && since === Infinity)) return
      const source = new AudioBufferSourceNode(context, { buffer: sound, loop })
      const level = new GainNode(context, { gain: volume })
      source.connect(level)
      if (pan) level.connect(new StereoPannerNode(context, { pan })).connect(all)
      else level.connect(all)
      const item = { source, early }
      running.add(item)
      source.onended = () => running.delete(item)
      source.start()
    }
    if (ambient) play(ambient, { loop: true })

    return {
      // The opening begins, or is over before its time.
      open() { since = 0 },
      skip() {
        since = Infinity
        for (const { source, early } of running) if (early) source.stop()
      },
      // entries: [rig, what one of its tracks plays] for everything that moves.
      tick(delta, volume, entries) {
        if (volume !== loudness) all.gain.setTargetAtTime((loudness = volume), context.currentTime, FADE / 5)
        if (!delta) return
        for (const sound of opening) if (sound.at >= since && sound.at < since + delta) play(sound, { early: true })
        since += delta
        for (const [rig, entry] of entries) {
          const sounds = clips[rig]?.[entry.animation.name]
          if (!sounds) continue
          const from = heard.get(entry) ?? 0, to = entry.trackTime, length = entry.animation.duration
          heard.set(entry, to)
          for (const sound of sounds) {
            const round = entry.loop ? Math.max(0, Math.ceil((from - sound.at) / length)) * length : 0
            if (sound.at + round >= from && sound.at + round < to) play(sound)
          }
        }
      },
      stop() {
        stopped = true
        all.gain.setTargetAtTime(0, context.currentTime, FADE / 5)
        setTimeout(() => {
          for (const { source } of running) source.stop()
          all.disconnect()
        }, FADE * 1000)
      },
    }
  }
  return { start }
})()
