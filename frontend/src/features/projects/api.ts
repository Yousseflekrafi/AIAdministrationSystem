import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api } from '@/lib/api'
import type { Project } from '@/lib/types'

export function useProjects(organizationId: string | undefined) {
  return useQuery({
    queryKey: ['projects', organizationId],
    queryFn: ({ signal }) =>
      api<Project[]>('/projects', { query: { organization_id: organizationId }, signal }),
    enabled: Boolean(organizationId),
  })
}

export function useProject(projectId: string | undefined) {
  return useQuery({
    queryKey: ['project', projectId],
    queryFn: ({ signal }) => api<Project>(`/projects/${projectId ?? ''}`, { signal }),
    enabled: Boolean(projectId),
  })
}

export function useCreateProject() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (body: { organization_id: string; name: string; description?: string }) =>
      api<Project>('/projects', { method: 'POST', body }),
    onSuccess: (project) =>
      queryClient.invalidateQueries({ queryKey: ['projects', project.organization_id] }),
  })
}

export function useDeleteProject() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (project: Project) =>
      api<undefined>(`/projects/${project.id}`, { method: 'DELETE' }),
    onSuccess: (_data, project) =>
      queryClient.invalidateQueries({ queryKey: ['projects', project.organization_id] }),
  })
}
