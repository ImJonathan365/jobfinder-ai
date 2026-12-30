import { useEffect, useState, type FormEvent } from 'react'
import { api, label, localDate, message, type Page } from './api'
import { SubmissionReview } from './SubmissionReview'
import { canLeave, Options, Pagination, PostingLink } from './common'

const statuses = ['pending_review', 'ready', 'submitted', 'interview', 'offer', 'rejected', 'withdrawn', 'unknown', 'failed']
type Job = { id: number, title: string, employer: string, source_url: string }
type Edit = {
  version: number, status: string, status_on: string, submitted_on: string | null,
  resume_id: string | null, notes: string
}
type Application = Edit & { id: number, job_id: number, updated_at: string }
type Summary = Omit<Application, 'notes' | 'resume_id'> & { title: string, employer: string }
type Activity = Edit & { id: number, created_at: string, action: string }
type CV = { id: string, language: string, started_at: string, approved_at: string | null, stale: boolean }
type Props = { setDirty: (changed: boolean) => void }

function today() {
  return new Date().toLocaleDateString('sv-SE', { timeZone: 'America/Costa_Rica' })
}

function display(value: string) {
  // Keep a date-only field on its original calendar day in Costa Rica.
  return localDate(value + 'T12:00:00Z')
}

function Status({ value }: { value: string }) {
  return <span className="status" data-status={value}>{label(value)}</span>
}

function ActivityLog({ record }: { record: Application }) {
  const [events, setEvents] = useState<Activity[]>([])
  const [offset, setOffset] = useState(0)
  const [error, setError] = useState('')
  useEffect(() => {
    let live = true
    api<Activity[]>('/applications/' + record.id + '/events?limit=5&offset=' + offset)
      .then(rows => { if (live) { setEvents(rows); setError('') } })
      .catch(err => { if (live) setError(message(err)) })
    return () => { live = false }
  }, [record.id, offset])
  return <aside className="panel min-w-0">
    <h2 className="subheading">Activity history</h2>
    <p className="subtitle">Newest changes first · Costa Rica</p>
    {error && <p role="alert">{error}</p>}
    <ol className="mt-5">
      {events.map(event => <li key={event.id} className="relative ml-1 border-l border-line pb-6 pl-5 text-sm last:pb-0">
        <span className="absolute top-2 -left-1.5 size-3 rounded-full border-2 border-white bg-forest" />
        <div className="flex flex-wrap items-center gap-2">
          <Status value={event.status} /><span>{display(event.status_on)}</span>
        </div>
        <p className="mt-2 text-xs text-muted">{label(event.action)} · {new Date(event.created_at).toLocaleString('en-US',
          { timeZone: 'America/Costa_Rica', dateStyle: 'medium', timeStyle: 'short' })}</p>
        {event.submitted_on && <p className="mt-2">Submitted {display(event.submitted_on)}</p>}
        {event.resume_id && <a className="link mt-2 inline-block" href={'/api/v1/resumes/' + event.resume_id + '/pdf?download=true'}>
          CV · {event.resume_id.slice(0, 8)} (PDF)</a>}
        {event.notes && <p className="mt-2 whitespace-pre-wrap">{event.notes}</p>}
      </li>)}
    </ol>
    <Pagination data={{ items: events, total: record.version, limit: 5, offset }} change={setOffset} />
  </aside>
}

