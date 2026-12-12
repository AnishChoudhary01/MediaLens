import { useRef, useState } from 'react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { m, useReducedMotion } from 'motion/react'
import { canAnalyzePlatform } from '../analyticsPolicy'
import { LensMark } from './Brand'
import AnimatedNumber from './AnimatedNumber'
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
        <span className={`tag ${record.quality.eligible_reaction ? 'violet' : 'neutral'}`}>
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
            disabled={!canReview || busy || !canAnalyzePlatform(record.platform)}
            onChange={onReview}
            aria-label={`Review reaction ${record.platform} ${record.reaction_id}`}
          />
          <span>
            I reviewed this reaction and its event context.
            <small>
              {canAnalyzePlatform(record.platform)
                ? 'Explicit selection for English sentiment analysis; original quality flags remain unchanged.'
                : 'YouTube is inspection-only. Derived analytics are not enabled in this workspace.'}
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
    if (analysisInFlight.current || !canAnalyzePlatform(record.platform)) return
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
        .filter((record) => reviewed.has(recordKey(record)) && canAnalyzePlatform(record.platform))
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
  const reduced = useReducedMotion()
  const allowedRecords = batch.records.filter((r) => canAnalyzePlatform(r.platform))
  const reviewCount = allowedRecords.filter((r) => r.quality.needs_review).length
  const allowedEligible = allowedRecords.filter((r) => r.quality.eligible_reaction).length
  const sentimentOutcomes = analysis?.outcomes.filter((o) => canAnalyzePlatform(o.platform)) || []
  const sentimentCounts = {
    Positive: sentimentOutcomes.filter((o) => o.sentiment === 'Positive').length,
    Negative: sentimentOutcomes.filter((o) => o.sentiment === 'Negative').length,
    analyzed: sentimentOutcomes.filter((o) => o.status === 'analyzed').length,
    skipped: sentimentOutcomes.filter((o) => o.status === 'skipped').length,
  }
  const records = batch.records.filter(
    (r) =>
      (platform === 'all' || r.platform === platform) &&
      (filter === 'all' ||
        (filter === 'eligible' && r.quality.eligible_reaction) ||
        (filter === 'review' && r.quality.needs_review) ||
        (filter === 'news' &&
          ['news_relay', 'repost', 'mixed_news_and_reaction'].includes(r.quality.content_type))),
  )
  const chart = [
    { name: 'Eligible candidates', value: allowedEligible, fill: '#5030E5' },
    { name: 'Other records', value: allowedRecords.length - allowedEligible, fill: '#D9D3E3' },
  ]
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
          <strong>
            {batch.counts.returned === null ? 'Unknown' : <AnimatedNumber value={batch.counts.returned} />}
          </strong>
          <small>{batch.counts.observed_returned} observed across available sources</small>
        </div>
        <div>
          <span>Unique, nonempty records</span>
          <strong>
            <AnimatedNumber value={batch.counts.unique_nonempty} />
          </strong>
          <small>After deduplication & empty removal</small>
        </div>
        <div>
          <span>Bluesky candidates</span>
          <strong>
            <AnimatedNumber value={allowedEligible} />
          </strong>
          <small>Heuristic eligibility, not verified opinion</small>
        </div>
        <div>
          <span>Bluesky review flags</span>
          <strong>
            <AnimatedNumber value={reviewCount} />
          </strong>
          <small>May overlap with eligible candidates</small>
        </div>
      </div>
      <div className="results-overview">
        <div className="panel chart-panel">
          <span className="eyebrow">PROVIDER-SEPARATED VIEW</span>
          <h3>Bluesky record mix</h3>
          <p className="muted">Retained Bluesky records · eligibility, not sentiment</p>
          {allowedRecords.length ? (
            <div className="donut-layout">
              <div
                className="chart"
                role="img"
                aria-label={`${allowedEligible} eligible Bluesky candidates; ${allowedRecords.length - allowedEligible} other Bluesky records`}
              >
                <ResponsiveContainer width="100%" height="100%" minWidth={0}>
                  <PieChart>
                    <Pie
                      data={chart}
                      dataKey="value"
                      nameKey="name"
                      cx="50%"
                      cy="50%"
                      innerRadius="65%"
                      outerRadius="86%"
                      paddingAngle={allowedEligible && allowedRecords.length > allowedEligible ? 4 : 0}
                      stroke="none"
                      isAnimationActive={!reduced}
                      animationDuration={600}
                    >
                      {chart.map((row) => (
                        <Cell key={row.name} fill={row.fill} />
                      ))}
                    </Pie>
                    <Tooltip
                      formatter={(value) => [value, 'Records']}
                      contentStyle={{ borderRadius: 10, border: '1px solid #E7E5EE', fontSize: 12 }}
                    />
                  </PieChart>
                </ResponsiveContainer>
                <div className="donut-label">
                  <strong>{allowedRecords.length}</strong>
                  <small>Bluesky records</small>
                </div>
              </div>
              <div className="donut-legend">
                {chart.map((row) => (
                  <span key={row.name}>
                    <i style={{ background: row.fill }} />
                    {row.name}
                    <strong>{row.value}</strong>
                  </span>
                ))}
              </div>
            </div>
          ) : (
            <div className="chart-empty">
              <LensMark />
              {!batch.records.length
                ? 'No retained records to chart.'
                : 'YouTube is inspection-only. No Bluesky data to chart.'}
            </div>
          )}
          <p className="policy-note">
            <Info size={14} />
            YouTube records remain inspectable. No YouTube-derived charts or cross-platform sentiment
            aggregation.
          </p>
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
        <h3 id="sentiment-title">Reviewed English sentiment</h3>
        <p>
          Read each eligible reaction and its context below, then tick its review checkbox. Only your selected
          eligible Bluesky records that pass backend English validation can receive Positive/Negative labels.
        </p>
        <p className="muted">
          Review selection applies across record pages and filters. Short, ambiguous, Hindi or Hinglish text
          may be skipped. No review flag is not human approval. YouTube stays inspection-only.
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
          <m.div
            className="sentiment-results"
            role="status"
            initial={reduced ? false : { opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
          >
            <h3>
              {analysis.status === 'insufficient_data'
                ? 'No reviewed English reactions could be analyzed'
                : 'Sentiment of the analyzed subset'}
            </h3>
            <div className="sentiment-totals">
              <span>
                Positive <strong>{sentimentCounts.Positive}</strong>
              </span>
              <span>
                Negative <strong>{sentimentCounts.Negative}</strong>
              </span>
              <span>
                Analyzed <strong>{sentimentCounts.analyzed}</strong>
              </span>
              <span>
                Skipped <strong>{sentimentCounts.skipped}</strong>
              </span>
            </div>
            <p>
              Counts cover Bluesky only; skipped records are unlabeled. This is sentiment, not agreement,
              accuracy, consensus or a representative measure of public opinion. No confidence score is
              available.
            </p>
            {sentimentCounts.analyzed > 0 && (
              <div
                className="chart sentiment-chart"
                role="img"
                aria-label={`${sentimentCounts.Positive} Positive; ${sentimentCounts.Negative} Negative in the analyzed subset`}
              >
                <ResponsiveContainer width="100%" height="100%" minWidth={0}>
                  <BarChart
                    data={[
                      { name: 'Positive', value: sentimentCounts.Positive, fill: '#18734D' },
                      { name: 'Negative', value: sentimentCounts.Negative, fill: '#BA3B44' },
                    ]}
                    layout="vertical"
                    accessibilityLayer
                    margin={{ left: 0, right: 16, top: 5, bottom: 0 }}
                  >
                    <CartesianGrid horizontal={false} stroke="#E7E5EE" />
                    <XAxis
                      type="number"
                      allowDecimals={false}
                      domain={[0, 'dataMax']}
                      axisLine={false}
                      tickLine={false}
                      tick={{ fontSize: 11 }}
                    />
                    <YAxis
                      type="category"
                      dataKey="name"
                      width={72}
                      axisLine={false}
                      tickLine={false}
                      tick={{ fontSize: 11 }}
                    />
                    <Tooltip
                      cursor={false}
                      formatter={(value) => [value, 'Analyzed records']}
                      contentStyle={{ borderRadius: 10, border: '1px solid #E7E5EE', fontSize: 12 }}
                    />
                    <Bar
                      dataKey="value"
                      name="Records"
                      maxBarSize={24}
                      radius={[0, 5, 5, 0]}
                      isAnimationActive={!reduced}
                      animationDuration={550}
                    >
                      <Cell fill="#18734D" />
                      <Cell fill="#BA3B44" />
                    </Bar>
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
          </m.div>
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
