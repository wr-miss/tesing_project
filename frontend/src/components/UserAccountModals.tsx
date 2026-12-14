import { useEffect, useState } from 'react'
import { Form, Input, Modal, message } from 'antd'
import { useAuth } from '../auth/AuthContext'

export function ProfileModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { user, updateDisplayName } = useAuth()
  const [form] = Form.useForm()
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    if (open && user) form.setFieldsValue({ displayName: user.displayName })
  }, [open, user, form])

  const submit = async () => {
    const { displayName } = await form.validateFields()
    setLoading(true)
    try {
      await updateDisplayName(String(displayName).trim())
      message.success('用户名已更新')
      onClose()
    } catch (e) {
      message.error(e instanceof Error ? e.message : '保存失败')
    } finally {
      setLoading(false)
    }
  }

  return (
    <Modal title="个人设置" open={open} onCancel={onClose} onOk={() => void submit()} confirmLoading={loading}>
      <Form form={form} layout="vertical">
        <Form.Item label="登录名">
          <Input value={user?.login} disabled />
        </Form.Item>
        <Form.Item
          name="displayName"
          label="用户名（展示名）"
          extra="新建 / 编辑用例时写入「创建人」「更新人」"
          rules={[{ required: true, message: '请输入用户名' }]}
        >
          <Input maxLength={64} />
        </Form.Item>
      </Form>
    </Modal>
  )
}