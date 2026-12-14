import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  Button,
  Collapse,
  Input,
  Modal,
  TreeSelect,
  Typography,
  message,
  Dropdown,
  Space,
} from 'antd'
import type { CollapseProps, MenuProps, TreeSelectProps } from 'antd'

/** TreeSelect 的 treeData 节点类型（带 value，与 Tree 的 DataNode 不同） */
type GroupTreeNode = NonNullable<TreeSelectProps['treeData']>[number]
import { PlusOutlined, MoreOutlined, FolderOpenOutlined, AppstoreOutlined } from '@ant-design/icons'
import { api } from '../api'
import type { NavGroup, NavRequirement, ProjectNav, Selection } from '../types'

type Props = {
  projectId?: number
  /** 由 App 统一拉取，避免与进项目逻辑重复请求 /nav */
  nav: ProjectNav | null
  refreshNav: () => Promise<ProjectNav | null>
  selection: Selection
  onSelect: (s: Selection) => void
  /** bump to force reload (e.g. after recycle / structural edits) */
  reloadKey?: number
  onCreateProject?: () => void
  /** 可编辑需求/分组结构（case:write） */
  canEditStructure?: boolean
}

/** 记住每个项目的分组展开/折叠状态，刷新后不再一律展开 */
function openKeysStorageKey(projectId: number): string {
  return `sidnav:open:${projectId}`
}

function readOpenKeys(projectId: number): string[] | null {
  try {
    const raw = localStorage.getItem(openKeysStorageKey(projectId))
    if (!raw) return null
    const parsed = JSON.parse(raw)
    return Array.isArray(parsed) ? parsed.map(String) : null
  } catch {
    return null
  }
}

function writeOpenKeys(projectId: number, keys: string[]): void {
  try {
    localStorage.setItem(openKeysStorageKey(projectId), JSON.stringify(keys))
  } catch {
    /* 忽略写入失败（隐私模式 / 存储被禁用） */
  }
}

