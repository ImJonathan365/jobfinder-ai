import { useEffect, useState, type FormEvent } from 'react'
import { api, label, message } from './api'

type Policy = { enabled: boolean, version: number, threshold: number }
type Review = { id: number, status: string, created_at: string, reasons: string[] }
type View = {
  scope: string, employer_id: number, employer_name: string, reasons: string[],
  global_policy: Policy, employer_policy: Policy, checks: Record<string, string>, history: Review[]
}

export function SubmissionReview({ base, reload, disabled }: {
  base: string, reload: () => Promise<void>, disabled: boolean
}) {
  const path = base + '/submission-review'
  const [view, setView] = useState<View>()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  async function request(method = 'GET', body?: unknown) {
    setBusy(true)
    setError('')
    try {
      const data = await api<View>(path, method, body)
      setView(data)
      if (method === 'POST') await reload()
    } catch (err) { setError(message(err)) }
    finally { setBusy(false) }
  }

  useEffect(() => { void request() }, [path])

  function save(event: FormEvent<HTMLFormElement>, target: 'global' | 'employer', policy: Policy) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    void request('PATCH', {
      target, version: policy.version, employer_id: view!.employer_id,
      enabled: form.has('enabled'), threshold: Number(form.get('threshold') ?? policy.threshold),
    })
  }

  return <section className="panel mt-5">
    <div className="flex flex-wrap items-center justify-between gap-3">
      <h2 className="subheading">Submission review</h2>
      <button className="link" disabled={busy || disabled} onClick={() => request()}>Refresh review</button>
    </div>
    <p className="subtitle">Local review only · Sending is unavailable. No connector is authorized.
      Changing preferences never schedules or sends an application.</p>
    {error && <p role="alert">{error}</p>}
    {view && <fieldset key={view.scope + '-' + view.history[0]?.id} disabled={busy || disabled}>
      <details className="my-4">
        <summary className="cursor-pointer font-semibold">Automatic submission preferences · Global {view.global_policy.enabled ? 'on' : 'off'} · Employer {view.employer_policy.enabled ? 'on' : 'off'}</summary>
        <p className="subtitle">Clear a checkbox and save to revoke permission. Each employer record has its own policy.</p>
        <form className="my-4 flex flex-wrap items-center gap-4" onSubmit={event => save(event, 'global', view.global_policy)}>
          <label className="check"><input type="checkbox" name="enabled" defaultChecked={view.global_policy.enabled} />
            Allow automatic submission globally for opted-in employers</label>
          <button className="secondary">Save global switch</button>
        </form>
        <form className="flex flex-wrap items-end gap-4" onSubmit={event => save(event, 'employer', view.employer_policy)}>
          <label className="check"><input type="checkbox" name="enabled" defaultChecked={view.employer_policy.enabled} />
            I authorize automatic submission for {view.employer_name} (#{view.employer_id})</label>
          <label className="field">Minimum score<input name="threshold" type="number" required min="1" max="100"
            defaultValue={view.employer_policy.threshold} /></label>
          <button className="secondary">Save employer policy</button>
        </form>
      </details>
      <h3 className="font-semibold">Needs attention</h3>
      <ul className="my-3 list-disc space-y-1 pl-5 text-sm">{view.reasons.map(reason => <li key={reason}>{reason}</li>)}</ul>
      <form className="space-y-3 border-t border-line pt-4" onSubmit={event => {
        event.preventDefault()
        void request('POST', { scope: view.scope, confirmed: new FormData(event.currentTarget).getAll('confirmed') })
      }}>
        <p className="subtitle">Confirm only what you have verified. Saving returns a ready record to pending review.
          Prior submission outcomes are preserved.</p>
        {Object.entries(view.checks).map(([id, text]) =>
          <label className="check whitespace-pre-wrap" key={id}><input type="checkbox" name="confirmed" value={id} />{text}</label>)}
        <button className="secondary">Save local review</button>
      </form>
      {view.history.length > 0 && <div aria-live="polite" className="mt-5">
        <h3 className="font-semibold">Recent reviews</h3>
        {view.history.map(row => <details key={row.id} className="mt-2 text-sm">
          <summary className="cursor-pointer">{label(row.status)} · {new Date(row.created_at).toLocaleString('en-US',
            { timeZone: 'America/Costa_Rica' })}</summary>
          {row.reasons.map(reason => <p key={reason}>{reason}</p>)}
        </details>)}
      </div>}
    </fieldset>}
  </section>
}
