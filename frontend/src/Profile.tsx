import { useEffect, useState, type FormEvent } from 'react'
import { api, label, localDate, message, modes } from './api'
import { canLeave, Options } from './common'

type Field = [name: string, caption: string, kind?: 'notes' | 'email' | 'url' | 'list' | 'modes' | 'required' | string[]]
type Section = { name: string, add?: string, fields: Field[] }
const sections: Section[] = [
  { name: 'contact', fields: [
    ['full_name', 'Full name'], ['email', 'Email', 'email'], ['phone', 'Phone'],
    ['location', 'Location'], ['website', 'Website (HTTPS)', 'url'],
  ] },
  { name: 'summary', fields: [['text', 'Professional summary', 'notes']] },
  { name: 'experience', add: 'experience', fields: [
    ['role', 'Role', 'required'], ['employer', 'Employer', 'required'], ['dates', 'Dates'],
    ['highlights', 'Responsibilities and achievements', 'notes'],
  ] },
  { name: 'education', add: 'education', fields: [
    ['institution', 'Institution', 'required'], ['program', 'Program', 'required'],
    ['status', 'Graduation status', ['unknown', 'in_progress', 'graduated', 'incomplete']], ['dates', 'Dates'],
  ] },
  { name: 'certifications', add: 'certification', fields: [
    ['name', 'Certification', 'required'], ['issuer', 'Issuer'],
    ['status', 'Status', ['unknown', 'planned', 'earned']], ['date', 'Date'],
  ] },
  { name: 'skills', add: 'skill', fields: [
    ['name', 'Skill', 'required'], ['evidence', 'Evidence', 'notes'],
  ] },
  { name: 'projects', add: 'project', fields: [
    ['name', 'Project', 'required'], ['repository_url', 'Repository URL (HTTPS)', 'url'],
    ['evidence', 'Description and evidence', 'notes'],
  ] },
  { name: 'languages', add: 'language', fields: [
    ['name', 'Language', 'required'], ['level', 'Proficiency level', 'required'],
  ] },
  { name: 'preferences', fields: [
    ['country', 'Country', 'required'], ['locations', 'Locations', 'list'],
    ['target_roles', 'Target roles', 'list'], ['keywords', 'Keywords', 'list'],
    ['seniority', 'Seniority levels', 'list'], ['employers', 'Companies and institutions', 'list'],
    ['exclusions', 'Exclusions', 'list'], ['salary', 'Salary preference (optional)'],
    ['work_modes', 'Work modes', 'modes'],
  ] },
]

type Fact = { id: string, confirmed_at: string | null, [key: string]: string | string[] | null }
type Snapshot = { version: number, data: Record<string, Fact | Fact[]> }
export type EditorProps = { dirty: boolean, setDirty: (value: boolean) => void }

function InputField({ field, fact }: { field: Field, fact: Fact }) {
  const [name, caption, kind] = field
  const key = fact.id + '.' + name
  const value = fact[name] ?? ''
  if (kind === 'modes') return <fieldset className="sm:col-span-2">
    <legend className="mb-2 text-sm font-medium">{caption}</legend>
    <div className="flex flex-wrap gap-4">{modes.map(mode => <label className="check" key={mode}>
      <input name={key} type="checkbox" value={mode} defaultChecked={value.includes(mode)} />
      {label(mode)}
    </label>)}</div>
  </fieldset>
  return <label className={'field ' + (kind === 'notes' ? 'sm:col-span-2' : '')}>
    {caption}{kind === 'required' && ' *'}
    {Array.isArray(kind) ?
      <select name={key} defaultValue={value || 'unknown'}><Options values={kind} /></select>
      : kind === 'notes' ?
        <textarea name={key} rows={5} maxLength={10000} defaultValue={value} />
        : <input type={kind === 'url' || kind === 'email' ? kind : 'text'} name={key}
          required={kind === 'required'} maxLength={kind === 'url' ? 2048 : kind === 'list' ? 10000 : 300}
          defaultValue={Array.isArray(value) ? value.join(', ') : value} />}
  </label>
}

