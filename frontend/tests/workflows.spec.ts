import { test, expect, type Page } from '@playwright/test'
import fixture from './fixture-batch.json' with { type: 'json' }

const event = {
  event_id: fixture.event.id,
  title: fixture.event.title,
  link: fixture.event.url,
  profile_key: 'tech',
  profile_version: '1',
}
const unknown = {
  event_id: 'evt_aaaaaaaaaaaaaaaaaaaaaaaa',
  title: 'Unreviewed synthetic news article',
  link: 'https://example.invalid/unreviewed',
  profile_status: 'required',
  profile_version: null,
}

async function mockDiscovery(page: Page) {
  await page.route('**/health/ready', (route) => route.fulfill({ json: { status: 'ready', checks: {} } }))
  await page.route('**/api/v1/news/categories', (route) =>
    route.fulfill({
      json: { categories: ['india', 'world', 'business', 'sports', 'entertainment', 'tech'] },
    }),
  )
  await page.route('**/api/v1/events', (route) => route.fulfill({ json: { events: [event], count: 1 } }))
  await page.route('**/api/v1/news?**', (route) =>
    route.fulfill({
      json: { category: 'india', articles: [unknown, { ...event, profile_status: 'reviewed' }], count: 2 },
    }),
  )
}
async function selectReviewed(page: Page) {
  await page.getByRole('tab', { name: /Reviewed events/ }).click()
  await page.getByRole('button', { name: 'Select event', exact: true }).click()
}

test.beforeEach(async ({ page }) => {
  await mockDiscovery(page)
})

