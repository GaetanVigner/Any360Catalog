#!/usr/bin/env node
// Checks catalog.json the way Any360Launcher reads it (its Store module,
// Catalog.Validate): run before every commit, `node tools/validate.mjs`.
// No dependency: Node 18+.
import { existsSync, readFileSync } from 'node:fs'
import { fileURLToPath, pathToFileURL } from 'node:url'
import { dirname, join } from 'node:path'

export const PLACEHOLDERS = ['{game}', '{userData}', '{build}']
export const OSES = ['windows', 'linux', 'macos']

/** Every problem of a catalog, empty when it is valid. root: the repository, to check that artwork files exist. */
export function validate(catalog, root = null) {
  const errors = []
  if (catalog?.version !== 1) errors.push(`version ${catalog?.version}: the launcher reads version 1`)
  const ids = new Set()
  for (const t of catalog?.titles ?? []) {
    const at = `'${t.id}'`
    if (typeof t.id !== 'string' || !/^[a-z0-9][a-z0-9-]{0,40}$/.test(t.id)) errors.push(`${at}: id must be lowercase letters, digits and dashes`)
    else if (ids.has(t.id)) errors.push(`${at}: id listed twice`)
    else ids.add(t.id)
    if (!t.title?.trim()) errors.push(`${at}: no title`)
    if (!/^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/.test(t.repo ?? '')) errors.push(`${at}: repo must be owner/name`)
    if (t.titleId != null && !/^[0-9A-F]{8}$/.test(t.titleId)) errors.push(`${at}: titleId must be 8 uppercase hex digits`)
    if (!/^[0-9A-Fa-f]{64}$/.test(t.disc?.xexSha256 ?? '') || !(t.disc?.xexSize > 0)) errors.push(`${at}: disc needs xexSha256 (64 hex digits) and xexSize`)
    if (!t.assets?.length) errors.push(`${at}: no release asset`)
    for (const asset of t.assets ?? []) {
      if (!OSES.includes(asset.os)) errors.push(`${at}: unknown os ${asset.os}`)
      if (!(t.executable ?? []).some(e => e.os === asset.os)) errors.push(`${at}: no executable for ${asset.os}`)
      if (!asset.name?.endsWith('.zip')) errors.push(`${at}: release assets are .zip archives`)
    }
    for (const value of [...(t.arguments ?? []), t.saves ?? '']) {
      for (const m of value.matchAll(/\{[A-Za-z]+\}/g)) {
        if (!PLACEHOLDERS.includes(m[0])) errors.push(`${at}: unknown placeholder ${m[0]}`)
      }
    }
    for (const kind of ['cover', 'hero']) {
      const value = t[kind]
      if (value == null) continue
      if (!/^(https:\/\/|art\/)[^\s]*\.(jpg|jpeg|png|webp)$/i.test(value) || value.includes('..')) errors.push(`${at}: ${kind} must be art/<file>.jpg|png|webp or an https URL`)
      else if (root && value.startsWith('art/') && !existsSync(join(root, value))) errors.push(`${at}: ${kind} ${value} is not in the repository`)
    }
    for (const option of t.options ?? []) {
      if (!option.key || !option.argument?.includes('{value}')) errors.push(`${at}: option ${option.key} needs an argument with {value}`)
    }
  }
  return errors
}

if (import.meta.url === pathToFileURL(process.argv[1] ?? '').href) {
  const file = process.argv[2] ?? join(dirname(fileURLToPath(import.meta.url)), '..', 'catalog.json')
  const errors = validate(JSON.parse(readFileSync(file, 'utf8')), dirname(file))
  for (const e of errors) console.error(`error: ${e}`)
  console.log(errors.length ? `${errors.length} problem(s)` : 'catalog.json is valid')
  process.exit(errors.length ? 1 : 0)
}
