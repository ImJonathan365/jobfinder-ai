import { useEffect, useState, type FormEvent } from 'react'
import { api, label, localDate, message, modes, request, type Page } from './api'
import { canLeave, Options, Pagination, PostingLink } from './common'
import { Landscape } from './Landscape'
import { Resumes } from './Resumes'
import { ApplicationEditor } from './Applications'
import { BatchPanel } from './Batch'
import { Assessment } from './Assessment'

const statuses = ['new', 'saved', 'in_review', 'applied', 'interview', 'offer', 'rejected', 'not_interested', 'archived']
type Job = {
  id: number, title: string, employer: string, location: string, work_mode: string,
  tracking_status: string, availability: string, source: string, source_url: string,
  availability_checked_at: string | null, first_seen_at: string, last_seen_at: string, score: number | null,
  application_status: string | null, remote_scope: 'costa_rica' | 'worldwide' | 'unconfirmed' | null,
}
type Detail = Job & {
  description_text: string, content_revision: number,
  listings: Pick<Job, 'source' | 'source_url'>[],
}
type Dirty = { setDirty: (value: boolean) => void }
const scopes = { costa_rica: 'Remote · Costa Rica listed', worldwide: 'Remote · Worldwide', unconfirmed: 'Remote · Check eligibility' }
const defaults = { q: '', work_mode: '', area: '', level: '', include_unknown: '', tracking_status: '', employer: '', location: '', availability: '', source: '', min_score: '', sort: 'newest' }

function ImportForm({ onSave, cancel, setDirty }: Dirty & {
  onSave: (job: Detail, created: boolean) => void, cancel: () => void,
}) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [piep, setPiep] = useState(false)
  const [edited, setEdited] = useState(false)
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setBusy(true)
    try {
      const data = Object.fromEntries(new FormData(event.currentTarget))
      const result = await request<Detail>('/jobs/import', 'POST', piep
        ? { ...data, external_competition: data.external_competition === 'on' } : data)
      setDirty(false)
      onSave(result.data, result.status === 201)
    } catch (err) { setError(message(err)) }
    finally { setBusy(false) }
  }

  return <form className="panel mx-auto max-w-3xl" onSubmit={submit}
    onChange={() => { setEdited(true); setDirty(true) }}>
    <h1 className="title">Import a job</h1>
    <p className="subtitle mb-6">Paste the posting details. The link stays local and is never fetched.
      Importing the same listing updates its details and keeps your tracking status.</p>
    <fieldset className="fields" disabled={busy}>
      <label className="field sm:col-span-2">Original posting URL
        <input name="source_url" type="url" required maxLength={2048} placeholder="https://"
          onChange={e => {
            try { setPiep(new URL(e.target.value).hostname === 'piep.dgsc.go.cr') }
            catch { setPiep(false) }
          }} />
        <span className="text-xs text-muted">Use a direct HTTPS link without private tokens.</span>
      </label>
      {piep && <label className="check sm:col-span-2">
        <input type="checkbox" name="external_competition" required />
        I verified this specific PIEP competition is open to external applicants. Internal postings are excluded.
      </label>}
      <label className="field">Job title<input name="title" required maxLength={300} /></label>
      <label className="field">Employer<input name="employer" required maxLength={300} /></label>
      <label className="field">Location (optional)<input name="location" maxLength={300} /></label>
      <label className="field">Work mode<select name="work_mode"><Options values={['unknown', ...modes]} /></select></label>
      <label className="field sm:col-span-2">Job description
        <textarea name="description_text" required rows={9} maxLength={100000} placeholder="Paste the original text here" />
      </label>
    </fieldset>
    {error && <p role="alert">{error}</p>}
    <div className="actions">
      <button type="button" className="secondary" disabled={busy} onClick={() => {
        if (canLeave(edited)) { setDirty(false); cancel() }
      }}>Cancel</button>
      <button className="primary" disabled={busy}>{busy ? 'Saving…' : 'Save job'}</button>
    </div>
  </form>
}

