import { useEffect, useState } from 'react'
import { Button, Checkbox, Form, Input, Modal, Select, Table, Tabs, Tag, message } from 'antd'
import { api, type PermissionDef, type ProjectPermissionGroup } from '../api'

type MemberRow = {
  userId: number
  login: string
  displayName: string
  groupIds: number[]
  groupNames: string[]
}

export function ProjectPermissionsModal({
  open,
  projectId,
  onClose,
}: {
  open: boolean
  projectId?: number
  onClose: () => void
}) {
  const [members, setMembers] = useState<MemberRow[]>([])
  const [groups, setGroups] = useState<ProjectPermissionGroup[]>([])
  const [catalog, setCatalog] = useState<PermissionDef[]>([])
  const [loading, setLoading] = useState(false)
  const [memberForm] = Form.useForm()
  const [permGroup, setPermGroup] = useState<ProjectPermissionGroup | null>(null)
  const [permChecked, setPermChecked] = useState<string[]>([])
  const [newGroupName, setNewGroupName] = useState('')

  const reload = async () => {
    if (!projectId) return
    setLoading(true)
    try {
      const [m, g, c] = await Promise.all([
        api.listProjectMembers(projectId),
        api.listPermissionGroups(projectId),
        catalog.length ? Promise.resolve(catalog) : api.permissionCatalog(),
      ])
      setMembers(m)
      setGroups(g)
      if (!catalog.length) setCatalog(c)
    } catch (e) {
      message.error(e instanceof Error ? e.message : '加载失败')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    if (open) void reload()
  }, [open, projectId])

  const addMember = async () => {
    if (!projectId) return
    const v = await memberForm.validateFields()
    try {
      await api.upsertProjectMember(projectId, String(v.login).trim(), v.groupIds as number[])
      memberForm.resetFields(['login'])
      message.success('已保存成员')
      void reload()
    } catch (e) {
      message.error(e instanceof Error ? e.message : '保存失败')
    }
  }

  const openPermModal = (g: ProjectPermissionGroup) => {
    setPermGroup(g)
    setPermChecked([...g.permissions])
  }

  const saveGroupPermissions = async () => {
    if (!projectId || !permGroup) return
    try {
      await api.setPermissionGroupPermissions(projectId, permGroup.id, permChecked)
      message.success('权限已保存')
      setPermGroup(null)
      void reload()
    } catch (e) {
      message.error(e instanceof Error ? e.message : '保存失败')
    }
  }

  const createGroup = async () => {
    if (!projectId || !newGroupName.trim()) return
    try {
      await api.createPermissionGroup(projectId, newGroupName.trim())
      setNewGroupName('')
      message.success('已添加用户组')
      void reload()
    } catch (e) {
      message.error(e instanceof Error ? e.message : '添加失败')
    }
  }

  const groupOptions = groups.map((g) => ({ value: g.id, label: g.name }))

  return (
    <>
      <Modal title="项目与权限" open={open} onCancel={onClose} footer={null} width={720} destroyOnClose>
        <Tabs
          items={[
            {
              key: 'members',
              label: '成员',
              children: (
                <>
                  <Table
                    size="small"
                    loading={loading}
                    rowKey="userId"
                    pagination={false}
                    dataSource={members}
                    columns={[
                      { title: '登录名', dataIndex: 'login' },
                      { title: '用户名', dataIndex: 'displayName' },
                      {
                        title: '用户组',
                        dataIndex: 'groupNames',
                        render: (names: string[]) => names.map((n) => <Tag key={n}>{n}</Tag>),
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
                  <Form form={memberForm} layout="inline" style={{ marginTop: 12 }} initialValues={{ groupIds: [] }}>
                    <Form.Item name="login" rules={[{ required: true, message: '登录名' }]}>
                      <Input placeholder="对方注册用的登录名" style={{ width: 160 }} />
                    </Form.Item>
                    <Form.Item name="groupIds" rules={[{ required: true, message: '选择用户组' }]}>
                      <Select
                        mode="multiple"
                        placeholder="用户组（可多选，权限并集）"
                        style={{ minWidth: 260 }}
                        options={groupOptions}
                      />
                    </Form.Item>
                    <Button type="primary" onClick={() => void addMember()}>
                      添加 / 更新
                    </Button>
                  </Form>
                </>
              ),
            },
            {
              key: 'groups',
              label: '用户组',
              children: (
                <>
                  <Table
                    size="small"
                    loading={loading}
                    rowKey="id"
                    pagination={false}
                    dataSource={groups}
                    columns={[
                      {
                        title: '名称',
                        dataIndex: 'name',
                        render: (n: string, row) => (
                          <>
                            {n}
                            {row.isSystem ? <Tag style={{ marginLeft: 6 }}>预置</Tag> : null}
                          </>
                        ),
                      },
                      { title: '成员数', dataIndex: 'memberCount', width: 80 },
                      {
                        title: '操作',
                        render: (_, row) => (
                          <>
                            <Button type="link" size="small" onClick={() => openPermModal(row)}>
                              查看权限
                            </Button>
                            {!row.isSystem ? (
                              <Button
                                type="link"
                                danger
                                size="small"
                                onClick={async () => {
                                  if (!projectId) return
                                  try {
                                    await api.deletePermissionGroup(projectId, row.id)
                                    void reload()
                                  } catch (e) {
                                    message.error(e instanceof Error ? e.message : '删除失败')
                                  }
                                }}
                              >
                                删除
                              </Button>
                            ) : null}
                          </>
                        ),
                      },
                    ]}
                  />
                  <div style={{ marginTop: 12, display: 'flex', gap: 8 }}>
                    <Input
                      placeholder="新用户组名称"
                      value={newGroupName}
                      onChange={(e) => setNewGroupName(e.target.value)}
                      style={{ width: 200 }}
                    />
                    <Button onClick={() => void createGroup()}>添加用户组</Button>
                  </div>
                </>
              ),
            },
          ]}
        />
      </Modal>

      <Modal
        title={permGroup ? `查看权限 · ${permGroup.name}` : '查看权限'}
        open={!!permGroup}
        onCancel={() => setPermGroup(null)}
        onOk={() => void saveGroupPermissions()}
        okText="保存"
        cancelText="取消"
        width={520}
      >
        <Checkbox.Group
          style={{ display: 'flex', flexDirection: 'column', gap: 8 }}
          value={permChecked}
          onChange={(v) => setPermChecked(v as string[])}
        >
          {catalog.map((p) => (
            <Checkbox key={p.key} value={p.key}>
              <strong>{p.label}</strong>
              <div style={{ color: '#888', fontSize: 12 }}>{p.description}</div>
            </Checkbox>
          ))}
        </Checkbox.Group>
      </Modal>
    </>
  )
}