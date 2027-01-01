// Switch translation packs while requests are outstanding, fail or have nothing to return.
// Run with a viewer serving an imported library. Packs and story text are fixtures, nothing is saved.
const assert = require('node:assert/strict')
const { chromium } = require('playwright')
const { base, blockLateSaves } = require('./browser.cjs')

const packs = [
  { id: 'one', name: 'Twin', importFolder: 'First', language: 'ru', fallback: 'en', regular: true, bold: true },
  { id: 'two', name: 'Twin', importFolder: 'Second', language: 'en', fallback: 'en' },
  // Listed when the page opened, but no longer known to the server.
  { id: 'gone', name: 'Gone', language: 'en', fallback: 'en' },
  { id: 'broken', name: 'Broken', language: 'en', fallback: 'en' },
]
const scene = [{ text: 'Official', name: 'Speaker' }, { text: '[s1]Yes[s2]No' }, { text: 'Last' }]
const overlay = id => ({
  0: { text: 'Text ' + id, name: 'Name ' + id },
  // Only pack two keeps the branch IDs, so pack one must show the official choice.
  1: { text: id === 'two' ? '[s1]Two[s2]Deux' : '[s1]One[s3]Un' },
})

async function open(browser, saved = {}) {
  const page = await browser.newPage()
  page.setDefaultTimeout(8000)
  const seen = { errors: [], warnings: [], held: new Map(), hold: () => false, fonts: 404 }
  page.on('pageerror', error => seen.errors.push(error.message))
  page.on('console', message => message.type() === 'warning' && seen.warnings.push(message.text()))
  await blockLateSaves(page)
  await page.route('**/*', async route => {
    const path = new URL(route.request().url()).pathname
    const answer = (() => {
      if (path === '/settings') return { json: { speed: 0, language: 'off', menuMusic: false, volume: 0, effects: 0, ...saved } }
      if (['/progress', '/episode-guide'].includes(path)) return { body: 'null', contentType: 'application/json' }
      if (path === '/fan.json') return { json: packs }
      const font = /^\/fan\/one\/fonts\/(\w+)$/.exec(path)
      if (font) return { status: seen.fonts, body: seen.font ?? '' }
      const fan = /^\/fan\/(\w+)\/(\w+)\.json$/.exec(path)
      if (fan) {
        const [, id, file] = fan
        if (id === 'gone') return { status: 204 }
        if (id === 'broken') return { status: 500 }
        if (file === 'library') return { json: { labels: { 'Main Story': 'Main ' + id }, entries: {}, items: {} } }
        return file === seen.group || file === seen.chat ? { json: overlay(id) } : { status: 204 }
      }
      if (seen.group && path === '/scenes/' + seen.group + '.json') return seen.scene ?? { json: scene }
      if (seen.chat && path === '/scenes/' + seen.chat + '.json') return { json: [{ group: 1, text: 'Official' }] }
    })()
    if (seen.hold(path)) await new Promise(resolve => seen.held.set(path, resolve))
    return answer ? route.fulfill(answer) : route.continue()
  })
  await page.goto(base, { waitUntil: 'domcontentloaded' })
  await page.waitForSelector('#tabs button')
  // Use a real one-scene story and a real conversation, with fixture text.
  Object.assign(seen, await page.evaluate(() => ({
    story: allEpisodes.find(e => e.category === MAIN_STORY && e.groups.length === 1 && !e.fieldBanners).id,
    chat: allEpisodes.find(isChat).id,
  })))
  seen.group = await page.evaluate(id => String(byId.get(id).groups[0]), seen.story)
  const release = path => (seen.held.get(path)(), seen.held.delete(path))
  const choose = id => page.evaluate(value => {
    if (!$('fanPack')) document.querySelector('.settings').onclick()
    $('fanPack').value = value
    $('fanPack').oninput()
  }, id)
  const line = text => page.waitForFunction(t => $('line').textContent === t, text)
  const read = () => page.evaluate(async () => {
    await render()
    return $('line').textContent
  })
  return { page, seen, release, choose, line, read }
}

