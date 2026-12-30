import { useEffect, useState, type FormEvent } from 'react'
import { api, label, message, type Page } from './api'
import { catalog } from './catalog'
import { Options, Pagination } from './common'

const hosts = { greenhouse: 'job-boards.greenhouse.io', lever: 'jobs.lever.co', ashby: 'jobs.ashbyhq.com' }

type Board = {
  connector_type: keyof typeof hosts, lever_location: string | null,
  id: number, employer: string, board_token: string, enabled: boolean,
  access_status: string, last_error: string | null, retry_after: string | null,
  last_success_at: string | null, last_search_at: string | null,
  last_search_status: string | null, found: number | null, matched: number | null,
}

export function when(value: string) {
  return new Date(value).toLocaleString('en-US', {
    timeZone: 'America/Costa_Rica', dateStyle: 'medium', timeStyle: 'short',
  })
}

export function reason(code: string) {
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

const manual = [
  ['Agencia Nacional de Empleo', 'Brete / ANE', 'https://www.brete.cr/'],
  ['Dirección General de Servicio Civil', 'Civil Service', 'https://www.dgsc.go.cr/ingreso.html'],
  ['Dirección General de Servicio Civil', 'PIEP', 'https://piep.dgsc.go.cr/PuestosVacantes'],
  ['Universidad de Costa Rica', 'External competitions', 'https://rh.ucr.ac.cr/concursos-externos/'],
  ['Grupo ICE', 'Careers', 'https://empleos.grupoice.com/'],
  ['Edify', 'Careers', 'https://edify.cr/es/carrera-profesional/vacantes/'],
  ['Akurey', 'Careers', 'https://www.akurey.com/careers/'],
  ['FusionHit', 'Careers', 'https://fusionhit.com/careers/'],
  ['Indeed', 'Costa Rica', 'https://cr.indeed.com/'],
  ['Computrabajo', 'Costa Rica', 'https://cr.computrabajo.com/'],
  ['Google', 'Job search', 'https://www.google.com/search?q=jobs+in+Costa+Rica'],
]

function official(board: Board) {
  return catalog.find(entry => entry.kind === board.connector_type &&
    entry.token.toLowerCase() === board.board_token.toLowerCase())?.url ??
    'https://' + hosts[board.connector_type] + '/' + encodeURIComponent(board.board_token)
}

export function Sources() {
  return <>
    <h1 className="title">Sources</h1>
    <p className="subtitle mb-5">Manage automatic searches or open a portal to look for jobs yourself.</p>
    <Boards />
    <section className="panel mt-5">
      <h2 className="subheading">Manual sources</h2>
      <p className="subtitle">Link only · No automatic reads or counts. Check terms and eligibility on each site.
        For PIEP, confirm an external competition. Import permitted original listings in Jobs.</p>
      <div className="mt-4 grid gap-x-6 sm:grid-cols-2">
        {manual.map(([name, platform, url]) =>
          <a key={url} className="link border-t border-line py-3" target="_blank" rel="noopener noreferrer" href={url}>
            {name} · {platform}
          </a>)}
      </div>
    </section>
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
    <h2 className="subheading">Automatic sources</h2>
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
    <div className="my-4 flex items-center justify-between">
      <h3 className="font-semibold">Registered boards {page && '· ' + page.total}</h3>
      <button className="link" disabled={busy} onClick={() => load(page?.offset)}>Refresh</button>
    </div>
    {page?.items.map(board => <article key={board.id} className="border-t border-line py-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="min-w-0 wrap-anywhere">
          <h3><a className="link" href={official(board)} target="_blank" rel="noopener noreferrer">{board.employer}</a></h3>
          <p className="text-sm text-muted">{label(board.connector_type)} · {board.board_token}{board.lever_location && ' · ' + board.lever_location} · {label(board.access_status)} · {board.enabled ? 'Enabled' : 'Disabled'}</p>
        </div>
        {board.access_status === 'verified' && <button disabled={busy} className="secondary"
          onClick={() => update('/' + board.id, 'PATCH', { enabled: !board.enabled })}>
          {board.enabled ? 'Disable' : 'Enable'}
        </button>}
      </div>
      <p className="subtitle">{board.last_search_at
        ? 'Last search · ' + when(board.last_search_at) + ' · ' + label(board.last_search_status ?? 'unknown') +
          (board.found === null ? '' : ' · ' + board.matched + ' matched out of ' + board.found + ' read')
        : 'No searches yet'}</p>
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
  </section>
}
