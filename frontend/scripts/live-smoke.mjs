// Explicit opt-in: real API access, real provider quota. No routes or responses are mocked.
import { chromium, expect } from '@playwright/test'
import { mkdir, writeFile } from 'node:fs/promises'
import { resolve } from 'node:path'

const origin = process.env.MEDIALENS_UI_URL || 'http://127.0.0.1:5173'
const output = resolve('../outputs/frontend_smoke', new Date().toISOString().replaceAll(':', '-'))
await mkdir(output, { recursive: true })
const browser = await chromium.launch()
const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } })
const pageErrors = []
page.on('pageerror', (error) => pageErrors.push(error.message))
try {
  await page.goto(origin)
  await expect(page.getByText('API ready', { exact: true })).toBeVisible({ timeout: 45_000 })
  await expect(page.locator('.story-card').first()).toBeVisible({ timeout: 45_000 })
  const news = await (await page.request.get(`${origin}/api/v1/news?category=india&limit=6`)).json()
  const discovery = await (await page.request.get(`${origin}/api/v1/events`)).json()
  const event = discovery.events.find((value) => value.profile_key === 'sports') || discovery.events[0]
  if (!event) throw new Error('No reviewed events available for live collection.')
  await page.screenshot({ path: resolve(output, 'desktop-news.png'), fullPage: true })
  await page.getByRole('tab', { name: /Reviewed events/ }).click()
  await page
    .locator('.story-card')
    .filter({ hasText: event.title })
    .getByRole('button', { name: 'Select event', exact: true })
    .click()
  await page.screenshot({ path: resolve(output, 'desktop-selected.png'), fullPage: true })
  const pending = page.waitForResponse(
    (response) =>
      response.url().endsWith('/api/v1/reactions/search') && response.request().method() === 'POST',
    { timeout: 210_000 },
  )
  const started = Date.now()
  await page.getByRole('button', { name: 'Collect reactions', exact: true }).click()
  const response = await pending
  const batch = await response.json()
  const reactionSeconds = (Date.now() - started) / 1000
  await expect(page.getByRole('heading', { name: 'Collection results' })).toBeVisible({ timeout: 20_000 })
  if (
    batch.schema_version !== '2.0' ||
    !batch.records.every(
      (record) =>
        typeof record.quality.needs_review === 'boolean' &&
        typeof record.quality.eligible_reaction === 'boolean',
    )
  )
    throw new Error('Quality contract missing')
  await page.locator('.results').evaluate((element) => element.scrollIntoView({ block: 'start' }))
  await page.screenshot({ path: resolve(output, 'desktop-results.png') })
  await page.getByLabel('Record quality filter').selectOption('eligible')
  await expect(page.locator('.record-card')).toHaveCount(Math.min(12, batch.counts.eligible_reactions))
  await page.getByLabel('Record quality filter').selectOption('all')
  await page.setViewportSize({ width: 390, height: 844 })
  await page.evaluate(() => window.scrollTo(0, 0))
  await page.screenshot({ path: resolve(output, 'mobile-news.png') })
  await page.locator('.results').evaluate((element) => element.scrollIntoView({ block: 'start' }))
  await page.screenshot({ path: resolve(output, 'mobile-results.png') })
  const noOverflow = await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)
  expect(noOverflow).toBe(true)
  expect(pageErrors).toEqual([])
  const summary = {
    tested_at: new Date().toISOString(),
    mock_data: false,
    origin,
    event_title: event.title,
    news_count: news.count,
    reviewed_events: discovery.count,
    reaction_http_status: response.status(),
    reaction_seconds: reactionSeconds,
    status: batch.status,
    counts: batch.counts,
    sources: batch.sources.map((source) => ({
      platform: source.platform,
      status: source.status,
      returned_count: source.returned_count,
    })),
    review_required: batch.records.filter((record) => record.quality.needs_review).length,
    mobile_no_overflow: noOverflow,
    browser_errors: pageErrors,
  }
  await writeFile(resolve(output, 'summary.json'), JSON.stringify(summary, null, 2))
  await writeFile(resolve(output, 'reaction-batch.json'), JSON.stringify(batch, null, 2))
  console.log(JSON.stringify({ output, ...summary }, null, 2))
} finally {
  await browser.close()
}
