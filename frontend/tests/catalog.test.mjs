import assert from 'node:assert/strict'
import test from 'node:test'
import { catalog } from '../src/catalog.ts'

test('catalog entries use distinct official board URLs and valid provider tokens', () => {
  const hosts = {
    greenhouse: ['job-boards.greenhouse.io', 'job-boards.eu.greenhouse.io'],
    ashby: ['jobs.ashbyhq.com'],
    lever: ['jobs.lever.co'],
  }
  const keys = new Set()
  for (const entry of catalog) {
    const host = new URL(entry.url).hostname
    assert.ok(hosts[entry.kind].includes(host))
    assert.equal(entry.url, 'https://' + host + '/' + entry.token)
    assert.match(entry.token, /^[a-zA-Z0-9][a-zA-Z0-9_-]{0,79}$/)
    if (entry.kind === 'greenhouse') assert.equal(entry.token, entry.token.toLowerCase())
    if (entry.location) assert.equal(entry.kind, 'lever')
    keys.add(entry.kind + '/' + entry.token.toLowerCase())
  }
  assert.equal(keys.size, catalog.length)
  assert.ok(keys.size >= 30)
})
