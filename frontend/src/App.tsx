import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import {
  ArrowRight,
  ArrowUpRight,
  Check,
  ChevronRight,
  ChevronsLeft,
  ChevronsRight,
  FileCheck2,
  Globe2,
  Info,
  Layers3,
  LoaderCircle,
  Menu,
  Newspaper,
  Radio,
  RefreshCw,
  Search,
  ShieldCheck,
  Sparkles,
  X,
} from 'lucide-react'
import { m, useReducedMotion } from 'motion/react'
import { api, ApiError } from './api'
import CollectionPanel, { DEFAULT_LIMITS, validLimits } from './components/CollectionPanel'
import { HeroLens, LensMark } from './components/Brand'
import StoryCard from './components/StoryCard'
import AnimatedNumber from './components/AnimatedNumber'
import type { Article, Batch, Event, Platform } from './types'
const Results = lazy(() => import('./components/Results'))
const titleCase = (value: string) =>
  value === 'tech' ? 'Technology' : value.charAt(0).toUpperCase() + value.slice(1)

function ErrorNotice({ error, retry }: { error: Error | null; retry?: () => void }) {
  if (!error) return null
  return (
    <div className="error-notice" role="alert">
      <Info size={18} />
      <div>
        <strong>{error.message}</strong>
        {error instanceof ApiError && error.requestId && <small>Request ID: {error.requestId}</small>}
      </div>
      {retry && (
        <button className="text-button" onClick={retry}>
          Try again
        </button>
      )}
    </div>
  )
}

