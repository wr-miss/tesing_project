import { createRoot } from 'react-dom/client'
import { App as AntApp } from 'antd'
import App from './App'
import { AuthProvider } from './auth/AuthContext'
import { ErrorBoundary } from './components/ErrorBoundary'
import { applyDocumentTheme, loadThemePref } from './theme'
import './index.css'

applyDocumentTheme(loadThemePref())

// 开发环境不用 StrictMode：避免 effect 双跑导致首屏 API 打两遍、冷启动更慢。
createRoot(document.getElementById('root')!).render(
  <ErrorBoundary>
    <AntApp>
      <AuthProvider>
        <App />
      </AuthProvider>
    </AntApp>
  </ErrorBoundary>,
)
