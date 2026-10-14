import { expect, type Page, test } from '@playwright/test'

/**
 * The confirmed role matrix, end to end, using the development seed
 * (`python -m app.seed`, run automatically by docker compose in development).
 */
const PASSWORD = process.env.SEED_PASSWORD ?? 'Demo-Password-2026!'

async function signIn(page: Page, email: string) {
  await page.goto('/auth/login')
  await page.getByLabel('Email').fill(email)
  await page.getByLabel('Password').fill(PASSWORD)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await page.waitForURL(/\/(app|admin)/)
}

async function openResource(page: Page, label: string) {
  await page.goto('/app/data')
  await page.getByRole('link', { name: new RegExp(label) }).first().click()
  await expect(page.locator('tbody tr').first()).toBeVisible()
}

test('analyst: read-only data with masked emails, no configuration or monitoring', async ({ page }) => {
  await signIn(page, 'analyst@acme.example.com')
  await openResource(page, 'Users')
  await expect(page.getByText('Read-only for your role')).toBeVisible()
  await expect(page.getByLabel('Masked for your role').first()).toBeVisible()
  await expect(page.getByRole('button', { name: /Add record/ })).toHaveCount(0)
  await expect(page.getByRole('link', { name: 'Monitoring' })).toHaveCount(0)
  await expect(page.getByRole('link', { name: 'Configuration' })).toHaveCount(0)
})

test('developer: edits products but cannot delete; sees monitoring', async ({ page }) => {
  await signIn(page, 'developer@acme.example.com')
  await openResource(page, 'Products')
  await expect(page.getByLabel('Edit record').first()).toBeVisible()
  await expect(page.getByLabel('Delete record')).toHaveCount(0)
  await page.getByLabel('Edit record').first().click()
  const stock = page.getByRole('dialog').getByLabel('Stock')
  await stock.fill(String(100 + (Date.now() % 900)))
  await page.getByRole('dialog').getByRole('button', { name: 'Save' }).click()
  await expect(page.getByText('Record saved.')).toBeVisible()
  await page.getByRole('link', { name: 'Monitoring' }).click()
  await expect(page.getByText('Health, failures and security events')).toBeVisible()
})

test('super admin: back office with company details and no credentials', async ({ page }) => {
  await signIn(page, 'superadmin@aap.example.com')
  await expect(page).toHaveURL(/\/admin/)
  await page.getByRole('link', { name: 'Organizations' }).click()
  await page.getByRole('link', { name: 'Acme', exact: true }).last().click()
  await expect(page.getByText('Database credentials are never shown')).toBeVisible()
  await expect(page.getByText('aap_app')).toHaveCount(0) // the database username is never shown
})
