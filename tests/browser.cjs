// Shared by the browser tests. A test must never change the settings or the reading
// progress of the person whose viewer it runs against, so both are kept in memory.
// Details of the band event, songs of the menu, posts of FruLink, event lobbies and Student Info, absent from older libraries.
const optional = ['/scenes/band.json', '/scenes/menu-music.json', '/scenes/frulink.json', '/scenes/event-lobbies.json', '/scenes/students.json', '/scenes/student-lines.json']

// The viewer saves once more while a page closes, too late for page.route to catch it.
function blockLateSaves(page) {
  return page.addInitScript(() => {
    const send = window.fetch
    let closing = false
    window.addEventListener('pagehide', () => (closing = true), { capture: true })
    window.addEventListener('pageshow', () => (closing = false), { capture: true })
    window.fetch = (resource, options) => closing && options?.method === 'PUT'
      ? Promise.resolve(new Response(null, { status: 204 })) : send(resource, options)
  })
}

// Prepare a new page before it opens the viewer. Returns the errors it runs into.
async function isolate(page, { settings = {}, errors = [] } = {}) {
  let stored = settings
  await blockLateSaves(page)
  await page.route((url) => ['/settings', '/progress'].includes(url.pathname), (route) => {
    const request = route.request()
    // Without a progress file the page uses its own browser storage.
    if (new URL(request.url()).pathname === '/progress')
      return route.fulfill({ body: 'null', contentType: 'application/json' })
    if (request.method() !== 'PUT') return route.fulfill({ json: stored })
    stored = request.postDataJSON()
    return route.fulfill({ status: 204 })
  })
  page.on('pageerror', (error) => errors.push(error.message))
  page.on('response', (response) => {
    if (response.status() >= 400 && !optional.includes(new URL(response.url()).pathname))
      errors.push([response.status(), response.url()])
  })
  return errors
}

module.exports = { base: process.env.VIEWER_URL || 'http://127.0.0.1:48931/', blockLateSaves, isolate }
