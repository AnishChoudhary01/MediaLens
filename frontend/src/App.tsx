import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import {
  ArrowRight,
  ArrowUpRight,
  BookOpen,
  Check,
  ChevronRight,
  CircleHelp,
  FileCheck2,
  Focus,
  Globe2,
  Info,
  Layers3,
  LoaderCircle,
  Newspaper,
  RefreshCw,
  Search,
  ShieldCheck,
  X,
} from 'lucide-react'
import { api, ApiError, safeUrl } from './api'
import CollectionPanel, { DEFAULT_LIMITS, validLimits } from './components/CollectionPanel'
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

  return (
    <div className="app-shell">
      <a className="skip-link" href="#main">
        Skip to content
      </a>
      <aside className="sidebar">
        <a className="brand" href="#main">
          <span className="brand-mark">
            <Focus size={23} strokeWidth={2.2} />
          </span>
          MediaLens<span className="brand-period">.</span>
        </a>
        <div className="workspace-label">
          <span className="workspace-icon">
            <Layers3 size={15} />
          </span>
          <span>
            Research workspace<small>News intelligence</small>
          </span>
        </div>
        <div className="nav-label">EXPLORE</div>
        <nav aria-label="Main navigation">
          <button
            className={tab === 'latest' ? 'active' : ''}
            onClick={() => {
              setTab('latest')
              setSearch('')
            }}
          >
            <Newspaper size={18} /> News desk <ChevronRight size={14} />
          </button>
          <button
            className={tab === 'reviewed' ? 'active' : ''}
            onClick={() => {
              setTab('reviewed')
              setSearch('')
            }}
          >
            <FileCheck2 size={18} /> Reviewed events{' '}
            <span className="nav-count">{eventsLoading ? '…' : events.length}</span>
          </button>
        </nav>
        <div className="sidebar-note">
          <span className="note-icon">
            <ShieldCheck size={20} />
          </span>
          <h3>Context comes first.</h3>
          <p>Every public response keeps its source, relevance evidence and review flags.</p>
          <button onClick={() => setGuide(true)}>
            How quality works <ArrowUpRight size={13} />
          </button>
        </div>
        <div className="sidebar-bottom">
          <span className="workspace-avatar">ML</span>
          <span>
            MediaLens<small>Local research workspace</small>
          </span>
          <CircleHelp size={16} />
        </div>
      </aside>
      <div className="main-shell">
        <header className="topbar">
          <div>
            <span className="breadcrumb-root">Workspace</span>
            <ChevronRight size={13} />
            <span>{tab === 'latest' ? 'News desk' : 'Reviewed events'}</span>
          </div>
          <span className={`connection ${ready}`}>
            <i />
            {ready === 'checking' ? 'Checking API' : ready === 'ready' ? 'API ready' : 'API needs attention'}
          </span>
        </header>
        <main id="main">
          <div className="page-heading">
            <div>
              <span className="eyebrow">A CLEARER VIEW OF THE CONVERSATION</span>
              <h1>
                News & reactions<span>.</span>
              </h1>
              <p>Follow the story. Understand the context. Listen with care.</p>
            </div>
            <button
              className="secondary refresh-button"
              onClick={() => setRefresh((v) => v + 1)}
              disabled={newsLoading || eventsLoading}
            >
              <RefreshCw size={15} className={newsLoading || eventsLoading ? 'spin' : ''} /> Refresh news
            </button>
          </div>
          <div className="workflow-strip">
            <span>
              <span className="step-number">1</span> Discover a story
            </span>
            <ArrowRight size={15} />
            <span>
              <span className="step-number">2</span> Choose a reviewed event
            </span>
            <ArrowRight size={15} />
            <span>
              <span className="step-number">3</span> Explore public responses
            </span>
            <span className="workflow-caption">Evidence before conclusions</span>
          </div>
          <ErrorNotice error={configError} retry={() => setRefresh((v) => v + 1)} />
          <div className="workspace-grid">
            <section className="discovery" aria-labelledby="discovery-title">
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
                  <Globe2 size={16} /> Latest headlines{' '}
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
                  <ShieldCheck size={16} /> Reviewed events{' '}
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
                  <div>
                    <h2 id="discovery-title">
                      {tab === 'latest' ? `${titleCase(category)} headlines` : 'Ready for a closer look'}
                    </h2>
                    <p>
                      {tab === 'latest'
                        ? 'Fresh stories from The Times of India'
                        : 'Server-reviewed profiles. These may be older than today’s news.'}
                    </p>
                  </div>
                  <BookOpen size={19} />
                </div>
                <label className="search-field">
                  <Search size={16} />
                  <input
                    aria-label={tab === 'latest' ? 'Filter headlines' : 'Filter reviewed events'}
                    placeholder={tab === 'latest' ? 'Filter these headlines…' : 'Find a reviewed event…'}
                    value={search}
                    onChange={(e) => setSearch(e.target.value)}
                  />
                </label>
                <div className="profile-notice">
                  <Info size={16} />
                  <p>
                    {tab === 'latest' ? (
                      <>
                        Collection needs a reviewed event profile. If a headline shows “Profile required”,
                        browse{' '}
                        <button
                          onClick={() => {
                            setTab('reviewed')
                            setSearch('')
                          }}
                        >
                          reviewed events <ArrowRight size={12} />
                        </button>{' '}
                        to get started.
                      </>
                    ) : (
                      'Profiles identify the specific event, not just the people in it. Review flags still apply to collected responses.'
                    )}
                  </p>
                </div>
                <ErrorNotice
                  error={tab === 'latest' ? newsError : eventsError}
                  retry={() => setRefresh((v) => v + 1)}
                />
                {(tab === 'latest' ? newsLoading : eventsLoading) ? (
                  <div className="loading-stories" role="status">
                    <LoaderCircle size={21} className="spin" />
                    <span>Loading {tab === 'latest' ? 'headlines' : 'reviewed events'}…</span>
                    {[1, 2, 3].map((n) => (
                      <div className="skeleton" key={n} />
                    ))}
                  </div>
                ) : (
                  <div className="story-grid">
                    {tab === 'latest'
                      ? visibleArticles.map((article, index) => (
                          <article
                            className={`story-card ${selected?.event_id === article.event_id ? 'selected' : ''}`}
                            key={article.event_id}
                          >
                            <div className="story-meta">
                              <span>{titleCase(category)}</span>
                              <span className="story-number">{String(index + 1).padStart(2, '0')}</span>
                            </div>
                            <h3>{article.title}</h3>
                            <div className="story-profile">
                              <span
                                className={`tag ${article.profile_status === 'reviewed' ? 'green' : 'neutral'}`}
                              >
                                {article.profile_status === 'reviewed' ? (
                                  <Check size={12} />
                                ) : (
                                  <Info size={12} />
                                )}
                                {article.profile_status === 'reviewed'
                                  ? 'Profile reviewed'
                                  : article.profile_status === 'required'
                                    ? 'Profile required'
                                    : 'Profiles unavailable'}
                              </span>
                            </div>
                            <div className="story-actions">
                              <button
                                disabled={article.profile_status !== 'reviewed' || busy}
                                onClick={() =>
                                  choose(
                                    events.find((e) => e.event_id === article.event_id) || {
                                      ...article,
                                      profile_key: category,
                                      profile_version: article.profile_version || '1',
                                    },
                                  )
                                }
                              >
                                {selected?.event_id === article.event_id
                                  ? 'Selected'
                                  : article.profile_status === 'reviewed'
                                    ? 'Select event'
                                    : 'Profile required'}
                                <ArrowRight size={14} />
                              </button>
                              {safeUrl(article.link) && (
                                <a
                                  href={safeUrl(article.link)}
                                  target="_blank"
                                  rel="noopener noreferrer"
                                  aria-label={`Read article: ${article.title}`}
                                >
                                  <ArrowUpRight size={17} />
                                </a>
                              )}
                            </div>
                          </article>
                        ))
                      : visibleEvents.map((event, index) => (
                          <article
                            className={`story-card reviewed-story ${selected?.event_id === event.event_id ? 'selected' : ''}`}
                            key={event.event_id}
                          >
                            <div className="story-meta">
                              <span>{titleCase(event.profile_key)}</span>
                              <span className="story-number">{String(index + 1).padStart(2, '0')}</span>
                            </div>
                            <h3>{event.title}</h3>
                            <div className="story-profile">
                              <span className="tag green">
                                <ShieldCheck size={12} /> Profile reviewed · v{event.profile_version}
                              </span>
                            </div>
                            <div className="story-actions">
                              <button disabled={busy} onClick={() => choose(event)}>
                                {selected?.event_id === event.event_id ? (
                                  <>
                                    <Check size={14} /> Selected
                                  </>
                                ) : (
                                  <>
                                    Select event <ArrowRight size={14} />
                                  </>
                                )}
                              </button>
                              {safeUrl(event.link) && (
                                <a
                                  href={safeUrl(event.link)}
                                  target="_blank"
                                  rel="noopener noreferrer"
                                  aria-label={`Read article: ${event.title}`}
                                >
                                  <ArrowUpRight size={17} />
                                </a>
                              )}
                            </div>
                          </article>
                        ))}
                  </div>
                )}
                {!(tab === 'latest' ? newsLoading || newsError : eventsLoading || eventsError) &&
                  (tab === 'latest' ? !visibleArticles.length : !visibleEvents.length) && (
                    <div className="empty-state panel">
                      <Search size={24} />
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
                  <ShieldCheck size={13} /> Public sources. Original context. Review before sentiment
                  analysis.
                </p>
              </div>
            </section>
            <div className="collection-column">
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
                <Info size={17} />
                <p>
                  <strong>A reaction is more than a repost.</strong> News relays and uncertain content remain
                  visible, separate from eligible candidates.
                </p>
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
              <Focus size={14} /> MediaLens
            </span>
            <p>Public conversation, with perspective.</p>
            <button onClick={() => setGuide(true)}>
              About quality flags <ArrowUpRight size={12} />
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
          <span className="eyebrow">A NOTE ON INTERPRETATION</span>
          <button className="icon-button" aria-label="Close quality guide" onClick={() => setGuide(false)}>
            <X size={20} />
          </button>
        </div>
        <h2 id="guide-title">Read the context, too.</h2>
        <p>
          <strong>Eligible candidate</strong> means an automated rule found a potentially relevant reaction.
          It does not verify a person’s opinion or intent.
        </p>
        <p>
          <strong>Review required</strong> is independent of eligibility. A context-based comment can be
          eligible and still need human review.
        </p>
        <p>
          <strong>News relays, reposts and uncertain text</strong> remain in the results so you can inspect
          what was collected and excluded.
        </p>
        <p>
          <strong>Source availability</strong> describes collection access. Unknown counts are not zero;
          complete collection is not exhaustive public coverage.
        </p>
        <p>
          Language labels are heuristic. Sentiment analysis is opt-in, restricted to eligible reactions you
          explicitly review and the backend accepts as English. The binary model returns Positive/Negative; it
          does not measure public consensus, fact accuracy or representativeness.
        </p>
        <button className="primary" onClick={() => setGuide(false)}>
          Got it <Check size={16} />
        </button>
      </dialog>
    </div>
  )
}
