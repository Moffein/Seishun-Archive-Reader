const { chromium } = require('playwright')
const assert = require('node:assert/strict')
const { base, isolate } = require('./browser.cjs')

async function checkMomoTalk() {
  const browser = await chromium.launch({ headless: true })
  const errors = []
  const prepare = async (page) => {
    page.setDefaultTimeout(10000)
    const settings = { username: '', volume: 0, effects: 0, voice: 0, language: 'off', speed: 0, reduce: true }
    await isolate(page, { settings, errors })
  }
  // The button also holds the status message. Other outfits add a bracket to the name.
  const student = (name) => new RegExp('^' + name + '(?! \\()\\b')
  try {
    const page = await browser.newPage({ viewport: { width: 1366, height: 768 } })
    await prepare(page)
    // Messages arrive one at a time. Tapping the conversation delivers the next one.
    const chatReady = () => page.waitForFunction(() => {
      if (!$('reader').hidden || $('chat').hidden || $('chat').getAttribute('aria-busy') !== 'false') return false
      if ($('messages').hidden) return $('relationshipStories').childElementCount > 0
      if (document.querySelector('.chat-typing')) $('messages').click()
      return !document.querySelector('.chat-typing') &&
        ($('reply').textContent || document.querySelector('.chat-replies, .invite'))
    })
    const replies = page.locator('.chat-replies button')
    const answer = async (index) => {
      await replies.nth(index).click()
      await chatReady()
    }
    const readerReady = () => page.waitForSelector('#reader:not([hidden]) #stage[aria-busy="false"]')
    const finishStory = async () => {
      await page.evaluate(() => {
        let beats = 0
        while (state.at < steps.length && beats++ < 2000) advance(options(steps[state.at].text)[0], true)
        if (state.at < steps.length) throw Error('Story did not end')
        // Nothing drawn before the story may count as the updated conversation.
        $('messages').replaceChildren()
        $('relationshipStories').replaceChildren()
        finish()
      })
      await chatReady()
      assert.equal(await page.locator('#reader:visible').count(), 0)
      assert.equal(await page.locator('#modal:visible').count(), 0)
    }
    await page.goto(base)
    await page.waitForSelector('.ep')
    assert.equal(await page.locator('#tabs').getByText('Relationships', { exact: true }).count(), 0)
    assert.equal(await page.locator('#tabs button').last().textContent(),
      await page.evaluate(() => episodes.some(e => e.category === CUSTOM) ? CUSTOM : categories.at(-2)))
    await page.locator('#tabs').getByText('MomoTalk', { exact: true }).click()
    await chatReady()
    const students = await page.evaluate(
      () => new Set(episodes.filter((e) => e.category === 'MomoTalk').map((e) => e.bookId)).size,
    )
    assert.equal(await page.locator('#books button').count(), students)
    assert.equal(await page.locator('#books .student').count(), students)
    await page.locator('#books').getByRole('button', { name: student('Airi') }).click()
    await chatReady()
    assert.equal(await page.locator('#showMessages').getAttribute('aria-selected'), 'true')
    assert.equal(await replies.count(), 2)
    await answer(1)
    assert.match(await page.textContent('#messages'), /Perhaps if I live to see tomorrow/)
    assert.equal(await page.locator('.invite').count(), 1)
    assert.equal(await page.locator('.invite').getAttribute('data-story-id'), 'r230002')
    assert.equal(await replies.count(), 0)
    assert.doesNotMatch(await page.textContent('#messages'), /Did you like the cupcake/)
    assert.equal(await page.textContent('#reply'), '', 'The conversation must wait for the story')

    await page.locator('.invite').click()
    await readerReady()
    assert.equal(await page.textContent('#exit'), '‹ MomoTalk')
    await page.evaluate(async () => {
      for (let i = 0; i < 4; i++) advance(options(steps[state.at].text)[0], true)
      await render()
    })
    await readerReady()
    const position = await page.evaluate(() => state.at)
    const line = await page.textContent('#line')
    await page.click('#exit')
    await chatReady()
    assert.equal(await replies.count(), 0)
    assert.doesNotMatch(await page.textContent('#messages'), /Did you like the cupcake/)
    assert.deepEqual(await page.evaluate(() => read('t23000', [])), [1])
    await page.locator('.invite').click()
    await page.getByRole('button', { name: 'Continue', exact: true }).click()
    await readerReady()
    assert.equal(await page.evaluate(() => state.at), position)
    await page.click('#exit')
    await chatReady()

    // Resume must restore the conversation that launched the unfinished story.
    await page.locator('#books').getByRole('button', { name: student('Hina') }).click()
    await chatReady()
    await page.reload()
    await chatReady()
    await page.click('#resume')
    await readerReady()
    assert.equal(await page.evaluate(() => current.id), 'r230002')
    assert.equal(await page.textContent('#line'), line)
    await finishStory()
    assert.equal(await page.textContent('#contact'), 'Airi')
    assert.equal(await page.evaluate(() => read('last', '')), 't23000')
    assert.equal(await page.evaluate(() => read('r230002', {}).done), true)
    assert.match(await page.textContent('#messages'), /Did you like the cupcake today/)
    assert.equal(await replies.count(), 2)
    assert.match(await page.locator('.invite').textContent(), /Replay/)

    await page.click('#showStories')
    const storyCount = await page.evaluate(
      () => episodes.filter((ep) => isRelationship(ep) && ep.book === 'Airi').length,
    )
    assert.equal(await page.locator('.story-entry').count(), storyCount)
    assert.equal(await page.locator('.story-entry[data-story-id="r230002"] em').textContent(), '✓')
    // Replaying and leaving a completed story must not lock later messages again.
    await page.click('.story-entry[data-story-id="r230002"]')
    await readerReady()
    await page.click('#exit')
    await chatReady()
    assert.equal(await page.locator('#showStories').getAttribute('aria-selected'), 'true')
    assert.equal(await page.evaluate(() => read('r230002', {}).done), true)
    await page.click('#showMessages')
    assert.match(await page.textContent('#messages'), /Did you like the cupcake today/)
    await page.click('#showStories')
    await page.click('.story-entry[data-story-id="r230003"]')
    await readerReady()
    await finishStory()
    assert.equal(await page.locator('#showStories').getAttribute('aria-selected'), 'true')
    assert.equal(await page.locator('.story-entry[data-story-id="r230003"] em').textContent(), '✓')
    await page.fill('#query', 'Dessert Over Lunch')
    await chatReady()
    assert.equal(await page.locator('#showStories').getAttribute('aria-selected'), 'true')
    assert.equal(await page.locator('.story-entry').count(), 1)
    assert.equal(await page.locator('.story-entry').getAttribute('data-story-id'), 'r230002')

    // Keep old reply choices, even if they extend beyond the first unread story.
    await page.evaluate(() => {
      localStorage.clear()
      save('shelf', { category: 'MomoTalk', bookId: 't23000', chapterId: 'stories' })
      save('t23000', [0, 1])
    })
    await page.reload()
    await chatReady()
    assert.equal(await page.locator('#tabs .selected').textContent(), 'MomoTalk')
    assert.equal(await page.locator('#showStories').getAttribute('aria-selected'), 'true')
    await page.click('#showMessages')
    assert.doesNotMatch(await page.textContent('#messages'), /Did you like the cupcake/)
    assert.equal(await page.locator('.invite').count(), 1)
    await page.locator('.invite').click()
    await readerReady()
    await finishStory()
    assert.match(await page.textContent('#messages'), /It was super delicious!/)
    assert.deepEqual(await page.evaluate(() => read('t23000', [])), [0, 1])
    assert.equal(await replies.count(), 2)
    for (let i = 0; i < 3; i++) await answer(0)
    assert.equal(await page.locator('.invite').count(), 2)
    assert.equal(await page.locator('.invite').last().getAttribute('data-story-id'), 'r230003')
    assert.equal(await replies.count(), 0)

    // Each finished episode with a choice has its own Restart.
    const restarts = page.locator('.chat-divider button')
    const replyList = () => page.evaluate(() => read('t23000', []))
    const before = await replyList()
    const count = await restarts.count()
    assert.equal(count, 1, 'The next episode waits for its story')
    const later = page.locator('.chat-episode').nth(1)
    const laterText = await later.textContent()
    await restarts.first().click()
    // The divider stays. So do the earlier replies, until the episode is finished again.
    assert.equal(await restarts.count(), 0)
    assert.equal(await page.locator('.chat-episode').first().locator('.chat-divider').count(), 1)
    assert.equal(await later.textContent(), laterText)
    assert.deepEqual(await replyList(), before)
    assert.equal(await page.evaluate(() => read('r230002', {}).done), true)
    await chatReady()
    assert.equal(await page.locator('.student.selected .student-unread').textContent(), '1')
    assert.equal(await page.locator('.student.selected').evaluate(row => row.closest('.student-section').dataset.section), 'active')
    // Leaving halfway keeps the place.
    await page.reload()
    await chatReady()
    assert.equal(await restarts.count(), 0)
    assert.equal(await replies.count(), 2)
    await answer(1)
    assert.match(await page.locator('.chat-episode').first().textContent(), /Perhaps if I live to see tomorrow/)
    // The story is still done, and the choice after it is open.
    assert.match(await page.locator('.invite').first().textContent(), /Replay/)
    assert.equal(await restarts.count(), 0)
    await answer(0)
    assert.equal(await restarts.count(), 1)
    assert.deepEqual(await replyList(), [1, 0, ...before.slice(2)])
    assert.equal(await page.evaluate(() => read('restart.t23000', null)), null)
    assert.equal(await later.textContent(), laterText)
    await page.setViewportSize({ width: 480, height: 800 })
    await page.click('#showStories')
    assert.equal(await page.locator('.story-entry:visible').count(), storyCount)
    if (process.env.MOMOTALK_CAPTURE) await page.screenshot({ path: process.env.MOMOTALK_CAPTURE })

    // A translation may give several students the same display name.
    const modern = await browser.newPage()
    await prepare(modern)
    await modern.route('**/library.json', async (route) => {
      const response = await route.fetch()
      const data = await response.json()
      for (const ep of data) {
        if (ep.category === 'MomoTalk') ep.book = 'Shared name'
      }
      await route.fulfill({ response, json: data })
    })
    await modern.goto(base)
    await modern.waitForSelector('.ep')
    await modern.locator('#tabs').getByText('MomoTalk', { exact: true }).click()
    await modern.waitForSelector('#chat[aria-busy="false"]')
    assert.equal(await modern.locator('#books button').count(), students)
    await modern.click('#showStories')
    assert.equal(await modern.locator('.story-entry').count(), storyCount)
    assert.deepEqual(errors, [])
    console.log(
      'Merged MomoTalk, invitation gating, completion, replay, resume, search, ID-based saves and duplicate names passed',
    )
  } finally {
    await browser.close()
  }
}
checkMomoTalk().catch((error) => {
  console.error(error)
  process.exitCode = 1
})
