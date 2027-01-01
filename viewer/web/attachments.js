'use strict'

function attachmentButton(thumbnail, sender, cls, options) {
  const trigger = button('', () => {
    if (!thumbnail.naturalWidth) return
    showAttachment(thumbnail, sender, options)
  }, cls)
  trigger.setAttribute('aria-label', 'Enlarge image from ' + sender)
  trigger.append(thumbnail)
  return trigger
}
function showAttachment(thumbnail, sender, { item, scale: initialScale = 1 } = {}) {
  const viewer = element('dialog', '', 'attachment-viewer')
  viewer.setAttribute('aria-label', 'Image from ' + sender)
  const full = thumbnail.cloneNode()
  full.loading = 'eager'
  full.className = ''
  full.draggable = false
  full.tabIndex = 0
  full.alt = 'Image from ' + sender
  full.setAttribute('aria-label', 'Image from ' + sender + '. Use plus or minus to zoom, 0 to fit, Escape to close.')
  const width = thumbnail.naturalWidth, height = thumbnail.naturalHeight
  const caption = item && element('div', '', 'chocolate-caption')
  const viewport = caption ? element('div', '', 'chocolate-viewport') : viewer
  if (caption) {
    viewer.classList.add('with-caption')
    viewer.append(viewport)
    caption.append(element('strong', item.name), element('p', item.description))
    viewer.setAttribute('aria-label', item.name)
  }
  const bar = element('div', '', 'zoom-controls')
  const percent = element('output')
  const pointers = new Map()
  let scale = 1, x = 0, y = 0, fitted = true, timer, outside
  const step = 1.15
  const fitScale = () => Math.min(5, viewer.clientWidth * 0.92 / width, Math.max(1, viewport.clientHeight - (caption ? 24 : 124)) / height)
  const minimum = () => Math.min(0.1, fitScale())

  function reveal() {
    bar.classList.remove('idle')
    clearTimeout(timer)
    timer = setTimeout(() => bar.classList.add('idle'), 3000)
  }
  function render() {
    const constrain = (offset, size, viewport) => {
      // Leave at least a small grip visible even after an edge drag.
      const limit = (size + viewport) / 2 - Math.min(64, size, viewport / 2)
      return Math.max(-limit, Math.min(limit, offset))
    }
    x = constrain(x, width * scale, viewer.clientWidth)
    y = constrain(y, height * scale, viewport.clientHeight)
    full.style.width = width * scale + 'px'
    full.style.transform = 'translate(-50%, -50%) translate(' + x + 'px,' + y + 'px)'
    full.classList.toggle('pannable', !fitted)
    const label = Math.round(scale * 100) + '%'
    if (percent.textContent !== label) percent.textContent = label
    reveal()
  }
  function fit() {
    fitted = true
    scale = fitScale() * initialScale
    x = y = 0
    render()
  }
  // Preserve the image point under the cursor or between the fingers.
  function zoom(next, anchorX = 0, anchorY = 0) {
    fitted = false
    next = Math.max(minimum(), Math.min(5, next))
    x = anchorX + (x - anchorX) * next / scale
    y = anchorY + (y - anchorY) * next / scale
    scale = next
    render()
  }
  function control(symbol, label, action) {
    const item = button(symbol, action)
    item.title = label
    item.setAttribute('aria-label', label)
    return item
  }
  bar.append(
    control('\u2212', 'Zoom out (-)', () => zoom(scale / step)),
    percent,
    control('+', 'Zoom in (+)', () => zoom(scale * step)),
    control('\u26f6', 'Fit to screen (0)', fit),
    control('\u00d7', 'Close (Esc)', () => viewer.close()),
  )
  viewport.append(full)
  if (caption) viewer.append(caption)
  viewer.append(bar)
  document.body.append(viewer)
  viewer.showModal()
  fit()
  const resize = () => fitted ? fit() : render()
  window.addEventListener('resize', resize)
  viewer.onclose = () => {
    clearTimeout(timer)
    window.removeEventListener('resize', resize)
    viewer.remove()
  }
  viewer.onkeydown = (e) => {
    if (e.altKey || e.ctrlKey || e.metaKey) return
    if (e.key === '0') fit()
    else if (e.key === '+' || e.key === '=') zoom(scale * step)
    else if (e.key === '-') zoom(scale / step)
    else return
    e.preventDefault()
  }
  const point = (e) => ({ x: e.clientX - viewer.clientWidth / 2, y: e.clientY - full.offsetTop })
  viewer.onwheel = (e) => {
    if (caption?.contains(e.target)) return
    e.preventDefault()
    const p = point(e)
    const ticks = e.deltaMode ? Math.sign(e.deltaY) : Math.max(-1, Math.min(1, e.deltaY / 100))
    zoom(scale * step ** -ticks, p.x, p.y)
  }
  full.ondblclick = (e) => {
    const p = point(e)
    if (fitted) zoom(1, p.x, p.y)
    else fit()
  }
  const distance = (a, b) => Math.hypot(a.x - b.x, a.y - b.y)
  viewer.onpointerdown = (e) => {
    reveal()
    outside = null
    if (caption?.contains(e.target) || bar.contains(e.target) || e.button !== 0 || pointers.size >= 2) return
    if (e.target === viewer && !pointers.size) outside = point(e)
    pointers.set(e.pointerId, point(e))
    e.target.setPointerCapture(e.pointerId)
  }
  viewer.onpointermove = (e) => {
    reveal()
    const old = pointers.get(e.pointerId)
    if (!old) return
    const p = point(e)
    pointers.set(e.pointerId, p)
    if (outside && distance(p, outside) > 5) outside = null
    if (pointers.size === 2) {
      const other = [...pointers.values()].find((v) => v !== p)
      zoom(scale * distance(p, other) / Math.max(1, distance(old, other)), other.x, other.y)
    } else if (!fitted && e.target === full) {
      x += p.x - old.x
      y += p.y - old.y
      render()
    }
  }
  viewer.onpointerup = viewer.onpointercancel = (e) => {
    pointers.delete(e.pointerId)
    if (e.type === 'pointercancel') outside = null
  }
  viewer.onclick = (e) => {
    if (e.target === viewer && outside && distance(point(e), outside) <= 5) viewer.close()
    outside = null
  }
}
