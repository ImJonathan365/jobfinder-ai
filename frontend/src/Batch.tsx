import { useEffect, useState } from 'react'
import { Evidence, type Preview } from './Assessment'
import { api, label, message } from './api'

type Choice = { id: number, title: string, employer: string }
type Batch = {
  id: string, status: string, max_calls: number, attempted: number,
  items: { job_id: number, status: string, reason: string | null }[]
}
type Props = {
  selected: Choice[], remove: (id: number) => void, clear: () => void,
  busy: boolean, setBusy: (busy: boolean) => void, refresh: () => void
}
const base = '/evaluation-batches'
const running = (batch: Batch | null) => batch && ['running', 'cancelling'].includes(batch.status)

function Review({ selected, remove, started }: Pick<Props, 'selected' | 'remove'> & { started: (b: Batch) => void }) {
  const [inputs, setInputs] = useState<Preview[]>([])
  const [consent, setConsent] = useState(false)
  const [cap, setCap] = useState(0)
  const [error, setError] = useState('')
  const [waiting, setWaiting] = useState(false)
  const calls = inputs.filter(input => !input.cached).length

  async function review() {
    setWaiting(true)
    setError('')
    try {
      const result = await Promise.all(selected.map(job => api<Preview>('/jobs/' + job.id + '/evaluation-input')
        .catch(err => { throw new Error(job.title + ' — ' + message(err)) })))
      setInputs(result)
      setCap(result.filter(input => !input.cached).length)
    } catch (err) { setError(message(err)) }
    finally { setWaiting(false) }
  }

  async function start() {
    setWaiting(true)
    setError('')
    try {
      const items = selected.map((job, i) => ({ job_id: job.id, input_hash: inputs[i].input_hash }))
      started(await api<Batch>(base, 'POST', { items, consent, max_calls: cap }))
    } catch (err) { setError(message(err)); setConsent(false) }
    finally { setWaiting(false) }
  }

  return <>
    <p className="font-semibold">{selected.length} of 5 selected</p>
    {selected.map((job, i) => <div key={job.id} className="mt-3 border-t border-line pt-3 text-sm">
      <div className="flex justify-between gap-3">
        <span className="wrap-anywhere">{job.title} · {job.employer}</span>
        <button className="link" disabled={waiting} onClick={() => remove(job.id)}>Remove</button>
      </div>
      {inputs[i] && (inputs[i].cached ? <p className="subtitle">Reuse current assessment</p> :
        <details className="mt-2">
          <summary className="cursor-pointer text-forest">Review description and confirmed evidence</summary>
          <div className="mt-2 max-h-72 overflow-auto rounded-lg bg-[#f5f7f5] p-3 wrap-anywhere">
            <p className="whitespace-pre-wrap">{inputs[i].data.description}</p>
            {inputs[i].data.facts.map(fact => <Evidence key={fact.id} fact={fact} />)}
            <details>
              <summary className="cursor-pointer">Raw input</summary>
              <pre className="mt-2 text-xs whitespace-pre-wrap">{JSON.stringify(inputs[i].data, null, 2)}</pre>
            </details>
          </div>
        </details>)}
    </div>)}
    {error && <p role="alert">{error}</p>}
    {!inputs.length ? <button className="secondary mt-4" disabled={waiting} onClick={review}>Review batch</button> :
      <fieldset className="mt-4 space-y-3" disabled={waiting}>
        <p className="text-sm">{inputs.length - calls} reusable · {calls} new {calls === 1 ? 'request' : 'requests'}. Jobs run in order.
          Review each input for personal details. New requests send the reviewed data to OpenAI using your Codex allowance.</p>
        <label className="field">Maximum new requests
          <select value={cap} onChange={e => { setCap(Number(e.target.value)); setConsent(false) }}>
            {Array.from({ length: calls + 1 }, (_, i) => <option key={i}>{i}</option>)}
          </select>
        </label>
        <label className="check">
          <input type="checkbox" checked={consent} onChange={e => setConsent(e.target.checked)} />
          {cap === 0 ? 'I approve this selection for reuse only. No data will be sent.' :
            'I approve these reviewed inputs for up to ' + cap + ' new Codex ' + (cap === 1 ? 'request.' : 'requests.')}
        </label>
        <button className="primary" disabled={!consent} onClick={start}>Start batch</button>
      </fieldset>}
  </>
}

export function BatchPanel({ selected, remove, clear, busy, setBusy, refresh }: Props) {
  const [batch, setBatch] = useState<Batch | null>(null)
  const [error, setError] = useState('')
  const [initial, setInitial] = useState(true)
  const [retry, setRetry] = useState(0)
  const id = batch?.id

  useEffect(() => {
    if (!initial && !busy) return
    let live = true
    let timer = 0
    async function load() {
      try {
        const result = await api<Batch | null>(base + '/latest')
        if (!live) return
        setInitial(false)
        setError('')
        if (running(result)) {
          setBusy(true)
          setBatch(result)
          timer = window.setTimeout(load, 900)
        } else {
          setBusy(false)
          if (id || busy) {
            setBatch(result)
            if (!result || (id && result.id !== id)) setError('The previous batch ended. Check saved results in Jobs.')
            refresh()
          }
        }
      } catch (err) { if (live) setError(message(err)) }
    }
    void load()
    return () => { live = false; clearTimeout(timer) }
  }, [id, initial, busy, retry])

  async function cancel() {
    try { setBatch(await api<Batch>(base + '/' + id + '/cancel', 'POST', {})) }
    catch (err) { setError(message(err)) }
  }

  if (!selected.length && !batch && !error) return null
  const count = (status: string) => batch?.items.filter(item => item.status === status).length ?? 0
  const done = (batch?.items.length ?? 0) - count('pending') - count('running')
  return <section className="panel mb-5">
    <h2 className="subheading mb-2">Batch assessment</h2>
    {error && <p role="alert">{error} <button className="link" onClick={() => setRetry(retry + 1)}>Refresh</button></p>}
    {batch ? <>
      <div className="flex flex-wrap justify-between gap-3 text-sm" role="status">
        <b>{label(batch.status)} · {done} of {batch.items.length}</b>
        <span>Requests attempted · {batch.attempted} of {batch.max_calls}</span>
      </div>
      <progress aria-label="Batch progress" className="my-3 w-full accent-forest" max={batch.items.length} value={done} />
      <p className="subtitle">{count('succeeded')} completed · {count('reused')} reused · {count('skipped')} skipped · {batch.items.length - done} remaining</p>
      {batch.items.map(item => <p className="mt-2 text-sm wrap-anywhere" key={item.job_id}>
        {selected.find(job => job.id === item.job_id)?.title ?? 'Job #' + item.job_id} · {label(item.status)}
        {item.reason && ' · ' + label(item.reason)}
        {item.reason === 'bridge_disconnected' && ' · Run sh jobfinder.sh ai, then review again.'}
      </p>)}
      {batch.status === 'running' ? <button className="secondary mt-4" onClick={cancel}>Cancel batch</button> :
        !busy && <button className="secondary mt-4" onClick={() => { clear(); setBatch(null) }}>Dismiss</button>}
    </> : !initial && selected.length > 0 && <Review key={selected.map(job => job.id).join(',')}
      selected={selected} remove={remove} started={value => { setBusy(true); setBatch(value) }} />}
  </section>
}
