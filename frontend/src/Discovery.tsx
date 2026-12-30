import { useEffect, useState, type FormEvent } from 'react'
import { api, label, message, type Page } from './api'
import { reason, when } from './Sources'
import { Options, Pagination } from './common'

type Schedule = {
  schedule_enabled: boolean, daily_time: string, next_run: string | null,
  timezone: string, run_timeout_seconds: number,
}
type Result = {
  connector_type: string, source_id: number, employer: string, board_token: string, status: string,
  counts: Record<string, number>, error_code: string | null,
}
type Run = {
  id: string, trigger: string, status: string, phase: string, started_at: string,
  finished_at: string | null, source_results: Result[], counts: Record<string, number>,
  cancel_requested: boolean,
  error_code: string | null,
}

function active(run?: Run) {
  return !!run && ['queued', 'running', 'cancelling'].includes(run.status)
}

function Progress({ run }: { run: Run }) {
  const elapsed = Math.max(0, Math.floor(
    ((run.finished_at ? Date.parse(run.finished_at) : Date.now()) - Date.parse(run.started_at)) / 1000,
  ))
  return <>
    <div className="flex flex-wrap items-center gap-3" aria-live="polite">
      <span className="status" data-status={run.status}>{label(run.status)}</span>
      {active(run) && <span className="font-medium">{label(run.phase)}</span>}
      <span className="text-sm text-muted">{label(run.trigger)} · {when(run.started_at)} · {elapsed}s</span>
    </div>
    {run.error_code && <p className="subtitle">{reason(run.error_code)}</p>}
    <dl className="my-6 grid grid-cols-3 gap-4 sm:grid-cols-6">
      {['boards', 'discovered', 'new', 'updated', 'filtered', 'failed'].map(name =>
        <div key={name}>
          <dt className="text-xs font-medium text-muted">{label(name)}</dt>
          <dd className="mt-1 text-2xl font-semibold tabular-nums">
            {name === 'boards' ? run.counts.sources_finished + '/' + run.counts.sources_total : run.counts[name]}
          </dd>
        </div>)}
    </dl>
    {run.source_results.map(source => <div key={source.source_id} className="border-t border-line py-3 text-sm">
      <div className="flex justify-between gap-3">
        <b className="wrap-anywhere">{source.employer} · {label(source.connector_type)} · {source.board_token}</b>
        <span>{label(source.status)}</span>
      </div>
      <p className="mt-1 text-muted">{source.counts.discovered} found · {source.counts.new} new · {source.counts.updated} updated · {source.counts.unchanged} unchanged · {source.counts.filtered} filtered · {source.counts.failed} failed</p>
      {source.error_code && <p className="mt-1 text-[#913422]">{reason(source.error_code)}</p>}
    </div>)}
  </>
}

function ScheduleForm() {
  const [settings, setSettings] = useState<Schedule>()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [saved, setSaved] = useState(false)
  useEffect(() => {
    api<Schedule>('/settings').then(setSettings).catch(err => setError(message(err)))
  }, [])
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    setBusy(true)
    setError('')
    try {
      setSettings(await api<Schedule>('/settings', 'PATCH', {
        schedule_enabled: form.has('enabled'), daily_time: form.get('daily_time'),
        run_timeout_seconds: Number(form.get('seconds')),
      }))
      setSaved(true)
    } catch (err) { setError(message(err)) }
    finally { setBusy(false) }
  }

  return <section className="panel">
    <h2 className="subheading">Daily schedule</h2>
    <p className="subtitle">Search enabled boards once per day while the app is running. Missed searches and overlapping runs are skipped.</p>
    {error && <p role="alert">{error}</p>}
    {settings && <form className="mt-6 space-y-5" onSubmit={save} onChange={() => setSaved(false)}>
      <label className="check"><input name="enabled" type="checkbox" defaultChecked={settings.schedule_enabled} />Enable daily search</label>
      <div className="fields">
        <label className="field">Local time · Costa Rica
          <input name="daily_time" type="time" required defaultValue={settings.daily_time} />
        </label>
        <label className="field">Time limit per search (30–3600 seconds)
          <input name="seconds" type="number" required min={30} max={3600} defaultValue={settings.run_timeout_seconds} />
        </label>
      </div>
      <p className="subtitle">{settings.next_run ? 'Next scheduled run · ' + when(settings.next_run) : 'Daily search is off.'}</p>
      {saved && <p role="status" className="notice">Search settings saved.</p>}
      <button className="primary" disabled={busy}>Save schedule</button>
    </form>}
  </section>
}

