import assert from 'node:assert/strict'
import test from 'node:test'
import { api, localDate, request } from '../src/api.ts'

test('mutations include the local request header and distinguish imports from updates', async t => {
  t.mock.method(globalThis, 'fetch', async (path, init) => {
    assert.equal(path, '/api/v1/jobs/import')
    assert.equal(init.method, 'POST')
    assert.equal(init.headers['X-JobFinder-Request'], '1')
    assert.equal(init.headers['Content-Type'], 'application/json')
    assert.deepEqual(JSON.parse(init.body), { title: 'Synthetic' })
    return Response.json({ id: 1 }, { status: 201 })
  })
  const result = await request('/jobs/import', 'POST', { title: 'Synthetic' })
  assert.equal(result.status, 201)
  assert.equal(result.data.id, 1)
})

test('profile conflicts surface the server message', async t => {
  t.mock.method(globalThis, 'fetch', async () =>
    Response.json({ error: { message: 'Reload profile' } }, { status: 409 }))
  await assert.rejects(api('/profile', 'PUT', {}), /Reload profile/)
})

test('import dates use Costa Rica local time', () => {
  assert.equal(localDate('2026-12-28T02:00:00Z'), 'Dec 27, 2026')
})
