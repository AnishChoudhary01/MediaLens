// Synthetic browser boundary fixtures; actual model inference is tested in Python and the live smoke.
import { test, expect, type Page } from '@playwright/test'
import baseFixture from './fixture-batch.json' with { type: 'json' }
// Explicitly synthetic Bluesky-only fixture for the permitted analytics path.
const fixture = {
  ...baseFixture,
  records: baseFixture.records.map((r) => ({
    ...r,
    reaction_id: `${r.platform}-${r.reaction_id}`,
    platform: 'bluesky' as const,
  })),
  sources: [
    { platform: 'bluesky', status: 'ok', returned_count: 4, metadata: { fixture: 'synthetic-not-live' } },
  ],
}

const token = 's'.repeat(32)
const event = {
  event_id: fixture.event.id,
  title: fixture.event.title,
  link: fixture.event.url,
  profile_key: 'tech',
  profile_version: '1',
}

async function collect(page: Page) {
  await page.route('**/health/ready', (route) => route.fulfill({ json: { status: 'ready', checks: {} } }))
  await page.route('**/api/v1/news/categories', (route) => route.fulfill({ json: { categories: ['india'] } }))
  await page.route('**/api/v1/news?**', (route) =>
    route.fulfill({ json: { category: 'india', articles: [], count: 0 } }),
  )
  await page.route('**/api/v1/events', (route) => route.fulfill({ json: { events: [event], count: 1 } }))
  await page.route('**/api/v1/reactions/search', (route) =>
    route.fulfill({ headers: { 'X-Collection-ID': token }, json: fixture }),
  )
  await page.goto('/')
  await page.getByRole('tab', { name: /Reviewed events/ }).click()
  await page.getByRole('button', { name: 'Select event', exact: true }).click()
  await page.getByRole('button', { name: 'Collect reactions', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Collection results' })).toBeVisible()
}

function analysis(reviewed: Set<string>, rejected = false) {
  let predicted = 0
  const outcomes = fixture.records.map((record) => {
    const approved = record.quality.eligible_reaction && reviewed.has(record.reaction_id)
    const analyzed = approved && !rejected
    return {
      platform: record.platform,
      reaction_id: record.reaction_id,
      reviewed: approved,
      reviewed_at: approved ? fixture.generated_at : null,
      status: analyzed ? 'analyzed' : 'skipped',
      sentiment: analyzed ? (predicted++ === 0 ? 'Positive' : 'Negative') : null,
      reason: !record.quality.eligible_reaction
        ? 'not_eligible'
        : !approved
          ? 'not_reviewed'
          : rejected
            ? 'invalid_or_non_english_text'
            : null,
      english_validation: !approved ? 'not_checked' : rejected ? 'rejected' : 'accepted',
    }
  })
  return {
    collection_id: token,
    status: predicted ? 'ok' : 'insufficient_data',
    model_id: 'sentiment-v1',
    policy_version: 'reviewed-english-v1',
    generated_at: fixture.generated_at,
    batch: fixture,
    outcomes,
    counts: {
      total: fixture.records.length,
      eligible: fixture.counts.eligible_reactions,
      reviewed: reviewed.size,
      analyzed: predicted,
      skipped: fixture.records.length - predicted,
      Positive: outcomes.filter((o) => o.sentiment === 'Positive').length,
      Negative: outcomes.filter((o) => o.sentiment === 'Negative').length,
    },
  }
}

test('explicit record review gates analysis and preserves quality flags alongside Positive/Negative', async ({
  page,
}) => {
  let calls = 0
  const eligible = fixture.records.filter((r) => r.quality.eligible_reaction)
  await page.route('**/api/v1/sentiment/analyze', async (route) => {
    calls++
    const body = route.request().postDataJSON()
    expect(body).toEqual({
      collection_id: token,
      review_confirmed: true,
      reviewed_reactions: eligible.map(({ platform, reaction_id }) => ({ platform, reaction_id })),
    })
    await new Promise((resolve) => setTimeout(resolve, 150))
    await route.fulfill({ json: analysis(new Set(eligible.map((r) => r.reaction_id))) })
  })
  await collect(page)
  await expect(page.getByRole('button', { name: 'Analyze reviewed reactions', exact: true })).toBeDisabled()
  const reviews = page.getByRole('checkbox', { name: /Review reaction/ })
  await expect(reviews).toHaveCount(eligible.length)
  await reviews.nth(0).check()
  await reviews.nth(1).check()
  await page.getByRole('button', { name: 'Analyze reviewed reactions', exact: true }).dblclick()
  await expect(page.getByText('Sentiment of the analyzed subset', { exact: true })).toBeVisible()
  expect(calls).toBe(1)
  await expect(page.locator('.sentiment-outcome.positive')).toHaveCount(1)
  await expect(page.locator('.sentiment-outcome.negative')).toHaveCount(1)
  await expect(
    page.locator('.record-card').getByText('Review required', { exact: true }).first(),
  ).toBeVisible()
  await expect(page.locator('.sentiment-results')).not.toContainText('Neutral')
  await reviews.nth(0).uncheck()
  await expect(page.locator('.sentiment-outcome')).toHaveCount(0)
})

test('language exclusions remain unlabeled and insufficient data is explicit', async ({ page }) => {
  const first = fixture.records.find((r) => r.quality.eligible_reaction)!
  await page.route('**/api/v1/sentiment/analyze', (route) =>
    route.fulfill({ json: analysis(new Set([first.reaction_id]), true) }),
  )
  await collect(page)
  await page
    .getByRole('checkbox', { name: /Review reaction/ })
    .first()
    .check()
  await page.getByRole('button', { name: 'Analyze reviewed reactions', exact: true }).click()
  await expect(page.getByText('No reviewed English reactions could be analyzed')).toBeVisible()
  await expect(page.locator('.sentiment-outcome').first()).toContainText('invalid or non english text')
  await expect(page.locator('.sentiment-outcome.positive,.sentiment-outcome.negative')).toHaveCount(0)
  await expect(page.locator('.sentiment-chart')).toHaveCount(0)
})

test('model failure keeps original collection and review selection', async ({ page }) => {
  await page.route('**/api/v1/sentiment/analyze', (route) =>
    route.fulfill({
      status: 503,
      json: {
        error: {
          message: 'The existing sentiment model is unavailable.',
          request_id: 'synthetic-model-error',
        },
      },
    }),
  )
  await collect(page)
  await page
    .getByRole('checkbox', { name: /Review reaction/ })
    .first()
    .check()
  await page.getByRole('button', { name: 'Analyze reviewed reactions', exact: true }).click()
  await expect(page.getByRole('alert')).toContainText('synthetic-model-error')
  await expect(page.locator('.record-card')).toHaveCount(4)
  await expect(page.getByRole('checkbox', { name: /Review reaction/ }).first()).toBeChecked()
  await expect(page.locator('.sentiment-outcome')).toHaveCount(0)
})

test('mobile review and sentiment results do not overflow', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  const first = fixture.records.find((r) => r.quality.eligible_reaction)!
  await page.route('**/api/v1/sentiment/analyze', (route) =>
    route.fulfill({ json: analysis(new Set([first.reaction_id])) }),
  )
  await collect(page)
  await page
    .getByRole('checkbox', { name: /Review reaction/ })
    .first()
    .check()
  await page.getByRole('button', { name: 'Analyze reviewed reactions', exact: true }).click()
  await expect(page.locator('.sentiment-outcome.positive')).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true)
})
