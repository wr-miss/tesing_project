import { useState } from 'react'
import { Button, Card, Form, Input, Tabs, Typography, message } from 'antd'
import { useAuth } from '../auth/AuthContext'
import { BrandLogo } from './BrandLogo'

export function LoginPage() {
  const { login, register } = useAuth()
  const [loading, setLoading] = useState(false)
  const [tab, setTab] = useState<'login' | 'register'>('login')

  const onFinish = async (values: { login: string; password: string; displayName?: string }) => {
    setLoading(true)
    try {
      if (tab === 'login') {
        await login(values.login.trim(), values.password)
        message.success('登录成功')
      } else {
        await register(values.login.trim(), values.password, values.displayName?.trim())
        message.success('注册成功')
      }
    } catch (e) {
      message.error(e instanceof Error ? e.message : '操作失败')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="login-page">
      <Card className="login-card" variant="borderless">
        <LoginHeader />
        <Tabs
          activeKey={tab}
          onChange={(k) => setTab(k as 'login' | 'register')}
          centered
          items={[
            { key: 'login', label: '登录' },
            { key: 'register', label: '注册' },
          ]}
        />
        <Form layout="vertical" onFinish={onFinish} autoComplete="on">
          <Form.Item
            name="login"
            label="登录名"
            rules={[{ required: true, message: '请输入登录名' }, { min: 2 }]}
          >
            <Input placeholder="用于登录，不可与他人重复" />
          </Form.Item>
          {tab === 'register' ? (
            <Form.Item name="displayName" label="用户名（展示名）" extra="可稍后在个人设置里修改">
              <Input placeholder="默认同登录名；将写入创建人/更新人" />
            </Form.Item>
          ) : null}
          <Form.Item
            name="password"
            label="密码"
            rules={[{ required: true, message: '请输入密码' }, { min: 6 }]}
          >
            <Input.Password placeholder="至少 6 位" />
          </Form.Item>
          <Button type="primary" htmlType="submit" block loading={loading}>
            {tab === 'login' ? '登录' : '注册并进入'}
          </Button>
        </Form>
      </Card>
    </div>
  )
}

function LoginHeader() {
  return (
    <div style={{ textAlign: 'center', marginBottom: 18 }}>
      <div className="login-logo-halo">
        <BrandLogo size={64} />
      </div>
      <Typography.Title level={4} className="login-title">
        测试用例管理平台
      </Typography.Title>
      <Typography.Text type="secondary">登录后按项目用户组分配权限</Typography.Text>
    </div>
  )
}