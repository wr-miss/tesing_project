import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react'
import { api } from '../api'
import { clearAuth, loadStoredUser, loadToken, saveAuth, type AuthUser } from './storage'
import { setHttpAuthToken } from '../api/http'

type AuthCtx = {
  user: AuthUser | null
  booting: boolean
  login: (login: string, password: string) => Promise<void>
  register: (login: string, password: string, displayName?: string) => Promise<void>
  logout: () => void
  updateDisplayName: (displayName: string) => Promise<void>
}

const Ctx = createContext<AuthCtx | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(() => loadStoredUser())
  const [booting, setBooting] = useState(true)

  const applyToken = useCallback((token: string | null) => {
    setHttpAuthToken(token)
  }, [])

  useEffect(() => {
    const token = loadToken()
    applyToken(token)
    if (!token) {
      setBooting(false)
      return
    }
    api
      .authMe()
      .then((u) => {
        setUser(u)
        saveAuth(token, u)
      })
      .catch(() => {
        clearAuth()
        setUser(null)
        applyToken(null)
      })
      .finally(() => setBooting(false))
  }, [applyToken])

  const login = useCallback(
    async (loginName: string, password: string) => {
      const res = await api.authLogin(loginName, password)
      saveAuth(res.accessToken, res.user)
      applyToken(res.accessToken)
      setUser(res.user)
    },
    [applyToken],
  )

  const register = useCallback(
    async (loginName: string, password: string, displayName?: string) => {
      const res = await api.authRegister(loginName, password, displayName)
      saveAuth(res.accessToken, res.user)
      applyToken(res.accessToken)
      setUser(res.user)
    },
    [applyToken],
  )

  const logout = useCallback(() => {
    clearAuth()
    applyToken(null)
    setUser(null)
  }, [applyToken])

  const updateDisplayName = useCallback(
    async (displayName: string) => {
      const u = await api.authPatchMe(displayName)
      const token = loadToken()
      if (token) saveAuth(token, u)
      setUser(u)
    },
    [],
  )

  const value = useMemo(
    () => ({ user, booting, login, register, logout, updateDisplayName }),
    [user, booting, login, register, logout, updateDisplayName],
  )

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

export function useAuth() {
  const v = useContext(Ctx)
  if (!v) throw new Error('useAuth outside AuthProvider')
  return v
}