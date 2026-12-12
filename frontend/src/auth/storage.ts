const TOKEN_KEY = 'lc_test_access_token'
const USER_KEY = 'lc_test_user'

export type AuthUser = { id: number; login: string; displayName: string }

export function loadToken(): string | null {
  return localStorage.getItem(TOKEN_KEY)
}

export function saveAuth(token: string, user: AuthUser) {
  localStorage.setItem(TOKEN_KEY, token)
  localStorage.setItem(USER_KEY, JSON.stringify(user))
}

export function loadStoredUser(): AuthUser | null {
  const raw = localStorage.getItem(USER_KEY)
  if (!raw) return null
  try {
    return JSON.parse(raw) as AuthUser
  } catch {
    return null
  }
}

export function clearAuth() {
  localStorage.removeItem(TOKEN_KEY)
  localStorage.removeItem(USER_KEY)
}