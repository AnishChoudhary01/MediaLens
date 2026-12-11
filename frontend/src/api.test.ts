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
