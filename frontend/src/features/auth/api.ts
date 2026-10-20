import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api } from '@/lib/api'
import type { AuthSessionInfo, TokenResponse, User } from '@/lib/types'
import { useAuthStore } from '@/stores/auth-store'

export function useLogin() {
  return useMutation({
    mutationFn: (body: { email: string; password: string }) =>
      api<TokenResponse>('/auth/login', { method: 'POST', body, auth: false }),
    onSuccess: (data) =>
      useAuthStore.getState().setSession(data.access_token, data.user, data.idle_timeout_seconds),
  })
}

export function useRegister() {
  return useMutation({
    mutationFn: (body: { email: string; full_name: string; password: string }) =>
      api<User>('/auth/register', { method: 'POST', body, auth: false }),
  })
}

export function useLogout() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: () => api<undefined>('/auth/logout', { method: 'POST', auth: false }),
    onSettled: () => {
      useAuthStore.getState().clear()
      queryClient.clear()
    },
  })
}

export function useForgotPassword() {
  return useMutation({
    mutationFn: (body: { email: string }) =>
      api<{ message: string }>('/auth/forgot-password', { method: 'POST', body, auth: false }),
  })
}

export function useResetPassword() {
  return useMutation({
    mutationFn: (body: { token: string; password: string }) =>
      api<{ message: string }>('/auth/reset-password', { method: 'POST', body, auth: false }),
  })
}

export function useVerifyEmail() {
  return useMutation({
    mutationFn: (body: { token: string }) =>
      api<{ message: string }>('/auth/verify-email', { method: 'POST', body, auth: false }),
  })
}

export function useResendVerification() {
  return useMutation({
    mutationFn: (body: { email: string }) =>
      api<{ message: string }>('/auth/resend-verification', { method: 'POST', body, auth: false }),
  })
}

export function useChangePassword() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (body: { current_password: string; new_password: string }) =>
      api<{ message: string }>('/auth/change-password', { method: 'POST', body }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['sessions'] }),
  })
}

export function useSessions() {
  return useQuery({
    queryKey: ['sessions'],
    queryFn: ({ signal }) => api<AuthSessionInfo[]>('/auth/sessions', { signal }),
  })
}

export function useRevokeSession() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => api<undefined>(`/auth/sessions/${id}`, { method: 'DELETE' }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['sessions'] }),
  })
}
