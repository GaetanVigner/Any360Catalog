// node --test tools/validate.test.mjs
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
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

test('the published catalog is valid, its artwork present', () => {
  const root = fileURLToPath(new URL('..', import.meta.url))
  assert.deepEqual(validate(JSON.parse(readFileSync(new URL('../catalog.json', import.meta.url), 'utf8')), root), [])
})

test('artwork is a repository image or an https URL', () => {
  for (const [cover, ok] of [['art/demo/cover.jpg', true], ['https://x.example/c.png', true], ['http://x/c.png', false],
    ['art/../secret.jpg', false], ['art/demo/cover.gif', false], ['cover.jpg', false]]) {
    const c = good()
    c.titles[0].cover = cover
    assert.equal(validate(c).length === 0, ok, cover)
  }
  const missing = good()
  missing.titles[0].hero = 'art/nope/hero.jpg'
  assert.ok(validate(missing, fileURLToPath(new URL('..', import.meta.url))).some(e => e.includes('not in the repository')))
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

test('features: a list of known launcher features, each once', () => {
  const ok = good()
  ok.titles[0].features = ['fpsOverlay', 'fsr']
  assert.deepEqual(validate(ok), [])
  const bad = good()
  bad.titles[0].features = ['fsr', 'fsr', 'raytracing']
  const errors = validate(bad).join('\n')
  assert.ok(errors.includes("unknown feature 'raytracing'"), errors)
  assert.ok(errors.includes('listed twice'), errors)
  const notList = good()
  notList.titles[0].features = 'fsr'
  assert.ok(validate(notList).some(e => e.includes('features must be a list')))
})

test('known add-on packs: content ID, name, title update flag', () => {
  const ok = good()
  ok.titles[0].dlc = [{ contentId: 'E'.repeat(40), name: 'Pack' }, { contentId: 'A'.repeat(40), name: 'Other', requiresTitleUpdate: true }]
  assert.deepEqual(validate(ok), [])
  const bad = good()
  bad.titles[0].dlc = [{ contentId: 'e4dd', name: 'Pack' }, { contentId: 'E'.repeat(40), name: ' ' },
    { contentId: 'E'.repeat(40), name: 'Again', requiresTitleUpdate: 'yes' }]
  const errors = validate(bad).join('\n')
  for (const expected of ['40 upper-case hex', 'has no name', 'listed twice', 'true or false']) {
    assert.ok(errors.includes(expected), `missing: ${expected}\n${errors}`)
  }
  const notList = good()
  notList.titles[0].dlc = { contentId: 'E'.repeat(40) }
  assert.ok(validate(notList).some(e => e.includes('dlc must be a list')))
})
