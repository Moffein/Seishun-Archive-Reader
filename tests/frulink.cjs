// The FruLink message board. Needs Playwright and a running viewer with an imported library.
// Brings its own posts, so it also runs with a library from before FruLink was imported.
const { chromium } = require('playwright')
const assert = require('node:assert/strict')
const { base, isolate } = require('./browser.cjs')

// The last posts have no story yet.
const all = Array.from({ length: 45 }, (_, i) => ({
  id: i + 1, profile: 1 + i % 2, text: 100 + i, level: i % 4 === 3 ? 1 : 0, likes: i,
  story: i < 10 ? 201100 : i < 40 ? 211170 : undefined,
}))
// A late reply to an older thread stands above newer posts, as in the game.
all.splice(5, 0, ...all.splice(12, 1))
const posts = all.filter((post) => post.story)
const names = ['FruLink', 'In Operation', 'Lore Friendly', 'About', 'Orwell', 'Night Cat', '@one', '@two']
const labels = Object.fromEntries([
  ...names.map((name, i) => [i + 1, { en: name, ko: name + ' ko' }]),
  ...all.map(({ text }) => [text, { en: 'Post ' + text + '\nsecond line', ko: 'ko ' + text }]),
])
const board = {
  info: { name: 1, status: 2, title: 3, description: 4 }, posts: all, labels, versions: {},
  profiles: { 1: { name: 5, handle: 7, icon: 'a', verified: true }, 2: { name: 6, handle: 8, icon: 'b' } },
}

