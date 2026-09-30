import { expect, test } from '@playwright/test'

import { latestToken } from './mailpit'

/**
 * Phase 1 regression flow. It grows into the full specification flow (§48):
 * register → organization → project → connect DB → configure → ask AI → export → audit.
 */
test('register, verify email, create organization and project, see audit trail', async ({ page }) => {
  const email = `e2e-${Date.now()}@example.com`
  const password = 'correct-horse-battery'

  await page.goto('/auth/register')
  await page.getByLabel('Full name').fill('E2E User')
  await page.getByLabel('Email').fill(email)
  await page.getByLabel('Password').fill(password)
  await page.getByRole('button', { name: 'Create account' }).click()
  await expect(page.getByText('Check your email')).toBeVisible()

  const token = await latestToken(email, 'Verify')
  await page.goto(`/auth/verify-email?token=${token}`)
  await expect(page.getByText('Your email address has been verified.')).toBeVisible()

  await page.goto('/auth/login')
  await page.getByLabel('Email').fill(email)
  await page.getByLabel('Password').fill(password)
  await page.getByRole('button', { name: 'Sign in' }).click()

  await expect(page.getByText('Create your organization')).toBeVisible()
  await page.getByLabel('Organization name').fill('E2E Corp')
  await page.getByRole('button', { name: 'Create organization' }).click()
  await expect(page.getByText('Welcome, E2E')).toBeVisible()
  await expect(page.getByText('Please verify your email address.')).toHaveCount(0)

  await page.keyboard.press('Control+k')
  await page.getByPlaceholder('Search or ask anything…').fill('Create project')
  await page.getByRole('option', { name: 'Create project', exact: true }).click()
  await page.getByLabel('Project name').fill('Back office')
  await page.getByRole('button', { name: 'Create', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Back office' })).toBeVisible()

  await page.getByRole('link', { name: 'Audit logs' }).click()
  await expect(page.getByText('organization.create')).toBeVisible()
  await expect(page.getByText('project.create')).toBeVisible()

  // A reload restores the session from the HttpOnly refresh cookie.
  await page.reload()
  await expect(page.getByText('project.create')).toBeVisible()
})

test('the session survives only through the HttpOnly cookie', async ({ page, context }) => {
  const email = `e2e-cookie-${Date.now()}@example.com`
  const res = await page.request.post('/api/v1/auth/register', {
    data: { email, full_name: 'Cookie Test', password: 'correct-horse-battery' },
  })
  expect(res.status()).toBe(201)
  await page.goto('/auth/login')
  await page.getByLabel('Email').fill(email)
  await page.getByLabel('Password').fill('correct-horse-battery')
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page.getByText('Create your organization')).toBeVisible()

  const cookie = (await context.cookies()).find((c) => c.name === 'aap_refresh')
  expect(cookie?.httpOnly).toBe(true)
  expect(cookie?.sameSite).toBe('Strict')
  expect(await page.evaluate(() => document.cookie)).not.toContain('aap_refresh')
  expect(await page.evaluate(() => JSON.stringify(localStorage))).not.toMatch(/eyJ|access_token/)
})
