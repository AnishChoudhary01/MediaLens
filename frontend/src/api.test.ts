import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { api, ApiError, dateLabel, isBatch, safeUrl } from './api'
import { DEFAULT_LIMITS, validLimits } from './components/CollectionPanel'
import fixture from '../tests/fixture-batch.json' with { type: 'json' }

const fetchMock = vi.fn<typeof fetch>()
beforeEach(() => vi.stubGlobal('fetch', fetchMock))
afterEach(() => {
  vi.unstubAllGlobals()
  vi.useRealTimers()
  fetchMock.mockReset()
})

describe('collection contract', () => {
  it.each([200, 429, 502, 503])('preserves a complete quality batch at HTTP %i', async (status) => {
    fetchMock.mockResolvedValue(new Response(JSON.stringify(fixture), { status }))
    const result = await api.collect({
      event_id: fixture.event.id,
      sources: ['youtube'],
      limits: DEFAULT_LIMITS,
    })
    expect(result).toEqual(fixture)
    expect(result.records[0].quality.needs_review).toBe(fixture.records[0].quality.needs_review)
    expect(fetchMock.mock.calls[0][1]?.credentials).toBe('omit')
    expect(JSON.parse(fetchMock.mock.calls[0][1]?.body as string)).toEqual({
      event_id: fixture.event.id,
      sources: ['youtube'],
      limits: DEFAULT_LIMITS,
    })
  })
  it('rejects missing quality flags instead of assuming eligibility', async () => {
    const data = structuredClone(fixture)
    Reflect.deleteProperty(data.records[0], 'quality')
    fetchMock.mockResolvedValue(new Response(JSON.stringify(data)))
    await expect(
      api.collect({ event_id: fixture.event.id, sources: ['youtube'], limits: DEFAULT_LIMITS }),
    ).rejects.toThrow('quality')
  })
  it('keeps structured API errors and request IDs', async () => {
    fetchMock.mockResolvedValue(
      new Response(
        JSON.stringify({
          error: {
            code: 'event_profile_required',
            message: 'Prepare a reviewed profile.',
            request_id: 'test-request',
          },
        }),
        { status: 422 },
      ),
    )
    await expect(
      api.collect({ event_id: fixture.event.id, sources: ['youtube'], limits: DEFAULT_LIMITS }),
    ).rejects.toMatchObject({ status: 422, requestId: 'test-request' })
  })
  it('handles unreachable backend', async () => {
    fetchMock.mockRejectedValue(new TypeError('Failed to fetch'))
    await expect(api.events()).rejects.toThrow('FastAPI backend')
  })
  it('handles non-JSON proxy errors', async () => {
    fetchMock.mockResolvedValue(new Response('<html>Bad gateway</html>', { status: 502 }))
    await expect(api.news('india')).rejects.toBeInstanceOf(ApiError)
  })
  it('times out without automatically retrying a provider collection', async () => {
    vi.useFakeTimers()
    fetchMock.mockImplementation(
      (_url, init) =>
        new Promise((_resolve, reject) =>
          init?.signal?.addEventListener('abort', () => reject(new DOMException('Aborted', 'AbortError'))),
        ),
    )
    const pending = expect(
      api.collect({ event_id: fixture.event.id, sources: ['youtube'], limits: DEFAULT_LIMITS }),
    ).rejects.toThrow('server may still be working')
    await vi.advanceTimersByTimeAsync(180_001)
    await pending
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })
  it('recognizes the supported batch shape only', () => {
    expect(isBatch(null)).toBe(false)
    expect(isBatch({ records: [] })).toBe(false)
    expect(isBatch(fixture)).toBe(true)
  })
})

describe('bounds and safe display', () => {
  it.each([0, 31, 1.2, NaN])('rejects invalid lookback %s', (days) =>
    expect(validLimits({ ...DEFAULT_LIMITS, days })).toBe(false),
  )
  it('uses valid conservative defaults', () => expect(validLimits(DEFAULT_LIMITS)).toBe(true))
  it.each(['javascript:alert(1)', 'data:text/html,test', 'https://user:secret@example.com', '/relative'])(
    'does not link unsafe URLs: %s',
    (value) => expect(safeUrl(value)).toBeUndefined(),
  )
  it('keeps legitimate public source links', () =>
    expect(safeUrl('https://bsky.app/profile/example/post/123')).toBe(
      'https://bsky.app/profile/example/post/123',
    ))
  it.each([null, '', 'bad timestamp'])('renders unavailable dates honestly: %s', (value) =>
    expect(dateLabel(value)).toBe('Time unavailable'),
  )
})

