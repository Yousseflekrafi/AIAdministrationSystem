import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import type { AIModelTest } from '@/features/admin/api'
import { useActiveOrganization } from '@/features/organizations/api'
import { api } from '@/lib/api'

export type AIProvider = 'groq' | 'anthropic' | 'openai' | 'ollama'

export interface CatalogModel {
  id: string
  label: string
  description: string | null
  provider: AIProvider
  hosted: boolean
  price_input_per_mtok: string
  price_output_per_mtok: string
  cost_per_1000_questions: string
  is_default: boolean
}

export interface AdminCatalogModel extends CatalogModel {
  model: string
  enabled: boolean
  key_configured: boolean
}

export interface CompanyChoice {
  selected_id: string | null
  effective_id: string | null
  models: CatalogModel[]
}

export function useCompanyModels() {
  const { organization } = useActiveOrganization()
  return useQuery({
    queryKey: ['ai-models', organization?.id],
    queryFn: ({ signal }) =>
      api<CompanyChoice>(`/organizations/${organization?.id ?? ''}/ai-model`, { signal }),
    enabled: Boolean(organization?.id),
  })
}

export function useChooseModel() {
  const { organization } = useActiveOrganization()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (modelId: string | null) =>
      api<CompanyChoice>(`/organizations/${organization?.id ?? ''}/ai-model`, {
        method: 'PUT',
        body: { model_id: modelId },
      }),
    onSuccess: (data) => queryClient.setQueryData(['ai-models', organization?.id], data),
  })
}

export function useCatalog() {
  return useQuery({
    queryKey: ['admin', 'ai-models'],
    queryFn: ({ signal }) => api<AdminCatalogModel[]>('/admin/ai/models', { signal }),
  })
}

export interface CatalogModelInput {
  label: string
  description?: string | null
  provider: AIProvider
  model: string
  price_input_per_mtok: string
  price_output_per_mtok: string
}

export function useCatalogMutations() {
  const queryClient = useQueryClient()
  const refresh = () => queryClient.invalidateQueries({ queryKey: ['admin', 'ai-models'] })
  return {
    add: useMutation({
      mutationFn: (body: CatalogModelInput) =>
        api<AdminCatalogModel>('/admin/ai/models', { method: 'POST', body }),
      onSuccess: refresh,
    }),
    update: useMutation({
      mutationFn: ({ id, ...body }: { id: string } & Record<string, unknown>) =>
        api<AdminCatalogModel>(`/admin/ai/models/${id}`, { method: 'PATCH', body }),
      onSuccess: refresh,
    }),
    test: useMutation({
      mutationFn: (id: string) =>
        api<AIModelTest>(`/admin/ai/models/${id}/test`, { method: 'POST' }),
    }),
  }
}

export const PROVIDER_NAMES: Record<AIProvider, string> = {
  groq: 'Groq',
  anthropic: 'Anthropic',
  openai: 'OpenAI-compatible',
  ollama: 'Ollama',
}
