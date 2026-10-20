import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api } from '@/lib/api'
import type { AuthSessionInfo, TokenResponse, TwoFactorRequired, User } from '@/lib/types'
import { useAuthStore } from '@/stores/auth-store'

const startSession = (data: TokenResponse) =>
  useAuthStore.getState().setSession(data.access_token, data.user, data.idle_timeout_seconds)

export function useLogin() {
  return useMutation({
    mutationFn: (body: { email: string; password: string }) =>
      api<TokenResponse | TwoFactorRequired>('/auth/login', { method: 'POST', body, auth: false }),
    onSuccess: (data) => {
      if (!('two_factor_required' in data)) startSession(data)
    },
  })
}

/** Second step of sign-in: an authenticator code or a recovery code. */
export function useLoginTwoFactor() {
  return useMutation({
    mutationFn: (body: { challenge: string; code: string }) =>
      api<TokenResponse>('/auth/login/2fa', { method: 'POST', body, auth: false }),
    onSuccess: startSession,
  })
}

export function useTwoFactorStatus() {
  return useQuery({
    queryKey: ['auth', '2fa'],
    queryFn: ({ signal }) =>
      api<{ enabled: boolean; recovery_codes_left: number }>('/auth/2fa', { signal }),
  })
}

export function useTwoFactorSetup() {
  return useMutation({
    mutationFn: () =>
      api<{ secret: string; otpauth_uri: string }>('/auth/2fa/setup', { method: 'POST' }),
  })
}

function useTwoFactorChange<TBody, TResult>(path: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (body: TBody) => api<TResult>(path, { method: 'POST', body }),
    onSuccess: async () => {
      const user = await api<User>('/auth/me')
      useAuthStore.getState().setUser(user)
      await queryClient.invalidateQueries({ queryKey: ['auth', '2fa'] })
      await queryClient.invalidateQueries({ queryKey: ['organizations'] })
    },
  })
}

export const useTwoFactorEnable = () =>
  useTwoFactorChange<{ code: string }, { codes: string[] }>('/auth/2fa/enable')
export const useTwoFactorDisable = () =>
  useTwoFactorChange<{ password: string; code: string }, undefined>('/auth/2fa/disable')
export const useRecoveryCodes = () =>
  useTwoFactorChange<{ code: string }, { codes: string[] }>('/auth/2fa/recovery-codes')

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
