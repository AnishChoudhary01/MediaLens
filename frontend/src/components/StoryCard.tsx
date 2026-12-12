import { ArrowRight, ArrowUpRight, Check, Clock3, Info, ShieldCheck, Newspaper } from 'lucide-react'
import { m, useReducedMotion } from 'motion/react'
import { safeUrl } from '../api'

export function StoryArtwork({ category, variant = 0 }: { category: string; variant?: number }) {
  return (
    <div className={`story-artwork art-${category} art-variant-${variant}`} aria-hidden="true">
      <svg viewBox="0 0 320 200" fill="none">
        <circle cx="257" cy="59" r="70" stroke="currentColor" strokeWidth="1" opacity=".3" />
        <circle cx="257" cy="59" r="43" stroke="currentColor" strokeWidth="24" opacity=".5" />
        <rect
          x="74"
          y="36"
          width="126"
          height="152"
          rx="8"
          transform="rotate(-12 74 36)"
          fill="currentColor"
          opacity=".18"
        />
        <rect x="101" y="30" width="126" height="152" rx="8" fill="var(--art-paper)" />
        <path
          d="M121 55h85M121 66h51M121 137h83M121 149h66M121 160h73"
          stroke="currentColor"
          strokeWidth="5"
        />
        <rect x="121" y="83" width="83" height="40" rx="3" fill="currentColor" opacity=".75" />
        <circle cx="159" cy="103" r="12" stroke="var(--art-paper)" strokeWidth="4" />
        <path d="m168 112 8 7" stroke="var(--art-paper)" strokeWidth="4" />
        <path d="M45 70v24M33 82h24M272 143v18M263 152h18" stroke="currentColor" strokeWidth="2" />
      </svg>
      <span className="art-category">{category === 'tech' ? 'TECHNOLOGY' : category.toUpperCase()}</span>
      <span className="art-caption">Editorial illustration</span>
    </div>
  )
}

type Props = {
  title: string
  link: string
  category: string
  index: number
  selected: boolean
  reviewed: boolean
  unavailable?: boolean
  version?: string | null
  busy: boolean
  onSelect: () => void
}
export default function StoryCard({
  title,
  link,
  category,
  index,
  selected,
  reviewed,
  unavailable,
  version,
  busy,
  onSelect,
}: Props) {
  const reduced = useReducedMotion()
  const url = safeUrl(link)
  const host = url ? new URL(url).hostname : ''
  const source = host.endsWith('timesofindia.indiatimes.com')
    ? 'The Times of India'
    : host || 'Source unavailable'
  return (
    <m.article
      initial={reduced ? false : { opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.32, delay: Math.min(index, 5) * 0.045 }}
      className={`story-card ${index === 0 ? 'featured-story' : ''} ${selected ? 'selected' : ''}`}
    >
      <StoryArtwork category={category} variant={index % 3} />
      <div className="story-body">
        <div className="story-meta">
          <span>
            <Newspaper size={12} />
            {source}
          </span>
          <span className="story-number">{String(index + 1).padStart(2, '0')}</span>
        </div>
        <h3>{title}</h3>
        <div className="story-timestamp">
          <Clock3 size={12} /> Publication time unavailable
        </div>
        <div className="story-profile">
          <span className={`tag ${reviewed ? 'violet' : 'neutral'}`}>
            {reviewed ? <ShieldCheck size={12} /> : <Info size={12} />}
            {reviewed
              ? `Profile reviewed${version ? ` · v${version}` : ''}`
              : unavailable
                ? 'Profiles unavailable'
                : 'Profile required'}
          </span>
        </div>
        <div className="story-actions">
          <button disabled={!reviewed || busy} onClick={onSelect}>
            {selected ? (
              <>
                <Check size={15} /> Selected
              </>
            ) : reviewed ? (
              <>
                Select event <ArrowRight size={15} />
              </>
            ) : (
              <>
                Profile required <Info size={13} />
              </>
            )}
          </button>
          {url && (
            <a href={url} target="_blank" rel="noopener noreferrer" aria-label={`Read article: ${title}`}>
              Read story <ArrowUpRight size={15} />
            </a>
          )}
        </div>
      </div>
    </m.article>
  )
}
