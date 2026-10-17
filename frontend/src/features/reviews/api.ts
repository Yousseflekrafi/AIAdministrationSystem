import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api } from '@/lib/api'

export type ReviewStatus = 'pending' | 'approved' | 'rejected'

export interface ReviewInput {
  rating: number
  title: string
  body: string
  display_name: string
  show_company: boolean
}

export interface Review extends ReviewInput {
  id: string
  status: ReviewStatus
  created_at: string
  updated_at: string
  published_at: string | null
}

export interface PublicReview {
  id: string
  rating: number
  title: string
  body: string
  display_name: string
  company: string | null
  published_at: string | null
}

export interface AdminReview extends Review {
  organization_id: string
  organization_name: string | null
  author_email: string | null
}

export function usePublicReviews() {
  return useQuery({
    queryKey: ['public-reviews'],
    queryFn: ({ signal }) =>
      api<{ items: PublicReview[]; count: number; average: number | null }>('/public/reviews', {
        auth: false,
        signal,
      }),
    staleTime: 5 * 60_000,
  })
}

export function useMyReview(organizationId: string | undefined) {
  return useQuery({
    queryKey: ['my-review', organizationId],
    queryFn: ({ signal }) =>
      api<Review | null>(`/organizations/${organizationId ?? ''}/review`, { signal }),
    enabled: Boolean(organizationId),
  })
}

export function useSaveReview(organizationId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (body: ReviewInput) =>
      api<Review>(`/organizations/${organizationId}/review`, { method: 'PUT', body }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['my-review', organizationId] }),
  })
}

export function useAdminReviews(status: ReviewStatus | '', enabled = true) {
  return useQuery({
    queryKey: ['admin', 'reviews', status],
    queryFn: ({ signal }) =>
      api<AdminReview[]>('/admin/reviews', { query: { status: status || undefined }, signal }),
    enabled,
  })
}

export function useModerateReview() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ id, status }: { id: string; status: 'approved' | 'rejected' }) =>
      api<Review>(`/admin/reviews/${id}/moderate`, { method: 'POST', body: { status } }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['admin', 'reviews'] }),
  })
}