test('discovery, profile gating, category fetch and headline filtering', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByRole('heading', { name: 'News & reactions.' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Collect reactions', exact: true })).toBeDisabled()
  await expect(page.getByRole('button', { name: 'Profile required', exact: true })).toBeDisabled()
  const categoryRequest = page.waitForRequest((request) => request.url().includes('category=business'))
  await page.getByRole('button', { name: 'Business', exact: true }).click()
  await categoryRequest
  await page.getByRole('textbox', { name: 'Filter headlines' }).fill('not-a-match')
  await expect(page.getByText('No matching stories')).toBeVisible()
  await page.getByRole('button', { name: 'Clear filter' }).click()
  await expect(page.getByText(unknown.title)).toBeVisible()
})

test('collects once with bounded limits, displays and preserves quality/review evidence', async ({
  page,
}) => {
  let calls = 0
  await page.route('**/api/v1/reactions/search', async (route) => {
    calls++
    expect(route.request().postDataJSON()).toEqual({
      event_id: event.event_id,
      sources: ['youtube', 'bluesky'],
      limits: { days: 7, videos_per_event: 3, comments_per_video: 10, posts_per_event: 10 },
    })
    await new Promise((resolve) => setTimeout(resolve, 250))
    await route.fulfill({ json: fixture })
  })
  const errors: string[] = []
  page.on('pageerror', (error) => errors.push(error.message))
  await page.goto('/')
  await selectReviewed(page)
  await page.getByRole('button', { name: 'Collect reactions', exact: true }).dblclick()
  await expect(page.getByRole('heading', { name: 'Collection results' })).toBeVisible()
  expect(calls).toBe(1)
  await expect(
    page.locator('.record-card').getByText('Review required', { exact: true }).first(),
  ).toBeVisible()
  await expect(page.getByText('news relay', { exact: true }).first()).toBeVisible()
  await page.getByLabel('Record quality filter').selectOption('eligible')
  await expect(page.locator('.record-card')).toHaveCount(fixture.counts.eligible_reactions)
  await page.getByLabel('Record quality filter').selectOption('news')
  await expect(page.locator('.record-card')).toHaveCount(2)
  await page.getByLabel('Record quality filter').selectOption('all')
  await page.getByLabel('Record source filter').selectOption('bluesky')
  await expect(page.locator('.record-card')).toHaveCount(1)
  await page.locator('.record-card summary').click()
  await expect(page.locator('.record-card pre')).toContainText('needs_review')
  await expect(page.locator('.record-card pre')).toContainText('classification_method')
  await page.getByText('Collection provenance', { exact: true }).click()
  await expect(page.locator('.batch-details pre')).toContainText(fixture.event.fingerprint)
  expect(errors).toEqual([])
})

test('partial collection keeps usable records and unknown totals', async ({ page }) => {
  const data = structuredClone(fixture)
  data.status = 'partial'
  data.records = data.records.filter((record) => record.platform === 'youtube')
  data.counts.returned = null as unknown as number
  data.counts.observed_returned = 3
  data.counts.unique_nonempty = 3
  data.counts.content_types = { reaction_candidate: 2, news_relay: 1 }
  data.counts.event_relevance = { context_match: 2, event_match: 1 }
  data.counts.requested_sources_unavailable = 1
  data.counts.coverage_complete = false
  data.sources[1].status = 'failed'
  data.sources[1].returned_count = null as unknown as number
  await page.route('**/api/v1/reactions/search', (route) => route.fulfill({ json: data }))
  await page.goto('/')
  await selectReviewed(page)
  await page.getByRole('button', { name: 'Collect reactions', exact: true }).click()
  await expect(page.getByText('Partial collection — some data is unavailable')).toBeVisible()
  await expect(page.getByText('Returned count unknown')).toBeVisible()
  await expect(page.locator('.record-card')).toHaveCount(3)
})

test('non-200 quota batch retains source diagnostics and empty chart state', async ({ page }) => {
  const data = {
    ...fixture,
    status: 'failed',
    records: [],
    counts: {
      ...fixture.counts,
      returned: null,
      observed_returned: 0,
      unique_nonempty: 0,
      eligible_reactions: 0,
      coverage_complete: false,
    },
    sources: [
      {
        platform: 'youtube',
        status: 'failed',
        returned_count: null,
        metadata: { error: 'quota_or_rate_limit' },
      },
    ],
  }
  await page.route('**/api/v1/reactions/search', (route) => route.fulfill({ status: 429, json: data }))
  await page.goto('/')
  await selectReviewed(page)
  await page.getByRole('button', { name: 'Collect reactions', exact: true }).click()
  await expect(page.getByText('Collection could not be completed')).toBeVisible()
  await expect(page.getByText('No retained records to chart.')).toBeVisible()
  await page.getByText('Source diagnostics', { exact: true }).click()
  await expect(page.locator('.source-result pre')).toContainText('quota_or_rate_limit')
})

test('insufficient data does not imply eligible reactions or sentiment', async ({ page }) => {
  const records = fixture.records.filter((record) => !record.quality.eligible_reaction)
  const counts = {
    ...fixture.counts,
    unique_nonempty: records.length,
    eligible_reactions: 0,
    returned: records.length,
    observed_returned: records.length,
    content_types: { news_relay: records.length },
    event_relevance: { event_match: records.length },
  }
  await page.route('**/api/v1/reactions/search', (route) =>
    route.fulfill({ json: { ...fixture, status: 'insufficient_reactions', records, counts } }),
  )
  await page.goto('/')
  await selectReviewed(page)
  await page.getByRole('button', { name: 'Collect reactions', exact: true }).click()
  await expect(page.getByText('Not enough eligible reactions', { exact: true })).toBeVisible()
  await expect(page.locator('.record-card')).toHaveCount(2)
})

test('structured errors expose request ID and allow a deliberate retry', async ({ page }) => {
  await page.route('**/api/v1/reactions/search', (route) =>
    route.fulfill({
      status: 503,
      json: {
        error: { message: 'Reviewed event configuration is unavailable.', request_id: 'synthetic-request' },
      },
    }),
  )
  await page.goto('/')
  await selectReviewed(page)
  await page.getByRole('button', { name: 'Collect reactions', exact: true }).click()
  await expect(page.getByRole('alert')).toContainText('Reviewed event configuration is unavailable.')
  await expect(page.getByRole('alert')).toContainText('synthetic-request')
  await expect(page.getByRole('button', { name: 'Collect reactions', exact: true })).toBeEnabled()
})

test('source and limit validation prevents invalid collection', async ({ page }) => {
  await page.goto('/')
  await selectReviewed(page)
  await page.getByRole('checkbox').nth(0).uncheck()
  await page.getByRole('checkbox').nth(1).uncheck()
  await expect(page.getByRole('button', { name: 'Collect reactions', exact: true })).toBeDisabled()
  await page.getByRole('checkbox').nth(0).check()
  await page.getByText('Collection limits', { exact: true }).click()
  await page.getByRole('spinbutton', { name: 'Lookback days' }).fill('31')
  await expect(page.getByRole('button', { name: 'Collect reactions', exact: true })).toBeDisabled()
  await expect(page.getByRole('alert')).toContainText('whole numbers')
})

test('public text is escaped and unsafe source URLs are not linked', async ({ page }) => {
  const data = structuredClone(fixture)
  data.records[0].original_text = '<img src=x onerror="window.pwned=true">'
  data.records[0].source_url = 'javascript:alert(1)'
  await page.route('**/api/v1/reactions/search', (route) => route.fulfill({ json: data }))
  await page.goto('/')
  await selectReviewed(page)
  await page.getByRole('button', { name: 'Collect reactions', exact: true }).click()
  await expect(page.locator('.record-card').first().locator('.original-text')).toContainText('<img')
  await expect(page.locator('.record-card').first().locator('img')).toHaveCount(0)
  await expect(
    page.locator('.record-card').first().getByRole('link', { name: 'Original source' }),
  ).toHaveCount(0)
})

test('mobile layout, keyboard guide and focus restoration', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/')
  await expect(page.getByText(unknown.title)).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true)
  await page.getByRole('button', { name: 'About quality flags' }).click()
  await expect(page.getByRole('dialog')).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(page.getByRole('dialog')).not.toBeVisible()
  await expect(page.getByRole('button', { name: 'About quality flags' })).toBeFocused()
  await selectReviewed(page)
  await expect(page.getByRole('button', { name: 'Collect reactions', exact: true })).toBeEnabled()
})

