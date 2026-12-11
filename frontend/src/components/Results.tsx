import { useRef, useState } from 'react'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import {
  ArrowUpRight,
  CheckCheck,
  ChevronDown,
  Heart,
  Info,
  LoaderCircle,
  MessageSquare,
  ShieldAlert,
} from 'lucide-react'
import { api, ApiError, dateLabel, humanize, safeUrl } from '../api'
import type { Analysis, AnalysisOutcome, Batch, Reaction } from '../types'

const statusText: Record<Batch['status'], string> = {
  ok: 'Collection complete',
  partial: 'Partial collection — some data is unavailable',
  empty: 'No public records found',
  insufficient_reactions: 'Not enough eligible reactions',
  blocked: 'Collection blocked — check source access',
  failed: 'Collection could not be completed',
}
export function ExternalLink({ url, children }: { url: string; children: React.ReactNode }) {
  const safe = safeUrl(url)
  return safe ? (
    <a href={safe} target="_blank" rel="noopener noreferrer">
      {children}
      <ArrowUpRight size={13} aria-hidden="true" />
    </a>
  ) : (
    <span>{children}</span>
  )
}

const recordKey = (record: { platform: string; reaction_id: string }) =>
  `${record.platform}:${record.reaction_id}`

function RecordCard({
  record,
  reviewed,
  onReview,
  busy,
  canReview,
  outcome,
}: {
  record: Reaction
  reviewed: boolean
  onReview: () => void
  busy: boolean
  canReview: boolean
  outcome?: AnalysisOutcome
}) {
  return (
    <article className="record-card">
      <div className="record-top">
        <span className={`platform-label ${record.platform}`}>
          {record.platform === 'youtube' ? 'YouTube' : 'Bluesky'}
        </span>
        <span className="muted">{dateLabel(record.created_at)}</span>
      </div>
      <p className="original-text">{record.original_text}</p>
      <div className="tags">
        <span className={`tag ${record.quality.eligible_reaction ? 'green' : 'neutral'}`}>
          {record.quality.eligible_reaction ? 'Eligible candidate' : 'Not eligible'}
        </span>
        <span className="tag neutral">{humanize(record.quality.content_type)}</span>
        <span className={`tag ${record.quality.needs_review ? 'amber' : 'neutral'}`}>
          {record.quality.needs_review ? 'Review required' : 'No review flag'}
        </span>
        <span className="tag neutral">{humanize(record.quality.event_relevance)}</span>
      </div>
      {record.context_title && (
        <p className="record-context">
          Context: {record.context_title}
          {record.channel_name ? ` · ${record.channel_name}` : ''}
        </p>
      )}
      <div className="record-footer">
        <span>
          <Heart size={13} /> {record.likes ?? 'Unknown'} likes
        </span>
        <span>
          {humanize(record.language_label || 'unknown language')} <span className="muted">(heuristic)</span>
        </span>
        <ExternalLink url={record.source_url}>Original source</ExternalLink>
      </div>
      {record.quality.eligible_reaction && (
        <label className="review-control">
          <input
            type="checkbox"
            checked={reviewed}
            disabled={!canReview || busy}
            onChange={onReview}
            aria-label={`Review reaction ${record.platform} ${record.reaction_id}`}
          />
          <span>
            I reviewed this reaction and its event context.
            <small>
              Explicit selection for English sentiment analysis; original quality flags remain unchanged.
            </small>
          </span>
        </label>
      )}
      {outcome && (
        <div
          className={`sentiment-outcome ${outcome.sentiment === 'Positive' ? 'positive' : outcome.sentiment === 'Negative' ? 'negative' : ''}`}
        >
          <strong>{outcome.sentiment || 'Not analyzed'}</strong>
          <span>
            {outcome.reason ? humanize(outcome.reason) : 'Existing binary model · English validation passed'}
          </span>
          {outcome.reviewed && (
            <small>Review confirmed for this request: {dateLabel(outcome.reviewed_at)}</small>
          )}
        </div>
      )}
      <details className="evidence">
        <summary>
          Quality & source details <ChevronDown size={13} />
        </summary>
        <p>
          Review flags describe automated rules, not verified opinion or intent. Predictions, when requested,
          apply only to the reviewed English subset and do not change these flags.
        </p>
        {!!record.quality.reasons.length && (
          <ul>
            {record.quality.reasons.map((reason, i) => (
              <li key={i}>{humanize(reason)}</li>
            ))}
          </ul>
        )}
        <p>Source flags: {record.flags.length ? record.flags.map(humanize).join(', ') : 'None reported'}</p>
        <p>
          Rules: {record.quality.rules_version} · Method: {humanize(record.quality.classification_method)}
        </p>
        <pre>
          {JSON.stringify(
            {
              quality: record.quality,
              language_evidence: record.language_evidence,
              relevance: record.relevance,
              flags: record.flags,
              original_record: record,
            },
            null,
            2,
          )}
        </pre>
      </details>
    </article>
  )
}

