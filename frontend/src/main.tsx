import { Sources } from './Sources'
import { Discovery } from './Discovery'
import { Applications } from './Applications'
import { Jobs } from './Jobs'
import { Profile } from './Profile'
import { Templates } from './Templates'
import { canLeave, useUnsaved } from './common'
import { useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { checkHealth, type Health } from './health'
import { Landscape } from './Landscape'
import './style.css'

const icons = {
  bag: <><rect x="2" y="7" width="20" height="14" rx="3" /><path d="M8 7V5q0-2 2-2h4q2 0 2 2v2M2 12q10 4 20 0M12 13v3" /></>,
  lock: <><rect x="5" y="10" width="14" height="11" rx="2" /><path d="M8 10V7a4 4 0 0 1 8 0v3m-4 5v1" /></>,
  refresh: <path d="M20 10a8 8 0 1 0-1 7M20 4v6h-6" />,
  server: <><rect x="3" y="4" width="18" height="7" rx="2"/><rect x="3" y="13" width="18" height="7" rx="2"/><path d="M7 7.5h1M7 16.5h1"/></>,
  database: <><ellipse cx="12" cy="5" rx="8" ry="3" /><path d="M4 5v14a8 3 0 0 0 16 0V5M4 12a8 3 0 0 0 16 0"/></>,
  pin: <><path d="M20 10q0 5-8 12-8-7-8-12a8 8 0 1 1 16 0"/><circle cx="12" cy="10" r="2.5"/></>,
  check: <path d="m5 12 4 4 10-10" />,
  alert: <path d="M12 5v9m0 4v1" />,
}

function Icon({ name, size = 20 }: { name: keyof typeof icons, size?: number }) {
  return (
    <svg aria-hidden="true" width={size} height={size} viewBox="0 0 24 24"
      fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      {icons[name]}
    </svg>
  )
}

function Service({ database = false, ok }: { database?: boolean, ok?: boolean }) {
  return (
    <li className="flex items-center gap-3 px-4 py-6 sm:gap-5 sm:px-8">
      <span className="grid size-11 shrink-0 place-items-center rounded-xl bg-[#edf5f0] text-[#176551]">
        <Icon name={database ? 'database' : 'server'} size={23} />
      </span>
      <div className="grow">
        <h3 className="font-semibold">{database ? 'Database' : 'Application'}</h3>
        <p className="text-sm text-muted">{database ? 'PostgreSQL · Schema check' : 'FastAPI · Web server'}</p>
      </div>
      <span className="badge" data-state={ok === undefined ? 'waiting' : ok ? 'ok' : 'error'}>
        {ok !== undefined && <Icon name={ok ? 'check' : 'alert'} size={16} />}
        {ok === undefined ? 'Checking' : ok ? database ? 'Ready' : 'Online' : database ? 'Unverified' : 'Offline'}
      </span>
    </li>
  )
}

const localTime = new Intl.DateTimeFormat('en-US', {
  timeZone: 'America/Costa_Rica', timeStyle: 'medium',
})

function Status() {
  const [health, setHealth] = useState<Health>()
  const [checking, setChecking] = useState(true)

  async function refresh() {
    setChecking(true)
    setHealth(await checkHealth())
    setChecking(false)
  }

  useEffect(() => { void refresh() }, [])
  const ready = health?.live && health.ready

  return (
    <>
      <main className="page py-7 sm:py-12">
        <section className="hero" aria-live="polite">
          <Landscape />
          <div className="relative">
            <div className="flex items-center gap-2 text-xs font-bold tracking-[.14em] uppercase">
              <Icon name="pin" size={16} /> Costa Rica
            </div>
            <h1 className="mt-5 mb-3 text-4xl font-semibold tracking-[-.045em] sm:text-5xl">
              {!health ? 'Checking system' : ready ? 'System ready' : 'Check required'}
            </h1>
            <p className="max-w-xs text-base text-[#385951]">
              {!health ? 'Connecting to your local workspace.' : ready ? 'Your local workspace is up and running.'
                : !health.live ? 'The application is unreachable. Check Docker and try again.'
                  : 'Check the database connection and migration status, then try again.'}
            </p>
          </div>
        </section>
        <section className="mt-7 overflow-hidden rounded-3xl border border-line bg-white shadow-xs" aria-busy={checking}>
          <div className="flex items-center justify-between gap-3 border-b border-line px-4 py-5 sm:px-8 sm:py-6">
            <div>
              <h2 className="text-xl font-semibold tracking-tight">Service status</h2>
              <p className="mt-1 text-sm text-muted">
                {health ? 'Last checked ' + localTime.format(health.checkedAt) : 'Checking services'}
              </p>
            </div>
            <button onClick={refresh} disabled={checking}
              className="flex cursor-pointer items-center gap-2 rounded-xl bg-forest px-4 py-3 text-sm font-semibold text-white hover:bg-[#095241] focus-visible:outline-2 focus-visible:outline-offset-4 disabled:opacity-70">
              <span className={checking ? 'motion-safe:animate-spin' : ''}><Icon name="refresh" size={17}/></span>
              Refresh
            </button>
          </div>
          <ul className="divide-y divide-line">
            <Service ok={health?.live} />
            <Service database ok={health?.ready} />
          </ul>
        </section>
      </main>
    </>
  )
}

const tabs = ['Jobs', 'Discover', 'Sources', 'Applications', 'Profile', 'CV templates', 'System status'] as const
type Tab = typeof tabs[number]

function App() {
  const [tab, setTab] = useState<Tab>('Jobs')
  const [dirty, setDirty] = useState(false)
  useUnsaved(dirty)
  useEffect(() => { document.title = tab + ' | JobFinder AI' }, [tab])

  function navigate(next: Tab) {
    if (tab === next || !canLeave(dirty)) return
    setDirty(false)
    setTab(next)
    window.scrollTo(0, 0)
  }

  return <>
    <header className="border-b border-line bg-white">
      <div className="page flex flex-wrap items-center justify-between gap-x-8">
        <div className="flex h-18 items-center gap-3 text-xl font-bold tracking-tight">
          <span className="grid size-10 place-items-center rounded-xl bg-forest text-white">
            <Icon name="bag" size={24} />
          </span>
          JobFinder AI
        </div>
        <nav className="order-last grid w-full grid-cols-3 gap-x-2 sm:flex sm:justify-between lg:order-none lg:w-auto lg:gap-5">
          {tabs.map(item => <button key={item} aria-current={item === tab ? 'page' : undefined}
            onClick={() => navigate(item)}>{item}</button>)}
        </nav>
        <span className="flex items-center gap-2 text-sm font-medium text-muted">
          <Icon name="lock" size={16} /> Local app
        </span>
      </div>
    </header>
    {tab === 'System status' ? <Status /> : <main className="page py-7 sm:py-10">
      {tab === 'Jobs' && <Jobs setDirty={setDirty} />}
      {tab === 'Applications' && <Applications setDirty={setDirty} />}
      {tab === 'Discover' && <Discovery sources={() => navigate('Sources')} />}
      {tab === 'Sources' && <Sources />}
      {tab === 'Profile' && <Profile dirty={dirty} setDirty={setDirty} />}
      {tab === 'CV templates' && <Templates dirty={dirty} setDirty={setDirty} />}
    </main>}
  </>
}

createRoot(document.getElementById('root')!).render(<App />)
