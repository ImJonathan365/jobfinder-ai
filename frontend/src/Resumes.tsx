import { useEffect, useState } from 'react'
import { api, label, message } from './api'
import { canLeave } from './common'

type Fact = { id: string, text: string, section: string }
type Entry = { fact_id: string, title: string, detail: string }
type Preview = {
  name: string, contact: string,
  sections: { heading: string, entries: (Entry & { context: string })[] }[]
}
type Inputs = {
  input_hash: string, cached: string | null, evaluation_id: string | null, template_id: number | null,
  data: { description: string, facts: Fact[], language: string }
}
type Summary = {
  id: string, language: string, status: string, stale: boolean, started_at: string, approved_at: string | null
}
type Version = Summary & {
  error_code: string | null, evidence: Fact[], content: { entries: Entry[] } | null, preview: Preview | null,
  template_id: number | null, job_content_revision: number, profile_revision_id: number, files_available: boolean
}
type Props = {
  job: { id: number, title: string, employer: string }, back: () => void, setDirty: (value: boolean) => void
}

const failures: Record<string, string> = {
  quota_exhausted: 'Included allowance unavailable. Check your Codex usage before retrying.',
  auth_required: 'Sign in to Codex before retrying.',
  rate_limited: 'Codex is rate limited. Wait before retrying.',
  invalid_output: 'Codex returned unsupported text or evidence. Review your profile before retrying.',
  compile_failed: 'The PDF could not be rendered. Check for unsupported characters and try again.',
  line_overflow: 'A line is too wide. Shorten long words or links and save another version.',
  storage_error: 'Could not store the files. Check free space and the artifacts volume.',
  timeout: 'The operation timed out.',
  process_restarted: 'The application restarted. This request will not be repeated.',
  unsafe_execution: 'Security checks stopped generation. Check the runner before trying again.',
}
function pending(row?: Summary) {
  return !!row && ['queued', 'running', 'cancelling'].includes(row.status)
}

function Paper({ data, language }: { data: Preview, language: string }) {
  return <article lang={language} className="min-h-96 bg-white px-6 py-9 font-serif text-sm leading-relaxed text-black shadow-sm sm:p-10">
    <h2 className="text-2xl font-bold">{data.name}</h2>
    <p>{data.contact}</p>
    {data.sections.map(section => <section key={section.heading} className="mt-5">
      <h3 className="text-lg font-bold">{section.heading}</h3>
      {section.entries.map(item => <div key={item.fact_id} className="mt-2">
        <strong>{item.title}</strong>{item.context && ' — ' + item.context}
        {item.detail && <p>{item.detail}</p>}
      </div>)}
    </section>)}
  </article>
}

