import {
  ArrowRight,
  Check,
  ChevronDown,
  LoaderCircle,
  Radio,
  SlidersHorizontal,
  SquarePlay,
} from 'lucide-react'
import type { Event, Limits, Platform } from '../types'

export const DEFAULT_LIMITS: Limits = {
  days: 7,
  videos_per_event: 3,
  comments_per_video: 10,
  posts_per_event: 10,
}
export function validLimits(limits: Limits) {
  return Object.entries(limits).every(
    ([key, value]) =>
      Number.isInteger(value) &&
      value >= (key === 'videos_per_event' ? 3 : 1) &&
      value <= (key === 'days' ? 30 : key === 'videos_per_event' ? 5 : 100),
  )
}
type Props = {
  selected: Event | null
  sources: Platform[]
  onSources: (sources: Platform[]) => void
  limits: Limits
  onLimits: (limits: Limits) => void
  busy: boolean
  onCollect: () => void
}

export default function CollectionPanel({
  selected,
  sources,
  onSources,
  limits,
  onLimits,
  busy,
  onCollect,
}: Props) {
  return (
    <aside className="collection-panel panel" aria-labelledby="collection-title">
      <div className="panel-heading">
        <span className="eyebrow">YOUR COLLECTION</span>
        <Radio size={17} />
      </div>
      <h2 id="collection-title">Bring the conversation into focus.</h2>
      <p className="muted">Collect public comments and posts around one reviewed event.</p>
      <div className={`selected-event ${selected ? 'has-event' : ''}`}>
        <span className="eyebrow">SELECTED EVENT</span>
        {selected ? (
          <>
            <p>{selected.title}</p>
            <span className="tag green">
              <Check size={12} /> Profile reviewed · v{selected.profile_version}
            </span>
          </>
        ) : (
          <>
            <p>Start with a story</p>
            <span className="muted">Choose an event with a reviewed profile to continue.</span>
          </>
        )}
      </div>
      <fieldset disabled={busy} className="source-options">
        <legend>Reaction sources</legend>
        {(['youtube', 'bluesky'] as Platform[]).map((platform) => (
          <label className={`source-option ${sources.includes(platform) ? 'checked' : ''}`} key={platform}>
            <span className={`source-icon ${platform}`}>
              {platform === 'youtube' ? (
                <SquarePlay size={21} />
              ) : (
                <svg width="22" height="22" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
                  <path d="M12 10C8 4 3 2 2 5c-2 5 2 8 6 8-5 2-5 6-2 7 2 1 5-2 6-5 1 3 4 6 6 5 3-1 3-5-2-7 4 0 8-3 6-8-1-3-6-1-10 5Z" />
                </svg>
              )}
            </span>
            <span>
              <strong>{platform === 'youtube' ? 'YouTube' : 'Bluesky'}</strong>
              <small>{platform === 'youtube' ? 'Public video comments' : 'Public posts'}</small>
            </span>
            <input
              type="checkbox"
              checked={sources.includes(platform)}
              onChange={() =>
                onSources(
                  sources.includes(platform) ? sources.filter((s) => s !== platform) : [...sources, platform],
                )
              }
            />
          </label>
        ))}
      </fieldset>
      <details className="limits">
        <summary>
          <SlidersHorizontal size={15} /> Collection limits <ChevronDown size={14} />
        </summary>
        <fieldset disabled={busy} className="limits-grid">
          {(
            [
              ['days', 'Lookback days', 1, 30],
              ['videos_per_event', 'YouTube videos', 3, 5],
              ['comments_per_video', 'Comments / video', 1, 100],
              ['posts_per_event', 'Bluesky posts', 1, 100],
            ] as const
          ).map(([key, label, min, max]) => (
            <label key={key}>
              {label}
              <input
                type="number"
                min={min}
                max={max}
                step="1"
                value={Number.isNaN(limits[key]) ? '' : limits[key]}
                onChange={(e) =>
                  onLimits({ ...limits, [key]: e.target.value === '' ? NaN : Number(e.target.value) })
                }
              />
            </label>
          ))}
        </fieldset>
        {!validLimits(limits) && (
          <p className="field-error" role="alert">
            Use whole numbers within the displayed limits: days 1–30, videos 3–5, comments and posts 1–100.
          </p>
        )}
      </details>
      <p className="collection-estimate">
        Past {Number.isNaN(limits.days) ? '—' : limits.days} days · Up to{' '}
        {sources.includes('youtube') && validLimits(limits)
          ? limits.videos_per_event * limits.comments_per_video
          : 0}{' '}
        comments + {sources.includes('bluesky') && validLimits(limits) ? limits.posts_per_event : 0} posts
      </p>
      <button
        className="primary collect-button"
        disabled={!selected || !sources.length || !validLimits(limits) || busy}
        onClick={onCollect}
      >
        {busy ? (
          <>
            <LoaderCircle className="spin" size={17} /> Collecting responses…
          </>
        ) : (
          <>
            Collect reactions <ArrowRight size={17} />
          </>
        )}
      </button>
      {busy && (
        <div className="collection-progress" role="status">
          Waiting for official sources · no automatic retries
        </div>
      )}
      <p className="collection-footnote">
        {busy
          ? 'This may take a few minutes. Please keep this page open; no automatic retries are made.'
          : !sources.length
            ? 'Select at least one source.'
            : 'Uses official APIs. Availability and provider quotas may limit results.'}
      </p>
    </aside>
  )
}
