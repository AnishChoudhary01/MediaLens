import { useState } from 'react'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { ArrowUpRight, CheckCheck, ChevronDown, Heart, Info, MessageSquare, ShieldAlert } from 'lucide-react'
import { dateLabel, humanize, safeUrl } from '../api'
import type { Batch, Reaction } from '../types'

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

function RecordCard({ record }: { record: Reaction }) {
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
      <details className="evidence">
        <summary>
          Quality & source details <ChevronDown size={13} />
        </summary>
        <p>
          Review flags describe automated rules, not verified opinion or intent. No sentiment is inferred.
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

export default function Results({ batch }: { batch: Batch }) {
  const [filter, setFilter] = useState('all')
  const [platform, setPlatform] = useState('all')
  const [page, setPage] = useState(1)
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
          for transparency. Sentiment analysis is not part of this collection.
        </p>
      </div>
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
          .map((record) => <RecordCard key={`${record.platform}:${record.reaction_id}`} record={record} />)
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