export default function App() {
  const [tab, setTab] = useState<'latest' | 'reviewed'>('latest')
  const [category, setCategory] = useState('india')
  const [categories, setCategories] = useState<string[]>([])
  const [articles, setArticles] = useState<Article[]>([])
  const [events, setEvents] = useState<Event[]>([])
  const [search, setSearch] = useState('')
  const [selected, setSelected] = useState<Event | null>(null)
  const [sources, setSources] = useState<Platform[]>(['youtube', 'bluesky'])
  const [limits, setLimits] = useState(DEFAULT_LIMITS)
  const [batch, setBatch] = useState<Batch | null>(null)
  const [collectionId, setCollectionId] = useState<string>()
  const [newsLoading, setNewsLoading] = useState(true)
  const [eventsLoading, setEventsLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [ready, setReady] = useState<'checking' | 'ready' | 'unavailable'>('checking')
  const [newsError, setNewsError] = useState<Error | null>(null)
  const [eventsError, setEventsError] = useState<Error | null>(null)
  const [configError, setConfigError] = useState<Error | null>(null)
  const [collectError, setCollectError] = useState<Error | null>(null)
  const [refresh, setRefresh] = useState(0)
  const [collapsed, setCollapsed] = useState(false)
  const [mobileNav, setMobileNav] = useState(false)
  const reduced = useReducedMotion()
  const [guide, setGuide] = useState(false)
  const inFlight = useRef(false)
  const resultRef = useRef<HTMLDivElement>(null)
  const dialogRef = useRef<HTMLDialogElement>(null)

  useEffect(() => {
    const controller = new AbortController()
    setReady('checking')
    setEventsLoading(true)
    setEventsError(null)
    setConfigError(null)
    api
      .ready(controller.signal)
      .then(() => {
        if (!controller.signal.aborted) setReady('ready')
      })
      .catch(() => {
        if (!controller.signal.aborted) setReady('unavailable')
      })
    api
      .categories(controller.signal)
      .then((data) => {
        if (!controller.signal.aborted) setCategories(data.categories)
      })
      .catch((error) => {
        if (!controller.signal.aborted) setConfigError(error)
      })
    api
      .events(controller.signal)
      .then((data) => {
        if (!controller.signal.aborted) setEvents(data.events)
      })
      .catch((error) => {
        if (!controller.signal.aborted) {
          setEvents([])
          setEventsError(error)
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setEventsLoading(false)
      })
    return () => controller.abort()
  }, [refresh])

  useEffect(() => {
    const controller = new AbortController()
    setNewsLoading(true)
    setNewsError(null)
    setArticles([])
    api
      .news(category, controller.signal)
      .then((data) => {
        if (!controller.signal.aborted) setArticles(data.articles)
      })
      .catch((error) => {
        if (!controller.signal.aborted) setNewsError(error)
      })
      .finally(() => {
        if (!controller.signal.aborted) setNewsLoading(false)
      })
    return () => controller.abort()
  }, [category, refresh])

  useEffect(() => {
    if (guide) dialogRef.current?.showModal()
    else dialogRef.current?.close()
  }, [guide])

  useEffect(() => {
    if (!mobileNav) return
    const previous = document.activeElement as HTMLElement | null
    const nav = document.querySelector<HTMLElement>('.sidebar')!
    const focusable = () =>
      Array.from(nav.querySelectorAll<HTMLElement>('a[href],button:not(:disabled)')).filter(
        (el) => el.getClientRects().length > 0,
      )
    focusable()[0]?.focus()
    const keydown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        event.preventDefault()
        setMobileNav(false)
      }
      if (event.key !== 'Tab') return
      const items = focusable(),
        first = items[0],
        last = items[items.length - 1]
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault()
        last?.focus()
      }
      if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault()
        first?.focus()
      }
    }
    const media = window.matchMedia('(min-width: 601px)')
    const resize = () => {
      if (media.matches) setMobileNav(false)
    }
    document.addEventListener('keydown', keydown)
    media.addEventListener('change', resize)
    return () => {
      document.removeEventListener('keydown', keydown)
      media.removeEventListener('change', resize)
      previous?.focus()
    }
  }, [mobileNav])

  function choose(event: Event) {
    if (inFlight.current) return
    setSelected(event)
    setBatch(null)
    setCollectionId(undefined)
    setCollectError(null)
  }

  async function collect() {
    if (!selected || !sources.length || !validLimits(limits) || inFlight.current) return
    inFlight.current = true
    setBusy(true)
    setBatch(null)
    setCollectionId(undefined)
    setCollectError(null)
    try {
      const data = await api.collect({ event_id: selected.event_id, sources, limits }, setCollectionId)
      setBatch(data)
      setTimeout(
        () =>
          resultRef.current?.scrollIntoView({
            behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth',
            block: 'start',
          }),
        100,
      )
    } catch (error) {
      setCollectError(error as Error)
    } finally {
      inFlight.current = false
      setBusy(false)
    }
  }

  const query = search.trim().toLowerCase()
  const visibleArticles = articles.filter((a) => a.title.toLowerCase().includes(query))
  const visibleEvents = events.filter((e) => e.title.toLowerCase().includes(query))

  function openReviewed() {
    setTab('reviewed')
    setSearch('')
    setMobileNav(false)
    document
      .getElementById('discovery-title')
      ?.scrollIntoView({ behavior: reduced ? 'instant' : 'smooth', block: 'start' })
  }
  return (
    <div className={`app-shell ${collapsed ? 'nav-collapsed' : ''} ${mobileNav ? 'mobile-nav-open' : ''}`}>
      <a className="skip-link" href="#main">
        Skip to content
      </a>
      {mobileNav && (
        <button
          className="navigation-backdrop"
          aria-label="Close navigation"
          onClick={() => setMobileNav(false)}
        />
      )}
      <aside
        className="sidebar"
        aria-label="Workspace navigation"
        role={mobileNav ? 'dialog' : undefined}
        aria-modal={mobileNav ? true : undefined}
      >
        <a className="brand" href="#main" aria-label="MediaLens home" onClick={() => setMobileNav(false)}>
          <span className="brand-mark">
            <LensMark />
          </span>
          <span className="wordmark">
            MediaLens<span>.</span>
          </span>
        </a>
        <button
          className="mobile-close icon-button"
          aria-label="Close navigation menu"
          onClick={() => setMobileNav(false)}
        >
          <X size={20} />
        </button>
        <div className="workspace-label">
          <span className="workspace-icon">
            <Layers3 size={17} />
          </span>
          <span>
            Research workspace<small>Beyond the headlines.</small>
          </span>
        </div>
        <div className="nav-label">YOUR WORKSPACE</div>
        <nav aria-label="Main navigation">
          <button
            className={tab === 'latest' ? 'active' : ''}
            aria-label="News desk"
            title="News desk"
            onClick={() => {
              setTab('latest')
              setSearch('')
              setMobileNav(false)
            }}
          >
            <Newspaper size={20} />
            <span className="nav-label-text">News desk</span>
            <ChevronRight className="nav-chevron" size={15} />
          </button>
          <button
            className={tab === 'reviewed' ? 'active' : ''}
            aria-label="Reviewed events"
            title="Reviewed events"
            onClick={openReviewed}
          >
            <FileCheck2 size={20} />
            <span className="nav-label-text">Reviewed events</span>
            <span className="nav-count">{eventsLoading ? '…' : events.length}</span>
          </button>
          {batch && (
            <button
              aria-label="View collected reactions"
              title="View collected reactions"
              onClick={() => {
                setMobileNav(false)
                resultRef.current?.scrollIntoView({
                  behavior: reduced ? 'instant' : 'smooth',
                  block: 'start',
                })
              }}
            >
              <Radio size={20} />
              <span className="nav-label-text">Collection results</span>
            </button>
          )}
        </nav>
        <div className="sidebar-note">
          <span className="note-icon">
            <ShieldCheck size={22} />
          </span>
          <h3>
            A little context.
            <br />A clearer picture.
          </h3>
          <p>Every reaction keeps its source, evidence and review flags.</p>
          <button
            onClick={() => {
              setGuide(true)
              setMobileNav(false)
            }}
            title="How quality works"
          >
            How quality works <ArrowUpRight size={15} />
          </button>
        </div>
        <button
          className="collapse-nav"
          aria-label={collapsed ? 'Expand navigation' : 'Collapse navigation'}
          onClick={() => setCollapsed((v) => !v)}
        >
          {collapsed ? <ChevronsRight size={18} /> : <ChevronsLeft size={18} />}
          <span>Collapse sidebar</span>
        </button>
        <div className="sidebar-bottom">
          <span className="workspace-avatar">
            <LensMark />
          </span>
          <span>
            MediaLens<small>Local research workspace</small>
          </span>
          <span className="local-dot" />
        </div>
      </aside>
      <div className="main-shell">
        <header className="topbar">
          <div className="topbar-path">
            <button
              className="mobile-menu icon-button"
              aria-label="Open navigation"
              onClick={() => setMobileNav(true)}
            >
              <Menu size={21} />
            </button>
            <span className="breadcrumb-root">Workspace</span>
            <ChevronRight size={14} />
            <strong>{tab === 'latest' ? 'News desk' : 'Reviewed events'}</strong>
          </div>
          <div className="topbar-right">
            <span className="workspace-mode">
              <span /> Research mode
            </span>
            <span className={`connection ${ready}`}>
              <i />
              {ready === 'checking'
                ? 'Checking API'
                : ready === 'ready'
                  ? 'API ready'
                  : 'API needs attention'}
            </span>
            <span className="header-avatar" aria-label="Local workspace">
              ML
            </span>
          </div>
        </header>
        <main id="main">
          <div className="page-heading">
            <div>
              <span className="eyebrow">A FRESH PERSPECTIVE</span>
              <h1>
                News & reactions<span>.</span>
              </h1>
            </div>
            <button
              className="secondary refresh-button"
              onClick={() => setRefresh((v) => v + 1)}
              disabled={newsLoading || eventsLoading}
            >
              <RefreshCw size={16} className={newsLoading || eventsLoading ? 'spin' : ''} /> Refresh news
            </button>
          </div>
          <section className="overview-bento" aria-label="Workspace overview">
            <m.div
              className="hero-card"
              initial={reduced ? false : { opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.4 }}
            >
              <div className="hero-copy">
                <span className="hero-kicker">
                  <Sparkles size={14} /> MEDIA INTELLIGENCE, IN FOCUS
                </span>
                <h2>
                  Beyond the
                  <br />
                  headlines<span>.</span>
                </h2>
                <p>
                  Discover stories. Explore reactions.
                  <br />
                  Understand sentiment.
                </p>
                <button className="lime-button" onClick={openReviewed}>
                  Explore reviewed events <ArrowUpRight size={18} />
                </button>
              </div>
              <HeroLens />
              <div className="hero-foot">
                ORIGINAL SOURCES. TRANSPARENT CONTEXT.<span>01 — EXPLORE</span>
              </div>
            </m.div>
            <div className="overview-side">
              <div className="focus-card">
                <div>
                  <span className="eyebrow">IN YOUR FOCUS</span>
                  <span className="focus-icon">
                    <Radio size={17} />
                  </span>
                </div>
                <h3>{selected ? selected.title : 'Your next story starts here.'}</h3>
                <p>
                  {selected
                    ? 'Event profile reviewed. Ready to explore public responses.'
                    : 'Choose a reviewed event to bring the conversation into focus.'}
                </p>
                {selected ? (
                  <span className="focus-tag">
                    <ShieldCheck size={13} /> Profile v{selected.profile_version}
                  </span>
                ) : (
                  <button onClick={openReviewed}>
                    Find an event <ArrowRight size={15} />
                  </button>
                )}
              </div>
              <div className="overview-stats">
                <div className="overview-stat lime-stat">
                  <Newspaper size={18} />
                  <strong>
                    <AnimatedNumber value={newsLoading || newsError ? null : articles.length} />
                  </strong>
                  <span>Headlines loaded</span>
                  <small>Current category</small>
                </div>
                <div className="overview-stat lavender-stat">
                  <ShieldCheck size={18} />
                  <strong>
                    <AnimatedNumber value={eventsLoading || eventsError ? null : events.length} />
                  </strong>
                  <span>Reviewed events</span>
                  <small>Available profiles</small>
                </div>
              </div>
            </div>
          </section>
          <ErrorNotice error={configError} retry={() => setRefresh((v) => v + 1)} />
          <div className="workspace-grid">
            <section className="discovery" aria-labelledby="discovery-title">
              <div className="section-title discovery-title-row">
                <div>
                  <span className="eyebrow">THE NEWS DESK</span>
                  <h2 id="discovery-title">
                    {tab === 'latest' ? 'Stories worth a closer look.' : 'Ready for a closer look.'}
                  </h2>
                </div>
                <span className="section-index">01 / DISCOVER</span>
              </div>
              <div
                className="discovery-tabs"
                role="tablist"
                aria-label="Story discovery"
                onKeyDown={(e) => {
                  if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(e.key)) return
                  e.preventDefault()
                  const next =
                    e.key === 'Home'
                      ? 'latest'
                      : e.key === 'End'
                        ? 'reviewed'
                        : tab === 'latest'
                          ? 'reviewed'
                          : 'latest'
                  setTab(next)
                  setSearch('')
                  document.getElementById(`${next}-tab`)?.focus()
                }}
              >
                <button
                  role="tab"
                  id="latest-tab"
                  tabIndex={tab === 'latest' ? 0 : -1}
                  aria-controls="discovery-content"
                  aria-selected={tab === 'latest'}
                  onClick={() => {
                    setTab('latest')
                    setSearch('')
                  }}
                >
                  <Globe2 size={17} /> Latest headlines{' '}
                  <span className="count-pill">{newsLoading ? '…' : articles.length}</span>
                </button>
                <button
                  role="tab"
                  id="reviewed-tab"
                  tabIndex={tab === 'reviewed' ? 0 : -1}
                  aria-controls="discovery-content"
                  aria-selected={tab === 'reviewed'}
                  onClick={() => {
                    setTab('reviewed')
                    setSearch('')
                  }}
                >
                  <ShieldCheck size={17} /> Reviewed events{' '}
                  <span className="count-pill">{eventsLoading ? '…' : events.length}</span>
                </button>
              </div>
              <div
                id="discovery-content"
                role="tabpanel"
                aria-labelledby={tab === 'latest' ? 'latest-tab' : 'reviewed-tab'}
              >
                {tab === 'latest' && (
                  <div className="category-list" aria-label="News category">
                    {categories.map((value) => (
                      <button
                        key={value}
                        aria-pressed={category === value}
                        className={category === value ? 'active' : ''}
                        onClick={() => {
                          setCategory(value)
                          setSearch('')
                        }}
                      >
                        {titleCase(value)}
                      </button>
                    ))}
                  </div>
                )}
                <div className="story-list-heading">
                  <p>
                    {tab === 'latest'
                      ? `${titleCase(category)} · The Times of India`
                      : 'Server-reviewed profiles · may be older than today’s news'}
                  </p>
                </div>
                <label className="search-field">
                  <Search size={17} />
                  <input
                    aria-label={tab === 'latest' ? 'Filter headlines' : 'Filter reviewed events'}
                    placeholder={
                      tab === 'latest' ? 'Find a story in these headlines…' : 'Find a reviewed event…'
                    }
                    value={search}
                    onChange={(e) => setSearch(e.target.value)}
                  />
                  <span>Filter stories</span>
                </label>
                <div className="profile-notice">
                  <Info size={16} />
                  <p>
                    {tab === 'latest' ? (
                      <>
                        A good analysis starts with a reviewed profile. Headlines marked “Profile required”
                        need preparation. Browse{' '}
                        <button onClick={openReviewed}>
                          reviewed events <ArrowRight size={12} />
                        </button>{' '}
                        to get started.
                      </>
                    ) : (
                      'Reviewed event profiles identify a specific story. Individual reactions still need your review before sentiment analysis.'
                    )}
                  </p>
                </div>
                <ErrorNotice
                  error={tab === 'latest' ? newsError : eventsError}
                  retry={() => setRefresh((v) => v + 1)}
                />
                {(tab === 'latest' ? newsLoading : eventsLoading) ? (
                  <div className="loading-stories" role="status">
                    <span>
                      <LoaderCircle size={18} className="spin" />
                      Loading {tab === 'latest' ? 'headlines' : 'reviewed events'}…
                    </span>
                    <div className="skeleton skeleton-feature" />
                    <div className="skeleton" />
                    <div className="skeleton" />
                  </div>
                ) : (
                  <div className="story-grid">
                    {tab === 'latest'
                      ? visibleArticles.map((article, index) => (
                          <StoryCard
                            key={article.event_id}
                            title={article.title}
                            link={article.link}
                            category={category}
                            index={index}
                            selected={selected?.event_id === article.event_id}
                            reviewed={article.profile_status === 'reviewed'}
                            unavailable={article.profile_status === 'unavailable'}
                            version={article.profile_version}
                            busy={busy}
                            onSelect={() =>
                              choose(
                                events.find((e) => e.event_id === article.event_id) || {
                                  ...article,
                                  profile_key: category,
                                  profile_version: article.profile_version || '1',
                                },
                              )
                            }
                          />
                        ))
                      : visibleEvents.map((event, index) => (
                          <StoryCard
                            key={event.event_id}
                            title={event.title}
                            link={event.link}
                            category={event.profile_key}
                            index={index}
                            selected={selected?.event_id === event.event_id}
                            reviewed
                            version={event.profile_version}
                            busy={busy}
                            onSelect={() => choose(event)}
                          />
                        ))}
                  </div>
                )}
                {!(tab === 'latest' ? newsLoading || newsError : eventsLoading || eventsError) &&
                  (tab === 'latest' ? !visibleArticles.length : !visibleEvents.length) && (
                    <div className="empty-state panel">
                      <Search size={28} />
                      <h3>{search ? 'No matching stories' : 'No stories available'}</h3>
                      <p>
                        {search
                          ? 'Try a different headline filter.'
                          : 'Refresh or try another category. Provider results may be empty.'}
                      </p>
                      {search && (
                        <button className="secondary" onClick={() => setSearch('')}>
                          Clear filter
                        </button>
                      )}
                    </div>
                  )}
                <p className="discovery-footer">
                  <ShieldCheck size={14} /> Source-linked. Context-preserved. Ready for your review.
                </p>
              </div>
            </section>
            <div className="collection-column">
              <div className="collection-section-label">
                <span className="eyebrow">02 / COLLECT</span>
                <span className="mini-line" />
              </div>
              <CollectionPanel
                selected={selected}
                sources={sources}
                onSources={setSources}
                limits={limits}
                onLimits={setLimits}
                busy={busy}
                onCollect={collect}
              />
              <ErrorNotice error={collectError} />
              <div className="quiet-note">
                <ShieldCheck size={22} />
                <div>
                  <strong>Context before conclusions.</strong>
                  <p>A repost is not a reaction. Quality flags make the difference visible.</p>
                  <button onClick={() => setGuide(true)}>
                    Understand the flags <ArrowUpRight size={13} />
                  </button>
                </div>
              </div>
            </div>
          </div>
          <div ref={resultRef} className="result-anchor">
            {batch && (
              <Suspense fallback={<p role="status">Loading collection view…</p>}>
                <Results key={batch.generated_at} batch={batch} collectionId={collectionId} />
              </Suspense>
            )}
          </div>
          <footer className="page-footer">
            <span>
              <LensMark /> MediaLens<span className="footer-tagline">Beyond the headlines.</span>
            </span>
            <button onClick={() => setGuide(true)}>
              About quality flags <ArrowUpRight size={14} />
            </button>
          </footer>
        </main>
      </div>
      <dialog
        ref={dialogRef}
        onCancel={() => setGuide(false)}
        onClose={() => setGuide(false)}
        aria-labelledby="guide-title"
      >
        <div className="guide-heading">
          <span className="eyebrow">THE MEDIALENS APPROACH</span>
          <button className="icon-button" aria-label="Close quality guide" onClick={() => setGuide(false)}>
            <X size={20} />
          </button>
        </div>
        <div className="guide-logo">
          <LensMark />
        </div>
        <h2 id="guide-title">Read the context, too.</h2>
        <p>
          <strong>Eligible candidate</strong> means a rule found a potentially relevant reaction. It does not
          verify author intent.
        </p>
        <p>
          <strong>Review required</strong> is independent of eligibility. A context-based comment can be
          eligible and still need your review.
        </p>
        <p>
          <strong>News relays, reposts and uncertain text</strong> stay visible. They do not automatically
          become sentiment inputs.
        </p>
        <p>
          <strong>Source availability</strong> describes access. Unknown counts are not zero; completed
          collection is not exhaustive coverage.
        </p>
        <p>
          Sentiment is opt-in, reviewed and English-validated. This workspace presents Bluesky-only analytics;
          YouTube stays available for source inspection. No public consensus or representativeness is
          inferred.
        </p>
        <button className="primary" onClick={() => setGuide(false)}>
          Got it <Check size={16} />
        </button>
      </dialog>
    </div>
  )
}
