import { MessageSquareHeart } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'

import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Checkbox } from '@/components/ui/checkbox'
import { ErrorMessage } from '@/components/ui/error-message'
import { FormField } from '@/components/ui/form-field'
import { Input, Textarea } from '@/components/ui/input'
import { Badge, Skeleton } from '@/components/ui/misc'
import { useActiveOrganization } from '@/features/organizations/api'
import { useAuthStore } from '@/stores/auth-store'

import { type Review, useMyReview, useSaveReview } from './api'
import { Stars } from './stars'

const STATUS_TONE = { pending: 'warning', approved: 'success', rejected: 'destructive' } as const

function Form({ organizationId, review }: { organizationId: string; review: Review | null }) {
  const { t } = useTranslation()
  const user = useAuthStore((s) => s.user)
  const save = useSaveReview(organizationId)
  const [rating, setRating] = useState(review?.rating ?? 5)
  const [title, setTitle] = useState(review?.title ?? '')
  const [body, setBody] = useState(review?.body ?? '')
  const [name, setName] = useState(review?.display_name ?? user?.full_name ?? '')
  const [showCompany, setShowCompany] = useState(review?.show_company ?? true)
  const valid = title.trim().length >= 2 && body.trim().length >= 10 && name.trim().length >= 2
  return (
    <form
      className="grid gap-4"
      onSubmit={(e) => {
        e.preventDefault()
        if (valid)
          save.mutate(
            { rating, title, body, display_name: name, show_company: showCompany },
            { onSuccess: () => toast.success(t('reviews.sent')) },
          )
      }}
    >
      <ErrorMessage error={save.error} />
      {review && (
        <p className="flex items-center gap-2 text-sm">
          <Badge tone={STATUS_TONE[review.status]}>{t(`reviews.status.${review.status}`)}</Badge>
          <span className="text-muted-foreground">{t(`reviews.statusHint.${review.status}`)}</span>
        </p>
      )}
      <FormField label={t('reviews.rating')}>
        <Stars value={rating} onChange={setRating} />
      </FormField>
      <FormField label={t('reviews.titleLabel')}>
        <Input value={title} maxLength={120} onChange={(e) => setTitle(e.target.value)} />
      </FormField>
      <FormField label={t('reviews.body')} hint={t('reviews.bodyHint')}>
        <Textarea
          rows={4}
          value={body}
          maxLength={1000}
          onChange={(e) => setBody(e.target.value)}
        />
      </FormField>
      <FormField label={t('reviews.displayName')} hint={t('reviews.displayNameHint')}>
        <Input value={name} maxLength={120} onChange={(e) => setName(e.target.value)} />
      </FormField>
      <label className="flex items-center gap-2 text-sm">
        <Checkbox checked={showCompany} onChange={(e) => setShowCompany(e.target.checked)} />
        {t('reviews.showCompany')}
      </label>
      <div>
        <Button type="submit" loading={save.isPending} disabled={!valid}>
          {review ? t('reviews.update') : t('reviews.submit')}
        </Button>
      </div>
    </form>
  )
}

/** Owners and admins review AAP; it appears on the home page once approved. */
export function ReviewCard() {
  const { t } = useTranslation()
  const { organization } = useActiveOrganization()
  const allowed = organization?.role === 'owner' || organization?.role === 'admin'
  const { data, isLoading } = useMyReview(allowed ? organization.id : undefined)
  if (!organization || !allowed) return null
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <MessageSquareHeart className="text-primary size-5" aria-hidden />{' '}
          {t('reviews.cardTitle')}
        </CardTitle>
        <CardDescription>{t('reviews.cardHint', { org: organization.name })}</CardDescription>
      </CardHeader>
      <CardContent>
        {isLoading ? (
          <Skeleton className="h-40" />
        ) : (
          <Form key={data?.id ?? 'new'} organizationId={organization.id} review={data ?? null} />
        )}
      </CardContent>
    </Card>
  )
}
