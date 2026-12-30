import { useEffect, useState, type FormEvent } from 'react'
import { api, label, message, type Page } from './api'
import { catalog } from './catalog'
import { Options, Pagination } from './common'

const hosts = { greenhouse: 'job-boards.greenhouse.io', lever: 'jobs.lever.co', ashby: 'jobs.ashbyhq.com' }

type Board = {
  connector_type: keyof typeof hosts, lever_location: string | null,
  id: number, employer: string, board_token: string, enabled: boolean,
  access_status: string, last_error: string | null, retry_after: string | null,
  last_success_at: string | null,
}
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

function when(value: string) {
  return new Date(value).toLocaleString('en-US', {
    timeZone: 'America/Costa_Rica', dateStyle: 'medium', timeStyle: 'short',
  })
}

function active(run?: Run) {
  return !!run && ['queued', 'running', 'cancelling'].includes(run.status)
}

function reason(code: string) {
  const help: Record<string, string> = {
    access_blocked: 'Access denied or board not found. Review the board and its permissions.',
    rate_limited: 'Rate limited. Wait before trying again.',
    cooldown: 'This board is cooling down. Try again later.',
    invalid_posting: 'Some postings could not be read.',
    incomplete_results: 'Some results are missing. Completed work is saved.',
    disabled: 'This board was disabled.',
    timeout: 'The board took too long to respond.',
    time_budget_reached: 'Search time limit reached. Completed work is saved.',
  }
  return help[code] ?? label(code)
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

function Boards() {
  const [choice, setChoice] = useState('')
  const selected = catalog.find(entry => entry.url === choice)
  const [kind, setKind] = useState<keyof typeof hosts>('greenhouse')
  const [employer, setEmployer] = useState('')
  const [token, setToken] = useState('')
  const [location, setLocation] = useState('')
  const [page, setPage] = useState<Page<Board>>()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function load(offset = 0) {
    try { setPage(await api<Page<Board>>('/sources?limit=10&offset=' + offset)) }
    catch (err) { setError(message(err)) }
  }
  useEffect(() => { void load() }, [])

  async function update(path: string, method: string, body: unknown, review?: HTMLFormElement) {
    setBusy(true)
    setError('')
    try {
      await api('/sources' + path, method, body)
      review?.reset()
      if (review) await api('/sources' + path.replace('/check', ''), 'PATCH', { enabled: true })
      if (!path) { setToken(''); setEmployer(''); setLocation(''); setChoice('') }
    } catch (err) { setError(message(err)) }
    finally { await load(path ? page?.offset : 0); setBusy(false) }
  }

  function add(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    void update('', 'POST', {
      connector_type: kind, employer, board_token: token,
      lever_location: kind === 'lever' ? location.trim() || null : null,
    })
  }

  return <section className="panel">
    <h2 className="subheading">Employer boards</h2>
    <p className="subtitle">These {catalog.length} boards listed Costa Rica roles on Dec 29, 2026. Openings change.
      Adding a board saves it locally, disabled until you review access.</p>
    <div className="mt-4 flex flex-wrap items-end gap-4">
      <label className="field min-w-0 grow">Employer catalog
        <select value={choice} disabled={busy} onChange={e => {
          const board = catalog.find(entry => entry.url === e.target.value)
          setChoice(e.target.value)
          setKind(board?.kind ?? 'greenhouse'); setEmployer(board?.employer ?? '')
          setToken(board?.token ?? ''); setLocation(board?.location ?? '')
        }}>
          <option value="">Choose an employer or enter a custom board</option>
          {catalog.map(entry => <option key={entry.url} value={entry.url}>
            {entry.employer} · {label(entry.kind)}
          </option>)}
        </select>
      </label>
      {selected && <a className="secondary" target="_blank" rel="noopener noreferrer" href={selected.url}>Official board</a>}
    </div>
    <form onSubmit={add} className="my-6">
      {selected && <p className="subtitle">{label(kind)} · {token}{location && ' · ' + location}</p>}
      {!selected && <fieldset disabled={busy} className="grid items-end gap-3 sm:grid-cols-2">
        <label className="field">Source
          <select name="connector_type" value={kind} onChange={e => {
            setKind(e.target.value as keyof typeof hosts); setToken(''); setLocation('')
          }}><Options values={Object.keys(hosts)} /></select>
        </label>
        <label className="field">Employer<input name="employer" required maxLength={300}
          value={employer} onChange={e => setEmployer(e.target.value)} /></label>
        <label className="field">Board token
          <input name="board_token" required maxLength={80} placeholder="example"
            value={token} onChange={e => setToken(e.target.value)} />
          <span className="text-xs text-muted wrap-anywhere">From {hosts[kind]}/example</span>
        </label>
        {kind === 'lever' && <label className="field">Exact Lever location (optional)
          <input name="lever_location" maxLength={120} value={location} onChange={e => setLocation(e.target.value)} />
          <span className="text-xs text-muted">Limits this board to one published location label.</span>
        </label>}
      </fieldset>}
      <button className="primary mt-4" disabled={busy}>Add board</button>
    </form>
    {error && <p role="alert">{error}</p>}
    {page?.items.map(board => <article key={board.id} className="border-t border-line py-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="min-w-0 wrap-anywhere">
          <h3 className="font-semibold">{board.employer}</h3>
          <p className="text-sm text-muted">{label(board.connector_type)} · {board.board_token}{board.lever_location && ' · ' + board.lever_location} · {label(board.access_status)} · {board.enabled ? 'Enabled' : 'Disabled'}</p>
        </div>
        {board.access_status === 'verified' && <button disabled={busy} className="secondary"
          onClick={() => update('/' + board.id, 'PATCH', { enabled: !board.enabled })}>
          {board.enabled ? 'Disable' : 'Enable'}
        </button>}
      </div>
      {board.last_success_at && <p className="subtitle">Last successful read · {when(board.last_success_at)}</p>}
      {board.last_error && <p className="subtitle">{reason(board.last_error)}
        {board.retry_after && ' Retry after ' + when(board.retry_after) + ' (Costa Rica).'}
      </p>}
      {!board.enabled && board.access_status !== 'verified' && <form className="mt-4 flex flex-wrap items-center gap-3" onSubmit={event => {
        event.preventDefault()
        void update('/' + board.id + '/check', 'POST', { reviewed: true }, event.currentTarget)
      }}>
        <label className="check flex-1 basis-60">
          <input type="checkbox" name="reviewed" required />
          I reviewed this board’s terms and confirmed automated reads and local storage are permitted.
        </label>
        <button disabled={busy} className="secondary">Check and enable</button>
      </form>}
    </article>)}
    {page && <Pagination data={page} change={load} />}
    <details className="mt-4 border-t border-line pt-4">
      <summary className="cursor-pointer font-semibold">Costa Rica · manual sources</summary>
      <p className="subtitle">Review terms and eligibility on each site. Import permitted listings in Jobs.
        For PIEP, confirm an external competition. Internal vacancies and promotions are excluded.</p>
      <div className="mt-3 flex flex-wrap gap-4">
        {Object.entries({
          'Brete / ANE': 'https://www.brete.cr/', 'Civil Service': 'https://www.dgsc.go.cr/ingreso.html',
          PIEP: 'https://piep.dgsc.go.cr/PuestosVacantes', UCR: 'https://rh.ucr.ac.cr/concursos-externos/',
          'Grupo ICE': 'https://empleos.grupoice.com/', Edify: 'https://edify.cr/es/carrera-profesional/vacantes/',
          Akurey: 'https://www.akurey.com/careers/', FusionHit: 'https://fusionhit.com/careers/',
        }).map(([name, href]) => <a key={name} className="link" target="_blank" rel="noopener noreferrer" href={href}>{name}</a>)}
      </div>
    </details>
  </section>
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

export function Discovery() {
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
      {['Search', 'Boards', 'Schedule', 'History'].map(name =>
        <button key={name} aria-pressed={name === tab} onClick={() => {
          setTab(name)
          if (name === 'Search' || name === 'History') void load()
        }}>{name}</button>)}
    </div>
    {error && <p role="alert">{error}</p>}
    {tab === 'Boards' && <Boards />}
    {tab === 'Schedule' && <ScheduleForm />}
    {tab === 'Search' && <section className="panel">
      <div className="mb-4 flex items-center justify-between">
        <h2 className="subheading">{run ? 'Latest search' : 'Get started'}</h2>
        <button className="link" onClick={() => load()}>Refresh</button>
      </div>
      {run ? <Progress run={run} /> : <div className="space-y-4">
        <p className="text-muted">Add a board, confirm permitted access, then check and enable it. Results will appear in Jobs.</p>
        <button className="secondary" onClick={() => setTab('Boards')}>Manage boards</button>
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
