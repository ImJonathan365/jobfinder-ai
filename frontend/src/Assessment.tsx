import { useCallback, useEffect, useState } from 'react'
import { api, label, localDate, message } from './api'

type Fact = { id: string, section: string, text: string }
export type Preview = { input_hash: string, cached: boolean, data: { description: string, facts: Fact[] } }
type Provider = { enabled: boolean, auth: string, model: string }
type Requirement = {
  id: string, excerpt: string, category: string, status: string, fact_ids: string[], rationale: string
}
type Report = {
  summary: string, requirements: Requirement[], uncertainties: string[],
  counts: Record<string, number>, insufficient_evidence: boolean, evidence: Fact[]
}
type Entry = {
  id: string, status: string, error_code: string | null, started_at: string, stale: boolean,
  job_content_revision: number, profile_revision_id: number, model: string,
  score: number | null, result: Report | null
}

const errors: Record<string, string> = {
  auth_required: 'Sign in to Codex again before retrying.',
  quota_exhausted: 'Included usage is low or unavailable. Check your allowance before retrying.',
  rate_limited: 'Codex is rate limited. Wait before retrying.',
  invalid_output: 'The response failed the evidence or format checks. No score was saved.',
  unsafe_execution: 'Safety checks stopped this assessment. Review the runner before retrying.',
  timeout: 'The assessment timed out. Your job is still saved.',
  process_restarted: 'The application restarted before this assessment finished.',
  input_too_large: 'The reviewed input exceeds the size limit. Shorten the text before retrying.',
}

export function Evidence({ fact }: { fact: Fact }) {
  return <div className="my-2 rounded-lg bg-white px-3 py-2 text-sm whitespace-pre-wrap">
    <strong className="block text-forest">{label(fact.section)}</strong>{fact.text}
  </div>
}

function Result({ entry }: { entry: Entry }) {
  const report = entry.result
  if (!report) return null
  return <div className="mt-4">
    <div className="flex flex-wrap items-center gap-4 rounded-xl bg-[#edf6f0] p-4">
      <div className="grid size-20 shrink-0 place-items-center rounded-full"
        style={{ background: 'conic-gradient(#11644e ' + entry.score + '%, #d4e6da 0)' }}>
        <div className="grid size-[68px] place-content-center rounded-full bg-white text-center">
          <strong className="text-2xl leading-6">{entry.score}</strong><span className="text-xs text-muted">of 100</span>
        </div>
      </div>
      <div className="min-w-0 flex-1 basis-60 text-sm leading-6">
        <p>{report.summary}</p>
        <p className="mt-1 font-semibold">{['met', 'missing', 'unknown'].map(s =>
          (report.counts[s] ?? 0) + ' ' + s).join(' · ')}</p>
      </div>
    </div>
    {report.insufficient_evidence && <p className="subtitle">Insufficient classified requirements for a meaningful score.</p>}
    <p className="subtitle">Ranking aid only. Mandatory requirements weigh 70% and desirable ones 30%.
      If only one group is present, it carries all the weight. Review the evidence yourself.</p>
    {['mandatory', 'desirable', 'unclear'].map(group => {
      const items = report.requirements.filter(r => r.category === group)
      if (!items.length) return null
      return <div className="mt-5" key={group}>
        <h3 className="mb-2 font-semibold">{label(group)} · {items.filter(r => r.status === 'met').length} of {items.length} met</h3>
        {items.map(r => <details className="border-t border-line py-3 text-sm" key={r.id}>
          <summary className="cursor-pointer leading-6">
            <span className="status mr-2" data-status={r.status}>{label(r.status)}</span>{r.excerpt}
          </summary>
          <div className="mt-2 rounded-xl bg-[#f4f7f5] p-3">
            <p className="leading-6">{r.rationale}</p>
            {report.evidence.filter(f => r.fact_ids.includes(f.id)).map(f => <Evidence key={f.id} fact={f} />)}
            {!r.fact_ids.length && <p className="mt-1 text-muted">No supporting fact cited.</p>}
          </div>
        </details>)}
      </div>
    })}
    {!!report.uncertainties.length && <div className="record">
      <h3 className="font-semibold">Points to verify</h3>
      <ul className="mt-2 list-disc pl-5 text-sm">{report.uncertainties.map((line, i) => <li key={i}>{line}</li>)}</ul>
    </div>}
    <p className="subtitle">{entry.model} · Job revision {entry.job_content_revision} · Profile revision {entry.profile_revision_id}</p>
  </div>
}

