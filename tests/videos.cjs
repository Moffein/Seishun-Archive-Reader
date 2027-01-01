// The Videos tab and its player. Needs Playwright and a running viewer with imported videos.
const { chromium } = require('playwright')
const assert = require('node:assert/strict')
const { base, isolate } = require('./browser.cjs')

async function check() {
  const browser = await chromium.launch({ args: ['--autoplay-policy=no-user-gesture-required'] })
  try {
    const page = await browser.newPage({ viewport: { width: 1280, height: 760 } })
    page.setDefaultTimeout(20000)
    const errors = []
    page.on('console', (message) => /Content Security Policy/.test(message.text()) && errors.push(message.text()))
    page.on('pageerror', (error) => errors.push(error.message))
    await isolate(page)
    await page.goto(base)
    await page.waitForSelector('#tabs button')
    await page.locator('#tabs').getByText('Videos', { exact: true }).click()
    await page.waitForSelector('.video-card')
    const gallery = await page.evaluate(() => filmGallery)
    const shown = await page.locator('.video-card').evaluateAll((cards) => cards.map((card) => card.dataset.film))
    assert.equal(new Set(shown).size, shown.length)
    for (const { film } of gallery.promotions) assert.ok(shown.includes(film), film)
    // Recaps are imported but not shown, and event intros never are.
    for (const { film } of gallery.recaps) assert.ok(!shown.includes(film), film)
    assert.ok(!shown.includes('11002') && shown.includes('pv_4_ep'))
    assert.ok(['11006', '11013', '11049'].every((film) => shown.includes(film)))
    assert.deepEqual(await page.locator('#videoGrid h2').allTextContents(), ['PV', 'MV', 'Events', 'Main Story'])
    const section = (film) => page.locator(`[data-film="${film}"]`).evaluate((card) => {
      while (card.tagName !== 'H2') card = card.previousElementSibling
      return card.textContent
    })
    assert.deepEqual([await section('11011'), await section('11012')], ['MV', 'Main Story'])
    assert.equal(await page.evaluate(() => {
      const headings = (list) => {
        musicVideos = list
        renderVideos()
        return [...document.querySelectorAll('#videoGrid h2')].map((h) => h.textContent).join()
      }
      const list = musicVideos
      const result = [headings({ ...list, 11044: '' }), document.querySelector('[data-film="11044"] strong').textContent,
        headings(null), !!document.querySelector('#videoGrid > p')]
      headings(list)
      return result.join('|')
    }), 'PV,MV,Main Story|A Girl Smiles in an Unknown World|PV,Events,Main Story,MomoTalk|true')
    assert.equal(await page.locator('[data-film="11013"] strong').textContent(), 'Kagerou')
    assert.equal(await page.getAttribute('[data-film="11013"]', 'title'), 'Rumors and Inscrutability · ID 11013')
    // By ID within a section, which puts Hatsune Miku's song last.
    assert.deepEqual(shown.slice(8, 21), await page.evaluate(() => Object.keys(musicVideos).sort((a, b) => a - b)))
    assert.deepEqual(shown.slice(21), ['11044', '11006', '11007', '11008', '11012', '11014'])
    assert.equal(shown[20], '90000001')
    const crossover = (hide) => page.evaluate((hide) => {
      prefs.hideCrossoverContent = hide
      applyContentFilter()
      renderLibrary(true)
      return !!document.querySelector('[data-film="90000001"]')
    }, hide)
    assert.deepEqual([await crossover(true), await crossover(false)], [false, true])
    assert.equal(await page.locator('[data-film="11000"] span').textContent(), 'Act 1 · 2. Clockwork Flower Pavane')
    assert.equal(await page.locator('#videoCount').textContent(), shown.length + ' videos')
    assert.equal(await page.locator('[data-film="11012"] strong').textContent(), 'The Sky of Unity (2)')
    assert.equal(await page.locator('[data-film="11049"] small').textContent(), 'Episode 13')
    assert.equal(await page.locator('[data-film="11006"] small').textContent(), 'Chapter 3 · Episode 29')
    assert.equal(await page.locator('[data-film="11004"] small').textContent(), 'Episode 9')
    // The first card shows a moment of its film, not a blank frame.
    const frame = page.locator('.video-poster > canvas').first()
    await frame.waitFor()
    assert.ok(await frame.evaluate((canvas) => {
      const { data } = canvas.getContext('2d').getImageData(0, 0, canvas.width, canvas.height)
      return new Set(data).size > 50
    }))
    assert.ok((await frame.boundingBox()).height > 100)

    // Languages and voices, with English where there is nothing else.
    const files = (id, textLanguage, language) => page.evaluate(([id, textLanguage, language]) => {
      const before = [prefs.textLanguage, prefs.language]
      Object.assign(prefs, { textLanguage, language })
      const result = filmFiles(id)
      ;[prefs.textLanguage, prefs.language] = before
      return result
    }, [id, textLanguage, language])
    const song = gallery.films['11049']
    assert.deepEqual(await files('11049', 'en', 'jp'), [song.video.en, song.sound])
    assert.deepEqual(await files('11049', 'zh-TW', 'off'), [song.video['zh-TW'], song.sound])
    assert.deepEqual(await files('11049', 'ja', 'kr'), [song.korean.video.en, song.korean.sound])
    assert.deepEqual(await files('11006', 'ko', 'kr'), [gallery.films['11006'].video.en, gallery.films['11006'].sound])
    // Intros are not in the gallery, but still play in stories.
    assert.match((await files('10049', 'ko', 'kr'))[0], /^10049_title_video/)

    // The sound follows the picture.
    await page.click('[data-film="11049"]')
    const now = () => page.evaluate(() => ({
      picture: $('theaterFilm').currentTime, sound: theaterSound.currentTime,
      silent: theaterSound.paused, menu: bgm.paused,
    }))
    const inStep = async () => {
      await page.waitForFunction(() => !theaterSound.paused && $('theaterFilm').currentTime > 0.5 &&
        Math.abs(theaterSound.currentTime - $('theaterFilm').currentTime) < 0.3)
    }
    await inStep()
    assert.ok((await now()).menu)
    await page.evaluate(() => ($('theaterFilm').currentTime = 40))
    await page.waitForFunction(() => $('theaterFilm').currentTime > 40.5)
    await inStep()
    await page.evaluate(() => $('theaterFilm').pause())
    await page.waitForFunction(() => theaterSound.paused)
    await page.evaluate(() => $('theaterFilm').play())
    await inStep()
    await page.evaluate(() => ($('theaterFilm').currentTime = $('theaterFilm').duration - 1))
    await page.waitForFunction(() => $('theaterFilm').ended && theaterSound.paused)
    await page.evaluate(() => bgm.removeAttribute('src'))
    await page.keyboard.press('Escape')
    await page.waitForFunction(() => !$('theater').open && !$('theaterFilm').hasAttribute('src') && theaterSound.paused &&
      bgm.src.endsWith('/music/theme_12.ogg'))

    // A search looks through the stories, and clearing it leads back to them.
    await page.fill('#query', 'Suzumi')
    await page.waitForSelector('#shelves:visible')
    assert.ok(await page.locator('#videos').isHidden())
    assert.deepEqual(errors, [])
    console.log(shown.length + ' videos, languages, player and search passed')
  } finally {
    await browser.close()
  }
}

check().catch((error) => {
  console.error(error)
  process.exitCode = 1
})