test('discovery failure can recover without erasing the reviewed-event path', async ({ page }) => {
  await page.route('**/api/v1/news?**', (route) =>
    route.fulfill({
      status: 502,
      json: { error: { message: 'News collection is temporarily unavailable.' } },
    }),
  )
  await page.goto('/')
  await expect(page.getByRole('alert')).toContainText('News collection is temporarily unavailable.')
  await selectReviewed(page)
  await expect(page.getByRole('button', { name: 'Collect reactions', exact: true })).toBeEnabled()
})

test('empty results are explicit and blocked credentials stay visible', async ({ page }) => {
  const empty = {
    ...fixture,
    status: 'empty',
    records: [],
    sources: [{ platform: 'youtube', status: 'empty', returned_count: 0, metadata: {} }],
    counts: {
      ...fixture.counts,
      returned: 0,
      observed_returned: 0,
      unique_nonempty: 0,
      eligible_reactions: 0,
      content_types: {},
      event_relevance: {},
    },
  }
  await page.route('**/api/v1/reactions/search', (route) => route.fulfill({ json: empty }))
  await page.goto('/')
  await selectReviewed(page)
  await page.getByRole('button', { name: 'Collect reactions', exact: true }).click()
  await expect(page.getByText('No public records found', { exact: true })).toBeVisible()
  await expect(page.getByText('No retained records to chart.')).toBeVisible()
  await page.route('**/api/v1/reactions/search', (route) =>
    route.fulfill({
      status: 503,
      json: {
        ...empty,
        status: 'blocked',
        sources: [
          {
            platform: 'youtube',
            status: 'blocked_missing_credentials',
            returned_count: null,
            metadata: { error: 'credentials_unavailable' },
          },
        ],
        counts: {
          ...empty.counts,
          returned: null,
          coverage_complete: false,
          requested_sources_unavailable: 1,
        },
      },
    }),
  )
  await page.getByRole('button', { name: 'Collect reactions', exact: true }).click()
  await expect(page.getByText('Collection blocked — check source access')).toBeVisible()
  await expect(page.getByText('Returned count unknown')).toBeVisible()
})

test('record pagination and filter reset preserve displayed counts', async ({ page }) => {
  const records = Array.from({ length: 14 }, (_, i) => ({
    ...fixture.records[0],
    reaction_id: 'page-' + i,
    original_text: 'Synthetic pagination record ' + i,
  }))
  await page.route('**/api/v1/reactions/search', (route) =>
    route.fulfill({
      json: {
        ...fixture,
        records,
        counts: {
          ...fixture.counts,
          unique_nonempty: 14,
          eligible_reactions: 14,
          returned: 14,
          observed_returned: 14,
        },
      },
    }),
  )
  await page.goto('/')
  await selectReviewed(page)
  await page.getByRole('button', { name: 'Collect reactions', exact: true }).click()
  await expect(page.locator('.record-card')).toHaveCount(12)
  await page.getByRole('button', { name: 'Next', exact: true }).click()
  await expect(page.locator('.record-card')).toHaveCount(2)
  await page.getByLabel('Record source filter').selectOption('bluesky')
  await expect(page.getByText('No records in this view')).toBeVisible()
  await page.getByLabel('Record source filter').selectOption('all')
  await expect(page.locator('.record-card')).toHaveCount(12)
  await expect(page.getByText('Page 1 of 2')).toBeVisible()
})

test('keyboard tabs and mobile results keep the whole workflow accessible', async ({ page }) => {
  await page.route('**/api/v1/reactions/search', (route) => route.fulfill({ json: fixture }))
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/')
  await page.getByRole('tab', { name: /Latest headlines/ }).focus()
  await page.keyboard.press('ArrowRight')
  await expect(page.getByRole('tab', { name: /Reviewed events/ })).toBeFocused()
  await expect(page.getByRole('tab', { name: /Reviewed events/ })).toHaveAttribute('aria-selected', 'true')
  await page.getByRole('button', { name: 'Select event', exact: true }).click()
  await page.getByRole('button', { name: 'Collect reactions', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Collection results' })).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true)
  await expect(page.locator('.chart svg').first()).toBeVisible()
})
