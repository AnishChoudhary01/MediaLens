// All API responses in this file are explicitly synthetic presentation fixtures.
import { test, expect, type Page } from '@playwright/test'
import { mkdir } from 'node:fs/promises'
import { resolve } from 'node:path'
import original from './fixture-batch.json' with { type: 'json' }
import type { Batch } from '../src/types'

const issues = new WeakMap<Page, string[]>()
test.beforeEach(async ({ page }) => {
  const errors: string[] = []
  issues.set(page, errors)
  page.on('pageerror', (error) => errors.push(error.message))
  page.on('console', (message) => {
    if (
      message.type() === 'error' &&
      !message.text().startsWith('Failed to load resource: the server responded with a status of')
    )
      errors.push(message.text())
  })
})
test.afterEach(async ({ page }) => {
  expect(issues.get(page)).toEqual([])
})

const folder = resolve('../outputs/electric-bento/states')
const base = original as unknown as Batch
const bluesky: Batch = {
  ...base,
  records: base.records.map((record) => ({
    ...record,
    reaction_id: `${record.platform}-${record.reaction_id}`,
    platform: 'bluesky',
    context_origin: 'synthetic_fixture',
    record_kind: 'post',
  })),
  sources: [
    { platform: 'bluesky', status: 'ok', returned_count: 4, metadata: { fixture: 'synthetic-not-live' } },
  ],
}
const event = {
  event_id: base.event.id,
  title: base.event.title,
  link: base.event.url,
  profile_key: 'tech',
  profile_version: '1',
}
const article = {
  event_id: 'evt_bbbbbbbbbbbbbbbbbbbbbbbb',
  title: 'Unreviewed synthetic headline for design validation',
  link: 'https://example.invalid/fixture',
  profile_status: 'required',
  profile_version: null,
}

async function setup(page: Page) {
  await page.route('**/health/ready', (route) => route.fulfill({ json: { status: 'ready', checks: {} } }))
  await page.route('**/api/v1/news/categories', (route) =>
    route.fulfill({
      json: { categories: ['india', 'world', 'business', 'sports', 'entertainment', 'tech'] },
    }),
  )
  await page.route('**/api/v1/events', (route) => route.fulfill({ json: { events: [event], count: 1 } }))
  await page.route('**/api/v1/news?**', (route) =>
    route.fulfill({
      json: { category: 'india', articles: [article, { ...event, profile_status: 'reviewed' }], count: 2 },
    }),
  )
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await mkdir(folder, { recursive: true })
}
async function shot(page: Page, name: string, selector?: string) {
  if (selector) await page.locator(selector).evaluate((el) => el.scrollIntoView({ block: 'start' }))
  await page.evaluate(() => document.fonts.ready)
  await page.screenshot({ path: resolve(folder, `${name}.png`) })
}
async function select(page: Page) {
  await page.getByRole('tab', { name: /Reviewed events/ }).click()
  await page.getByRole('button', { name: 'Select event', exact: true }).click()
}

test('bento navigation, responsive layout and reduced motion', async ({ page }) => {
  await setup(page)
  await page.goto('/')
  await expect(page.locator('.hero-card h2')).toContainText('Beyond the')
  await expect(page.locator('.hero-card')).toHaveCSS('background-color', 'rgb(80, 48, 229)')
  await expect(page.locator('.story-card')).toHaveCount(2)
  await page.getByRole('button', { name: 'Collapse navigation', exact: true }).click()
  await expect(page.locator('.app-shell')).toHaveClass(/nav-collapsed/)
  await page.getByRole('button', { name: 'Expand navigation', exact: true }).click()
  for (const [name, width, height] of [
    ['small-mobile', 320, 820],
    ['mobile', 390, 844],
    ['tablet', 768, 1024],
    ['wide-tablet', 1024, 900],
    ['laptop', 1280, 900],
    ['desktop', 1440, 1000],
    ['wide-desktop', 1920, 1080],
  ] as const) {
    await page.setViewportSize({ width, height })
    await page.evaluate(() => window.scrollTo(0, 0))
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), name).toBe(
      true,
    )
    await shot(page, `${name}-discovery`)
  }
  await page.setViewportSize({ width: 390, height: 844 })
  await page.getByRole('button', { name: 'Open navigation', exact: true }).click()
  await expect(page.getByRole('dialog', { name: 'Workspace navigation' })).toBeVisible()
  await shot(page, 'mobile-navigation')
  await page.keyboard.press('Escape')
  await expect(page.getByRole('button', { name: 'Open navigation', exact: true })).toBeFocused()
  await page.getByRole('button', { name: 'About quality flags', exact: true }).click()
  await expect(page.getByRole('dialog')).toBeVisible()
  await shot(page, 'quality-guide')
  await page.keyboard.press('Escape')
  expect(await page.evaluate(() => window.matchMedia('(prefers-reduced-motion: reduce)').matches)).toBe(true)
})

