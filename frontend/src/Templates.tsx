import { useEffect, useState, type FormEvent } from 'react'
import { api, localDate, message, type Page } from './api'
import { canLeave, Pagination } from './common'
import type { EditorProps } from './Profile'

const path = '/profile/templates'
type Template = { id: number, name: string, version: number, reviewed_at: string, latex_template: string }
type Versions = Page<Omit<Template, 'latex_template'>> & { active_id: number | null }

export function Templates({ dirty, setDirty }: EditorProps) {
  const [versions, setVersions] = useState<Versions>()
  const [starter, setStarter] = useState('')
  const [current, setCurrent] = useState<Template>()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  async function load(offset = 0) {
    try {
      setVersions(await api<Versions>(path + '?limit=10&offset=' + offset))
    } catch (err) { setError(message(err)) }
  }
  useEffect(() => { void load() }, [])

  async function view(id?: number) {
    if (!canLeave(dirty)) return
    setBusy(true)
    setNotice('')
    setError('')
    try {
      setStarter('')
      setCurrent(id ? await api<Template>(path + '/' + id) : undefined)
      setDirty(false)
    } catch (err) { setError(message(err)) }
    finally { setBusy(false) }
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    setBusy(true)
    setError('')
    try {
      const template = await api<Template>(path, 'POST', {
        name: form.get('name'), latex_template: form.get('latex_template'),
        reviewed: form.has('reviewed'), activate: form.has('activate'),
      })
      setStarter('')
      setCurrent(template)
      setDirty(false)
      setNotice('Version ' + template.version + ' saved.')
      await load()
    } catch (err) { setError(message(err)) }
    finally { setBusy(false) }
  }

  async function activate(id: number) {
    setBusy(true)
    setError('')
    try {
      await api(path + '/' + id + '/activate', 'PATCH', {})
      await load(versions?.offset)
      setNotice('Active template updated.')
    } catch (err) { setError(message(err)) }
    finally { setBusy(false) }
  }

  return <>
    <h1 className="title">CV templates</h1>
    <p className="subtitle">Keep your own reviewed LaTeX source here. Saving creates a new version. The CV editor renders only supported ATS layouts.</p>
    <div className="editor">
      <aside>
        <div className="side">
          <button onClick={() => view()} disabled={busy || (!current && !starter)} aria-pressed={!current && !starter}>+ New template</button>
          <button disabled={busy || !!starter} aria-pressed={!!starter} onClick={async () => {
            if (!canLeave(dirty)) return
            setBusy(true)
            try {
              setStarter((await api<{latex_template: string}>('/resume-template')).latex_template)
              setCurrent(undefined)
              setDirty(false)
              setNotice('')
              setError('')
            } catch (err) { setError(message(err)) }
            finally { setBusy(false) }
          }}>Use ATS starter</button>
          {versions?.items.map(item => <button key={item.id} onClick={() => view(item.id)}
            disabled={busy || item.id === current?.id} aria-pressed={current?.id === item.id}>
            <span className="block text-xs text-muted">Version {item.version}{item.id === versions.active_id && ' · Active'}</span>
            {item.name}
          </button>)}
        </div>
        {versions && <Pagination data={versions} change={load} />}
      </aside>
      <form className="panel" key={current?.id || (starter ? 'starter' : 0)} onSubmit={save} onChange={() => setDirty(true)}>
        <p className="mb-4 text-sm leading-6">Use the ATS starter to change font size (10, 11 or 12pt), margin (0.6–1.0in in 0.1 steps) or paragraph spacing (2–8pt). Keep all other source unchanged. Other templates can be stored for reference.</p>
        {notice && !dirty && <p role="status" className="notice">{notice}</p>}
        {current && <div className="mb-5 flex flex-wrap items-center justify-between gap-2">
          <div><h2 className="subheading">Version {current.version}</h2>
            <p className="subtitle">Reviewed {localDate(current.reviewed_at)}</p></div>
          {versions?.active_id === current.id ? <span className="badge">Active</span> :
            <button type="button" className="secondary" disabled={busy || dirty}
              onClick={() => activate(current.id)}>Make active</button>}
        </div>}
        <fieldset disabled={busy} className="space-y-4" onChange={event => {
          if (event.target instanceof HTMLTextAreaElement) {
            const reviewed = event.currentTarget.querySelector<HTMLInputElement>('input[name=reviewed]')
            if (reviewed) reviewed.checked = false
          }
        }}>
          <label className="field">Template name
            <input name="name" defaultValue={current?.name} required maxLength={300} />
          </label>
          <label className="field">LaTeX source
            <textarea name="latex_template" className="font-mono" rows={15} required
              maxLength={100000} spellCheck={false} defaultValue={current?.latex_template ?? starter} />
          </label>
          <label className="check"><input type="checkbox" name="reviewed" required />I reviewed this source and trust its contents.</label>
          <label className="check"><input type="checkbox" name="activate" defaultChecked />Make the new version active</label>
        </fieldset>
        {error && <p role="alert">{error}</p>}
        <div className="actions"><button className="primary" disabled={busy}>Save new version</button></div>
      </form>
    </div>
  </>
}