export function Assessment({ jobId }: { jobId: number }) {
  const [provider, setProvider] = useState<Provider>()
  const [history, setHistory] = useState<Entry[]>([])
  const [selected, setSelected] = useState('')
  const [preview, setPreview] = useState<Preview>()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [offset, setOffset] = useState(0)
  const base = '/jobs/' + jobId
  const active = history.find(item => ['queued', 'running', 'cancelling'].includes(item.status))
  const entry = history.find(item => item.id === selected) ?? history[0]
  const current = history.some(item => !item.stale && item.status === 'succeeded')
  const load = useCallback(async () => {
    const [status, rows] = await Promise.all([
      api<Provider>('/ai/status'), api<Entry[]>(base + '/evaluations?limit=6&offset=' + offset),
    ])
    setProvider(status)
    setHistory(rows)
  }, [base, offset])
  useEffect(() => { load().catch(err => setError(message(err))) }, [load])
  useEffect(() => {
    if (!active) return
    const timer = setTimeout(() => load().catch(err => setError(message(err))), 1500)
    return () => clearTimeout(timer)
  }, [active, load])

  async function act(task: () => Promise<void>) {
    setBusy(true)
    setError('')
    try { await task() } catch (err) { setError(message(err)) }
    finally { setBusy(false) }
  }
  function start(input: Preview) {
    return act(async () => {
      const row = await api<Entry>(base + '/evaluations', 'POST', {
        consent: true, input_hash: input.input_hash, refresh: current,
      })
      setSelected(row.id)
      setPreview(undefined)
      await load()
    })
  }

  return <section className="mt-7 border-t border-line pt-6" aria-label="Job fit">
    <div className="flex items-center justify-between gap-4">
      <h2 className="subheading">Job fit</h2>
      <button className="link" disabled={busy} onClick={() => act(load)}>Refresh</button>
    </div>
    {provider && <p className="subtitle">{provider.enabled
      ? provider.auth === 'fixture' ? 'Offline test fixture' : 'Codex subscription connected · ' + provider.model
      : <>Run <code>sh jobfinder.sh ai</code> in a terminal and refresh to assess this job.</>}</p>}
    {active && <div className="record flex items-center justify-between gap-3">
      <span role="status">{label(active.status)} assessment…</span>
      <button className="secondary" disabled={busy || active.status === 'cancelling'} onClick={() => act(async () => {
        await api('/evaluations/' + active.id + '/cancel', 'POST', {})
        await load()
      })}>Cancel</button>
    </div>}
    {provider?.enabled && !active && !offset && !preview && <button className="primary mt-4" disabled={busy}
      onClick={() => act(async () => setPreview(await api<Preview>(base + '/evaluation-input')))}>
      {current ? 'Review for reassessment' : 'Review assessment data'}
    </button>}
    {preview && !active && <div className="record">
      <h3 className="font-semibold">Review before sending</h3>
      <p className="subtitle">The job description and confirmed facts below will be sent to OpenAI using your Codex allowance.
        Check for private details. Contact filtering may miss information.</p>
      <div className="my-4 max-h-72 overflow-y-auto text-sm" tabIndex={0}>
        <p className="whitespace-pre-wrap">{preview.data.description}</p>
        {preview.data.facts.map(f => <Evidence key={f.id} fact={f} />)}
      </div>
      <div className="flex flex-wrap gap-3">
        <button className="primary" disabled={busy || !provider?.enabled} onClick={() => start(preview)}>Send to Codex</button>
        <button className="secondary" disabled={busy} onClick={() => setPreview(undefined)}>Discard</button>
      </div>
    </div>}
    {error && <p role="alert">{error}</p>}
    {(history.length > 1 || offset > 0) && <div className="mt-5 flex flex-wrap items-end gap-2">
      <label className="field min-w-0 flex-1">Assessment history
        <select value={entry?.id} onChange={e => setSelected(e.target.value)}>
          {history.slice(0, 5).map(row => <option key={row.id} value={row.id}>
            {localDate(row.started_at)} · {row.score === null ? label(row.status) : row.score + '/100'}{row.stale ? ' · Outdated' : ''}
          </option>)}
        </select>
      </label>
      {[-5, 5].map(step => <button key={step} className="link py-3"
        disabled={busy || !!active || !!preview || (step < 0 ? !offset : history.length < 6)}
        onClick={() => { setSelected(''); setOffset(offset + step) }}>{step < 0 ? 'Newer' : 'Older'}</button>)}
    </div>}
    {entry?.stale && <p className="mt-4 notice">Outdated assessment. The job, profile or assessment version changed.</p>}
    {entry?.error_code && <p role="alert">{errors[entry.error_code] ?? 'Assessment unavailable. Check the bridge and try again.'}</p>}
    {entry?.status === 'cancelled' && <p className="subtitle">Assessment cancelled.</p>}
    {entry && <Result entry={entry} />}
  </section>
}