test('loading, reviewed collection, permitted sentiment and error state captures', async ({ page }) => {
  test.setTimeout(60_000)
  await setup(page)
  let release!: () => void
  const gate = new Promise<void>((resolve) => {
    release = resolve
  })
  await page.route('**/api/v1/news?**', async (route) => {
    await gate
    await route.fulfill({ json: { category: 'india', articles: [article], count: 1 } })
  })
  await page.goto('/')
  await expect(page.getByText('Loading headlines…', { exact: true })).toBeVisible()
  await shot(page, 'loading-news')
  release()
  await expect(page.locator('.story-card')).toHaveCount(1)
  await page.getByRole('textbox', { name: 'Filter headlines' }).fill('does-not-exist')
  await expect(page.getByText('No matching stories')).toBeVisible()
  await shot(page, 'empty-search', '.discovery')
  await select(page)
  await shot(page, 'selected-event', '.workspace-grid')
  let releaseCollection!: () => void
  const collecting = new Promise<void>((resolve) => {
    releaseCollection = resolve
  })
  await page.route('**/api/v1/reactions/search', async (route) => {
    await collecting
    await route.fulfill({ headers: { 'X-Collection-ID': 'd'.repeat(32) }, json: bluesky })
  })
  await page.getByRole('button', { name: 'Collect reactions', exact: true }).click()
  await expect(page.getByText('Waiting for official sources · no automatic retries')).toBeVisible()
  await shot(page, 'collecting', '.collection-panel')
  releaseCollection()
  await expect(page.getByRole('heading', { name: 'Collection results' })).toBeVisible()
  await shot(page, 'collection-success', '.results')
  const candidates = bluesky.records.filter((r) => r.quality.eligible_reaction)
  const chosen = new Set(candidates.map((r) => r.reaction_id))
  let index = 0
  const outcomes = bluesky.records.map((r) => ({
    platform: r.platform,
    reaction_id: r.reaction_id,
    status: chosen.has(r.reaction_id) ? 'analyzed' : 'skipped',
    reviewed: chosen.has(r.reaction_id),
    reviewed_at: chosen.has(r.reaction_id) ? base.generated_at : null,
    sentiment: chosen.has(r.reaction_id) ? (index++ ? 'Negative' : 'Positive') : null,
    reason: chosen.has(r.reaction_id) ? null : 'not_eligible',
    english_validation: chosen.has(r.reaction_id) ? 'accepted' : 'not_checked',
  }))
  await page.route('**/api/v1/sentiment/analyze', (route) =>
    route.fulfill({
      json: {
        collection_id: 'd'.repeat(32),
        status: 'ok',
        model_id: 'sentiment-v1',
        policy_version: 'reviewed-english-v1',
        generated_at: base.generated_at,
        batch: bluesky,
        outcomes,
        counts: { total: 4, eligible: 2, reviewed: 2, analyzed: 2, skipped: 2, Positive: 1, Negative: 1 },
      },
    }),
  )
  const reviews = page.getByRole('checkbox', { name: /Review reaction/ })
  await reviews.nth(0).check()
  await reviews.nth(1).check()
  await page.getByRole('button', { name: 'Analyze reviewed reactions', exact: true }).click()
  await expect(page.locator('.sentiment-outcome.positive')).toHaveCount(1)
  await expect(page.locator('.sentiment-outcome.negative')).toHaveCount(1)
  await shot(page, 'sentiment-desktop', '.sentiment-panel')
  await shot(page, 'reviewed-records', '.records-toolbar')
  await page.setViewportSize({ width: 390, height: 844 })
  await shot(page, 'sentiment-mobile', '.sentiment-panel')
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
  await page.setViewportSize({ width: 1440, height: 1000 })
  await page.route('**/api/v1/news?**', (route) =>
    route.fulfill({
      status: 502,
      json: { error: { message: 'Synthetic upstream failure for design testing.' } },
    }),
  )
  await page.getByRole('button', { name: 'Refresh news', exact: true }).click()
  await page.getByRole('tab', { name: /Latest headlines/ }).click()
  await expect(page.getByRole('alert')).toContainText('Synthetic upstream failure')
  await shot(page, 'error-news', '.discovery')
})

