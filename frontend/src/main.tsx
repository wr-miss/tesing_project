import { createRoot } from 'react-dom/client'
import { App as AntApp } from 'antd'
import App from './App'
import { AuthProvider } from './auth/AuthContext'
import './index.css'

// 开发环境不用 StrictMode：避免 effect 双跑导致首屏 API 打两遍、冷启动更慢。
createRoot(document.getElementById('root')!).render(
  <AntApp>
    <AuthProvider>
      <App />
    </AuthProvider>
  </AntApp>,
)