function JobDetails({ initial, back, setDirty }: { initial: Detail, back: () => void } & Dirty) {
  const [cv, setCV] = useState(false)
  const [application, setApplication] = useState(false)
  const [job, setJob] = useState(initial)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function track(tracking_status: string) {
    setBusy(true)
    setError('')
    try { setJob(await api<Detail>('/jobs/' + job.id, 'PATCH', { tracking_status })) }
    catch (err) { setError(message(err)) }
    finally { setBusy(false) }
  }

  if (cv) return <Resumes job={job} back={() => setCV(false)} setDirty={setDirty} />
  if (application) return <ApplicationEditor job={job} origin="job" setDirty={setDirty}
    back={() => { setApplication(false); api<Detail>('/jobs/' + job.id).then(setJob).catch(err => setError(message(err))) }} />
  return <>
    <button className="link mb-5" onClick={back}>← Back to jobs</button>
    <div className="grid items-start gap-5 md:grid-cols-[minmax(0,1fr)_17rem]">
      <article className="panel wrap-anywhere">
        <p className="mb-2 font-semibold text-forest">{job.employer}</p>
        <h1 className="title">{job.title}</h1>
        <p className="subtitle">{job.location || 'Location unspecified'} · {job.remote_scope ? scopes[job.remote_scope] : label(job.work_mode) + ' work mode'}</p>
        <Assessment jobId={job.id} />
        <h2 className="subheading mt-7 mb-4 border-t border-line pt-6">Job description</h2>
        <p className="leading-7 whitespace-pre-wrap">{job.description_text}</p>
      </article>
      <aside className="panel row-start-1 md:col-start-2">
        <button className="primary mb-2 w-full" onClick={() => { setCV(true); window.scrollTo(0, 0) }}>Tailor CV</button>
        <button className="secondary mb-3 w-full" onClick={() => { setApplication(true); window.scrollTo(0, 0) }}>Track application</button>
        {job.application_status && <p className="mb-4 text-sm">Application · {label(job.application_status)}</p>}
        <label className="field mt-2">Job board status
          <select value={job.tracking_status} disabled={busy} onChange={e => track(e.target.value)}>
            <Options values={statuses} />
          </select>
        </label>
        <p className="subtitle">This label only organizes your board.</p>
        {error && <p role="alert">{error}</p>}
        <dl className="my-5 space-y-3 border-y border-line py-5 text-sm">
          {Object.entries({ Availability: label(job.availability),
            ...(job.availability_checked_at ? { 'Board checked': localDate(job.availability_checked_at) } : {}),
            Imported: localDate(job.first_seen_at), Updated: localDate(job.last_seen_at),
            Revision: job.content_revision }).map(([key, value]) =>
            <div className="flex justify-between gap-2" key={key}><dt className="text-muted">{key}</dt><dd>{value}</dd></div>)}
        </dl>
        {job.listings.map(listing => <div key={listing.source + listing.source_url} className="mt-3">
          <span className="block text-xs text-muted">{label(listing.source)}</span>
          <PostingLink url={listing.source_url} />
          <p className="mt-1 text-xs wrap-anywhere text-muted">{listing.source_url}</p>
        </div>)}
      </aside>
    </div>
  </>
}

