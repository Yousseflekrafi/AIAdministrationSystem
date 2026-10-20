import { expect, type Page, test } from '@playwright/test'

/** Responsive shell: the sidebar button collapses on desktop and opens a drawer on phones. */
const PASSWORD = process.env.SEED_PASSWORD ?? 'Demo-Password-2026!'

async function signIn(page: Page, email: string) {
  await page.goto('/auth/login')
  await page.getByLabel('Email').fill(email)
  await page.getByLabel('Password').fill(PASSWORD)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await page.waitForURL(/\/(app|admin)/)
}

const sidebarWidth = (page: Page) =>
  page.locator('aside').first().evaluate((el) => Math.round(el.getBoundingClientRect().width))

for (const [email, start] of [
  ['owner@acme.example.com', '/app'],
  ['superadmin@aap.example.com', '/admin'],
] as const) {
  test(`desktop sidebar collapses and expands (${start})`, async ({ page }) => {
    await page.setViewportSize({ width: 1366, height: 800 })
    await signIn(page, email)
    await page.goto(start)
    await expect.poll(() => sidebarWidth(page)).toBe(240)
    await page.getByRole('button', { name: 'Collapse sidebar' }).click()
    await expect.poll(() => sidebarWidth(page)).toBe(64)
    // The choice is remembered.
    await page.reload()
    await expect.poll(() => sidebarWidth(page)).toBe(64)
    await page.getByRole('button', { name: 'Expand sidebar' }).click()
    await expect.poll(() => sidebarWidth(page)).toBe(240)
  })

  test(`phone menu opens a drawer and closes after navigating (${start})`, async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 })
    await signIn(page, email)
    await page.goto(start)
    await page.getByRole('button', { name: 'Open menu' }).click()
    const drawer = page.getByRole('dialog')
    await expect(drawer).toBeVisible()
    await drawer.locator('nav a').nth(1).click()
    await expect(drawer).toBeHidden()
    // No page is wider than the phone.
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    )
    expect(overflow).toBe(0)
  })
}
