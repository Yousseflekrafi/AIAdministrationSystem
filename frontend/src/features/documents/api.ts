import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api } from '@/lib/api'

export interface DocumentItem {
  id: string
  created_at: string
  updated_at: string
  organization_id: string | null
  organization_name: string | null
  folder: string
  title: string
  description: string | null
  tags: string[]
  filename: string
  content_type: string
  size_bytes: number
  source: string
  uploaded_by: string | null
  uploaded_by_name: string | null
}

export interface DocumentPage {
  items: DocumentItem[]
  folders: string[]
  tags: string[]
  total_bytes: number
}

export interface DocumentFilters {
  folder?: string
  search?: string
  tag?: string
}

/** `base` is `/organizations/{id}/documents` (company) or `/admin/documents` (archive). */
export function useDocuments(base: string | null, filters: DocumentFilters) {
  return useQuery({
    queryKey: ['documents', base, filters],
    queryFn: ({ signal }) => api<DocumentPage>(base ?? '', { query: { ...filters }, signal }),
    enabled: Boolean(base),
    placeholderData: keepPreviousData,
  })
}

export function useUploadDocument(base: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (form: FormData) => api<DocumentItem>(base, { method: 'POST', body: form }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['documents', base] }),
  })
}

export function useUpdateDocument(base: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({
      id,
      ...body
    }: {
      id: string
      title?: string
      folder?: string
      description?: string
      tags?: string[]
    }) => api<DocumentItem>(`${base}/${id}`, { method: 'PATCH', body }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['documents', base] }),
  })
}

export function useDeleteDocument(base: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => api<undefined>(`${base}/${id}`, { method: 'DELETE' }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['documents', base] }),
  })
}

// --- My AI conversations (company members) -------------------------------------------

export interface ConversationSummary {
  conversation_id: string
  resource_id: string | null
  resource_label: string
  title: string
  questions: number
  first_at: string
  last_at: string
}

export interface ConversationItem {
  id: string
  created_at: string
  resource_label: string
  question: string
  result_kind: string
  result_summary: string | null
  intent: Record<string, unknown> | null
  model?: string | null
  latency_ms?: number | null
  from_cache?: boolean
  input_tokens?: number
  output_tokens?: number
}

export interface ConversationFilters {
  search?: string
  resource_id?: string
  result?: '' | 'answered' | 'failed' | 'saved'
}

export function useMyConversations(
  organizationId: string | undefined,
  filters: ConversationFilters = {},
) {
  return useQuery({
    queryKey: ['my-ai-conversations', organizationId, 'list', filters],
    queryFn: ({ signal }) =>
      api<ConversationSummary[]>(`/organizations/${organizationId ?? ''}/ai/conversations`, {
        query: {
          search: filters.search?.trim() || undefined,
          resource_id: filters.resource_id || undefined,
          result: filters.result || undefined,
        },
        signal,
      }),
    placeholderData: keepPreviousData,
    enabled: Boolean(organizationId),
  })
}

export function useMyConversation(organizationId: string | undefined, id: string | null) {
  return useQuery({
    queryKey: ['my-ai-conversations', organizationId, id],
    queryFn: ({ signal }) =>
      api<ConversationItem[]>(
        `/organizations/${organizationId ?? ''}/ai/conversations/${id ?? ''}`,
        {
          signal,
        },
      ),
    enabled: Boolean(organizationId && id),
  })
}