test('YouTube source inspection cannot enable derived analytics', async ({ page }) => {
  await setup(page)
  const onlyYoutube = {
    ...base,
    records: base.records.filter((r) => r.platform === 'youtube'),
    sources: base.sources.filter((s) => s.platform === 'youtube'),
    counts: { ...base.counts, returned: 3, observed_returned: 3, unique_nonempty: 3, eligible_reactions: 2 },
  }
  await page.route('**/api/v1/reactions/search', (route) =>
    route.fulfill({ headers: { 'X-Collection-ID': 'y'.repeat(32) }, json: onlyYoutube }),
  )
  let requests = 0
  await page.route('**/api/v1/sentiment/analyze', (route) => {
    requests++
    return route.abort()
  })
  await page.goto('/')
  await select(page)
  await page.getByRole('button', { name: 'Collect reactions', exact: true }).click()
  await expect(page.getByText('YouTube is inspection-only. No Bluesky data to chart.')).toBeVisible()
  for (const checkbox of await page.getByRole('checkbox', { name: /Review reaction/ }).all())
    await expect(checkbox).toBeDisabled()
  await expect(page.getByRole('button', { name: 'Analyze reviewed reactions', exact: true })).toBeDisabled()
  expect(requests).toBe(0)
  await shot(page, 'youtube-inspection-only', '.results')
})

test('collection outcome and insufficient-sentiment presentation captures', async ({ page }) => {
  test.setTimeout(60_000)
  await setup(page)
  let mode = 'empty'
  const empty = {
    ...bluesky,
    status: 'empty',
    records: [],
    counts: {
      ...bluesky.counts,
      returned: 0,
      observed_returned: 0,
      unique_nonempty: 0,
      eligible_reactions: 0,
      content_types: {},
      event_relevance: {},
    },
  }
  await page.route('**/api/v1/reactions/search', (route) => {
    const json =
      mode === 'blocked'
        ? {
            ...empty,
            status: 'blocked',
            counts: { ...empty.counts, returned: null, coverage_complete: false },
            sources: [
              {
                platform: 'bluesky',
                status: 'blocked_public_search',
                returned_count: null,
                metadata: { error: 'authentication_or_access_required' },
              },
            ],
          }
        : mode === 'insufficient_reactions'
          ? {
              ...bluesky,
              status: mode,
              records: bluesky.records.filter((r) => !r.quality.eligible_reaction),
              counts: { ...bluesky.counts, unique_nonempty: 2, eligible_reactions: 0 },
            }
          : mode === 'partial'
            ? { ...bluesky, status: mode, counts: { ...bluesky.counts, coverage_complete: false } }
            : empty
    return route.fulfill({
      status: mode === 'blocked' ? 503 : 200,
      headers: { 'X-Collection-ID': 'c'.repeat(32) },
      json,
    })
  })
  await page.goto('/')
  await select(page)
  for (const state of ['empty', 'blocked', 'partial', 'insufficient_reactions']) {
    mode = state
    await page.getByRole('button', { name: 'Collect reactions', exact: true }).click()
    await expect(page.locator('.results>.section-title .tag')).toHaveText(state.replaceAll('_', ' '))
    await shot(page, `collection-${state}`, '.results')
  }
})