function SectionForm({ section, snapshot, saved, setDirty }: {
  section: Section, snapshot: Snapshot, saved: (profile: Snapshot) => void,
  setDirty: (value: boolean) => void,
}) {
  const original = snapshot.data[section.name]
  const [records, setRecords] = useState(Array.isArray(original) ? original : [original])
  const [edited, setEdited] = useState(new Set<string>())
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  function add() {
    setRecords([...records, { id: crypto.randomUUID(), confirmed_at: null }])
    setDirty(true)
  }
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const confirm_ids = records.filter(row => form.has(row.id + '.confirm')).map(row => row.id)
    const updated = records.map(row => {
      const fact = { ...row }
      for (const [name, , kind] of section.fields) {
        const key = row.id + '.' + name
        const value = String(form.get(key) ?? '')
        fact[name] = kind === 'modes' ? form.getAll(key).map(String)
          : kind === 'list' ? value.split(',').map(item => item.trim()).filter(Boolean) : value
      }
      return fact
    })
    const data = { ...snapshot.data, [section.name]: section.add ? updated : updated[0] }
    setBusy(true)
    try {
      saved(await api<Snapshot>('/profile', 'PUT', { data, version: snapshot.version, confirm_ids }))
    } catch (err) { setError(message(err)) }
    finally { setBusy(false) }
  }

  return <form onSubmit={save} onChange={() => setDirty(true)}>
    <fieldset disabled={busy}>
      <h2 className="subheading">{label(section.name)}</h2>
      {section.name === 'preferences' && <p className="subtitle">Separate multiple entries with commas. Include the currency and pay period for salary.</p>}
      {!records.length && <p className="subtitle">No records yet. Add only information you can support.</p>}
      {records.map((fact, index) => <section className={section.add ? 'record' : 'mt-5'} key={fact.id}>
        {section.add && <div className="mb-4 flex items-center justify-between">
          <h3 className="font-medium">{label(section.add)} {index + 1}</h3>
          <button type="button" className="link" onClick={() => {
            setRecords(records.filter(row => row.id !== fact.id))
            setDirty(true)
          }}>Remove</button>
        </div>}
        <div className="fields" onChange={event => {
          const checkbox = event.currentTarget.parentElement?.querySelector<HTMLInputElement>('input[name$=".confirm"]')
          if (checkbox) checkbox.checked = false
          setEdited(prev => new Set(prev).add(fact.id))
        }}>
          {section.fields.map(field => <InputField key={field[0]} field={field} fact={fact} />)}
        </div>
        {section.name !== 'preferences' && <div className="mt-4 text-sm text-muted">
          {fact.confirmed_at && !edited.has(fact.id) ? 'Confirmed ' + localDate(fact.confirmed_at) :
            <label className="check"><input type="checkbox" name={fact.id + '.confirm'} />
              I confirm this information is accurate</label>}
        </div>}
      </section>)}
      {section.add && <button className="secondary mt-5" type="button" onClick={add}>+ Add {section.add}</button>}
      {error && <p role="alert">{error}</p>}
      <div className="actions">
        <button className="primary">{busy ? 'Saving…' : 'Save profile'}</button>
      </div>
    </fieldset>
  </form>
}

export function Profile({ dirty, setDirty }: EditorProps) {
  const [snapshot, setSnapshot] = useState<Snapshot>()
  const [section, setSection] = useState(sections[0])
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  useEffect(() => {
    api<Snapshot>('/profile').then(setSnapshot).catch(err => setError(message(err)))
  }, [])
  return <>
    <h1 className="title">Professional profile</h1>
    <p className="subtitle">Save one section at a time. Editing confirmed information clears its confirmation.</p>
    {error && <p role="alert">{error}</p>}
    {snapshot ? <div className="editor">
      <aside className="side">{sections.map(item => <button key={item.name}
        aria-pressed={section === item} onClick={() => {
          if (item === section || !canLeave(dirty)) return
          setSection(item)
          setDirty(false)
          setNotice('')
        }}>{label(item.name)}</button>)}</aside>
      <div className="panel">
        <div className="mb-4 flex justify-between text-xs font-semibold tracking-wide text-muted uppercase">
          <span>Revision {snapshot.version}</span>{dirty && <span>Unsaved changes</span>}
        </div>
        {notice && !dirty && <p role="status" className="notice">{notice}</p>}
        <SectionForm key={section.name + snapshot.version} section={section} snapshot={snapshot}
          setDirty={setDirty} saved={value => {
            setSnapshot(value)
            setDirty(false)
            setNotice(value.version === snapshot.version ? 'No changes to save.' : 'Profile saved.')
          }} />
      </div>
    </div> : !error && <p className="mt-6">Loading profile…</p>}
  </>
}
