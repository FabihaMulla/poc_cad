// Screenshots of every screen at the prototype size (1352×647) against the mock API.
// Usage: node scripts/screenshots.mjs [baseUrl] [outDir]   (dev server must be running; uses the preinstalled Playwright)
import { createRequire } from 'node:module'
const require = createRequire(import.meta.url)
const { chromium } = require('playwright')

const base = process.argv[2] ?? 'http://localhost:5173'
const out = process.argv[3] ?? 'screenshots'
const browser = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] })
const page = await browser.newPage({ viewport: { width: 1352, height: 647 } })
const errors = []
page.on('pageerror', e => errors.push(String(e)))
page.on('console', m => m.type() === 'error' && errors.push(m.text()))

async function role(r) {
  await page.selectOption('select[aria-label="Role (demo)"]', r)
  await page.waitForTimeout(300)
}
async function shot(name, url, { wait = 600, waitFor } = {}) {
  if (url) await page.goto(base + url)
  if (waitFor) await page.waitForFunction(waitFor, null, { timeout: 60000 })
  await page.waitForTimeout(wait)
  await page.screenshot({ path: `${out}/${name}.png` })
  console.log('saved', name)
}
const viewerReady = () => !document.querySelector('.viewer-msg')

await page.goto(base + '/dashboard')
await page.evaluate(() => localStorage.clear())
await page.goto(base + '/dashboard')
await shot('lab-tech-1-dashboard', null, { wait: 900 })
await shot('lab-tech-2-new-case', '/cases/new')
await shot('lab-tech-3-segment', '/cases/c-1042/workspace?step=segment', { waitFor: viewerReady, wait: 1500 })
await shot('lab-tech-3.1-margin', '/cases/c-1042/workspace?step=margin', { waitFor: () => !document.querySelector('.viewer-msg') && !!document.querySelector('.check'), wait: 2500 })
await shot('lab-tech-3.2-crown', '/cases/c-1042/workspace?step=crown', { waitFor: viewerReady, wait: 1500 })
await shot('lab-tech-3.3-export', '/cases/c-1042/workspace?step=export', { waitFor: viewerReady, wait: 1500 })
await shot('report', '/cases/c-1042/report', { waitFor: () => !!document.querySelector('.report'), wait: 500 })
await page.goto(base + '/dashboard'); await role('lab_admin')
await shot('lab-admin-1-dashboard', '/dashboard', { wait: 900 })
await shot('lab-admin-2-users', '/admin/users')
await shot('lab-admin-3-plan', '/admin/plan')
await shot('lab-admin-4-audit', '/admin/audit')
await role('platform_admin')
await shot('platform-admin', '/platform/rules')
await role('dentist_link')
await shot('dentist-link', '/review/demo', { waitFor: viewerReady, wait: 1500 })
await role('lab_technician')
await page.click('.avatar'); await page.click('text=Log out')
await shot('login', null, { wait: 400 })
console.log(errors.length ? 'ERRORS:\n' + errors.join('\n') : 'no console errors')
await browser.close()
