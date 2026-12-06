import axios from 'axios'

export const http = axios.create({
  baseURL: '/api',
  timeout: 30000,
})

http.interceptors.response.use(
  (r) => r,
  (err) => {
    const status = err.response?.status
    const detail = err.response?.data?.detail
    let msg = err.message || '请求失败'
    if (typeof detail === 'string') msg = detail
    else if (detail != null) msg = JSON.stringify(detail)
    if (status === 409) msg = msg || '操作冲突（可能仍有引用或名称重复）'
    return Promise.reject(new Error(msg))
  },
)
