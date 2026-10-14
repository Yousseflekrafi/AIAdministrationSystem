import { useMutation } from '@tanstack/react-query'

import { api } from '@/lib/api'

export const CONTACT_TOPICS = ['sales', 'support', 'security', 'partnership', 'other'] as const
export type ContactTopic = (typeof CONTACT_TOPICS)[number]

export interface ContactPayload {
  name: string
  email: string
  company: string
  topic: ContactTopic
  message: string
  website: string
}

export function useSendContact() {
  return useMutation({
    mutationFn: (payload: ContactPayload) =>
      api<{ received: boolean }>('/contact', { method: 'POST', body: payload, auth: false }),
  })
}
