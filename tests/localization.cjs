// Run with a viewer serving an imported library. All persistence is intercepted.
const assert = require('node:assert/strict')
const { chromium } = require('playwright')
const fs = require('node:fs')
const paths = require('node:path')
const { base, blockLateSaves } = require('./browser.cjs')
const languages = ['th', 'ja', 'zh-TW', 'ko'] // Intentionally different from compiler order.

async function check(browser, legacy) {
  const page = await browser.newPage()
  await blockLateSaves(page)
  page.setDefaultTimeout(15000)
  const errors = []
  page.on('pageerror', error => errors.push(error.message))
  const data = [
    { text: 'Hello', name: 'Student', club: 'Club', branch: 1 },
    { text: '[s1]Yes[s2]No' },
    { text: 'Caption', timed: { parts: [{ text: 'Caption' }] } },
    { text: 'Untranslated' },
  ]
  const variants = make => languages.map(make)
  const overlay = {
    count: data.length,
    lines: {
      0: variants(lang => ({ text: lang, name: lang + ' name' })),
      1: variants(lang => ({ text: '[s1]' + lang + '[s2]No' })),
      2: variants(lang => ({ text: lang, timed: { parts: [{ text: lang }] } })),
    },
  }
  const files = {
    languages,
    'ui-labels': Object.fromEntries(['en', ...languages].map(lang => [lang, {
      'Enter Student Name': 'Search ' + lang,
      'field.42': 'Objective ' + lang,
    }])),
    ...Object.fromEntries(languages.map(lang => ['library-' + lang, {
      entries: { sample: { title: 'Title ' + lang } },
    }])),
    987654320: [{ bg: 'fixture.webp', anim: 'Idle_01', ...data[2] }],
    'text-987654320': { count: 1, lines: { 0: overlay.lines[2] } },
    987654321: data,
    'text-987654321': overlay,
    t987654321: data,
    'text-t987654321': overlay,
    987654323: [{ text: '[s1]First[s2]Second' }, { text: 'Wait here' }],
    'text-987654323': { count: 2, lines: {
      0: variants(() => ({ text: '[s2]Wrong branch' })),
      1: variants(() => ({ text: '#wait;350' })),
    } },
    987654322: data,
    'text-987654322': { ...overlay, count: 1 },
  }
  await page.route('**/*', route => {
    const path = new URL(route.request().url()).pathname
    if (['/settings', '/progress', '/episode-guide'].includes(path))
      return route.fulfill({ body: 'null', contentType: 'application/json' })
    const file = path.match(/^\/scenes\/(.+)\.json$/)?.[1]
    if (Object.hasOwn(files, file)) {
      if (legacy && file === 'languages') return route.fulfill({ status: 404 })
      return route.fulfill({ json: files[file] })
    }
    if (!process.env.VIEWER_WEB) return route.continue()
    // Optional offline mode for testing a staged web directory without a server.
    if (path === '/fonts.css') return route.fulfill({ body: '', contentType: 'text/css' })
    const web = /^\/(?:[a-z]+\.(?:js|css|html))?$/.test(path)
    const root = paths.resolve(web ? process.env.VIEWER_WEB : 'Assets')
    const filePath = paths.join(root, path === '/' ? 'index.html' : path)
    if (!filePath.startsWith(root + paths.sep)) return route.abort()
    return fs.existsSync(filePath) ? route.fulfill({ path: filePath }) : route.fulfill({ status: 404 })
  })
  await page.goto(base, { waitUntil: 'domcontentloaded' })
  await page.waitForFunction(() => document.querySelector('#tabs button') || document.querySelector('#modal').open)
  assert.deepEqual(errors, [])
  await page.locator('.settings:visible').first().click()
  await page.click('.settings-section > summary:text-is("Text")')
  const select = page.locator('#textLanguage')
  assert.deepEqual(await select.locator('option:enabled').evaluateAll(list => list.map(o => o.value)),
    legacy ? ['en'] : ['en', 'ko', 'ja', 'th', 'zh-TW'])
  if (!legacy) {
    for (const lang of [...languages, 'en']) {
      await select.selectOption(lang)
      await page.waitForFunction(l => document.querySelector('#listQuery').placeholder === 'Search ' + l, lang)
      const result = await page.evaluate(async () => {
        const rows = await loadScene(987654321)
        const memo = { kind: 'relationship', id: 'rFixture', model: 'fixture', book: 'Sample',
          name: 'Sample', title: 'Lobby', groups: [987654320] }
        byId.set(memo.id, memo)
        const lobby = await memoLines({ episodeId: memo.id, model: memo.model, name: 'Renamed' })
        byId.delete(memo.id)
        return {
          title: labelFor({ id: 'sample', title: 'Title en' }, 'title'),
          objective: fieldName('field.42'),
          speaker: rows[0],
          answers: options(rows[1].text).map(choice => choice.id),
          lobby: lobby.Idle_01[0].subtitle.parts[0].text,
          caption: rows[2].timed.parts[0].text,
          fallback: rows[3].text,
          stale: (await loadScene(987654322))[0].text,
          message: (await loadScene('t987654321'))[0].text,
        }
      })
      const english = lang === 'en'
      assert.deepEqual(result, {
        title: 'Title ' + lang, objective: 'Objective ' + lang,
        speaker: { ...data[0], ...(english ? {} : { text: lang, name: lang + ' name' }) },
        answers: [1, 2], caption: english ? 'Caption' : lang,
        lobby: english ? 'Caption' : lang,
        fallback: 'Untranslated', stale: 'Hello', message: english ? 'Hello' : lang,
      })
    }

    // Exercise a visible line through the actual settings handler.
    await page.evaluate(async () => {
      current = { groups: [987654321] }
      steps = await loadScene(987654321)
      state = { ...initial(), at: 0 }
      $('library').hidden = true
      $('reader').hidden = false
      drawStoryText(steps[0], false)
    })
    await select.selectOption('ko')
    await page.waitForFunction(() => document.querySelector('#line').textContent === 'ko')
    assert.equal(await page.locator('#speaker').textContent(), 'ko name')
    await select.selectOption('en')
    await page.waitForFunction(() => document.querySelector('#line').textContent === 'Hello')

    // Include synthetic playback rows that have no counterpart in the source scene.
    const refreshed = await page.evaluate(async () => {
      current = { groups: [987654321] }
      steps = [{ reset: true }, { battle: true }, ...await loadScene(987654321)]
      state = { at: 2 }
      presenting = true
      history = [{ at: 3, answer: { id: 1, text: 'Yes' } }]
      prefs.textLanguage = 'ja'
      await refreshStoryText()
      const result = [steps[2].text, history[0].answer.text, state.at, steps[4].timed.parts[0].text]
      prefs.textLanguage = 'en'
      await refreshStoryText()
      return [...result, steps[2].text, history[0].answer.text, steps[4].timed.parts[0].text]
    })
    assert.deepEqual(refreshed, ['ja', 'ja', 2, 'ja', 'Hello', 'Yes', 'Caption'])

    const controls = await page.evaluate(async () => {
      current = { groups: [987654323] }
      steps = await loadScene(987654323)
      history = []
      prefs.textLanguage = 'th'
      await refreshStoryText()
      const translated = structuredClone(steps)
      prefs.textLanguage = 'en'
      await refreshStoryText()
      return [translated, steps]
    })
    const choice = { text: '[s1]First[s2]Second' }
    assert.deepEqual(controls, [[choice, { wait: 350 }], [choice, { text: 'Wait here' }]])
  }
  assert.deepEqual(errors, [])
  await page.close()
}

async function main() {
  const browser = await chromium.launch({ executablePath: process.env.CHROME_PATH })
  try {
    await check(browser, false)
    await check(browser, true)
    console.log('Localization, refresh, fallback and legacy library checks passed')
  } finally {
    await browser.close()
  }
}
main().catch(error => {
  console.error(error)
  process.exitCode = 1
})