export default function Results({ batch, collectionId }: { batch: Batch; collectionId?: string }) {
  const [filter, setFilter] = useState('all')
  const [platform, setPlatform] = useState('all')
  const [page, setPage] = useState(1)
  const [reviewed, setReviewed] = useState<Set<string>>(new Set())
  const [analysis, setAnalysis] = useState<Analysis | null>(null)
  const [analyzing, setAnalyzing] = useState(false)
  const [analysisError, setAnalysisError] = useState<Error | null>(null)
  const analysisInFlight = useRef(false)
  function toggleReview(record: Reaction) {
    if (analysisInFlight.current) return
    const next = new Set(reviewed)
    const key = recordKey(record)
    if (next.has(key)) next.delete(key)
    else next.add(key)
    setReviewed(next)
    setAnalysis(null)
    setAnalysisError(null)
  }
  async function analyze() {
    if (!collectionId || !reviewed.size || analysisInFlight.current) return
    analysisInFlight.current = true
    setAnalyzing(true)
    setAnalysis(null)
    setAnalysisError(null)
    try {
      const keys = batch.records
        .filter((record) => reviewed.has(recordKey(record)))
        .map(({ platform, reaction_id }) => ({ platform, reaction_id }))
      setAnalysis(await api.analyze(collectionId, keys))
    } catch (error) {
      setAnalysisError(error as Error)
    } finally {
      analysisInFlight.current = false
      setAnalyzing(false)
    }
  }
  const outcomes = new Map(analysis?.outcomes.map((outcome) => [recordKey(outcome), outcome]) || [])
  const reviewCount = batch.records.filter((r) => r.quality.needs_review).length
  const records = batch.records.filter(
    (r) =>
      (platform === 'all' || r.platform === platform) &&
      (filter === 'all' ||
        (filter === 'eligible' && r.quality.eligible_reaction) ||
        (filter === 'review' && r.quality.needs_review) ||
        (filter === 'news' &&
          ['news_relay', 'repost', 'mixed_news_and_reaction'].includes(r.quality.content_type))),
  )
  const chart = batch.sources.map((source) => ({
    name: source.platform === 'youtube' ? 'YouTube' : 'Bluesky',
    eligible: batch.records.filter((r) => r.platform === source.platform && r.quality.eligible_reaction)
      .length,
    other: batch.records.filter((r) => r.platform === source.platform && !r.quality.eligible_reaction).length,
  }))
  return (
    <section className="results" aria-labelledby="results-title">
      <div className="section-title">
        <div>
          <span className="eyebrow">THE PUBLIC RESPONSE</span>
          <h2 id="results-title">Collection results</h2>
        </div>
        <span className={`tag ${batch.status === 'ok' ? 'green' : 'amber'}`}>{humanize(batch.status)}</span>
      </div>
      <div className={`batch-banner ${batch.status === 'ok' ? '' : 'attention'}`} role="status">
        {batch.status === 'ok' ? <CheckCheck size={20} /> : <ShieldAlert size={20} />}
        <div>
          <strong>{statusText[batch.status]}</strong>
          <p>{batch.event.title}</p>
          <small>
            Collected {dateLabel(batch.generated_at)} ·{' '}
            {batch.counts.coverage_complete
              ? 'Requested sources completed; coverage is not exhaustive.'
              : 'Incomplete source coverage. Unavailable counts are unknown, not zero.'}
          </small>
        </div>
      </div>
      <div className="metrics">
        <div>
          <span>Source records returned</span>
          <strong>{batch.counts.returned ?? 'Unknown'}</strong>
          <small>{batch.counts.observed_returned} observed across available sources</small>
        </div>
        <div>
          <span>Unique, nonempty records</span>
          <strong>{batch.counts.unique_nonempty}</strong>
          <small>After deduplication & empty removal</small>
        </div>
        <div>
          <span>Eligible candidates</span>
          <strong>{batch.counts.eligible_reactions}</strong>
          <small>Heuristic eligibility, not verified opinion</small>
        </div>
        <div>
          <span>Need review</span>
          <strong>{reviewCount}</strong>
          <small>May overlap with eligible candidates</small>
        </div>
      </div>
      <div className="results-overview">
        <div className="panel chart-panel">
          <h3>What was collected</h3>
          <p className="muted">Retained records by source · eligibility, not sentiment</p>
          {batch.records.length ? (
            <div
              className="chart"
              role="img"
              aria-label={chart
                .map((row) => `${row.name}: ${row.eligible} eligible candidates, ${row.other} other records`)
                .join('; ')}
            >
              <ResponsiveContainer width="100%" height="100%" minWidth={0}>
                <BarChart
                  data={chart}
                  layout="vertical"
                  margin={{ left: 0, right: 20, top: 12, bottom: 0 }}
                  accessibilityLayer
                >
                  <CartesianGrid horizontal={false} stroke="#e9ece9" />
                  <XAxis
                    type="number"
                    allowDecimals={false}
                    tick={{ fontSize: 11 }}
                    axisLine={false}
                    tickLine={false}
                  />
                  <YAxis
                    type="category"
                    dataKey="name"
                    width={65}
                    tick={{ fontSize: 12 }}
                    axisLine={false}
                    tickLine={false}
                  />
                  <Tooltip cursor={{ fill: '#f4f6f1' }} />
                  <Bar
                    dataKey="eligible"
                    name="Eligible candidates"
                    stackId="records"
                    fill="#48795c"
                    maxBarSize={28}
                    isAnimationActive={false}
                  />
                  <Bar
                    dataKey="other"
                    name="Other records"
                    stackId="records"
                    fill="#d8dfd6"
                    maxBarSize={28}
                    radius={[0, 4, 4, 0]}
                    isAnimationActive={false}
                  />
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <div className="chart-empty">No retained records to chart.</div>
          )}
          <div className="chart-legend">
            <span>
              <i className="eligible-dot" /> Eligible candidates
            </span>
            <span>
              <i className="other-dot" /> Other records
            </span>
          </div>
          <details className="evidence">
            <summary>
              Content buckets & removals <ChevronDown size={13} />
            </summary>
            <pre>
              {JSON.stringify(
                {
                  content_types: batch.counts.content_types,
                  event_relevance: batch.counts.event_relevance,
                  removed: batch.counts.removed,
                },
                null,
                2,
              )}
            </pre>
          </details>
        </div>
        <div className="panel source-health">
          <h3>Source availability</h3>
          <p className="muted">Completion does not guarantee relevance.</p>
          {batch.sources.map((source) => (
            <div className="source-result" key={source.platform}>
              <div>
                <strong>{source.platform === 'youtube' ? 'YouTube' : 'Bluesky'}</strong>
                <span className={`tag ${['ok', 'empty'].includes(source.status) ? 'green' : 'amber'}`}>
                  {humanize(source.status)}
                </span>
              </div>
              <p>
                {source.returned_count === null
                  ? 'Returned count unknown'
                  : `${source.returned_count} records returned`}
              </p>
              <details className="evidence">
                <summary>
                  Source diagnostics <ChevronDown size={13} />
                </summary>
                <pre>{JSON.stringify(source.metadata, null, 2)}</pre>
              </details>
            </div>
          ))}
        </div>
      </div>
      <div className="review-note">
        <Info size={17} />
        <p>
          Context is not consensus. Keep review flags in mind; news reposts and uncertain content are retained
          for transparency. Sentiment is a separate, opt-in analysis of the reviewed English subset.
        </p>
      </div>
      <section className="panel sentiment-panel" aria-labelledby="sentiment-title">
        <span className="eyebrow">REVIEW FIRST · ANALYZE SECOND</span>
        <h3 id="sentiment-title">English reaction sentiment</h3>
        <p>
          Read each eligible reaction and its context below, then tick its review checkbox. Only your selected
          eligible records that pass backend English validation can receive Positive/Negative labels.
        </p>
        <p className="muted">
          Review selection applies across record pages and filters. Short, ambiguous, Hindi or Hinglish text
          may be skipped. No review flag is not human approval.
        </p>
        {!collectionId && (
          <p className="field-error">
            This collection is not available for analysis. Collect again using the updated backend.
          </p>
        )}
        <div className="sentiment-actions">
          <span>
            {reviewed.size} reaction{reviewed.size === 1 ? '' : 's'} reviewed by you
          </span>
          <button
            className="primary"
            onClick={analyze}
            disabled={!collectionId || !reviewed.size || analyzing}
          >
            {analyzing ? (
              <>
                <LoaderCircle size={15} className="spin" /> Analyzing…
              </>
            ) : (
              'Analyze reviewed reactions'
            )}
          </button>
        </div>
        {analysisError && (
          <div role="alert" className="error-notice">
            <div>
              <strong>{analysisError.message}</strong>
              {analysisError instanceof ApiError && analysisError.requestId && (
                <small>Request ID: {analysisError.requestId}</small>
              )}
            </div>
          </div>
        )}
        {analysis && (
          <div className="sentiment-results" role="status">
            <h3>
              {analysis.status === 'insufficient_data'
                ? 'No reviewed English reactions could be analyzed'
                : 'Sentiment of the analyzed subset'}
            </h3>
            <div className="sentiment-totals">
              <span>
                Positive <strong>{analysis.counts.Positive}</strong>
              </span>
              <span>
                Negative <strong>{analysis.counts.Negative}</strong>
              </span>
              <span>
                Analyzed <strong>{analysis.counts.analyzed}</strong>
              </span>
              <span>
                Skipped <strong>{analysis.counts.skipped}</strong>
              </span>
            </div>
            <p>
              Counts cover this collection only; skipped records are unlabeled. This is sentiment, not
              agreement, accuracy, consensus or a representative measure of public opinion. No confidence
              score is available.
            </p>
            {analysis.counts.analyzed > 0 && (
              <div
                className="chart sentiment-chart"
                role="img"
                aria-label={`${analysis.counts.Positive} Positive; ${analysis.counts.Negative} Negative in the analyzed subset`}
              >
                <ResponsiveContainer width="100%" height="100%" minWidth={0}>
                  <BarChart
                    data={[
                      {
                        name: 'Reviewed English',
                        Positive: analysis.counts.Positive,
                        Negative: analysis.counts.Negative,
                      },
                    ]}
                    layout="vertical"
                    accessibilityLayer
                  >
                    <CartesianGrid horizontal={false} stroke="#e9ece9" />
                    <XAxis type="number" allowDecimals={false} />
                    <YAxis type="category" dataKey="name" width={115} tick={{ fontSize: 10 }} />
                    <Tooltip />
                    <Bar dataKey="Positive" stackId="sentiment" fill="#48795c" isAnimationActive={false} />
                    <Bar dataKey="Negative" stackId="sentiment" fill="#b17b42" isAnimationActive={false} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
            <details className="evidence">
              <summary>
                Analysis provenance <ChevronDown size={13} />
              </summary>
              <pre>
                {JSON.stringify(
                  {
                    model_id: analysis.model_id,
                    policy_version: analysis.policy_version,
                    generated_at: analysis.generated_at,
                    counts: analysis.counts,
                    outcomes: analysis.outcomes,
                  },
                  null,
                  2,
                )}
              </pre>
            </details>
          </div>
        )}
      </section>
      <div className="records-toolbar">
        <h3>
          Public records <span className="count-pill">{records.length}</span>
        </h3>
        <div>
          <label>
            Show{' '}
            <select
              value={filter}
              onChange={(e) => {
                setFilter(e.target.value)
                setPage(1)
              }}
              aria-label="Record quality filter"
            >
              <option value="all">All records</option>
              <option value="eligible">Eligible candidates</option>
              <option value="review">Review required</option>
              <option value="news">News & reposts</option>
            </select>
          </label>
          <label>
            Source{' '}
            <select
              value={platform}
              onChange={(e) => {
                setPlatform(e.target.value)
                setPage(1)
              }}
              aria-label="Record source filter"
            >
              <option value="all">All sources</option>
              {batch.sources.map((source) => (
                <option key={source.platform} value={source.platform}>
                  {source.platform === 'youtube' ? 'YouTube' : 'Bluesky'}
                </option>
              ))}
            </select>
          </label>
        </div>
      </div>
      {records.length ? (
        records
          .slice((page - 1) * 12, page * 12)
          .map((record) => (
            <RecordCard
              key={recordKey(record)}
              record={record}
              reviewed={reviewed.has(recordKey(record))}
              onReview={() => toggleReview(record)}
              busy={analyzing}
              canReview={!!collectionId}
              outcome={outcomes.get(recordKey(record))}
            />
          ))
      ) : (
        <div className="empty-state panel">
          <MessageSquare size={26} />
          <h3>No records in this view</h3>
          <p>Try another filter. Empty or blocked sources do not indicate a lack of public opinion.</p>
        </div>
      )}
      {records.length > 12 && (
        <nav className="pagination" aria-label="Record pages">
          <button className="secondary" disabled={page === 1} onClick={() => setPage((p) => p - 1)}>
            Previous
          </button>
          <span>
            Page {page} of {Math.ceil(records.length / 12)}
          </span>
          <button
            className="secondary"
            disabled={page * 12 >= records.length}
            onClick={() => setPage((p) => p + 1)}
          >
            Next
          </button>
        </nav>
      )}
      <details className="panel evidence batch-details">
        <summary>
          Collection provenance <ChevronDown size={14} />
        </summary>
        <pre>
          {JSON.stringify(
            {
              event: batch.event,
              schema_version: batch.schema_version,
              rules_version: batch.rules_version,
              generated_at: batch.generated_at,
              counts: batch.counts,
              requests: batch.requests,
            },
            null,
            2,
          )}
        </pre>
      </details>
    </section>
  )
}
