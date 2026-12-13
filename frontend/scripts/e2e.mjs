// End-to-end check of the main flows against the mock API (dev server must be running).
// Usage: node scripts/e2e.mjs [baseUrl] [outDir] [samplesDir]
import { createRequire } from 'node:module'
const require = createRequire(import.meta.url)
const { chromium } = require('playwright')
const base = process.argv[2] ?? 'http://localhost:5173'
const out = process.argv[3] ?? 'screenshots'
const samples = process.argv[4] ?? '../..'
const browser = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] })
const page = await browser.newPage({ viewport: { width: 1352, height: 647 } })
const errors = []
page.on('pageerror', e => errors.push(String(e)))
const ok = (cond, msg) => { if (!cond) { console.error('FAIL:', msg); process.exitCode = 1 } else console.log('ok  ', msg) }
const viewerReady = () => page.waitForFunction(() => !document.querySelector('.viewer-msg'), null, { timeout: 90000 })
const canvasBox = async () => page.locator('.viewer-canvas canvas').boundingBox()

await page.goto(base + '/dashboard'); await page.evaluate(() => localStorage.clear()); await page.goto(base + '/dashboard')

// 1. new case with two scans, jaw pre-filled from the file name
await page.goto(base + '/cases/new')
await page.setInputFiles('input[type=file]', [`${samples}/2/upper.stl`, `${samples}/2/lower.stl`])
ok(await page.locator('select[aria-label="Jaw of upper.stl"]').inputValue() === 'upper', 'jaw pre-filled from file name (upper)')
ok(await page.locator('select[aria-label="Jaw of lower.stl"]').inputValue() === 'lower', 'jaw pre-filled from file name (lower)')
await page.screenshot({ path: `${out}/e2e-1-new-case-files.png` })
await page.click('text=Submit case')
await page.waitForURL('**/dashboard')
ok(await page.locator('tr', { hasText: '#1043' }).locator('.chip').innerText() === 'Queued', 'new case #1043 appears as Queued')
await page.waitForFunction(() => [...document.querySelectorAll('tr')].some(r => r.textContent.includes('#1043') && r.textContent.includes('Ready for review')), null, { timeout: 30000 })
ok(true, 'case #1043 moves to Ready for review')
await page.locator('tr', { hasText: '#1043' }).locator('text=Open').click()
await viewerReady(); await page.waitForTimeout(800)
await page.screenshot({ path: `${out}/e2e-2-new-case-workspace.png` })
ok((await page.locator('.step-btn:has-text("2 · Margin")').isDisabled()), 'step 2 locked until the target is confirmed')

// 2. click a tooth in the 3D view to select it
const box = await canvasBox()
const before = await page.locator('.selected-chip b').innerText()
await page.mouse.click(box.x + box.width * 0.5, box.y + box.height * 0.47)
await page.waitForTimeout(300)
const picked = await page.locator('.selected-chip b').innerText()
ok(picked !== '—', `click in the viewer selects a tooth (was ${before}, now ${picked})`)
await page.selectOption('.step-panel select', '36')
await page.click('text=Confirm tooth 36')
await page.waitForSelector('text=Target confirmed')
ok(!(await page.locator('.step-btn:has-text("2 · Margin")').isDisabled()), 'confirming opens step 2')

// 3. margin step: edit a control point by dragging
await page.click('.step-btn:has-text("2 · Margin")')
await page.waitForSelector('text=Margin line'); await page.waitForTimeout(1200)
await page.screenshot({ path: `${out}/e2e-3-margin-closeup.png` })
await page.click('text=Edit margin points'); await page.waitForTimeout(300)
const h = await page.evaluate(() => {
  const v = window.__viewer, cam = v.camera, el = v.renderer.domElement.getBoundingClientRect()
  const hs = v.overlays.children.filter(o => o.userData.handle !== undefined)
  const p = hs[0].position.clone().project(cam)
  return { x: el.left + (p.x + 1) / 2 * el.width, y: el.top + (1 - p.y) / 2 * el.height, n: hs.length }
})
ok(h.n >= 8, `${h.n} margin handles shown`)
await page.mouse.move(h.x, h.y); await page.mouse.down(); await page.mouse.move(h.x + 8, h.y + 4, { steps: 5 }); await page.mouse.up()
await page.waitForTimeout(300)
await page.screenshot({ path: `${out}/e2e-4-margin-edit.png` })
ok(!(await page.locator('text=Save margin').isDisabled()), 'dragging a handle makes the margin editable to save')
await page.click('text=Save margin'); await page.waitForSelector('text=Edited by hand', { timeout: 30000 })
ok(true, 'saved margin shows as edited (new version)')
await page.check('text=Show on the colour map'); await page.waitForTimeout(800)
await page.screenshot({ path: `${out}/e2e-5-undercut-map.png` })

// 4. measure
await page.click('.measure-toggle')
const b2 = await canvasBox()
await page.mouse.click(b2.x + b2.width * 0.45, b2.y + b2.height * 0.5)
await page.mouse.click(b2.x + b2.width * 0.58, b2.y + b2.height * 0.5)
await page.waitForTimeout(300)
const dist = await page.locator('.measure-val').innerText()
ok(/\d+\.\d\d mm/.test(dist), `measure shows a distance (${dist})`)
await page.screenshot({ path: `${out}/e2e-6-measure.png` })

// 5. export
await page.click('.step-btn:has-text("4 · Export")')
await page.check('text=All teeth (zip of STLs)')
await page.click('text=Export STL + metadata')
await page.waitForSelector('.file-list a', { timeout: 60000 })
const files = await page.locator('.file-list a').allInnerTexts()
ok(files.some(f => f.endsWith('_tooth36.stl')) && files.some(f => f.endsWith('.zip')), `export files: ${files.join(', ')}`)
const dl = page.waitForEvent('download'); await page.locator('.file-list a').first().click(); const d = await dl
const p = await d.path(); const fs = await import('node:fs'); const buf = fs.readFileSync(p)
ok(buf.length === 84 + buf.readUInt32LE(80) * 50 && buf.readUInt32LE(80) > 1000, `tooth STL is a valid binary STL (${buf.readUInt32LE(80)} faces)`)
await page.screenshot({ path: `${out}/e2e-7-export.png` })

// 6. stubs answer "not part of the POC"
await page.click('.step-btn:has-text("3 · Crown")')
await page.click('text=Contacts')
await page.waitForSelector('.toast-stub', { timeout: 5000 })
ok(true, 'crown tool shows the not-in-POC toast')

// 7. audit log records the actions
await page.selectOption('select[aria-label="Role (demo)"]', 'lab_admin')
await page.goto(base + '/admin/audit'); await page.waitForTimeout(500)
const log = await page.locator('.audit-table').innerText()
ok(log.includes('Margin edited') && log.includes('Export created') && log.includes('Case created'), 'audit log has case, margin and export events')
await page.screenshot({ path: `${out}/e2e-8-audit.png` })

console.log(errors.length ? 'PAGE ERRORS:\n' + errors.join('\n') : 'no page errors')
await browser.close()
