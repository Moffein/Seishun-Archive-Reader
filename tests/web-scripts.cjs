// Run with node tests/web-scripts.cjs. The page loads plain scripts that share one scope,
// so a repeated top-level name in any of them stops the whole viewer.
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const vm = require('node:vm')
const web = path.join(__dirname, '..', 'viewer', 'web')
const page = fs.readFileSync(path.join(web, 'index.html'), 'utf8')
const listed = [...page.matchAll(/<script defer src="([^"]+)"/g)].map(match => match[1])
  .filter(name => name !== 'spine.js') // Copied from its package during the build.

assert.deepEqual([...listed].sort(), fs.readdirSync(web).filter(name => name.endsWith('.js')).sort(),
  'index.html must load every script once')
for (const name of listed)
  assert.match(name, /^[a-z]+\.js$/, 'the viewer only serves scripts with plain lowercase names (Program.cs)')
const scripts = listed.map(name => fs.readFileSync(path.join(web, name), 'utf8'))
listed.forEach((name, index) => new vm.Script(scripts[index], { filename: name }))
new vm.Script(scripts.join('\n;\n'), { filename: 'all scripts together' })
console.log(listed.length + ' scripts share the page without conflicts')