export function SideNav({
  projectId,
  nav,
  refreshNav,
  selection,
  onSelect,
  reloadKey = 0,
  onCreateProject,
  canEditStructure = true,
}: Props) {
  const [reqName, setReqName] = useState('')
  const [creatingReq, setCreatingReq] = useState(false)
  const [createReqGroupId, setCreateReqGroupId] = useState<number | null>(null)
  const [renamingReq, setRenamingReq] = useState<NavRequirement>()
  const [groupName, setGroupName] = useState('')
  const [creatingGroup, setCreatingGroup] = useState(false)
  // 新建分组的父组：null = 顶级；undefined 未选择
  const [createGroupParentId, setCreateGroupParentId] = useState<number | null>(null)
  const [renamingGroup, setRenamingGroup] = useState<NavGroup>()
  const [openKeys, setOpenKeys] = useState<string[]>(['ungrouped'])

  const persistOpenKeys = useCallback(
    (keys: string[]) => {
      setOpenKeys(keys)
      if (projectId) writeOpenKeys(projectId, keys)
    },
    [projectId],
  )

  const applyOpenKeysForNav = useCallback(
    (data: ProjectNav): string[] => {
      if (!projectId) return []
      const allKeys = [...data.groups.map((g) => `g-${g.id}`), 'ungrouped']
      const saved = readOpenKeys(projectId)
      if (saved) {
        const valid = new Set(allKeys)
        const applied = saved.filter((k) => valid.has(k))
        persistOpenKeys(applied)
        return applied
      }
      persistOpenKeys(allKeys)
      return allKeys
    },
    [projectId, persistOpenKeys],
  )

  /** 返回本次实际应用的展开集合，供调用方（如新建分组）继续追加 */
  const reloadNav = useCallback(async (): Promise<string[]> => {
    const data = await refreshNav()
    if (!data) return []
    return applyOpenKeysForNav(data)
  }, [refreshNav, applyOpenKeysForNav])

  useEffect(() => {
    if (!nav || !projectId) return
    applyOpenKeysForNav(nav)
  }, [nav, projectId, reloadKey, applyOpenKeysForNav])

  const allGroups = useMemo(() => nav?.groups ?? [], [nav])
  const groupById = useMemo(() => new Map(allGroups.map((g) => [g.id, g])), [allGroups])
  const childGroupsOf = useCallback(
    (parentId: number | null) => allGroups.filter((g) => (g.parentId ?? null) === parentId),
    [allGroups],
  )
  /** 分组完整路径（含所有祖先），用于菜单 / 下拉里区分同名子分组 */
  const groupPath = useCallback(
    (id: number): string => {
      const parts: string[] = []
      let cur = groupById.get(id)
      let guard = 0
      while (cur && guard++ < 32) {
        parts.unshift(cur.name)
        cur = cur.parentId != null ? groupById.get(cur.parentId) : undefined
      }
      return parts.join(' / ')
    },
    [groupById],
  )
  /** 自己 + 全部后代（移动分组时这些都不能当目标，否则成环） */
  const selfAndDescendants = useCallback(
    (id: number): Set<number> => {
      const set = new Set<number>([id])
      let grew = true
      while (grew) {
        grew = false
        for (const g of allGroups) {
          if (g.parentId != null && set.has(g.parentId) && !set.has(g.id)) {
            set.add(g.id)
            grew = true
          }
        }
      }
      return set
    },
    [allGroups],
  )

  const createReq = async () => {
    if (!projectId || !reqName.trim()) return
    try {
      const r = await api.createRequirement(projectId, reqName.trim())
      if (createReqGroupId != null) {
        await api.patchRequirement(r.id, { groupId: createReqGroupId })
      }
      setCreatingReq(false)
      setReqName('')
      setCreateReqGroupId(null)
      await reloadNav()
      onSelect({ projectId, requirementId: r.id, view: 'requirement' })
      message.success('已创建需求')
    } catch (e) {
      message.error(e instanceof Error ? e.message : '创建失败')
    }
  }

  const createGroup = async () => {
    if (!projectId || !groupName.trim()) return
    try {
      const created = await api.createGroup(projectId, groupName.trim(), createGroupParentId)
      setCreatingGroup(false)
      setGroupName('')
      setCreateGroupParentId(null)
      const current = await reloadNav()
      // 只展开本次新建的分组（以及它的父组链，保证看得见），不动其它分组已有的折叠状态
      const chain: string[] = []
      let cur = created as { id: number; parentId?: number | null }
      let guard = 0
      while (cur && guard++ < 32) {
        chain.push(`g-${cur.id}`)
        const p = (cur as { parentId?: number | null }).parentId
        cur = p != null ? (groupById.get(p) as unknown as { id: number; parentId?: number | null }) : (undefined as never)
      }
      const toOpen = chain.filter((k) => !current.includes(k))
      if (toOpen.length) persistOpenKeys([...current, ...toOpen])
      message.success(createGroupParentId != null ? '已创建子分组' : '已创建分组')
    } catch (e) {
      message.error(e instanceof Error ? e.message : '创建失败')
    }
  }

  const duplicateReq = async (r: NavRequirement) => {
    if (!projectId) return
    try {
      const created = await api.duplicateRequirement(r.id)
      await reloadNav()
      onSelect({ projectId, requirementId: created.id, view: 'requirement' })
      message.success('已复制需求')
    } catch (e) {
      message.error(e instanceof Error ? e.message : '复制失败')
    }
  }

  const deleteReq = (r: NavRequirement) => {
    if (!projectId) return
    Modal.confirm({
      title: '删除需求到回收站？',
      content: '将级联回收该需求下场景/验证点/用例，可在回收站恢复。',
      okType: 'danger',
      onOk: async () => {
        await api.deleteRequirement(r.id)
        await reloadNav()
        if (selection.requirementId === r.id) onSelect({ projectId, view: 'allCases' })
        message.success('已移入回收站')
      },
    })
  }

  const moveReq = async (r: NavRequirement, groupId: number | null) => {
    try {
      await api.patchRequirement(r.id, { groupId })
      await reloadNav()
      message.success(groupId == null ? '已移到未分组' : `已移入「${groupPath(groupId)}」`)
    } catch (e) {
      message.error(e instanceof Error ? e.message : '移动失败')
    }
  }

  const deleteGroup = (g: NavGroup) => {
    const kids = childGroupsOf(g.id)
    Modal.confirm({
      title: '删除分组？',
      content:
        kids.length > 0
          ? `组内 ${kids.length} 个子分组将上移一级，组内需求回到「未分组」，不会删除需求。`
          : '组内需求将回到「未分组」，不会删除需求。',
      okType: 'danger',
      onOk: async () => {
        await api.deleteGroup(g.id)
        await reloadNav()
        message.success('已删除分组')
      },
    })
  }

  const reqMenuItems = (r: NavRequirement) => {
    const moveChildren = [
      ...allGroups
        .filter((g) => g.id !== r.groupId)
        .map((g) => ({
          key: `move-${g.id}`,
          label: groupPath(g.id),
          onClick: () => void moveReq(r, g.id),
        })),
      ...(r.groupId != null
        ? [
            {
              key: 'ungroup',
              label: '移到未分组',
              onClick: () => void moveReq(r, null),
            },
          ]
        : []),
    ]
    return [
      {
        key: 'rename',
        label: '重命名',
        onClick: () => {
          setRenamingReq(r)
          setReqName(r.name)
        },
      },
      {
        key: 'dup',
        label: '复制需求',
        onClick: () => void duplicateReq(r),
      },
      ...(moveChildren.length
        ? [
            {
              key: 'move',
              label: '移入分组',
              children: moveChildren,
            },
          ]
        : []),
      {
        key: 'del',
        label: '删除到回收站',
        danger: true,
        onClick: () => deleteReq(r),
      },
    ]
  }

  const renderReqRow = (r: NavRequirement) => {
    const selected =
      selection.view !== 'allCases' && selection.requirementId === r.id
    return (
      <div
        key={r.id}
        className={`nav-req-row${selected ? ' nav-row-active' : ''}`}
        onClick={() =>
          onSelect({ projectId, requirementId: r.id, view: 'requirement' })
        }
      >
        <Typography.Text ellipsis style={{ flex: 1, minWidth: 0 }}>
          {r.name}
        </Typography.Text>
        <Typography.Text type="secondary" style={{ fontSize: 12, flexShrink: 0 }}>
          {r.caseCount}
        </Typography.Text>
        {canEditStructure ? (
          <Dropdown menu={{ items: reqMenuItems(r) }} trigger={['click']}>
            <Button
              type="text"
              size="small"
              icon={<MoreOutlined />}
              onClick={(e) => e.stopPropagation()}
            />
          </Dropdown>
        ) : null}
      </div>
    )
  }

  const groupMenuItems = (g: NavGroup): MenuProps['items'] => [
    {
      key: 'rename',
      label: '重命名',
      onClick: ({ domEvent }) => {
        domEvent.stopPropagation()
        setRenamingGroup(g)
        setGroupName(g.name)
      },
    },
    {
      key: 'add-req',
      label: '新建需求',
      onClick: ({ domEvent }) => {
        domEvent.stopPropagation()
        setCreateReqGroupId(g.id)
        setCreatingReq(true)
      },
    },
    {
      key: 'add-subgroup',
      label: '新建子分组',
      onClick: ({ domEvent }) => {
        domEvent.stopPropagation()
        setCreateGroupParentId(g.id)
        setCreatingGroup(true)
      },
    },
    {
      key: 'move',
      label: '移入分组',
      children: [
        {
          key: 'root',
          label: '顶级分组',
          onClick: ({ domEvent }) => {
            domEvent.stopPropagation()
            void api
              .patchGroup(g.id, { parentId: null })
              .then(reloadNav)
              .then(() => message.success('已移到顶级'))
              .catch((e: Error) => message.error(e.message))
          },
        },
        ...allGroups
          .filter((x) => x.id !== g.id && !selfAndDescendants(g.id).has(x.id))
          .map((x): NonNullable<MenuProps['items']> => [
            {
              key: `to-${x.id}`,
              label: groupPath(x.id),
              onClick: ({ domEvent }) => {
                domEvent.stopPropagation()
                void api
                  .patchGroup(g.id, { parentId: x.id })
                  .then(reloadNav)
                  .then(() => message.success(`已移入「${groupPath(x.id)}」`))
                  .catch((e: Error) => message.error(e.message))
              },
            },
          ])
          .flat(),
      ],
    },
    {
      key: 'del',
      label: '删除分组',
      danger: true,
      onClick: ({ domEvent }) => {
        domEvent.stopPropagation()
        deleteGroup(g)
      },
    },
  ]

  /**
   * 递归生成某一层分组的 Collapse items：
   * children 里先渲染子分组（嵌套 Collapse，同一套 openKeys 受控），再渲染本组需求。
   * 嵌套层用 .nav-nest 缩进，视觉上组套组。
   */
  const collapseItemsFor = (gs: NavGroup[]): CollapseProps['items'] =>
    gs.map((g) => {
      const children = childGroupsOf(g.id)
      const levelKeys = new Set(children.map((c) => `g-${c.id}`))
      return {
        key: `g-${g.id}`,
        label: (
          <div
            style={{ display: 'flex', alignItems: 'center', gap: 4, width: '100%' }}
            onClick={(e) => e.stopPropagation()}
          >
            <Typography.Text
              ellipsis
              style={{ flex: 1, minWidth: 0, cursor: 'text' }}
              title="双击重命名"
              onDoubleClick={
                canEditStructure
                  ? (e) => {
                      e.stopPropagation()
                      setRenamingGroup(g)
                      setGroupName(g.name)
                    }
                  : undefined
              }
            >
              {g.name}
            </Typography.Text>
            {children.length > 0 ? (
              <Typography.Text type="secondary" style={{ fontSize: 12, flexShrink: 0 }}>
                {children.length}
              </Typography.Text>
            ) : null}
            {canEditStructure ? (
              <Dropdown menu={{ items: groupMenuItems(g) }} trigger={['click']}>
                <Button
                  type="text"
                  size="small"
                  icon={<MoreOutlined />}
                  onClick={(e) => e.stopPropagation()}
                />
              </Dropdown>
            ) : null}
          </div>
        ),
        children: (
          <div className="nav-nest">
            {children.length > 0 ? (
              <Collapse
                size="small"
                ghost
                collapsible="icon"
                activeKey={openKeys}
                onChange={(keys) => {
                  // 只合并本层的开合，其它层已打开的 key 原样保留
                  const others = openKeys.filter((k) => !levelKeys.has(k))
                  persistOpenKeys([...others, ...(keys as string[])])
                }}
                items={collapseItemsFor(children)}
              />
            ) : null}
            {g.requirements.length ? (
              g.requirements.map(renderReqRow)
            ) : children.length === 0 ? (
              <Typography.Text type="secondary" style={{ fontSize: 12, paddingLeft: 8 }}>
                暂无需求
              </Typography.Text>
            ) : null}
          </div>
        ),
      }
    })

  const collapseItems = [
    ...(collapseItemsFor(childGroupsOf(null)) ?? []),
    {
      key: 'ungrouped',
      label: (
        <div
          style={{ display: 'flex', alignItems: 'center', gap: 4, width: '100%' }}
          onClick={(e) => e.stopPropagation()}
        >
          <Typography.Text style={{ flex: 1 }}>未分组</Typography.Text>
          {canEditStructure ? (
            <Dropdown
              menu={{
                items: [
                  {
                    key: 'add-req',
                    label: '新建需求',
                    onClick: ({ domEvent }) => {
                      domEvent.stopPropagation()
                      setCreateReqGroupId(null)
                      setCreatingReq(true)
                    },
                  },
                ] as MenuProps['items'],
              }}
              trigger={['click']}
            >
              <Button
                type="text"
                size="small"
                icon={<MoreOutlined />}
                onClick={(e) => e.stopPropagation()}
              />
            </Dropdown>
          ) : null}
        </div>
      ),
      children: (nav?.ungrouped.length ?? 0) > 0 ? (
        <div>{nav!.ungrouped.map(renderReqRow)}</div>
      ) : (
        <Typography.Text type="secondary" style={{ fontSize: 12, paddingLeft: 8 }}>
          暂无需求
        </Typography.Text>
      ),
    },
  ]

  // 「未分组」置顶：新建需求默认落在未分组，应当是侧边栏第一眼看到的位置，
  // 排在一堆分组后面会让每次新建都要往下翻
  const ungroupedIdx = collapseItems.findIndex((i) => i.key === 'ungrouped')
  if (ungroupedIdx > 0) {
    collapseItems.unshift(...collapseItems.splice(ungroupedIdx, 1))
  }

  const allCasesSelected = selection.view === 'allCases' && !!projectId

  // 一键展开 / 折叠：覆盖所有「分组 + 未分组」
  const groupKeys = [...allGroups.map((g) => `g-${g.id}`), 'ungrouped']
  const hasCollapsed = groupKeys.some((k) => !openKeys.includes(k))
  const toggleAllGroups = () => {
    persistOpenKeys(hasCollapsed ? groupKeys : [])
  }

  // 新建分组弹窗的父组树（含嵌套结构）
  const parentTreeData = useMemo((): GroupTreeNode[] => {
    const toNode = (g: NavGroup): GroupTreeNode => ({
      value: g.id,
      title: g.name,
      children: childGroupsOf(g.id).map(toNode),
    })
    return childGroupsOf(null).map(toNode)
  }, [childGroupsOf])

  return (
    <div className="side-nav">
      {!projectId ? (
        <div className="nav-empty">
          <div className="nav-empty-icon">
            <FolderOpenOutlined />
          </div>
          <p className="nav-empty-text">还没有项目</p>
          <p className="nav-empty-hint">创建项目后即可建立需求、编写用例</p>
          <Button
            type="primary"
            block
            icon={<PlusOutlined />}
            onClick={onCreateProject}
          >
            新建项目
          </Button>
        </div>
      ) : (
        <>
          {/* 顶部固定：全部用例入口 + 一键展开/折叠（不随列表滚动） */}
          <div className="side-nav-top">
            <div
              className={`nav-all-row${allCasesSelected ? ' nav-row-active' : ''}`}
              onClick={() => onSelect({ projectId, view: 'allCases' })}
            >
              <AppstoreOutlined className="nav-all-row-icon" />
              <span className="nav-all-row-text">全部用例</span>
              <span className="nav-all-row-count">{nav?.totalCaseCount ?? 0}</span>
            </div>
            <div className="side-nav-subhead">
              <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                分组 / 需求
              </Typography.Text>
              <Button
                size="small"
                type="link"
                style={{ padding: 0, fontSize: 12, height: 'auto' }}
                disabled={groupKeys.length === 0}
                onClick={toggleAllGroups}
              >
                {hasCollapsed ? '展开全部' : '折叠全部'}
              </Button>
            </div>
          </div>

          {/* 中部仅此处滚动：分组 / 需求列表 */}
          <div className="side-nav-list">
            {/* 不再单独渲染 Empty：空态由「未分组 → 暂无需求」面板自解释，
                多一块占位会把「未分组」往下顶，看起来像悬在侧栏中间 */}
            <Collapse
              size="small"
              ghost
              collapsible="icon"
              activeKey={openKeys}
              onChange={(keys) => persistOpenKeys(keys as string[])}
              items={collapseItems}
            />
          </div>

          {/* 底部固定：新建入口不随列表滚动 */}
          <div className="side-nav-actions">
            <Space direction="vertical" style={{ width: '100%' }} size={8}>
              <Button
                type="dashed"
                block
                icon={<PlusOutlined />}
                disabled={!canEditStructure}
                onClick={() => {
                  setCreateGroupParentId(null)
                  setCreatingGroup(true)
                }}
              >
                新建分组
              </Button>
              <Button
                type="dashed"
                block
                icon={<PlusOutlined />}
                disabled={!canEditStructure}
                onClick={() => {
                  setCreateReqGroupId(null)
                  setCreatingReq(true)
                }}
              >
                新建需求
              </Button>
            </Space>
          </div>
        </>
      )}

      <Modal
        title="新建需求"
        open={creatingReq}
        onOk={() => void createReq()}
        onCancel={() => {
          setCreatingReq(false)
          setReqName('')
          setCreateReqGroupId(null)
        }}
        destroyOnHidden
      >
        <Input
          autoFocus
          placeholder="需求名称（同项目唯一）"
          value={reqName}
          onChange={(e) => setReqName(e.target.value)}
          onPressEnter={() => void createReq()}
        />
        {createReqGroupId != null && (
          <Typography.Text type="secondary" style={{ display: 'block', marginTop: 8 }}>
            将放入分组：{groupPath(createReqGroupId)}
          </Typography.Text>
        )}
      </Modal>
      <Modal
        title="重命名需求"
        open={!!renamingReq}
        onOk={async () => {
          if (!renamingReq || !reqName.trim()) return
          try {
            await api.patchRequirement(renamingReq.id, { name: reqName.trim() })
            setRenamingReq(undefined)
            setReqName('')
            await reloadNav()
            message.success('已更新')
          } catch (e) {
            message.error(e instanceof Error ? e.message : '更新失败')
          }
        }}
        onCancel={() => {
          setRenamingReq(undefined)
          setReqName('')
        }}
      >
        <Input value={reqName} onChange={(e) => setReqName(e.target.value)} />
      </Modal>
      <Modal
        title={createGroupParentId != null ? `新建子分组（在「${groupPath(createGroupParentId)}」下）` : '新建分组'}
        open={creatingGroup}
        onOk={() => void createGroup()}
        onCancel={() => {
          setCreatingGroup(false)
          setGroupName('')
          setCreateGroupParentId(null)
        }}
        destroyOnHidden
      >
        <Input
          autoFocus
          placeholder="分组名称"
          value={groupName}
          onChange={(e) => setGroupName(e.target.value)}
          onPressEnter={() => void createGroup()}
          style={{ marginBottom: 12 }}
        />
        <div>
          <Typography.Text type="secondary" style={{ fontSize: 12 }}>
            上级分组（留空 = 顶级分组，支持组套组）
          </Typography.Text>
          <TreeSelect
            style={{ width: '100%', marginTop: 4 }}
            allowClear
            placeholder="顶级分组"
            treeData={parentTreeData}
            treeDefaultExpandAll
            value={createGroupParentId ?? undefined}
            onChange={(v) => setCreateGroupParentId(typeof v === 'number' ? v : null)}
          />
        </div>
      </Modal>
      <Modal
        title="重命名分组"
        open={!!renamingGroup}
        onOk={async () => {
          if (!renamingGroup || !groupName.trim()) return
          try {
            await api.patchGroup(renamingGroup.id, { name: groupName.trim() })
            setRenamingGroup(undefined)
            setGroupName('')
            await reloadNav()
            message.success('已更新')
          } catch (e) {
            message.error(e instanceof Error ? e.message : '更新失败')
          }
        }}
        onCancel={() => {
          setRenamingGroup(undefined)
          setGroupName('')
        }}
        destroyOnHidden
      >
        <Input
          autoFocus
          value={groupName}
          onChange={(e) => setGroupName(e.target.value)}
          onPressEnter={async () => {
            if (!renamingGroup || !groupName.trim()) return
            try {
              await api.patchGroup(renamingGroup.id, { name: groupName.trim() })
              setRenamingGroup(undefined)
              setGroupName('')
              await reloadNav()
              message.success('已更新')
            } catch (e) {
              message.error(e instanceof Error ? e.message : '更新失败')
            }
          }}
        />
      </Modal>
    </div>
  )
}
