import { afterEach, describe, expect, it } from 'vitest'

import i18n from '.'
import ar from './locales/ar.json'
import en from './locales/en.json'
import fr from './locales/fr.json'

function flatKeys(obj: object, prefix = ''): string[] {
  return Object.entries(obj).flatMap(([key, value]) =>
    typeof value === 'object' && value !== null
      ? flatKeys(value as object, `${prefix}${key}.`)
      : [`${prefix}${key}`],
  )
}

afterEach(async () => {
  await i18n.changeLanguage('en')
})

describe('i18n', () => {
  it('has the same keys in every locale', () => {
    const base = flatKeys(en).sort()
    expect(flatKeys(fr).sort()).toEqual(base)
    expect(flatKeys(ar).sort()).toEqual(base)
  })

  it('switches the document to RTL for Arabic', async () => {
    await i18n.changeLanguage('ar')
    expect(document.documentElement.dir).toBe('rtl')
    expect(document.documentElement.lang).toBe('ar')
    await i18n.changeLanguage('fr')
    expect(document.documentElement.dir).toBe('ltr')
  })
})
