import { expect, type Page, test } from '@playwright/test'

/** Live data pages, Ask AI, analytics, inbox and embedding — across roles (seeded accounts). */
const PASSWORD = process.env.SEED_PASSWORD ?? 'Demo-Password-2026!'

async function signIn(page: Page, email: string) {
  await page.goto('/auth/login')
  await page.getByLabel('Email').fill(email)
  await page.getByLabel('Password').fill(PASSWORD)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await page.waitForURL(/\/(app|admin)/)
}

test('data page: live cards, cards/table switch and recent changes', async ({ page }) => {
  await signIn(page, 'owner@acme.example.com')
  await page.goto('/app/data')
  const orders = page.getByRole('link', { name: /Orders/ }).first()
  await expect(orders).toContainText(/\d[\d,.\s]* records/)
  await expect(orders).toContainText('Read only')
  await expect(page.getByText('Recent changes').first()).toBeVisible()
  await page.getByRole('radio', { name: 'Table' }).click()
  await expect(page.getByText('Last change', { exact: true })).toBeVisible()
  await page.getByRole('radio', { name: 'Cards' }).click()
})

test('export is offered to analysts but not viewers', async ({ page }) => {
  await signIn(page, 'analyst@acme.example.com')
  await page.goto('/app/data')
  await page.getByRole('link', { name: /Users/ }).first().click()
  await page.waitForURL(/\/app\/data\/[^/?]+/)
  await expect(page.locator('tbody tr').first()).toBeVisible()
  await expect(page.getByRole('button', { name: 'Export' })).toBeVisible()

  await page.context().clearCookies()
  await signIn(page, 'viewer@acme.example.com')
  await page.goto('/app/data')
  await page.getByRole('link', { name: /Users/ }).first().click()
  await page.waitForURL(/\/app\/data\/[^/?]+/)
  await expect(page.locator('tbody tr').first()).toBeVisible()
  await expect(page.getByRole('button', { name: 'Export' })).toHaveCount(0)
})

test('Ask AI: from the sidebar into a table, with the question box', async ({ page }) => {
  await signIn(page, 'analyst@acme.example.com')
  await page.getByRole('link', { name: 'Ask AI' }).click()
  await expect(page.getByRole('heading', { name: 'Ask AI' })).toBeVisible()
  await page.getByRole('link', { name: /Users/ }).first().click()
  await expect(page.getByRole('heading', { name: 'Ask about Users' })).toBeVisible()
  await expect(page.getByRole('textbox', { name: 'Ask about Users' })).toBeVisible()
})

test('analytics explorer and dashboard KPIs', async ({ page }) => {
  await signIn(page, 'developer@acme.example.com')
  await expect(page.getByText('New this week')).toBeVisible()
  await page.goto('/app/analytics')
  await expect(page.getByRole('heading', { name: 'Explore' })).toBeVisible()
  await page.getByLabel('Measure').selectOption('avg')
  await expect(page.getByText(/^Average /).first()).toBeVisible()
})

test('contact form → super admin inbox → reply; platform developers have no inbox', async ({ page }) => {
  const stamp = Date.now()
  await page.goto('/contact')
  await page.getByLabel('Your name').fill(`E2E Visitor ${stamp}`)
  await page.getByLabel('Work email').fill(`visitor${stamp}@shop.example.com`)
  await page.getByLabel('Message').fill('Please call me about a demo of AAP.')
  await page.getByRole('button', { name: 'Send message' }).click()
  await expect(page.getByText('Message sent')).toBeVisible()

  await signIn(page, 'platform-dev@aap.example.com')
  await page.goto('/admin')
  // Wait for the nav first: otherwise "no Inbox link" passes before anything rendered
  // and the cookies below get cleared while the session refresh is still in flight.
  await expect(page.getByRole('link', { name: 'Audit & security' })).toBeVisible()
  await expect(page.getByRole('link', { name: 'Inbox' })).toHaveCount(0)
  await expect(page.getByRole('link', { name: 'AI conversations' })).toHaveCount(0)
  await expect(page.getByRole('link', { name: 'Embeds & billing' })).toHaveCount(0)

  await page.context().clearCookies()
  await signIn(page, 'superadmin@aap.example.com')
  await page.goto('/admin/inbox')
  await page.getByRole('searchbox').fill(`visitor${stamp}`)
  await page.getByRole('button', { name: new RegExp(`E2E Visitor ${stamp}`) }).click()
  await page.getByRole('textbox', { name: /Reply to/ }).fill('Thanks, we will call you tomorrow.')
  await page.getByRole('button', { name: 'Send reply' }).click()
  await expect(page.getByText('Thanks, we will call you tomorrow.')).toBeVisible()
})

test('embedding: owner creates a key and previews the embedded panel', async ({ page }) => {
  await signIn(page, 'owner@acme.example.com')
  await page.goto('/app/settings/embed')
  await page.getByRole('button', { name: 'New embed key' }).first().click()
  const dialog = page.getByRole('dialog')
  await dialog.getByLabel('Name').fill(`E2E portal ${Date.now()}`)
  await dialog.getByLabel(/Orders/).check()
  await dialog.locator('textarea').fill('https://portal.example.com')
  await dialog.getByRole('button', { name: 'Create key' }).click()
  await expect(page.getByRole('dialog').locator('code')).toContainText('aapk_')
  await page.getByRole('button', { name: 'I have saved it' }).click()
  await page.getByRole('button', { name: 'Preview' }).first().click()
  const frame = page.frameLocator('iframe[src="/embed"]')
  await expect(frame.getByText(/Signed in as .*\(preview\)/)).toBeVisible()
  await expect(frame.locator('tbody tr').first()).toBeVisible()
})

test('super admin: AI conversations, embeds & billing CSV, company alert banner', async ({ page }) => {
  await signIn(page, 'superadmin@aap.example.com')
  await page.getByRole('link', { name: 'AI conversations' }).click()
  await expect(page.getByRole('heading', { name: 'AI conversations' })).toBeVisible()
  await expect(page.getByText('Why questions were flagged')).toBeVisible()

  await page.getByRole('link', { name: 'Embeds & billing' }).click()
  await expect(page.getByRole('heading', { name: 'Embeds & billing' })).toBeVisible()
  const download = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Download CSV' }).click()
  expect((await download).suggestedFilename()).toMatch(/\.csv$/)

  const stamp = Date.now()
  await page.goto('/admin/organizations')
  await page.getByRole('link', { name: 'Acme' }).click()
  await page.getByRole('button', { name: 'Alert company' }).click()
  await page.getByLabel('Title').fill(`E2E notice ${stamp}`)
  await page.getByLabel('What happened and what to do').fill('Testing the company banner.')
  await page.getByLabel('Who should know').selectOption('all')
  await page.getByRole('button', { name: 'Send alert' }).click()
  await expect(page.getByText(`E2E notice ${stamp}`)).toBeVisible()

  await page.context().clearCookies()
  await signIn(page, 'viewer@acme.example.com')
  await expect(page.getByText(`E2E notice ${stamp}`)).toBeVisible()

  await page.context().clearCookies()
  await signIn(page, 'superadmin@aap.example.com')
  await page.goto('/admin/organizations')
  await page.getByRole('link', { name: 'Acme' }).click()
  await page
    .getByRole('listitem')
    .filter({ hasText: `E2E notice ${stamp}` })
    .getByRole('button', { name: 'Resolve' })
    .click()
  await expect(page.getByText('Alert resolved; the banner is gone for members')).toBeVisible()
})
