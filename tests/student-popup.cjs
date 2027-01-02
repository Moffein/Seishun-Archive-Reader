const { chromium } = require('playwright')
const assert = require('node:assert/strict')
const { base, isolate } = require('./browser.cjs')

// Student Info of MomoTalk. Picks its students from the imported library.
async function checkStudentInfo() {
  const browser = await chromium.launch({ headless: true })
  try {
    for (const idle of [true, false]) {
      const errors = []
      const page = await browser.newPage({ viewport: { width: 1366, height: 768 } })
      page.setDefaultTimeout(15000)
      await isolate(page, { settings: { volume: 0, effects: 0, voice: 0, speed: 0, idle, motion: false }, errors })
      await page.goto(base)
      await page.waitForSelector('.ep')
      await page.locator('#tabs').getByText('MomoTalk', { exact: true }).click()
      const found = await page.evaluate(async () => {
        const catalog = await loadStudents()
        if (!catalog) return null
        const entries = Object.entries(catalog.students).filter(([id]) => byId.has('t' + id))
        const pick = test => entries.find(([, student]) => test(student))?.[0]
        return { item: pick(s => s.item && !s.look), look: pick(s => s.look), style: pick(s => s.style),
          change: pick(s => s.change && !s.style), story: catalog.students[pick(s => s.change && !s.style)]?.change.story }
      })
      assert.ok(found, 'import the student info first')
      const open = async id => {
        await page.evaluate(id => openChat(byId.get('t' + id), []), id)
        await page.locator('#studentInfo').click()
        await page.waitForFunction(idle => document.querySelector(idle ? '.student-body > canvas:not([hidden])' : '.student-body > img')
          ?.[idle ? 'width' : 'naturalWidth'] > 0, idle)
      }
      const close = async () => {
        await page.keyboard.press('Escape')
        await page.waitForSelector('.student-info', { state: 'detached' })
        assert.equal(await page.evaluate(() => document.activeElement.id), 'studentInfo')
      }
      const pressed = cls => page.locator(`.${cls} [aria-pressed="true"]`).allTextContents()

      await open(found.item)
      assert.equal(await page.locator('.student-styles:visible').count(), 0)
      assert.equal(await page.locator('.student-item strong').count(), 1)
      assert.ok(await page.locator('.student-weapon p').textContent())

      // One line at a time. It ends with the popup.
      const bubble = page.locator('.student-bubble')
      await page.locator('.student-touch').click()
      const line = await bubble.textContent()
      assert.ok(line)
      await page.locator('.student-touch').click()
      assert.deepEqual(await bubble.allTextContents(), [line])
      await close()
      assert.equal(await bubble.count(), 0)

      // The recap stands beside the profile, and no two voices speak at once.
      await open(found.item)
      await page.locator('.student-tabs button').nth(1).click()
      assert.equal(await page.locator('.student-weapon').count(), 0)
      const lines = page.locator('.recap-line'), playing = page.locator('.recap-line.playing')
      assert.ok(await lines.first().locator('p').textContent())
      const first = await lines.allTextContents()
      await page.locator('.recap-tabs button').last().click()
      assert.notDeepEqual(await lines.allTextContents(), first)
      // Recordings that never end.
      await page.evaluate(() => { window.Audio = class { play() { return Promise.resolve() } pause() {} } })
      for (const index of [0, 1]) {
        await lines.nth(index).locator('button').click()
        assert.equal(await playing.count(), 1)
        assert.match(await lines.nth(index).getAttribute('class'), /playing/)
      }
      await page.locator('.student-touch').click()
      assert.deepEqual([await playing.count(), await bubble.count()], [0, 1])
      await lines.first().locator('button').click()
      await page.waitForFunction(() => !document.querySelector('.student-bubble'))
      await lines.first().locator('button').click()
      assert.equal(await playing.count(), 0)
      await close()

      // Both kinds of styles are chosen from the same list.
      for (const id of [found.look, found.style]) {
        await open(id)
        const styles = page.locator('.student-style-choices button')
        assert.equal(await styles.count(), 2)
        assert.deepEqual(await pressed('student-style-choices'), ['No. 1'])
        await styles.nth(1).click()
        assert.deepEqual(await pressed('student-style-choices'), ['No. 2'])
        if (id === found.look)
          await page.waitForFunction(() => [...document.querySelectorAll('.student-style-choices canvas')].every(canvas =>
            canvas.getContext('2d').getImageData(0, 0, canvas.width, canvas.height).data.some(value => value)))
        await close()
      }

      // The profile follows the story until the reader chooses one.
      for (const done of [false, true]) {
        await page.evaluate(([story, done]) => done && save('m' + story, { done }), [found.story, done])
        await open(found.change)
        const versions = page.locator('.student-versions button')
        assert.equal(await versions.nth(Number(done)).getAttribute('aria-pressed'), 'true')
        const before = await page.locator('.student-copy').textContent()
        await versions.nth(Number(!done)).click()
        assert.notEqual(await page.locator('.student-copy').textContent(), before)
        await close()
      }
      assert.deepEqual(errors, [])
      await page.close()
    }
    console.log('Student Info: items, lines, recap, styles, looks and changed profiles passed, with and without idle animations.')
  } finally {
    await browser.close()
  }
}

checkStudentInfo().catch(error => {
  console.error(error)
  process.exitCode = 1
})
