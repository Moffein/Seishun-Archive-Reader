// Run after compiling both versions with identical inputs:
// node tests/compiler.cjs <baseline Assets> <candidate Assets>
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const vm = require('node:vm')

const [before, after] = process.argv.slice(2)
assert.ok(before && after && path.resolve(before) !== path.resolve(after), 'Provide two separate Assets directories')

// Exercise the viewer's actual navigation rules on the compiler output.
const app = fs.readFileSync(path.join(__dirname, '../viewer/web/app.js'), 'utf8')
const viewer = vm.createContext({})
for (const name of ['quizPrompt', 'options']) {
  const fn = app.match(new RegExp('^function ' + name + '\\(text\\) \\{[^]*?^\\}', 'm'))
  assert.ok(fn, 'Missing ' + name)
  vm.runInContext(fn[0], viewer)
}

function files(root) {
  const scenes = fs.readdirSync(path.join(root, 'scenes'))
    .filter(file => /^(?:t?\d+|text-t?\d+|library-.+|languages|field-layout)\.json$/.test(file))
  return ['library.json', 'ui.json', ...scenes.sort().map(file => 'scenes/' + file)]
}

const outputs = files(before)
assert.deepEqual(files(after), outputs)
let scenes = 0
let choices = 0
const ids = text => Array.from(viewer.options(text), option => option.id)
for (const file of outputs) {
  const data = fs.readFileSync(path.join(after, file))
  assert.ok(data.equals(fs.readFileSync(path.join(before, file))), 'Changed output in ' + file)
  if (!/^scenes\/\d+\.json$/.test(file)) continue
  scenes++
  const steps = JSON.parse(data)
  const overlay = JSON.parse(fs.readFileSync(path.join(after, 'scenes', 'text-' + path.basename(file))))
  assert.equal(overlay.count, steps.length, file)
  for (const [index, variants] of Object.entries(overlay.lines)) {
    const original = ids(steps[index].text)
    if (original.length) choices++
    for (const variant of variants) {
      if (variant) assert.deepEqual(ids(variant.text), original, file + ' step ' + index)
    }
  }
}
assert.ok(scenes && choices, 'Expected compiled scenes with choices')
console.log(outputs.length, 'identical files,', scenes, 'scenes,', choices, 'choice rows')