describe('reviewed English sentiment contract', () => {
  const token = 'a'.repeat(32)
  const keys = [{ platform: 'bluesky' as const, reaction_id: fixture.records[0].reaction_id }]
  function result(label: string | null = 'Positive') {
    return {
      collection_id: token,
      status: 'ok',
      model_id: 'sentiment-v1',
      policy_version: 'reviewed-english-v1',
      generated_at: fixture.generated_at,
      batch: { ...fixture, records: fixture.records.map((r) => ({ ...r, platform: 'bluesky' })) },
      counts: { total: 4, eligible: 2, reviewed: 1, analyzed: 1, skipped: 3, Positive: 1, Negative: 0 },
      outcomes: fixture.records.map((r, i) => ({
        platform: 'bluesky',
        reaction_id: r.reaction_id,
        status: i === 0 ? 'analyzed' : 'skipped',
        sentiment: i === 0 ? label : null,
        reviewed: i === 0,
        reviewed_at: i === 0 ? fixture.generated_at : null,
        english_validation: i === 0 ? 'accepted' : 'not_checked',
        reason: i === 0 ? null : r.quality.eligible_reaction ? 'not_reviewed' : 'not_eligible',
      })),
    }
  }
  it('captures the opaque collection ID without altering the batch', async () => {
    const callback = vi.fn()
    fetchMock.mockResolvedValue(
      new Response(JSON.stringify(fixture), { headers: { 'X-Collection-ID': token } }),
    )
    expect(
      await api.collect(
        { event_id: fixture.event.id, sources: ['youtube'], limits: DEFAULT_LIMITS },
        callback,
      ),
    ).toEqual(fixture)
    expect(callback).toHaveBeenCalledWith(token)
  })
  it('sends IDs and explicit review confirmation, never client text or quality flags', async () => {
    const data = result()
    fetchMock.mockResolvedValue(new Response(JSON.stringify(data)))
    expect(await api.analyze(token, keys)).toEqual(data)
    expect(JSON.parse(fetchMock.mock.calls[0][1]?.body as string)).toEqual({
      collection_id: token,
      reviewed_reactions: keys,
      review_confirmed: true,
    })
  })
  it.each(['Neutral', 'Agree', 'Disagree', null])('rejects unsupported analyzed label %s', async (label) => {
    fetchMock.mockResolvedValue(new Response(JSON.stringify(result(label))))
    await expect(api.analyze(token, keys)).rejects.toThrow('binary review policy')
  })
  it('rejects analyzed text without review', async () => {
    const data = result()
    data.outcomes[0].reviewed = false
    fetchMock.mockResolvedValue(new Response(JSON.stringify(data)))
    await expect(api.analyze(token, keys)).rejects.toThrow('binary review policy')
  })
  it('surfaces safe model-unavailable responses', async () => {
    fetchMock.mockResolvedValue(
      new Response(
        JSON.stringify({
          error: {
            message: 'The existing sentiment model is unavailable.',
            request_id: 'unit-model-failure',
          },
        }),
        { status: 503 },
      ),
    )
    await expect(api.analyze(token, keys)).rejects.toMatchObject({
      status: 503,
      requestId: 'unit-model-failure',
    })
  })
})

describe('provider-separated analytics presentation', () => {
  it('blocks YouTube analysis before any request is sent', async () => {
    await expect(
      api.analyze('a'.repeat(32), [{ platform: 'youtube', reaction_id: 'synthetic' }]),
    ).rejects.toThrow('source inspection only')
    expect(fetchMock).not.toHaveBeenCalled()
  })
  it('blocks mixed-provider inference rather than pooling sources', async () => {
    await expect(
      api.analyze('a'.repeat(32), [
        { platform: 'bluesky', reaction_id: 'one' },
        { platform: 'youtube', reaction_id: 'two' },
      ]),
    ).rejects.toThrow('source inspection only')
    expect(fetchMock).not.toHaveBeenCalled()
  })
})
