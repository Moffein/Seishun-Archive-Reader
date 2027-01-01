// When characters blink. The game's settings for the clip Eye_Close_01 (SpineClip) are the same for everybody: a wait of
// 2.5 to 4.5 seconds, then the clip once or twice. Measured from a recording: both are drawn anew for every blink, twice
// is about as common as once, and the wait counts from the end of the last clip.
;(() => {
  const WAIT = [2.5, 4.5]
  // For a clip of this length: where in it the character is after so many seconds with the same face, or null between blinks.
  window.blinking = (length, random = Math.random) => {
    const wait = () => WAIT[0] + random() * (WAIT[1] - WAIT[0]),
      count = () => (random() < 0.5 ? 1 : 2)
    let start = wait(),
      times = count()
    return (time) => {
      while (time >= start + times * length) {
        start += times * length + wait()
        times = count()
      }
      return time < start ? null : (time - start) % length
    }
  }
})()
