import type { TFunction } from 'i18next'
import { z } from 'zod'

// Mirrors backend constraints (12–128 chars). The backend still validates everything.
export const passwordSchema = (t: TFunction) =>
  z.string().min(12, t('auth.passwordTooShort')).max(128)

export const emailSchema = (t: TFunction) => z.email(t('auth.invalidEmail'))
