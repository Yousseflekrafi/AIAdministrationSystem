import { Check, MessageSquareHeart, X } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import { toast } from 'sonner'

import { Button } from '@/components/ui/button'
import { ErrorMessage } from '@/components/ui/error-message'
import { NativeSelect } from '@/components/ui/input'
import { Badge, EmptyState, PageHeader, Skeleton } from '@/components/ui/misc'
import { formatDateTime } from '@/lib/format'

import { type ReviewStatus, useAdminReviews, useModerateReview } from './api'
import { Stars } from './stars'

const TONE = { pending: 'warning', approved: 'success', rejected: 'destructive' } as const

/** Super admin: approve customer reviews before they appear on the home page. */
export function ReviewModerationPage() {
  const { t } = useTranslation()
  const [status, setStatus] = useState<ReviewStatus | ''>('pending')
  const { data, isLoading, error } = useAdminReviews(status)
  const moderate = useModerateReview()
  const act = (id: string, next: 'approved' | 'rejected') =>
    moderate.mutate(
      { id, status: next },
      { onSuccess: () => toast.success(t(`reviews.moderated.${next}`)) },
    )
  return (
    <>
      <PageHeader title={t('reviews.adminTitle')} description={t('reviews.adminHint')} />
      <div className="mb-4 flex items-center gap-2">
        <NativeSelect
          aria-label={t('reviews.statusFilter')}
          className="h-9 w-44"
          value={status}
          onChange={(e) => setStatus(e.target.value as ReviewStatus | '')}
        >
          <option value="pending">{t('reviews.status.pending')}</option>
          <option value="approved">{t('reviews.status.approved')}</option>
          <option value="rejected">{t('reviews.status.rejected')}</option>
          <option value="">{t('reviews.all')}</option>
        </NativeSelect>
        <Link to="/#reviews" className="text-primary ms-auto text-sm hover:underline">
          {t('reviews.seeHome')}
        </Link>
      </div>
      <ErrorMessage error={error ?? moderate.error} />
      {isLoading ? (
        <Skeleton className="h-48" />
      ) : !data?.length ? (
        <EmptyState icon={<MessageSquareHeart />} title={t('reviews.none')} />
      ) : (
        <ul className="grid gap-3 lg:grid-cols-2">
          {data.map((r) => (
            <li key={r.id} className="bg-card space-y-2 rounded-xl border p-4 text-sm">
              <div className="flex flex-wrap items-center gap-2">
                <Stars value={r.rating} />
                <Badge tone={TONE[r.status]}>{t(`reviews.status.${r.status}`)}</Badge>
                <span className="text-muted-foreground ms-auto text-xs">
                  {formatDateTime(r.updated_at)}
                </span>
              </div>
              <p className="font-semibold">{r.title}</p>
              <p className="text-muted-foreground whitespace-pre-wrap">{r.body}</p>
              <p className="text-xs">
                <span className="font-medium">{r.display_name}</span>
                {' · '}
                <Link to={`/admin/organizations/${r.organization_id}`} className="hover:underline">
                  {r.organization_name}
                </Link>
                {!r.show_company && (
                  <span className="text-muted-foreground"> ({t('reviews.companyHidden')})</span>
                )}
                {r.author_email && (
                  <span className="text-muted-foreground"> · {r.author_email}</span>
                )}
              </p>
              <div className="flex gap-2">
                {r.status !== 'approved' && (
                  <Button
                    size="sm"
                    loading={moderate.isPending}
                    onClick={() => act(r.id, 'approved')}
                  >
                    <Check /> {t('reviews.approve')}
                  </Button>
                )}
                {r.status !== 'rejected' && (
                  <Button size="sm" variant="outline" onClick={() => act(r.id, 'rejected')}>
                    <X /> {t('reviews.reject')}
                  </Button>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
    </>
  )
}
