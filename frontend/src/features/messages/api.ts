import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api } from '@/lib/api'
import type { OrgRole, PlatformRole } from '@/lib/types'
import { useAuthStore } from '@/stores/auth-store'

export type ConversationKind = 'staff' | 'support' | 'company'

export interface Person {
  id: string
  full_name: string
  email: string
  platform_role: PlatformRole | null
  org_role: OrgRole | null
}

export interface OrgRef {
  id: string
  name: string
}

export interface ContactGroup {
  kind: ConversationKind
  organization: OrgRef | null
  people: Person[]
}

export interface ChatMessage {
  id: string
  conversation_id: string
  sender_id: string | null
  body: string
  created_at: string
}

export interface Conversation {
  id: string
  kind: ConversationKind
  organization: OrgRef | null
  other: Person | null
  last_message: ChatMessage | null
  unread: number
  can_send: boolean
}

// Polling keeps the MVP simple; a WebSocket push channel can replace it later.
const LIST_POLL_MS = 8_000
const THREAD_POLL_MS = 4_000

export function useUnreadMessages() {
  const authenticated = useAuthStore((s) => s.status === 'authenticated')
  return useQuery({
    queryKey: ['messages', 'unread'],
    queryFn: ({ signal }) => api<{ count: number }>('/messages/unread', { signal }),
    enabled: authenticated,
    refetchInterval: 15_000,
  })
}

export function useContacts(enabled: boolean) {
  return useQuery({
    queryKey: ['messages', 'contacts'],
    queryFn: ({ signal }) => api<ContactGroup[]>('/messages/contacts', { signal }),
    enabled,
  })
}

export function useConversations() {
  return useQuery({
    queryKey: ['messages', 'conversations'],
    queryFn: ({ signal }) => api<Conversation[]>('/messages/conversations', { signal }),
    refetchInterval: LIST_POLL_MS,
  })
}

export function useThread(conversationId: string | null) {
  return useQuery({
    queryKey: ['messages', 'thread', conversationId],
    queryFn: ({ signal }) =>
      api<ChatMessage[]>(`/messages/conversations/${conversationId ?? ''}/messages`, { signal }),
    enabled: Boolean(conversationId),
    refetchInterval: THREAD_POLL_MS,
  })
}

export function useStartConversation() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (body: { user_id: string; organization_id: string | null }) =>
      api<Conversation>('/messages/conversations', { method: 'POST', body }),
    onSuccess: (conversation) => {
      // Open the thread immediately instead of waiting for the next list refresh.
      queryClient.setQueryData<Conversation[]>(['messages', 'conversations'], (old = []) =>
        old.some((c) => c.id === conversation.id) ? old : [conversation, ...old],
      )
      void queryClient.invalidateQueries({ queryKey: ['messages', 'conversations'] })
    },
  })
}

export function useSendMessage(conversationId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (body: string) =>
      api<ChatMessage>(`/messages/conversations/${conversationId}/messages`, {
        method: 'POST',
        body: { body },
      }),
    onSuccess: (message) => {
      queryClient.setQueryData<ChatMessage[]>(['messages', 'thread', conversationId], (old) => [
        ...(old ?? []),
        message,
      ])
      void queryClient.invalidateQueries({ queryKey: ['messages', 'conversations'] })
    },
  })
}

export function useMarkRead() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (conversationId: string) =>
      api<undefined>(`/messages/conversations/${conversationId}/read`, { method: 'POST' }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['messages', 'unread'] })
      await queryClient.invalidateQueries({ queryKey: ['messages', 'conversations'] })
    },
  })
}
