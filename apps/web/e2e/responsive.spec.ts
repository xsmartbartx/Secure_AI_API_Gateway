import { expect, test } from './fixtures'

const PAGES = ['/', '/pricing', '/security', '/data-handling', '/app', '/app/keys', '/app/logs', '/app/usage', '/app/playground', '/app/billing', '/app/settings']

test.describe('390px phone', () => {
  test.use({ viewport: { width: 390, height: 844 } })

  for (const path of PAGES) {
    test(`no horizontal scroll on ${path}`, async ({ page }) => {
      await page.goto(path)
      await expect(page.locator('h1').first()).toBeVisible()
      const { sw, cw } = await page.evaluate(() => ({ sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth }))
      expect(sw).toBeLessThanOrEqual(cw)
    })
  }

  test('no horizontal scroll with rows in the keys table', async ({ page, gateway }) => {
    await gateway.createKey('phone-key')
    await page.goto('/app/keys')
    await expect(page.getByRole('cell', { name: 'phone-key' })).toBeVisible()
    const { sw, cw } = await page.evaluate(() => ({ sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth }))
    expect(sw).toBeLessThanOrEqual(cw)
  })

  test('the dashboard menu opens and closes and navigates', async ({ page }) => {
    await page.goto('/app')
    const nav = page.getByRole('navigation', { name: 'Dashboard' })
    await expect(nav).not.toBeInViewport()
    await page.getByRole('button', { name: 'Open menu' }).click()
    await expect(nav).toBeInViewport()
    await nav.getByRole('link', { name: 'API keys' }).click()
    await expect(page).toHaveURL(/\/app\/keys$/)
    await expect(nav).not.toBeInViewport() // closes after navigating
  })

  test('Escape closes the dashboard menu and returns to its button', async ({ page }) => {
    await page.goto('/app')
    const open = page.getByRole('button', { name: 'Open menu' })
    await open.click()
    await expect(page.getByRole('dialog', { name: 'Menu' })).toBeVisible()
    await page.keyboard.press('Escape')
    await expect(page.getByRole('dialog', { name: 'Menu' })).toBeHidden()
    await expect(open).toBeFocused()
  })
})

test('the sidebar marks the current page, and the NEXORA theme switch changes the dashboard', async ({ page }) => {
  await page.goto('/app/keys')
  const nav = page.getByRole('navigation', { name: 'Dashboard' })
  await expect(nav.locator('[aria-current=page]')).toHaveText('API keys')
  const background = () => page.locator('.nexora-app').evaluate(e => getComputedStyle(e).backgroundColor)
  await page.getByRole('radio', { name: /dark/i }).or(page.getByRole('button', { name: /dark/i })).first().click()
  await expect.poll(background).not.toBe('rgb(255, 255, 255)')
  await page.reload() // the choice is kept, and the dashboard no longer overrides it
  await expect.poll(background).not.toBe('rgb(255, 255, 255)')
})
