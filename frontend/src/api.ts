import type { Analysis, Batch, CollectionRequest, Event, News, ReactionKey } from './types'
import { canAnalyzePlatform } from './analyticsPolicy'

const base = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/$/, '')
export class ApiError extends Error {
  constructor(
    message: string,
    public readonly status?: number,
    public readonly requestId?: string,
  ) {
    super(message)
  }
}
export function isBatch(value: unknown): value is Batch {
  if (!value || typeof value !== 'object') return false
  const data = value as Partial<Batch>
  return (
    data.schema_version === '2.0' &&
    Array.isArray(data.records) &&
    Array.isArray(data.sources) &&
    !!data.event &&
    !!data.counts &&
    typeof data.counts.coverage_complete === 'boolean' &&
    data.records.every(
      (r) =>
        r.quality &&
        typeof r.quality.eligible_reaction === 'boolean' &&
        typeof r.quality.needs_review === 'boolean',
    )
  )
}

async function request(
  path: string,
  init: RequestInit = {},
  collection = false,
  onCollectionId?: (id: string | undefined) => void,
): Promise<unknown> {
  const controller = new AbortController()
  const forward = () => controller.abort()
  init.signal?.addEventListener('abort', forward, { once: true })
  if (init.signal?.aborted) controller.abort()
  const timeout = setTimeout(() => controller.abort(), collection ? 180_000 : 35_000)
  try {
    const response = await fetch(base + path, {
      ...init,
      signal: controller.signal,
      credentials: 'omit',
      headers: { Accept: 'application/json', ...init.headers },
    })
    const data: unknown = await response.json().catch(() => null)
    // Provider failures still contain a meaningful quality batch. Do not discard it.
    if (collection && isBatch(data)) {
      onCollectionId?.(response.headers.get('X-Collection-ID') || undefined)
      return data
    }
    if (!response.ok) {
      const envelope = data as { error?: { code?: string; message?: string; request_id?: string } } | null
      throw new ApiError(
        envelope?.error?.message || `The API could not complete this request (HTTP ${response.status}).`,
        response.status,
        envelope?.error?.request_id || response.headers.get('X-Request-ID') || undefined,
      )
    }
    if (data === null) throw new ApiError('The API returned an unreadable response.')
    if (collection) throw new ApiError('The reaction response is missing its quality information.')
    return data
  } catch (error) {
    if (error instanceof ApiError) throw error
    if (controller.signal.aborted)
      throw new ApiError(
        collection
          ? 'Stopped waiting for collection. The server may still be working; avoid starting another request immediately.'
          : 'The request was interrupted or timed out. Try refreshing.',
      )
    throw new ApiError('Cannot reach MediaLens. Check that the FastAPI backend is running.')
  } finally {
    clearTimeout(timeout)
    init.signal?.removeEventListener('abort', forward)
  }
}

export const api = {
  categories: (signal?: AbortSignal) =>
    request('/api/v1/news/categories', { signal }) as Promise<{ categories: string[] }>,
  news: (category: string, signal?: AbortSignal) =>
    request(`/api/v1/news?category=${encodeURIComponent(category)}&limit=6`, { signal }) as Promise<News>,
  events: (signal?: AbortSignal) =>
    request('/api/v1/events', { signal }) as Promise<{ events: Event[]; count: number }>,
  ready: (signal?: AbortSignal) =>
    request('/health/ready', { signal }) as Promise<{ status: string; checks: Record<string, boolean> }>,
  collect: (body: CollectionRequest, onCollectionId?: (id: string | undefined) => void) =>
    request(
      '/api/v1/reactions/search',
      { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) },
      true,
      onCollectionId,
    ) as Promise<Batch>,
  analyze: async (collection_id: string, reviewed_reactions: ReactionKey[]): Promise<Analysis> => {
    if (reviewed_reactions.some((record) => !canAnalyzePlatform(record.platform))) {
      throw new ApiError(
        'YouTube is available for source inspection only. Select reviewed Bluesky reactions for analytics.',
      )
    }
    const value = await request('/api/v1/sentiment/analyze', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ collection_id, reviewed_reactions, review_confirmed: true }),
    })
    const data = value as Analysis
    if (
      !data ||
      !isBatch(data.batch) ||
      data.collection_id !== collection_id ||
      !Array.isArray(data.outcomes) ||
      !data.counts ||
      !data.outcomes.every((outcome) =>
        outcome.status === 'skipped'
          ? outcome.sentiment === null
          : outcome.status === 'analyzed' &&
            canAnalyzePlatform(outcome.platform) &&
            ['Positive', 'Negative'].includes(outcome.sentiment || '') &&
            outcome.reviewed === true &&
            outcome.english_validation === 'accepted',
      )
    ) {
      throw new ApiError('The analysis response does not match the binary review policy.')
    }
    return data
  },
}

export function safeUrl(value: string): string | undefined {
  try {
    const url = new URL(value)
    return ['http:', 'https:'].includes(url.protocol) && !url.username && !url.password ? url.href : undefined
  } catch {
    return undefined
  }
}
export const humanize = (value: string) => value.replaceAll('_', ' ')
export function dateLabel(value: string | null): string {
  if (!value || Number.isNaN(Date.parse(value))) return 'Time unavailable'
  return new Intl.DateTimeFormat('en-IN', { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(value))
}
