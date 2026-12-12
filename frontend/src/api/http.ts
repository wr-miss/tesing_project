import axios from 'axios'

export const http = axios.create({
  baseURL: '/api',
  timeout: 30000,
})

export function setHttpAuthToken(token: string | null) {
  if (token) {
    http.defaults.headers.common.Authorization = `Bearer ${token}`
  } else {
    delete http.defaults.headers.common.Authorization
  }
}

const saved = typeof localStorage !== 'undefined' ? localStorage.getItem('lc_test_access_token') : null
if (saved) setHttpAuthToken(saved)

http.interceptors.response.use(
  (r) => r,
  (err) => {
    const status = err.response?.status
    const detail = err.response?.data?.detail
    let msg = err.message || '请求失败'
    if (typeof detail === 'string') msg = detail
    else if (detail != null) msg = JSON.stringify(detail)
    if (status === 401) {
      return Promise.reject(new Error(typeof detail === 'string' ? detail : '请先登录'))
    }
    if (status === 403) {
      return Promise.reject(new Error(typeof detail === 'string' ? detail : '无权执行此操作'))
    }
    if (status === 409) msg = msg || '操作冲突（可能仍有引用或名称重复）'
    return Promise.reject(new Error(msg))
  },
)
