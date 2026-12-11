import { defineConfig, devices } from '@playwright/test'
const preview = process.env.PLAYWRIGHT_PREVIEW === '1'
const origin = preview ? 'http://127.0.0.1:4173' : 'http://127.0.0.1:5173'
export default defineConfig({
  testDir: './tests',
  testMatch: '*.spec.ts',
  timeout: 45_000,
  fullyParallel: false,
  workers: 1,
  reporter: 'list',
  use: { baseURL: origin, trace: 'retain-on-failure' },
  projects: [
    { name: 'chromium', use: { ...devices['Desktop Chrome'], viewport: { width: 1440, height: 1000 } } },
  ],
  webServer: {
    command: `node node_modules/vite/bin/vite.js ${preview ? 'preview ' : ''}--host 127.0.0.1`,
    url: origin,
    reuseExistingServer: !process.env.CI,
  },
})