export function ApplicationEditor({ job, back, setDirty, origin }: Props & {
  job: Job, back: () => void, origin: string
}) {
  const [record, setRecord] = useState<Application | null>()
  const [edit, setEdit] = useState<Edit>()
  const [cvs, setCVs] = useState<CV[]>([])
  const [busy, setBusy] = useState(false)
  const [changed, setChanged] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const base = '/jobs/' + job.id
  const beforeSubmission = edit?.status === 'pending_review' || edit?.status === 'ready'
  function reset(value: Application | null) {
    setRecord(value)
    setEdit(value ? {
      version: value.version, status: value.status, submitted_on: value.submitted_on,
      status_on: value.status_on, resume_id: value.resume_id, notes: value.notes,
    } : { version: 0, status: 'pending_review', submitted_on: null, status_on: today(), resume_id: null, notes: '' })
    setChanged(false)
    setDirty(false)
  }
  async function load() {
    setError('')
    setNotice('')
    setBusy(true)
    try {
      const value = await api<Application | null>(base + '/application')
      const versions: CV[] = []
      let batch: CV[]
      do {
        batch = await api<CV[]>(base + '/resumes?rendered=true&limit=50&offset=' + versions.length)
        versions.push(...batch)
      } while (batch.length === 50)
      setCVs(versions)
      reset(value)
    } catch (err) { setError(message(err)) }
    finally { setBusy(false) }
  }
  useEffect(() => { void load() }, [base])
  function change(patch: Partial<Edit>) {
    setEdit({ ...edit!, ...patch })
    setChanged(true)
    setDirty(true)
    setNotice('')
  }
  async function save(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      const body = beforeSubmission ? { ...edit, submitted_on: null } : edit
      reset(await api<Application>(base + '/application', 'PUT', body))
      setNotice('Application saved locally.')
    } catch (err) { setError(message(err)) }
    finally { setBusy(false) }
  }
  const linked = cvs.find(cv => cv.id === edit?.resume_id)
  return <div className="wrap-anywhere">
    <button className="link mb-5" disabled={busy} onClick={() => {
      if (canLeave(changed)) { setDirty(false); back() }
    }}>← Back to {origin}</button>
    <p className="mb-2 font-semibold text-forest">{job.employer}</p>
    <div className="flex flex-wrap items-center justify-between gap-3">
      <h1 className="title min-w-0">{job.title}</h1>
      <PostingLink url={job.source_url} button />
    </div>
    <p className="subtitle">Apply on the employer’s site. This private record never sends an application.</p>
    {error && <div role="alert">{error} <button className="link" onClick={() => { if (canLeave(changed)) void load() }}>Reload</button></div>}
    {edit && <div className="mt-6 grid items-start gap-5 md:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
      <form className="panel min-w-0" onSubmit={save}>
        <h2 className="subheading">Manual application</h2>
        <fieldset disabled={busy} className="mt-5 space-y-4">
          <div className="fields">
            <label className="field">Application status
              <select name="status" value={edit.status} onChange={event => {
                const status = event.target.value
                change({ status, status_on: today() })
              }}><Options values={statuses} /></select>
            </label>
            <label className="field">Status date
              <input name="status_on" type="date" required max={today()} value={edit.status_on}
                onChange={event => change({status_on: event.target.value})} />
            </label>
          </div>
          {beforeSubmission ? <p className="subtitle">This status is saved without a submission date.</p> :
          <label className="field">Submission date{edit.status !== 'submitted' && ' (if known)'}
            <input name="submitted_on" type="date" max={edit.status_on || today()} required={edit.status === 'submitted'}
              value={edit.submitted_on ?? ''} onChange={event => change({submitted_on: event.target.value || null})} />
          </label>}
          <label className="field">CV version (optional)
            <select name="resume_id" value={edit.resume_id ?? ''} onChange={event => change({resume_id: event.target.value || null})}>
              <option value="">No CV linked</option>
              {cvs.map(cv => <option key={cv.id} value={cv.id}>
                {cv.language.toUpperCase()} · {localDate(cv.started_at)} · {cv.id.slice(0, 8)}
              </option>)}
            </select>
            {linked && <span className="text-xs text-muted">{linked.approved_at ? 'Approved' : 'Not approved'}
              {linked.stale ? ' · Outdated profile or job' : ''}</span>}
          </label>
          <label className="field">Private notes
            <textarea name="notes" rows={5} maxLength={4000} placeholder="Outcome, contact or next step"
              value={edit.notes} onChange={event => change({notes: event.target.value})} />
            <span className="text-xs font-normal text-muted">Earlier notes remain in history. Leave out passwords and sensitive identifiers.</span>
          </label>
          {notice && <p className="notice" role="status">{notice}</p>}
          <button className="primary w-full" disabled={!!record && !changed}>Save application</button>
        </fieldset>
      </form>
      {record ? <ActivityLog key={record.version} record={record} /> :
        <aside className="panel"><h2 className="subheading">Activity history</h2>
          <p className="subtitle">Your first saved status and any later changes will appear here.</p></aside>}
    </div>}
    {edit && !changed && <SubmissionReview key={base + '-' + edit.version} base={base} reload={load} disabled={busy} />}
    {changed && <p className="subtitle">Save or discard edits to review submission requirements.</p>}
  </div>
}

export function Applications({ setDirty }: Props) {
  const [job, setJob] = useState<Job>()
  const [query, setQuery] = useState('')
  const [status, setStatus] = useState('')
  const [offset, setOffset] = useState(0)
  const [page, setPage] = useState<Page<Summary>>()
  const [error, setError] = useState('')
  useEffect(() => {
    if (job) return
    let active = true
    const timer = setTimeout(() => {
      const params = new URLSearchParams({q: query, offset: String(offset)})
      if (status) params.set('status', status)
      api<Page<Summary>>('/applications?' + params)
        .then(data => { if (active) { setPage(data); setError('') } })
        .catch(err => { if (active) setError(message(err)) })
    }, 200)
    return () => { active = false; clearTimeout(timer) }
  }, [query, status, offset, job])
  if (job) return <ApplicationEditor job={job} setDirty={setDirty} origin="applications" back={() => setJob(undefined)} />
  return <>
    <h1 className="title">Applications</h1>
    <p className="subtitle">Track your manual applications. Open a vacancy in Jobs to start a record.</p>
    <section className="panel mt-6">
      <div className="grid gap-3 sm:grid-cols-[1fr_13rem]">
        <input type="search" aria-label="Search applications" placeholder="Search title or employer" maxLength={300}
          value={query} onChange={e => { setQuery(e.target.value); setOffset(0) }} />
        <select aria-label="Application status" value={status} onChange={e => { setStatus(e.target.value); setOffset(0) }}>
          <option value="">All statuses</option><Options values={statuses} />
        </select>
      </div>
      {error && <p role="alert">{error}</p>}
      {page && <p className="my-4 text-sm text-muted" role="status">{page.total ? page.total + ' ' + (page.total === 1 ? 'record' : 'records') + ' · Recently updated first' : 'No applications found.'}</p>}
      {page?.items.map(item => <article key={item.id} className="flex flex-wrap items-center justify-between gap-3 border-t border-line py-5">
        <div className="min-w-0 flex-1 basis-60 wrap-anywhere">
          <button className="text-left text-lg font-semibold hover:text-forest hover:underline" onClick={async () => {
            try { setJob(await api<Job>('/jobs/' + item.job_id)); window.scrollTo(0, 0) }
            catch (err) { setError(message(err)) }
          }}>{item.title}</button>
          <p className="mt-1 text-sm">{item.employer}</p>
          <p className="subtitle">{item.submitted_on ? 'Submitted ' + display(item.submitted_on) : 'No submission date'} · {item.version} {item.version === 1 ? 'entry' : 'entries'}</p>
        </div>
        <div className="flex items-center gap-3"><Status value={item.status} />
          <span className="text-sm text-muted">{display(item.status_on)}</span></div>
      </article>)}
      {page && <Pagination data={page} change={setOffset} />}
    </section>
  </>
}