export function Jobs({ setDirty }: Dirty) {
  const [view, setView] = useState<'list' | 'import' | Detail>('list')
  const [notice, setNotice] = useState('')
  const [selected, setSelected] = useState<Job[]>([])
  const [batchBusy, setBatchBusy] = useState(false)
  const [revision, setRevision] = useState(0)
  const [filters, setFilters] = useState(defaults)
  const [offset, setOffset] = useState(0)
  const [page, setPage] = useState<Page<Job>>()
  const [error, setError] = useState('')
  const [more, setMore] = useState(false)
  const [loading, setLoading] = useState(false)
  const filtered = Object.keys(defaults).some(k => k !== 'sort' && filters[k as keyof typeof defaults])

  useEffect(() => {
    if (view !== 'list') return
    let active = true
    setLoading(true)
    const timer = setTimeout(async () => {
      const query = new URLSearchParams({ offset: String(offset), limit: '12' })
      for (const [key, value] of Object.entries(filters)) if (value) query.set(key, value)
      try {
        const result = await api<Page<Job>>('/jobs?' + query)
        if (active) { setPage(result); setError('') }
      } catch (err) { if (active) setError(message(err)) }
      finally { if (active) setLoading(false) }
    }, 200)
    return () => { active = false; clearTimeout(timer) }
  }, [filters, offset, view, revision])

  function change(next: Partial<typeof defaults>) {
    setOffset(0)
    setFilters({ ...filters, ...next })
  }
  async function open(id: number) {
    try { setView(await api<Detail>('/jobs/' + id)); window.scrollTo(0, 0) }
    catch (err) { setError(message(err)) }
  }
  function back() {
    setView('list')
    setPage(undefined)
  }

  if (view === 'import') return <ImportForm setDirty={setDirty} cancel={back}
    onSave={(job, created) => {
      change(defaults)
      setNotice(created ? 'Job imported.' : 'Existing listing updated. Your tracking status was kept.')
      setView(job)
    }} />
  if (view !== 'list') return <>
    {notice && <p className="notice" role="status">{notice}</p>}
    <JobDetails initial={view} setDirty={setDirty} back={() => { setNotice(''); back() }} />
  </>

  return <>
    <div className="mb-6 flex items-center justify-between gap-3">
      <div>
        <h1 className="title">Job board</h1>
        <p className="subtitle">Select up to five open or unverified jobs to review a batch.</p>
      </div>
      <button className="primary shrink-0" onClick={() => setView('import')}>
        <span className="text-xl leading-none" aria-hidden="true">+</span> Import job
      </button>
    </div>
    {error && <p role="alert">{error}</p>}
    <BatchPanel selected={selected} clear={() => setSelected([])} remove={id => setSelected(selected.filter(j => j.id !== id))}
      busy={batchBusy} setBusy={setBatchBusy} refresh={() => setRevision(n => n + 1)} />
    {page?.total === 0 && !filtered && !offset && !error ?
      <section className="hero">
        <Landscape />
        <div className="relative max-w-xs">
          <p className="mb-3 text-xs font-bold tracking-widest text-forest uppercase">Costa Rica</p>
          <h2 className="text-3xl font-semibold tracking-tight">Save your first job</h2>
          <p className="mt-3 leading-relaxed text-[#385951]">Paste a posting with Import job or open Discover to search employer boards.</p>
        </div>
      </section> :
      <section className="panel" aria-busy={loading}>
        <div className="grid gap-3 sm:grid-cols-[1fr_10rem_9rem_auto]">
          <input type="search" aria-label="Search jobs" placeholder="Search title, employer, location or text"
            value={filters.q} maxLength={300} onChange={e => change({ q: e.target.value })} />
          <select aria-label="Tracking status" value={filters.tracking_status} onChange={e => change({ tracking_status: e.target.value })}>
            <option value="">All statuses</option><Options values={statuses} />
          </select>
          <select aria-label="Sort jobs" value={filters.sort} onChange={e => change({ sort: e.target.value })}>
            <option value="newest">Newest first</option><option value="oldest">Oldest first</option>
            <option value="score">Best fit first</option>
          </select>
          <button className="secondary" aria-expanded={more} onClick={() => setMore(!more)}>{more ? 'Less' : 'Filters'}</button>
        </div>
        {more && <div className="mt-3 grid gap-3 sm:grid-cols-3">
          <input type="number" min={0} max={100} placeholder="Minimum fit (0–100)" aria-label="Minimum fit"
            value={filters.min_score} onChange={e => change({ min_score: e.target.value })} />
          <select aria-label="Source" value={filters.source} onChange={e => change({ source: e.target.value })}>
            <option value="">All sources</option><Options values={['manual', 'greenhouse', 'lever', 'ashby']} />
          </select>
          <input placeholder="Employer" aria-label="Employer" value={filters.employer} onChange={e => change({ employer: e.target.value })} />
          <input placeholder="Location" aria-label="Location" value={filters.location} onChange={e => change({ location: e.target.value })} />
          <select aria-label="Work mode" value={filters.work_mode} onChange={e => change({ work_mode: e.target.value })}>
            <option value="">Any work mode</option><Options values={modes} />
          </select>
          <select aria-label="Professional area" value={filters.area} onChange={e => change({ area: e.target.value })}>
            <option value="">Any professional area</option>
            <option value="software">Software &amp; QA</option><option value="cloud_devops">Cloud &amp; DevOps</option>
            <Options values={['infrastructure', 'networks', 'security', 'support', 'data', 'other']} />
          </select>
          <select aria-label="Experience level" value={filters.level} onChange={e => change({ level: e.target.value })}>
            <option value="">Any experience level</option><Options values={['entry', 'mid', 'senior', 'lead']} />
          </select>
          <label className="check sm:col-span-2">
            <input type="checkbox" checked={!filters.include_unknown}
              onChange={e => change({ include_unknown: e.target.checked ? '' : 'false' })} />
            Include jobs with missing details
          </label>
          <select aria-label="Availability" value={filters.availability} onChange={e => change({ availability: e.target.value })}>
            <option value="">Any availability</option><Options values={['unknown', 'open', 'closed']} />
          </select>
        </div>}
        {more && <p className="subtitle mt-3">Area and experience use title keywords. Unclear matches need review.
          Remote labels reflect the posting, not confirmed residency or work authorization.</p>}
        <div className="my-5 flex justify-between text-sm text-muted" aria-live="polite">
          {loading ? 'Loading jobs…' : page && page.total + (page.total === 1 ? ' job' : ' jobs')}
          {filtered && <button className="link" onClick={() => change(defaults)}>Clear filters</button>}
        </div>
        {page?.items.map(job => <article className="flex flex-wrap items-center justify-between gap-3 border-t border-line py-5" key={job.id}>
          {job.availability !== 'closed' && <input aria-label={'Select for batch: ' + job.title} type="checkbox"
            checked={selected.some(j => j.id === job.id)}
            disabled={batchBusy || (selected.length >= 5 && !selected.some(j => j.id === job.id))}
            onChange={e => setSelected(e.target.checked ? [...selected, job] : selected.filter(j => j.id !== job.id))} />}
          <div className="min-w-0 flex-1 basis-60 wrap-anywhere">
            <button onClick={() => open(job.id)} className="text-left text-lg font-semibold hover:text-forest hover:underline">{job.title}</button>
            <p className="mt-1 text-sm">{job.employer} · {job.location || 'Location unspecified'}</p>
            <p className="mt-1 text-sm text-forest">{job.remote_scope ? scopes[job.remote_scope] :
              job.work_mode === 'unknown' ? 'Work mode unspecified' : label(job.work_mode)}</p>
            <p className="mt-1 text-xs text-muted">{label(job.source)} · {localDate(job.last_seen_at)} · Availability {job.availability}</p>
            {job.application_status && <p className="mt-1 text-sm font-semibold text-forest">Application · {label(job.application_status)}</p>}
          </div>
          <div className="flex flex-wrap items-center gap-3">
            {job.score != null && <span className="text-sm font-semibold text-forest">{job.score}/100 fit</span>}
            <span className="status" data-status={job.tracking_status}>{job.application_status && 'Board · '}{label(job.tracking_status)}</span>
            <PostingLink url={job.source_url} />
          </div>
        </article>)}
        {page && <Pagination data={page} change={setOffset} />}
      </section>}
  </>
}
