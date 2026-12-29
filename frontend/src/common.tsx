import { useEffect } from 'react'
import { type Page, label } from './api'

export function PostingLink({ url, button = false }: { url: string, button?: boolean }) {
  return <a className={button ? 'secondary' : 'link inline-flex items-center gap-1'} href={url}
    target="_blank" rel="noopener noreferrer">Original posting
    <svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.6"
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M6 3H2v11h11v-4M8 8l6-6M9 2h5v5" />
    </svg>
  </a>
}

export function Options({ values }: { values: readonly string[] }) {
  return values.map(value => <option key={value} value={value}>{label(value)}</option>)
}

export function Pagination({ data, change }: { data: Page<unknown>, change: (offset: number) => void }) {
  const { total, limit, offset } = data
  if (total <= limit && !offset) return null
  return <div className="mt-5 flex items-center justify-between gap-2 text-sm">
    <button className="secondary" disabled={!offset} onClick={() => change(Math.max(offset - limit, 0))}>Previous</button>
    {offset + 1}–{Math.min(offset + limit, total)} of {total}
    <button className="secondary" disabled={offset + limit >= total} onClick={() => change(offset + limit)}>Next</button>
  </div>
}

export function useUnsaved(dirty: boolean) {
  useEffect(() => {
    if (!dirty) return
    const warn = (event: BeforeUnloadEvent) => { event.preventDefault() }
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [dirty])
}

export function canLeave(dirty: boolean) {
  return !dirty || window.confirm('Discard your unsaved changes?')
}
