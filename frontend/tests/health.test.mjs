import assert from 'node:assert/strict'
import test from 'node:test'
import { checkHealth } from '../src/health.ts'

test('both endpoints must report their expected status', async (t) => {
  t.mock.method(globalThis, 'fetch', async (path) => {
    if (path === '/health/live') return Response.json({ status: 'ok' })
    if (path === '/health/ready') return Response.json({ status: 'ready' })
    throw new Error('Unexpected path')
  })
  const result = await checkHealth()
  assert.equal(result.live, true)
  assert.equal(result.ready, true)
})

test('an unavailable database leaves the application online', async (t) => {
  t.mock.method(globalThis, 'fetch', async (path) =>
    path === '/health/live'
      ? Response.json({ status: 'ok' })
      : Response.json({ error: { code: 'not_ready' } }, { status: 503 }),
  )
  const result = await checkHealth()
  assert.equal(result.live, true)
  assert.equal(result.ready, false)
})

test('network errors and unexpected HTML never signal success', async (t) => {
  t.mock.method(globalThis, 'fetch', async (path) => {
    if (path === '/health/live') throw new Error('Offline')
    return new Response('<html></html>')
  })
  const result = await checkHealth()
  assert.equal(result.live, false)
  assert.equal(result.ready, false)
})
