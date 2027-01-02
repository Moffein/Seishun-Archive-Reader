// Run with node --test tests/student-info.cjs. No game assets or server required.
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const test = require('node:test')
const vm = require('node:vm')

// Stills are given as the part that differs from the other one, in units from the left and top of the widest still.
class OffscreenCanvas {
  constructor(width, height) {
    Object.assign(this, { width, height })
  }
  getContext() {
    const data = new Uint8ClampedArray(this.width * this.height * 4)
    const unit = 1664 / this.height
    return {
      fillRect() {},
      drawImage: ({ part }) => {
        if (!part) return
        for (let y = part.top / unit; y < part.bottom / unit; y++)
          data.fill(200, (y * this.width + part.left / unit) * 4, (y * this.width + part.right / unit) * 4)
      },
      getImageData: () => ({ data }),
    }
  }
}
const viewer = vm.createContext({ OffscreenCanvas })
const source = fs.readFileSync(path.join(__dirname, '../viewer/web/student.js'), 'utf8')
vm.runInContext(source + '\nObject.assign(globalThis, { STYLE_CROPS, STYLE_EXCEPTIONS })', viewer, { filename: 'student.js' })
const plain = value => JSON.parse(JSON.stringify(value))

const catalog = {
  students: {
    100: { person: 1 }, 205: { person: 1, style: 'a.webp' }, 206: { person: 1, style: 'b.webp' },
    300: { person: 1, look: 'S2_01' }, 400: { person: 4 },
  },
}

test('styles are two versions with pictures or two looks of one version', () => {
  const pair = [{ id: '205', face: '01', picture: 'a.webp' }, { id: '206', face: '01', picture: 'b.webp' }]
  assert.deepEqual(plain(viewer.studentStyles(catalog, '205')), pair)
  assert.deepEqual(plain(viewer.studentStyles(catalog, '206')), pair)
  assert.deepEqual(plain(viewer.studentStyles(catalog, '300')), [{ id: '300', face: '01' }, { id: '300', face: 'S2_01' }])
  assert.deepEqual(plain(viewer.studentStyles(catalog, '100')), [])
})

test('a second style is not another outfit', () => {
  for (const id of ['100', '206', '300'])
    assert.deepEqual(plain(viewer.studentOutfits(catalog, id)), ['100', '205', '300'])
  assert.deepEqual(plain(viewer.studentOutfits(catalog, '400')), ['400'])
})

test('the base outfit comes first, then the others by release', () => {
  const students = {}
  // Two series of different length, and a base outfit with the highest ID.
  for (let id = 10000; id < 10010; id++) students[id] = { person: id }
  for (let id = 20000; id < 20004; id++) students[id] = { person: id }
  for (const id of [10003, 10008, 20001, 20003]) students[id].person = 20003
  assert.deepEqual(plain(viewer.studentOutfits({ students }, '10008')), ['20003', '10003', '20001', '10008'])
})

test('pictures of looks are cut where the stills differ', () => {
  const crop = (model, left, right, top, bottom) => {
    const difference = viewer.stillDifference([{}, { part: { left: left + 2200, right: right + 2200, top, bottom } }])
    const { x, y, height } = viewer.styleCrop(model, difference)
    return [Math.round(x / 10) * 10 || 0, Math.round(y / 10) * 10, height]
  }
  const { face, head, figure } = viewer.STYLE_CROPS
  assert.deepEqual(crop('mask_spr', 20, 140, 400, 600), [80, 500, face.height])
  assert.deepEqual(crop('hat_spr', -200, 200, 300, 720), [0, 510, head.height])
  assert.deepEqual(crop('clothes_spr', -400, 400, 400, 1400), [0, 900, figure.height])
  // Never above the top of the sprite.
  assert.deepEqual(crop('high_spr', 0, 100, 0, 100), [50, Math.round(face.height / 20) * 10, face.height])
  viewer.STYLE_EXCEPTIONS.mask_spr = { crop: 'head', right: 30, down: -40 }
  assert.deepEqual(crop('mask_spr', 20, 140, 400, 600), [110, 460, head.height])
})

test('looks that hardly differ show the face', () => {
  const { height } = viewer.styleCrop('same_spr', viewer.stillDifference([{}, {}]))
  assert.equal(height, viewer.STYLE_CROPS.face.height)
})