const checks = {
  async 'a story opened during a switch uses the new pack'({ page, seen, release, choose }) {
    await choose('one')
    await page.waitForFunction(() => libraryLabel('Main Story') === 'Main one')
    seen.hold = path => path === '/fan/one/' + seen.group + '.json'
    await page.evaluate(id => { window.opening = openStory(byId.get(id)) }, seen.story)
    await until(() => seen.held.size)
    await choose('two')
    await page.waitForFunction(() => libraryLabel('Main Story') === 'Main two')
    release('/fan/one/' + seen.group + '.json')
    await page.evaluate(() => window.opening)
    assert.equal(await page.textContent('#line'), 'Text two')
    assert.equal(await page.textContent('#speaker'), 'Name two')
  },

  async 'late answers never replace the last choice'({ page, seen, release, choose, line }) {
    await page.evaluate(id => openStory(byId.get(id)), seen.story)
    await line('Official')
    seen.hold = path => /^\/fan\/(one|two)\/\w+\.json$/.test(path)
    await choose('one')
    await choose('two')
    await choose('')
    await until(() => seen.held.size === 4)
    for (const path of [...seen.held.keys()].reverse()) release(path)
    await page.waitForTimeout(200)
    assert.equal(await page.textContent('#line'), 'Official')
    assert.equal(await page.evaluate(() => libraryLabel('Main Story')), 'Main Story')
    seen.hold = () => false
    await choose('two')
    await line('Text two')
  },

  async 'an open conversation follows the switch'({ page, seen, release, choose: choosePack }) {
    await page.evaluate(id => { selection = { category: MOMOTALK, bookId: byId.get(id).bookId, chapterId: 'messages' }; return renderLibrary() }, seen.chat)
    const bubble = text => page.waitForFunction(t => $('messages').querySelector('.bubble p')?.textContent === t, text)
    await bubble('Official')
    // Messages wait while a dialog is open.
    const choose = async id => {
      await choosePack(id)
      await page.evaluate(() => $('modal').close())
    }
    seen.hold = path => path === '/fan/one/' + seen.chat + '.json'
    await choose('one')
    await until(() => seen.held.size)
    await choose('two')
    await bubble('Text two')
    release('/fan/one/' + seen.chat + '.json')
    await page.waitForTimeout(100)
    await bubble('Text two')
  },

  async 'incompatible choices stay official'({ page, seen, choose, line }) {
    await page.evaluate(id => openStory(byId.get(id)), seen.story)
    await choose('one')
    await line('Text one')
    await page.evaluate(() => { $('modal').close(); next() })
    await page.waitForFunction(() => $('choices').textContent === 'YesNo')
    await choose('two')
    await page.waitForFunction(() => $('choices').textContent === 'TwoDeux')
    await choose('one')
    await page.waitForFunction(() => $('choices').textContent === 'YesNo')
  },

  async 'a pack without data shows official text quietly'({ page, seen, choose, line }) {
    await page.evaluate(id => openStory(byId.get(id)), seen.story)
    await choose('two')
    await line('Text two')
    await choose('gone')
    await line('Official')
    assert.equal(await page.evaluate(() => libraryLabel('Main Story')), 'Main Story')
    assert.deepEqual(seen.warnings, [])
  },

  async 'a failed overlay shows official text and says why'({ page, seen, choose, line }) {
    await page.evaluate(id => openStory(byId.get(id)), seen.story)
    await choose('two')
    await line('Text two')
    await choose('broken')
    await line('Official')
    await until(() => seen.warnings.length >= 2)
    assert.equal(seen.warnings.length, 2, seen.warnings.join('\n'))
    assert.ok(seen.warnings.some(text => text.includes('fan/broken/library')))
    assert.ok(seen.warnings.some(text => text.includes('fan/broken/' + seen.group)))
  },

  async 'a story that cannot be read leaves the library usable'({ page, seen, release, choose }) {
    seen.hold = path => path === '/scenes/' + seen.group + '.json'
    seen.scene = { status: 500 }
    await page.evaluate(id => { window.opening = openStory(byId.get(id)).catch(error => error.message) }, seen.story)
    await until(() => seen.held.size)
    await choose('two')
    await page.waitForFunction(() => libraryLabel('Main Story') === 'Main two')
    release('/scenes/' + seen.group + '.json')
    assert.match(await page.evaluate(() => window.opening), /Could not open/)
    await page.waitForFunction(() => $('tabs').textContent.includes('Main two'))
    assert.equal(await page.evaluate(() => $('library').hidden || $('stage').ariaBusy === 'true'), false)
  },

  async 'packs with the same name can be told apart'({ page, choose }) {
    await choose('')
    assert.deepEqual(await page.locator('#fanPack option').allTextContents(),
      ['Off', 'Twin (First)', 'Twin (Second)', 'Gone', 'Broken'])
  },

  async 'fonts reset, and a failed font is tried again'({ page, seen, choose }) {
    const family = () => page.evaluate(async () => (await storyFonts, $('stage').style.fontFamily))
    await choose('one')
    assert.match(await family(), /^"Archive Pack one"/)
    assert.equal(await page.evaluate(() => $('stage').lang), 'ru')
    await until(() => seen.warnings.length === 2)
    await choose('')
    assert.equal(await family(), '')
    assert.equal(await page.evaluate(() => document.body.style.fontFamily), '')
    // The file was busy or incomplete the first time.
    const file = await page.request.get(base + 'fonts/MainFont.ttf')
    Object.assign(seen, { fonts: 200, font: await file.body() })
    await choose('one')
    await family()
    assert.equal(await page.evaluate(() => [...document.fonts].filter(f => f.family.includes('Pack one')).length), 2)
  },
}

async function until(ready) {
  for (let i = 0; i < 200; i++) {
    if (ready()) return
    await new Promise(resolve => setTimeout(resolve, 20))
  }
  throw Error('Timed out waiting for a request')
}

async function main() {
  const browser = await chromium.launch({ executablePath: process.env.CHROME_PATH })
  let failed = 0
  try {
    for (const [name, check] of Object.entries(checks)) {
      const session = await open(browser)
      try {
        await check(session)
        assert.deepEqual(session.seen.errors, [])
        console.log('ok   ' + name)
      } catch (error) {
        failed++
        console.error('FAIL ' + name + '\n' + (error.stack || error))
      }
      await session.page.close()
    }
    // A pack removed since the last visit must not leave the page without text.
    const { page, seen } = await open(browser, { fanPack: 'removed' })
    assert.equal(await page.evaluate(() => prefs.fanPack + storyLocale()), 'en')
    assert.deepEqual([seen.errors, seen.warnings], [[], []])
    console.log('ok   a removed pack is switched off')
  } finally {
    await browser.close()
  }
  if (failed) process.exitCode = 1
}
main().catch(error => {
  console.error(error)
  process.exitCode = 1
})
