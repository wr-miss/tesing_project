import { useEffect, useState } from 'react'
import { Button, Form, Input, Modal, Select, Table, Tag, message } from 'antd'
import { api, type ProjectRole } from '../api'
import { useAuth } from '../auth/AuthContext'

const ROLE_LABEL: Record<ProjectRole, string> = {
  view: '仅查看',
  edit: '可编辑',
  manage: '管理员',
}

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

type MemberRow = { userId: number; login: string; displayName: string; role: ProjectRole }

export function ProjectMembersModal({
  open,
  projectId,
  onClose,
}: {
  open: boolean
  projectId?: number
  onClose: () => void
}) {
  const [rows, setRows] = useState<MemberRow[]>([])
  const [loading, setLoading] = useState(false)
  const [form] = Form.useForm()

  const reload = async () => {
    if (!projectId) return
    setLoading(true)
    try {
      setRows(await api.listProjectMembers(projectId))
    } catch (e) {
      message.error(e instanceof Error ? e.message : '加载成员失败')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    if (open) void reload()
  }, [open, projectId])

  const addMember = async () => {
    if (!projectId) return
    const v = await form.validateFields()
    try {
      await api.upsertProjectMember(projectId, String(v.login).trim(), v.role)
      form.resetFields(['login'])
      message.success('已保存成员权限')
      void reload()
    } catch (e) {
      message.error(e instanceof Error ? e.message : '添加失败')
    }
  }

  return (
    <Modal title="项目成员与权限" open={open} onCancel={onClose} footer={null} width={560}>
      <Table
        size="small"
        loading={loading}
        rowKey="userId"
        pagination={false}
        dataSource={rows}
        columns={[
          { title: '登录名', dataIndex: 'login' },
          { title: '用户名', dataIndex: 'displayName' },
          {
            title: '权限',
            dataIndex: 'role',
            render: (r: ProjectRole) => <Tag>{ROLE_LABEL[r]}</Tag>,
          },
          {
            title: '',
            render: (_, row) =>
              projectId ? (
                <Button
                  type="link"
                  danger
                  size="small"
                  onClick={async () => {
                    try {
                      await api.removeProjectMember(projectId, row.userId)
                      void reload()
                    } catch (e) {
                      message.error(e instanceof Error ? e.message : '移除失败')
                    }
                  }}
                >
                  移除
                </Button>
              ) : null,
          },
        ]}
      />
      <Form form={form} layout="inline" style={{ marginTop: 12 }} initialValues={{ role: 'view' }}>
        <Form.Item name="login" rules={[{ required: true, message: '登录名' }]}>
          <Input placeholder="对方注册用的登录名" style={{ width: 180 }} />
        </Form.Item>
        <Form.Item name="role">
          <Select
            style={{ width: 120 }}
            options={(
              [
                ['view', ROLE_LABEL.view],
                ['edit', ROLE_LABEL.edit],
                ['manage', ROLE_LABEL.manage],
              ] as const
            ).map(([value, label]) => ({ value, label }))}
          />
        </Form.Item>
        <Button type="primary" onClick={() => void addMember()}>
          添加 / 更新
        </Button>
      </Form>
    </Modal>
  )
}