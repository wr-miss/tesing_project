import { useEffect, useMemo, useState } from 'react'
import { Modal, Radio, Select, Input, Space, TreeSelect, Typography, message, Divider, Button } from 'antd'
import type { TreeSelectProps } from 'antd'

type GroupTreeNode = NonNullable<TreeSelectProps['treeData']>[number]
import { api } from '../api'
import type { NavGroup, ProjectNav } from '../types'

type Props = {
  open: boolean
  projectId: number
  onCancel: () => void
  /** 用户选定导入目标需求后回调 */
  onPicked: (requirementId: number) => void
}

export function ImportTargetModal({ open, projectId, onCancel, onPicked }: Props) {
  const [nav, setNav] = useState<ProjectNav | null>(null)
  const [mode, setMode] = useState<'existing' | 'create'>('existing')
  const [requirementId, setRequirementId] = useState<number>()
  const [newName, setNewName] = useState('')
  const [groupId, setGroupId] = useState<number | null | undefined>(undefined)
  const [newGroupName, setNewGroupName] = useState('')
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    if (!open) return
    setMode('existing')
    setRequirementId(undefined)
    setNewName('')
    setGroupId(undefined)
    setNewGroupName('')
    void api
      .getProjectNav(projectId)
      .then((n) => {
        setNav(n)
        const first =
          n.groups.flatMap((g) => g.requirements)[0] ?? n.ungrouped[0]
        if (first) setRequirementId(first.id)
      })
      .catch((e: Error) => message.error(e.message))
  }, [open, projectId])

  const groupById = useMemo(
    () => new Map((nav?.groups ?? []).map((g) => [g.id, g])),
    [nav],
  )
  /** 分组完整路径（含祖先），嵌套分组在选项里不再撞名 */
  const groupPath = (id: number): string => {
    const parts: string[] = []
    let cur = groupById.get(id)
    let guard = 0
    while (cur && guard++ < 32) {
      parts.unshift(cur.name)
      cur = cur.parentId != null ? groupById.get(cur.parentId) : undefined
    }
    return parts.join(' / ')
  }
  const childGroupsOf = (parentId: number | null) =>
    (nav?.groups ?? []).filter((g) => (g.parentId ?? null) === parentId)

  const reqOptions =
    nav == null
      ? []
      : [
          ...nav.groups.flatMap((g) =>
            g.requirements.map((r) => ({
              value: r.id,
              label: `${groupPath(g.id)} / ${r.name}`,
            })),
          ),
          ...nav.ungrouped.map((r) => ({
            value: r.id,
            label: `未分组 / ${r.name}`,
          })),
        ]

  // 分组选择用 TreeSelect：嵌套层级原样呈现，导入用例时能选到任意深度的组
  const groupTreeData = useMemo((): GroupTreeNode[] => {
    const toNode = (g: NavGroup): GroupTreeNode => ({
      value: g.id,
      title: g.name,
      children: childGroupsOf(g.id).map(toNode),
    })
    const nodes = childGroupsOf(null).map(toNode)
    return [{ value: -1, title: '未分组', children: nodes.length ? nodes : undefined }]
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [nav])

  const confirm = async () => {
    if (mode === 'existing') {
      if (!requirementId) {
        message.warning('请选择要导入到的需求（或新建需求 / 分组）')
        return
      }
      onPicked(requirementId)
      return
    }
    const name = newName.trim()
    if (!name) {
      message.warning('请输入新需求名称')
      return
    }
    setLoading(true)
    try {
      let gid = groupId
      if (newGroupName.trim()) {
        const g = await api.createGroup(projectId, newGroupName.trim(), null)
        gid = g.id
      }
      const req = await api.createRequirement(projectId, name)
      if (gid !== undefined && gid !== null && gid !== -1) {
        await api.patchRequirement(req.id, { groupId: gid })
      } else {
        await api.patchRequirement(req.id, { groupId: null })
      }
      message.success('已创建需求')
      onPicked(req.id)
    } catch (e) {
      message.error(e instanceof Error ? e.message : '创建失败')
    } finally {
      setLoading(false)
    }
  }

  return (
    <Modal
      title="选择导入目标"
      open={open}
      onCancel={onCancel}
      onOk={() => void confirm()}
      confirmLoading={loading}
      okText="下一步"
      destroyOnClose
    >
      <Typography.Paragraph type="secondary" style={{ marginBottom: 12 }}>
        全部用例模式下请先指定要写入的需求；也可新建需求（可选嵌套分组）。
      </Typography.Paragraph>
      <Radio.Group
        value={mode}
        onChange={(e) => setMode(e.target.value)}
        style={{ marginBottom: 16 }}
      >
        <Radio value="existing">选择已有需求</Radio>
        <Radio value="create">新建需求</Radio>
      </Radio.Group>

      {mode === 'existing' ? (
        <Select
          style={{ width: '100%' }}
          placeholder={reqOptions.length ? '按分组选择需求' : '暂无需求，请新建'}
          options={reqOptions}
          value={requirementId}
          onChange={setRequirementId}
          showSearch
          optionFilterProp="label"
        />
      ) : (
        <Space direction="vertical" style={{ width: '100%' }} size="middle">
          <Input
            placeholder="新需求名称"
            value={newName}
            onChange={(e) => setNewName(e.target.value)}
          />
          <div>
            <Typography.Text type="secondary">所属分组（支持嵌套分组）</Typography.Text>
            <TreeSelect
              style={{ width: '100%', marginTop: 4 }}
              treeData={groupTreeData}
              treeDefaultExpandAll
              placeholder="未分组"
              value={groupId === undefined || groupId === null ? -1 : groupId}
              onChange={(v) => setGroupId(typeof v === 'number' && v !== -1 ? v : null)}
            />
          </div>
          <Divider style={{ margin: '4px 0' }}>或新建分组</Divider>
          <Input
            placeholder="新分组名称（可选，填写则创建为顶级分组并归入该组）"
            value={newGroupName}
            onChange={(e) => setNewGroupName(e.target.value)}
          />
        </Space>
      )}
      {mode === 'existing' && reqOptions.length === 0 && (
        <Button type="link" style={{ paddingLeft: 0, marginTop: 8 }} onClick={() => setMode('create')}>
          去新建需求 / 分组
        </Button>
      )}
    </Modal>
  )
}
