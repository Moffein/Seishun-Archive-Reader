// Wrong quiz answers lead back to the question and must not pile up in the log or the checkpoint.
// Run with a viewer serving an imported library. The story is a fixture, nothing is saved.
const assert = require('node:assert/strict')
const { chromium } = require('playwright')
const { base, isolate } = require('./browser.cjs')

const wrong = { id: 1, text: '"Wrong"' }, other = { id: 3, text: '"Also wrong"' }, right = { id: 2, text: '"Right"' }
const scene = [
  { text: 'Before' },
  { text: 'Question\n[as1] "Wrong"\n[as3] "Also wrong"\n[as2] "Right"' },
  { branch: 1, text: 'Think again' },
  { branch: 1, wait: 50, retry: 2 },
  { branch: 3, text: 'Not that' },
  { branch: 3, wait: 50, retry: 4 },
  { branch: 2, text: 'Correct' },
  { text: 'After' },
  { text: 'End' },
]

async function main() {
  const browser = await chromium.launch()
  try {
    const page = await browser.newPage()
    page.setDefaultTimeout(15000)
    const errors = []
    await isolate(page, { settings: { speed: 0, language: 'off', menuMusic: false, volume: 0, effects: 0, reduce: true } })
    page.on('pageerror', error => errors.push(error.message))
    await page.goto(base)
    await page.waitForFunction(() => typeof byId === 'object' && byId?.size)
    const { id, group } = await page.evaluate(() => {
      const ep = allEpisodes.find(e => e.category === 'Main Story' && e.groups.length === 1 && !e.battle && !e.fieldBanners)
      return { id: ep.id, group: ep.groups[0] }
    })
    await page.route(`**/scenes/${group}.json`, route => route.fulfill({ json: scene }))
    await page.route(`**/scenes/text-${group}.json`, route => route.fulfill({ status: 404 }))

    const open = (saved = null) => page.evaluate(async ([id, saved]) => {
      if (saved) save(id, saved)
      await openStory(byId.get(id), !!saved)
    }, [id, saved])
    const text = () => page.evaluate(() => steps[state.at]?.text || '')
    const until = value => page.waitForFunction(value => !presenting && steps[state.at]?.text?.startsWith(value), value)
    const look = () => page.evaluate(id => ({
      saved: read(id, null), log: history.flatMap(storyLogEntries).map(entry => entry.text),
    }), id)
    // Play on until a line shows. Pauses pass by themselves.
    async function onward(value) {
      for (let i = 0; i < 40 && !(await text()).startsWith(value); i++) {
        await page.evaluate(() => { if (!presenting && !options(steps[state.at]?.text || '').length) advance() })
        await page.waitForTimeout(60)
      }
      await until(value)
    }
    const answer = choice => page.evaluate(choice => advance(choice), choice)

    await open()
    await onward('Question')
    const fresh = await look()
    for (const [choice, reaction] of [[wrong, 'Think again'], [other, 'Not that'], [wrong, 'Think again']]) {
      await answer(choice)
      await until(reaction)
      assert.deepEqual((await look()).saved.answers, [choice.id], 'The current attempt can be resumed')
      await onward('Question')
      assert.deepEqual(await look(), fresh, 'Being sent back must leave no trace')
    }
    await answer(right)
    await until('Correct')
    await onward('After')
    const done = await look()
    assert.deepEqual(done.saved.answers, [right.id])
    assert.ok(!done.log.some(line => /wrong|again|Not that/i.test(line)), 'The log keeps only the right answer')

    // Leaving during a wrong attempt resumes there, and still leads back.
    await open({ at: 3, done: false, answers: [wrong] })
    await until('Think again')
    await onward('Question')
    assert.deepEqual((await look()).saved.answers, [])

    // Saves of earlier versions hold every attempt. They open at the same line and are cleaned up.
    for (const [at, line, attempts, retries, kept] of [
      [8, 'After', [wrong, other, wrong, right], 3, [right.id]],
      [2, 'Question', [wrong, other], 2, []],
      [3, 'Think again', [other, wrong], 1, [wrong.id]],
    ]) {
      await open({ at, done: false, retries, answers: attempts })
      await until(line)
      const { saved } = await look()
      assert.deepEqual(saved.answers, kept, 'Old save at ' + line)
      assert.equal(saved.retries, undefined)
      assert.equal(saved.at, at)
    }
    assert.deepEqual(errors, [])
    console.log('Quiz answers: retries, log, resuming and old saves passed')
  } finally {
    await browser.close()
  }
}
main().catch(error => { console.error(error); process.exitCode = 1 })
