import { expect, type Page, test } from '@playwright/test'

const PASSWORD = process.env.SEED_PASSWORD ?? 'Demo-Password-2026!'

async function signIn(page: Page, email: string) {
  await page.goto('/auth/login')
  await page.getByLabel('Email').fill(email)
  await page.getByLabel('Password').fill(PASSWORD)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await page.waitForURL(/\/(app|admin)/)
}

async function startChat(page: Page, person: string) {
  await page.getByRole('button', { name: 'New message' }).click()
  await page.getByRole('dialog').getByText(person, { exact: true }).click()
  await page.getByRole('dialog').waitFor({ state: 'detached' })
  await expect(page.locator('section').getByText(person, { exact: true }).first()).toBeVisible()
}

/** The open conversation (the list next to it also previews the last message). */
const thread = (page: Page) => page.locator('[aria-live="polite"]')

test('messenger: support and company chats reach the right people', async ({ browser }) => {
  const stamp = Date.now()
  const support = `Support check ${stamp}`
  const colleague = `Colleague ping ${stamp}`

  const admin = await (await browser.newContext()).newPage()
  await signIn(admin, 'superadmin@aap.example.com')
  await admin.goto('/admin/messages')
  await startChat(admin, 'Acme Owner')
  await admin.getByLabel('Write a message…').fill(support)
  await admin.keyboard.press('Enter')
  await expect(thread(admin).getByText(support)).toBeVisible()

  const owner = await (await browser.newContext()).newPage()
  await signIn(owner, 'owner@acme.example.com')
  await owner.goto('/app/messages')
  await owner.getByText('Super Admin').first().click()
  await expect(thread(owner).getByText(support)).toBeVisible()
  await startChat(owner, 'Acme Analyst')
  await owner.getByLabel('Write a message…').fill(colleague)
  await owner.keyboard.press('Enter')
  await expect(thread(owner).getByText(colleague)).toBeVisible()

  // The analyst receives the company message and never sees the support thread.
  const analyst = await (await browser.newContext()).newPage()
  await signIn(analyst, 'analyst@acme.example.com')
  await analyst.goto('/app/messages')
  await analyst.getByText('Acme Owner').first().click()
  await expect(thread(analyst).getByText(colleague)).toBeVisible()
  await expect(analyst.getByText(support)).toHaveCount(0)
})

test('platform developer exports selected history rows', async ({ page }) => {
  await signIn(page, 'platform-dev@aap.example.com')
  await page.goto('/admin/users')
  await page.getByRole('link', { name: 'Acme Owner' }).click()
  await expect(page.getByText('History', { exact: true })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Delete user' })).toHaveCount(0) // super admin only
  await page.locator('tbody input[type=checkbox]').first().check()
  const [download] = await Promise.all([
    page.waitForEvent('download'),
    page.getByRole('button', { name: /Export selected \(1\)/ }).click(),
  ])
  expect(download.suggestedFilename()).toMatch(/^history-.+\.xlsx$/)
})
