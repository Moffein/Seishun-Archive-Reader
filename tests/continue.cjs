// What stays saved of a story or chat, and where Continue leads.
// Run with a viewer serving an imported library. The scenes are fixtures, nothing is saved.
const assert = require('node:assert/strict')
const { chromium } = require('playwright')
const { base, isolate } = require('./browser.cjs')

const scene = [{ text: 'First' }, { text: '[s1]One[s2]Two' }, { branch: 2, text: 'Second branch' }, { text: 'Last' }]
const chat = [
  { group: 1, next: 2, text: 'Hello' },
  { group: 2, next: 3, text: 'A' }, { group: 2, next: 3, text: 'B' },
  { group: 3, next: 4, reply: true, text: 'Yes' }, { group: 3, next: 4, reply: true, text: 'No' },
  { group: 4, next: 5, text: 'C' }, { group: 5, next: 0, text: 'D' },
]

async function main() {
  const browser = await chromium.launch()
  try {
    const context = await browser.newContext()
    const page = await context.newPage()
    page.setDefaultTimeout(15000)
    const errors = []
    page.on('pageerror', error => errors.push(error.message))
    await isolate(page, { settings: { speed: 0, language: 'off', menuMusic: false, volume: 0, effects: 0, reduce: true } })
    const ready = () => page.waitForFunction(() => typeof byId === 'object' && byId?.size && !$('library').hidden && list.length)
    await page.goto(base)
    await ready()
    // Three plain neighbours in one chapter, the last episode of a chapter, and a chat.
    const ids = await page.evaluate(() => {
      const plain = e => e.groups.length === 1 && !e.battle && !e.fieldBanners && e.nextId === undefined
      const main = allEpisodes.filter(e => e.category === 'Main Story')
      const same = (a, b) => b && a.bookId === b.bookId && a.chapterId === b.chapterId
      const i = main.findIndex((e, i) => plain(e) && plain(main[i + 1]) && plain(main[i + 2]) && same(e, main[i + 1]) && same(e, main[i + 2]))
      const end = main.findLast((e, i) => plain(e) && !same(e, main[i + 1]))
      return { a: main[i].id, b: main[i + 1].id, end: end.id, chat: allEpisodes.find(isChat).id }
    })
    await page.route(/\/scenes\/\d+\.json/, route => route.fulfill({ json: scene }))
    await page.route(/\/scenes\/text-t?\d+\.json/, route => route.fulfill({ status: 404 }))
    await page.route(/\/scenes\/t\d+\.json/, route => route.fulfill({ json: chat }))

    const saved = id => page.evaluate(id => read(id, null), id)
    const title = id => page.evaluate(id => labelFor(byId.get(id), 'title'), id)
    const show = async value => page.waitForFunction(value => !presenting && steps[state.at]?.text?.startsWith(value), value)
    const next = () => page.evaluate(() => advance())
    async function open(id) {
      await page.evaluate(async id => { await select(byId.get(id)); await openStory(byId.get(id)) }, id)
      await show('First')
    }
    async function toLastLine() {
      await next()
      await show('[s1]')
      await page.click('#choices button:nth-of-type(2)')
      await show('Second branch')
      await next()
      await show('Last')
    }
    const leave = async () => { await page.evaluate(() => exit()); await ready() }
    const resume = async () => { await page.click('#resume'); await page.waitForFunction(() => current && !presenting) }

    // Unfinished: the position, and choices as numbers.
    await open(ids.a)
    await toLastLine()
    const halfway = await saved(ids.a)
    assert.deepEqual([halfway.done, halfway.answers], [false, [2]])
    await leave()
    await resume()
    assert.deepEqual(await page.evaluate(() => [current.id, steps[state.at].text, history.flatMap(storyLogEntries).map(e => e.text)]),
      [ids.a, 'Last', ['First', 'Two', 'Second branch', 'Last']])

    // Finished: only the mark is left, and Continue offers what Next does.
    await next()
    await page.waitForSelector('#modal[open]')
    assert.ok((await page.textContent('#modal .gold')).includes(await title(ids.b)))
    assert.deepEqual(await saved(ids.a), { done: true })
    await leave()
    assert.equal(await page.getAttribute('#resume', 'title'), await title(ids.b))
    await page.reload()
    await ready()
    await resume()
    assert.deepEqual(await page.evaluate(() => [current.id, steps[state.at].text]), [ids.b, 'First'])
    await leave()

    // Reading a finished story again: Continue returns to the middle, and it stays finished.
    await open(ids.a)
    await toLastLine()
    await leave()
    await page.reload()
    await ready()
    assert.equal((await saved(ids.a)).done, true)
    await resume()
    assert.deepEqual(await page.evaluate(() => [current.id, steps[state.at].text]), [ids.a, 'Last'])
    await leave()
    // Once something else was opened, nothing can lead back there.
    await open(ids.b)
    await leave()
    await page.reload()
    await ready()
    assert.deepEqual(await saved(ids.a), { done: true })

    // The end of a chapter has no Next button, so there is nothing to continue.
    await open(ids.end)
    await toLastLine()
    await next()
    await page.waitForSelector('#modal[open]')
    assert.equal(await page.locator('#modal .gold').count(), 0)
    await leave()
    assert.equal(await page.isHidden('#resume'), true)

    // Chats remember what was shown since the latest reply only.
    const list = () => page.evaluate(id => [read(id, []), read('sent.' + id, [])], ids.chat)
    await page.evaluate(id => save('sent.' + id, []), ids.chat)
    await page.evaluate(id => select(byId.get(id)), ids.chat)
    for (let i = 0; i < 6; i++) { await page.waitForTimeout(80); await page.click('#messages') }
    await page.waitForSelector('.chat-replies')
    assert.deepEqual(await list(), [[], ['1:0', '2:0', '2:1']])
    await page.locator('.chat-replies button').nth(1).click()
    for (let i = 0; i < 4; i++) { await page.waitForTimeout(80); await page.click('#messages') }
    assert.deepEqual(await list(), [[1], ['4:0', '5:0']])
    // Nothing that was shown is typed again.
    await page.reload()
    await page.waitForFunction(() => $('messages').textContent.includes('D'))
    assert.equal(await page.locator('.chat-typing').count(), 0)
    assert.equal(await page.locator('.bubble').count(), 5)

    // Files of earlier versions are tidied when the viewer opens.
    await page.evaluate(({ a, b, end }) => {
      const text = [{ id: 2, text: 'Two' }]
      save(a, { at: 4, done: true, answers: text, origin: null })
      save(b, { at: 3, done: false, answers: text, origin: null })
      save(end, { at: 3, done: true, answers: text, fieldGroups: '1,2' })
      save('last', b)
      save('shelf', { category: 'Main Story', bookId: 'Main:1', act: 1 })
    }, ids)
    await page.reload()
    await ready()
    assert.deepEqual(await saved(ids.a), { done: true })
    assert.deepEqual(await saved(ids.end), { done: true, fieldGroups: '1,2' })
    assert.deepEqual(await saved(ids.b), { at: 3, done: false, answers: [2], origin: null })
    await resume()
    assert.deepEqual(await page.evaluate(() => [current.id, state.branch]), [ids.b, 2])
    assert.deepEqual(errors, [])
    console.log('Continue, finished stories, chats and older files passed')
  } finally {
    await browser.close()
  }
}
main().catch(error => { console.error(error); process.exitCode = 1 })