function Editor({ row, save, dirty, onChange, busy }: {
  row: Version, save: (entries: Entry[], template: number) => void, dirty: boolean, onChange: (value: boolean) => void, busy: boolean
}) {
  const [entries, setEntries] = useState(row.content!.entries)
  const [confirmed, confirm] = useState(false)
  const [pdf, showPdf] = useState(row.files_available)
  const [template, setTemplate] = useState(row.template_id ?? 0)
  const [active, setActive] = useState<number | null>(null)
  useEffect(() => {
    api<{active_id: number | null}>('/profile/templates?limit=1')
      .then(result => setActive(result.active_id)).catch(() => setActive(null))
  }, [])
  const preview = row.preview!
  const original = preview.sections.flatMap(section => section.entries.map(item => ({
    ...item, heading: section.heading,
  })))
  const ordered = entries.map(item => ({ ...original.find(e => e.fact_id === item.fact_id)!, ...item }))
  const sections = [...new Set(ordered.map(item => item.heading))].map(heading => ({
    heading, entries: ordered.filter(item => item.heading === heading),
  }))
  function change(next: Entry[]) {
    setEntries(next)
    confirm(false)
    showPdf(false)
    onChange(true)
  }
  function move(index: number, step: number) {
    const next = [...entries]
    const [item] = next.splice(index, 1)
    next.splice(index + step, 0, item)
    change(next)
  }
  return <div className="mt-6 grid items-start gap-5 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.15fr)]">
    <form className="panel" onSubmit={event => { event.preventDefault(); save(entries, template) }}>
      <h2 className="subheading">Review the evidence</h2>
      <p className="subtitle">Check each line against its confirmed source. Translations can be wrong. Sections follow the first entry in each group. Contact details and dates come from the saved profile.</p>
      <fieldset disabled={busy || row.stale}>
        {entries.map((entry, index) => {
          const fact = row.evidence.find(f => f.id === entry.fact_id)!
          const update = (patch: Partial<Entry>) => change(entries.map(e => e === entry ? { ...e, ...patch } : e))
          return <div key={entry.fact_id} className="record space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="font-semibold">{label(fact.section)}</h3>
              <div className="flex gap-3">
                <button type="button" className="link" disabled={!index} onClick={() => move(index, -1)}>Up</button>
                <button type="button" className="link" disabled={index === entries.length - 1} onClick={() => move(index, 1)}>Down</button>
                <button type="button" className="link" disabled={entries.length === 1}
                  onClick={() => change(entries.filter(e => e !== entry))}>Remove</button>
              </div>
            </div>
            <p className="rounded-lg bg-white p-3 text-sm whitespace-pre-wrap text-muted">{fact.text}</p>
            <label className="field">Title
              <input required maxLength={300} value={entry.title} onChange={e => update({title: e.target.value})} />
            </label>
            <label className="field">Description
              <textarea rows={3} maxLength={900} value={entry.detail} onChange={e => update({detail: e.target.value})} />
            </label>
          </div>
        })}
        {entries.length < row.content!.entries.length && <button type="button" className="link mt-3"
          onClick={() => change(row.content!.entries)}>Restore saved entries</button>}
        {!row.stale && <>
          <label className="field mt-5">Layout for this version
            <select value={template} onChange={event => { setTemplate(Number(event.target.value)); change(entries) }}>
              <option value={0}>ATS default</option>
              {row.template_id && <option value={row.template_id}>Saved template #{row.template_id}</option>}
              {active && active !== row.template_id && <option value={active}>Active template #{active}</option>}
            </select>
          </label>
          <label className="check mt-6"><input type="checkbox" checked={confirmed}
            onChange={e => confirm(e.target.checked)} />I verified every statement against the source facts.</label>
          <button className="primary mt-4 w-full" disabled={!confirmed}>Save version and render PDF</button>
          <p className="subtitle">Runs locally without using Codex quota.</p>
        </>}
      </fieldset>
    </form>
    <section className="min-w-0 rounded-2xl border border-line bg-[#e4ece8] p-3 lg:sticky lg:top-4">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2 px-2">
        <h2 className="font-semibold">{pdf ? 'Saved PDF' : 'Text preview'}</h2>
        {row.files_available && !dirty && <button className="secondary" onClick={() => showPdf(!pdf)}>
          {pdf ? 'Show text' : 'Show PDF'}
        </button>}
      </div>
      {pdf ? <iframe className="h-[72vh] w-full rounded-lg" title="CV PDF preview"
        src={'/api/v1/resumes/' + row.id + '/pdf'} />
        : <Paper language={row.language} data={{ ...preview, sections }} />}
    </section>
  </div>
}

export function Resumes({ job, back, setDirty }: Props) {
  const [language, setLanguage] = useState('en')
  const [layout, setLayout] = useState('')
  const [versions, setVersions] = useState<Summary[]>([])
  const [selected, setSelected] = useState<Version>()
  const [inputs, setInputs] = useState<Inputs>()
  const [parent, setParent] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [dirty, changeDirty] = useState(false)
  const [offset, setOffset] = useState(0)
  const [editorVersion, resetEditor] = useState(0)
  const base = '/jobs/' + job.id
  const path = '/resumes/' + selected?.id
  const active = pending(selected)
  function edit(changed: boolean) { changeDirty(changed); setDirty(changed) }
  async function act(operation: () => Promise<void>) {
    setBusy(true)
    setError('')
    try { await operation() } catch (err) { setError(message(err)) }
    finally { setBusy(false) }
  }
  async function load(id?: string, start = 0) {
    const list = await api<Summary[]>(base + '/resumes?limit=21&offset=' + start)
    const key = id || list[0]?.id
    const row = key ? await api<Version>('/resumes/' + key) : undefined
    setVersions(list)
    setOffset(start)
    setSelected(row)
    resetEditor(value => value + 1)
    setInputs(undefined)
    edit(false)
  }
  useEffect(() => { void act(() => load()) }, [])
  useEffect(() => {
    if (!active) return
    const timer = setTimeout(() => act(() => load(selected?.id)), 1300)
    return () => clearTimeout(timer)
  }, [selected, active])

  function review(regenerate = false) {
    const target = regenerate ? selected!.language : language
    void act(async () => {
      const url = base + '/resume-input?language=' + target + (layout ? '&template_id=' + layout : '')
      setInputs(await api<Inputs>(url))
      setParent(regenerate ? selected!.id : '')
    })
  }
  function post(url: string, body: object) {
    return act(async () => {
      const row = await api<Version>(url, 'POST', body)
      await load(row.id)
    })
  }
  const locked = busy || active || dirty || !!inputs
  return <div className="wrap-anywhere">
    <button className="link mb-5" onClick={() => { if (canLeave(dirty)) { edit(false); back() } }}>← Back to job</button>
    <h1 className="title">Tailor CV</h1>
    <p className="subtitle">{job.title} · {job.employer}</p>
    <section className="panel mt-6">
      <fieldset className="grid items-end gap-3 sm:grid-cols-3" disabled={locked}>
        <label className="field">CV language
          <select value={language} onChange={e => setLanguage(e.target.value)}>
            <option value="en">English</option><option value="es">Spanish</option>
          </select>
        </label>
        <label className="field">Layout for new drafts
          <select value={layout} onChange={e => setLayout(e.target.value)}>
            <option value="">Active template or ATS default</option><option value="0">ATS default</option>
          </select>
        </label>
        <button className="primary" onClick={() => review()}>Review draft input</button>
      </fieldset>
      <p className="subtitle">Use confirmed profile records and the latest assessment when available. Start <code>bash scripts/codex-bridge.sh --live</code> for new drafts.</p>
      {inputs && <div className="record">
        <h2 className="subheading">{parent ? 'Regenerate' : 'Draft'} in {inputs.data.language === 'es' ? 'Spanish' : 'English'}</h2>
        <p className="subtitle">{inputs.evaluation_id ? 'Using requirements from the current assessment.' : 'Using the job description.'}
          {' '}Layout: {inputs.template_id ? 'saved template #' + inputs.template_id : 'ATS default'}.</p>
        {inputs.cached && !parent ? <>
          <p className="subtitle">A matching version already exists. Reuse it without spending quota.</p>
          <button className="primary mt-4" onClick={() => act(() => load(inputs.cached!))}>Open saved CV</button>
        </> : <>
          <p className="subtitle">Only the text below and language go to OpenAI. Review for personal details before using your subscription. Contact fields stay local.</p>
          <div className="my-4 max-h-72 space-y-3 overflow-y-auto rounded-xl bg-white p-4 text-sm whitespace-pre-wrap" tabIndex={0}>
            <p>{inputs.data.description}</p>
            {inputs.data.facts.map(f => <p key={f.id}><strong>{label(f.section)}</strong>{'\n'}{f.text}</p>)}
          </div>
          <button className="primary" disabled={busy} onClick={() => post(parent ? '/resumes/' + parent + '/regenerate' : base + '/resumes',
            { language: inputs.data.language, input_hash: inputs.input_hash, template_id: inputs.template_id ?? 0, confirmed: true })}>
            Send to Codex
          </button>
        </>}
        <button className="secondary ml-2" disabled={busy} onClick={() => setInputs(undefined)}>Discard</button>
      </div>}
      {!!versions.length && <div className="mt-5 flex flex-wrap items-end gap-3 border-t border-line pt-5">
        <label className="field min-w-0 flex-1 basis-64">Version history
          <select disabled={locked} value={selected?.id} onChange={e => act(() => load(e.target.value, offset))}>
            {versions.slice(0, 20).map(v => <option key={v.id} value={v.id}>
              {v.language.toUpperCase()} · {new Date(v.started_at).toLocaleString('en-US', {timeZone:'America/Costa_Rica'})} · {v.approved_at ? 'Approved' : label(v.status)}{v.stale ? ' · Outdated' : ''}
            </option>)}
          </select>
        </label>
        {offset > 0 && <button className="link" disabled={locked} onClick={() => act(() => load(undefined, offset - 20))}>Newer</button>}
        {versions.length > 20 && <button className="link" disabled={locked} onClick={() => act(() => load(undefined, offset + 20))}>Older</button>}
        {selected && !active && <button className="secondary" disabled={locked} onClick={() => review(true)}>Regenerate {selected.language.toUpperCase()}</button>}
        {dirty && <button className="secondary" disabled={busy} onClick={() => act(() => load(selected?.id, offset))}>Discard edits</button>}
      </div>}
      {selected && <p className="subtitle">Job revision {selected.job_content_revision} · Profile revision {selected.profile_revision_id} · {selected.template_id ? 'Template #' + selected.template_id : 'ATS default'}</p>}
      {active && <div className="record flex items-center justify-between">
        <p role="status">{label(selected!.status)}…</p>
        <button className="secondary" disabled={busy} onClick={() => post(path + '/cancel', {})}>Cancel</button>
      </div>}
      {selected?.stale && <p className="notice mt-3">Outdated version. Regenerate from the current job and profile to continue.</p>}
      {selected?.error_code && <p role="alert">{failures[selected.error_code] ?? 'Generation stopped. Check the bridge and try again.'} Previous versions are preserved.</p>}
      {selected?.status === 'succeeded' && !selected.files_available &&
        <p role="alert">Saved files are missing or changed. Review and render a new version to restore them.</p>}
      {selected?.files_available && !dirty && <div className="mt-4 flex flex-wrap items-center gap-3">
        <a className="primary" href={'/api/v1' + path + '/pdf?download=true'}>Download PDF</a>
        <a className="secondary" href={'/api/v1' + path + '/tex'}>Download LaTeX</a>
        {selected.approved_at ? <span className="status">Approved</span> : !selected.stale &&
          <button className="link" disabled={busy} onClick={() => post(path + '/approve', {confirmed:true})}>Approve saved CV</button>}
      </div>}
      {error && <p role="alert">{error}</p>}
    </section>
    {selected?.content && !active && <Editor key={editorVersion} row={selected} busy={busy || !!inputs}
      dirty={dirty} onChange={edit} save={(entries, template_id) => post(path + '/revisions', {confirmed:true, content:{entries}, template_id})} />}
  </div>
}