async function check() {
  const browser = await chromium.launch()
  try {
    const page = await browser.newPage({ viewport: { width: 1280, height: 760 } })
    page.setDefaultTimeout(20000)
    const errors = []
    page.on('pageerror', (error) => errors.push(error.message))
    await isolate(page)
    await page.route('**/scenes/frulink.json', (route) => route.fulfill({ json: board }))
    await page.route('**/fan.json', (route) => route.fulfill({ json: [{ id: 'one', name: 'One', language: 'ru', fallback: 'en' }] }))
    await page.route('**/fan/one/library.json', (route) => route.fulfill({
      json: { entries: {}, labels: { 'frulink.100': 'Translated <b>post</b>', 'frulink.5': 'Translated name' } } }))
    await page.goto(base)
    await page.waitForSelector('#episodes .ep')
    const entry = page.locator('#frulinkButton')
    const show = (bookId, act) => page.evaluate(([bookId, act]) => {
      selection = { category: MAIN_STORY, bookId, act }
      return renderLibrary(true)
    }, [bookId, act])

    // Nothing is visible before its episode is finished.
    await show('Main:Series2_1', 2)
    assert.equal(await entry.getAttribute('aria-label'), 'FruLink')
    await entry.click()
    await page.locator('.frulink-empty').waitFor()
    await page.keyboard.press('Escape')
    await page.evaluate(() => {
      // Earlier versions saved the last message as a number.
      save('frulink', 40)
      for (const story of ['m201100', 'm211170']) save(story, { done: true })
    })
    await show('Main:1', 1)

    // Only the chapters of Act 2 have the button, and all of them lead to the same board.
    assert.equal(await entry.isVisible(), false)
    for (const book of ['Prologue:Series2_1', 'Main:Series2_1', 'Main:Series2_2', 'SpecialOperation:Series2_1']) {
      await show(book, 2)
      assert.equal(await entry.getAttribute('aria-label'), 'FruLink, 40 new messages', book)
    }
    await page.fill('#query', 'gehenna')
    await page.waitForFunction(() => $('frulinkButton').hidden)
    await show('Main:1', 1)
    await page.fill('#query', '')
    await page.waitForFunction(() => $('frulinkButton').hidden)
    await show('Main:Series2_1', 2)

    // In the corner of the banner, also on screens that are too short for the banner itself.
    for (const [width, height] of [[1280, 760], [1920, 1080], [820, 520], [400, 800], [800, 400]]) {
      await page.setViewportSize({ width, height })
      const [inner, outer] = await page.evaluate(() => ['frulinkButton', 'hero'].map((id) => $(id).getBoundingClientRect().toJSON()))
      assert.ok(inner.height > 20 && inner.top >= outer.top && inner.bottom <= outer.bottom && inner.right <= outer.right &&
        inner.left > (outer.left + outer.right) / 2, `${width}x${height}: ${JSON.stringify([inner, outer])}`)
    }
    await page.setViewportSize({ width: 1280, height: 760 })

    const area = page.locator('.frulink-posts')
    const open = async () => {
      await entry.click()
      await area.waitFor()
    }
    const close = async () => {
      await page.keyboard.press('Escape')
      await area.waitFor({ state: 'detached' })
    }
    const lastRead = () => page.evaluate(() => readPosts().size)
    const scroll = (to) => area.evaluate((node, to) => { node.scrollTop = to ?? node.scrollHeight }, to)

    // In the order of the import, with a divider for each chapter. Posts without a story are hidden.
    await open()
    assert.deepEqual(await area.locator('article p').allTextContents(), posts.map(({ text }) => `Post ${text}\nsecond line`))
    const order = await area.evaluate((node) => [...node.children].map((row) =>
      row.matches('article') ? '' : row.className).join(' ').trim().split(/ +/))
    assert.deepEqual(order, ['frulink-chapter', 'frulink-new', 'frulink-chapter', 'frulink-chapter', 'frulink-chapter'])
    assert.equal(await area.locator('.frulink-reply').count(), 10)
    assert.equal(await area.evaluate((node) => node.scrollTop), 0)
    const first = await lastRead()
    assert.ok(first > 0 && first < 10, 'only the visible posts are read: ' + first)

    // Scrolling reads further posts. Scrolling back does not make them new again.
    await scroll(1200)
    await page.waitForFunction((first) => readPosts().size > first, first)
    const second = await lastRead()
    await scroll(0)
    await close()
    assert.equal(await lastRead(), second)
    assert.equal(await entry.getAttribute('aria-label'), `FruLink, ${40 - second} new messages`)
    assert.equal(await entry.locator('.frulink-unread').textContent(), String(40 - second))

    // Opens at the latest message that was read, directly above the new ones.
    await open()
    const places = await area.evaluate((node) => {
      let post = node.querySelector('.frulink-new')
      while (!post.matches('article')) post = post.previousElementSibling // Skip a chapter divider.
      return { last: post.querySelector('p').textContent,
        offset: post.getBoundingClientRect().top - node.getBoundingClientRect().top }
    })
    assert.equal(places.last, `Post ${posts[second - 1].text}\nsecond line`)
    assert.ok(places.offset >= 0 && places.offset < 30, 'offset ' + places.offset)
    await scroll()
    await page.waitForFunction(() => readPosts().size === 40)
    await close()
    assert.equal(await entry.getAttribute('aria-label'), 'FruLink')
    await open()
    assert.equal(await area.locator('.frulink-new').count(), 0)
    assert.ok(await area.evaluate((node) => node.scrollTop + node.clientHeight >= node.scrollHeight - 2))
    await page.mouse.click(5, 5) // Outside the board.
    await area.waitFor({ state: 'detached' })

    // A pack replaces single texts. The others stay official, and markup is never interpreted.
    await page.evaluate(async () => {
      prefs.fanPack = 'one'
      await loadLibraryText()
      renderLibrary()
    })
    await open()
    assert.equal(await area.locator('article p').nth(0).textContent(), 'Translated <b>post</b>')
    assert.equal(await area.locator('article p').nth(1).textContent(), 'Post 101\nsecond line')
    assert.deepEqual(await area.locator('.frulink-author strong').evaluateAll((all) => all.slice(0, 2).map((name) => name.textContent)),
      ['Translated name', 'Night Cat'])
    await close()

    // Without any link to stories nothing is hidden.
    assert.equal(await page.evaluate((board) => {
      frulink = { ...board, posts: board.posts.map(({ story, ...post }) => post) }
      return visiblePosts().length
    }, board), 45)

    // Posts follow their episodes, and replies also need the post they answer. Any order is possible.
    const thread = [[1, 0, 201100], [2, 1, 211160], [3, 2, 211170], [4, 1, 201100], [5, 0, 211170], [6, 0, 90101040], [7, 0, 221010]]
    const shown = (...finished) => page.evaluate(([board, thread, finished]) => {
      frulink = { ...board, posts: thread.map(([id, level, story]) => ({ id, level, story, profile: 1, text: 100 })) }
      for (const story of [201100, 211160, 211170, 90101040, 221010])
        save('m' + story, finished.includes(story) ? { done: true } : { at: 3 })
      renderLibrary()
      return visiblePosts().map((post) => post.id)
    }, [board, thread, finished])
    assert.deepEqual(await shown(), [])
    assert.deepEqual(await shown(201100), [1, 4])
    assert.deepEqual(await shown(211170), [5], 'its reply waits for the post it answers')
    assert.deepEqual(await shown(201100, 211170), [1, 4, 5])
    assert.deepEqual(await shown(201100, 211160, 211170), [1, 2, 3, 4, 5])

    // An episode that is a folder is finished with its last part. Its own entry is only the title card.
    assert.deepEqual(await shown(90101040), [])
    assert.deepEqual(await page.evaluate(() => {
      const parts = episodes.filter((episode) => episode.fieldFolder === 'm90101040')
      return parts.map((part) => {
        save(part.id, { done: true })
        return visiblePosts().length
      })
    }).then((counts) => [counts.length > 1, counts.at(-2), counts.at(-1)]), [true, 0, 1])

    // Posts that appear between older ones are new, while the older ones stay read.
    await shown(201100, 211170)
    await page.evaluate(() => save('frulink', [1, 4, 5, 6]))
    await shown(201100, 211160, 211170, 221010)
    assert.equal(await entry.getAttribute('aria-label'), 'FruLink, 3 new messages')
    await open()
    const layout = await area.evaluate((node) => [...node.children].filter((row) => !row.matches('.frulink-chapter'))
      .map((row) => row.matches('.frulink-new') ? 'line' : row.matches('.frulink-unseen') ? 'new' : 'read'))
    assert.deepEqual(layout, ['read', 'line', 'new', 'new', 'read', 'read', 'read', 'line', 'new'])
    await scroll()
    await page.waitForFunction(() => readPosts().size === 7)
    await close()
    assert.equal(await entry.getAttribute('aria-label'), 'FruLink')

    // Finishing an episode in the reader is enough.
    await page.evaluate(() => {
      save('frulink', [])
      save('m201100', null)
      renderLibrary()
    })
    assert.equal(await page.evaluate(() => visiblePosts().some((post) => post.id === 1)), false)
    await page.evaluate(() => openStory(byId.get('m201100')))
    await page.waitForFunction(() => current?.id === 'm201100' && steps.length)
    await page.evaluate(() => finish(true))
    await page.locator('#modal[open]').waitFor()
    await page.keyboard.press('Escape')
    await entry.waitFor()
    assert.equal(await page.evaluate(() => visiblePosts().some((post) => post.id === 1)), true)
    assert.match(await entry.getAttribute('aria-label'), /new messages/)

    // Libraries without the import have no button.
    await page.evaluate(() => { frulink = null; renderLibrary() })
    await page.waitForFunction(() => $('frulinkButton').hidden)
    assert.deepEqual(errors, [])
    console.log('FruLink order, dividers, reading position, unread count and fan translation passed')
  } finally {
    await browser.close()
  }
}
check().catch((error) => {
  console.error(error)
  process.exit(1)
})