export function Discovery({ sources }: { sources: () => void }) {
  const [tab, setTab] = useState('Search')
  const [history, setHistory] = useState<Page<Run>>()
  const [run, setRun] = useState<Run>()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function load(offset = 0) {
    try {
      const page = await api<Page<Run>>('/search-runs?limit=10&offset=' + offset)
      setHistory(page)
      if (!offset) setRun(page.items[0])
      setError('')
    } catch (err) { setError(message(err)) }
  }
  useEffect(() => { void load() }, [])

  useEffect(() => {
    if (!run || !active(run)) return
    let current = true
    const timer = setTimeout(async () => {
      try {
        const result = await api<Run>('/search-runs/' + run.id)
        if (!current) return
        setRun(result)
        setError('')
        if (!active(result)) void load()
      } catch (err) {
        if (current) { setError(message(err)); setRun({ ...run }) }
      }
    }, 2000)
    return () => { current = false; clearTimeout(timer) }
  }, [run])

  async function perform(path: string) {
    setBusy(true)
    setError('')
    try {
      const result = await api<Run>(path, 'POST', {})
      setRun(result)
      setTab('Search')
      if (!active(result)) void load()
    } catch (err) { setError(message(err)) }
    finally { setBusy(false) }
  }

  return <>
    <div className="flex flex-wrap items-center justify-between gap-4">
      <h1 className="title">Job discovery</h1>
      {run && active(run) ?
        <button className="secondary" disabled={busy || run.cancel_requested}
          onClick={() => perform('/search-runs/' + run.id + '/cancel')}>Cancel search</button> :
        <button className="primary" disabled={busy} onClick={() => perform('/search-runs')}>Start search</button>}
    </div>
    <p className="subtitle">Search selected Greenhouse, Lever and Ashby boards for Costa Rica and worldwide remote roles.
      Searches save jobs without using Codex. Review each match in Jobs to request an assessment.</p>
    <div className="side search-tabs my-5">
      {['Search', 'Schedule', 'History'].map(name =>
        <button key={name} aria-pressed={name === tab} onClick={() => {
          setTab(name)
          if (name === 'Search' || name === 'History') void load()
        }}>{name}</button>)}
    </div>
    {error && <p role="alert">{error}</p>}
    <button className="link mb-4" onClick={sources}>Manage sources</button>
    {tab === 'Schedule' && <ScheduleForm />}
    {tab === 'Search' && <section className="panel">
      <div className="mb-4 flex items-center justify-between">
        <h2 className="subheading">{run ? 'Latest search' : 'Get started'}</h2>
        <button className="link" onClick={() => load()}>Refresh</button>
      </div>
      {run ? <Progress run={run} /> : <div className="space-y-4">
        <p className="text-muted">Add a board, confirm permitted access, then check and enable it. Results will appear in Jobs.</p>
      </div>}
    </section>}
    {tab === 'History' && history && <section className="panel">
      <h2 className="subheading mb-4">Search history</h2>
      {!history.total && <p className="subtitle">No searches yet.</p>}
      {history.items.map(item => <details key={item.id} className="border-t border-line py-4">
        <summary className="cursor-pointer text-sm font-medium">{when(item.started_at)} · {label(item.trigger)} · {label(item.status)}</summary>
        <div className="pt-4"><Progress run={run?.id === item.id ? run : item} /></div>
      </details>)}
      <Pagination data={history} change={load} />
    </section>}
  </>
}
