// node --test tools/validate.test.mjs
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { validate } from './validate.mjs'

const good = () => ({
  version: 1,
  titles: [{
    id: 'demo', title: 'Demo', titleId: '4D5307DC', repo: 'owner/demo',
    disc: { xexSha256: 'A'.repeat(64), xexSize: 3, excluded: ['$SystemUpdate/'] },
    assets: [{ os: 'windows', name: 'Demo-*-windows-x64.zip' }],
    executable: [{ os: 'windows', path: 'demo.exe' }],
    arguments: ['--game_data_root={game}', '--user_data_root={userData}'],
    options: [{ key: 'fpsLimit', argument: '--fps={value}' }],
  }],
})

test('the published catalog is valid', () => {
  assert.deepEqual(validate(JSON.parse(readFileSync(new URL('../catalog.json', import.meta.url), 'utf8'))), [])
})

test('a good entry passes', () => assert.deepEqual(validate(good()), []))

test('every problem is reported', () => {
  const c = good()
  c.version = 2
  c.titles.push({ ...good().titles[0] })
  c.titles.push({
    id: 'Bad Id', title: ' ', repo: 'nope', titleId: 'xyz',
    disc: { xexSha256: '12', xexSize: 0 },
    assets: [{ os: 'plan9', name: 'a.tar' }],
    executable: [],
    arguments: ['{gaem}'],
    options: [{ key: 'x', argument: '--x' }],
  })
  const errors = validate(c).join('\n')
  for (const expected of ['version 2', 'listed twice', 'lowercase', 'no title', 'owner/name', 'titleId', 'xexSha256',
    'unknown os plan9', 'no executable for plan9', '.zip', '{gaem}', 'needs an argument with {value}']) {
    assert.ok(errors.includes(expected), `missing: ${expected}\n${errors}`)
  }
})
