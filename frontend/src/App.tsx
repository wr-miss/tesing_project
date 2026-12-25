import { lazy, Suspense, useCallback, useEffect, useRef, useState } from 'react'
import zhCN from 'antd/locale/zh_CN'
import {
  Layout,
  Select,
  Typography,
  Button,
  message,
  Spin,
  Input,
  Pagination,
  Modal,
  Dropdown,
  Divider,
  Space,
  Segmented,
  ConfigProvider,
} from 'antd'
import {
  ImportOutlined,
  ExportOutlined,
  HistoryOutlined,
  PlusOutlined,
  MenuFoldOutlined,
  MenuUnfoldOutlined,
  SearchOutlined,
  DeleteOutlined,
  MoreOutlined,
  AppstoreOutlined,
  BgColorsOutlined,
  UserOutlined,
  TeamOutlined,
  LogoutOutlined,
} from '@ant-design/icons'
import { api, type ProjectWithRole } from './api'
import { useAuth } from './auth/AuthContext'
import { LoginPage } from './components/LoginPage'
import { ProfileModal } from './components/UserAccountModals'
import { ProjectPermissionsModal } from './components/ProjectPermissionsModal'
import type {
  ExportScope,
  FieldDef,
  Requirement,
  RequirementTree,
  ProjectNav,
  Selection,
} from './types'
import { SideNav } from './components/SideNav'
import { CaseTable } from './components/CaseTable'
const ExecutionView = lazy(() =>
  import('./components/ExecutionView').then((m) => ({ default: m.ExecutionView })),
)
const ColumnSettings = lazy(() =>
  import('./components/ColumnSettings').then((m) => ({ default: m.ColumnSettings })),
)
const AuditDrawer = lazy(() =>
  import('./components/AuditDrawer').then((m) => ({ default: m.AuditDrawer })),
)
const ExcelPreviewModal = lazy(() =>
  import('./components/ExcelPreviewModal').then((m) => ({ default: m.ExcelPreviewModal })),
)
const ImportPreviewModal = lazy(() =>
  import('./components/ImportPreviewModal').then((m) => ({ default: m.ImportPreviewModal })),
)
const ImportTargetModal = lazy(() =>
  import('./components/ImportTargetModal').then((m) => ({ default: m.ImportTargetModal })),
)
const RecycleDrawer = lazy(() =>
  import('./components/RecycleDrawer').then((m) => ({ default: m.RecycleDrawer })),
)
import { EXPAND_DEPTH_LABEL, type ExpandDepth } from './utils/expandDepth'
import { BrandLogo } from './components/BrandLogo'
import {
  THEME_PRESETS,
  loadThemePref,
  saveThemePref,
  applyDocumentTheme,
  buildAntdTheme,
  type ThemePref,
} from './theme'

const { Header, Sider, Content } = Layout

/** 侧栏展开宽度：由 300 收窄，给用例表格让出横向空间 */
const SIDER_WIDTH = 240
/** 视口窄于此宽度时侧栏自动收起（展开态在窄屏会明显挤压表格） */
const SIDER_NARROW_QUERY = '(max-width: 1200px)'

export default function App() {
  const { user, booting: authBooting, logout } = useAuth()
  const [profileOpen, setProfileOpen] = useState(false)
  const [membersOpen, setMembersOpen] = useState(false)

  // 全站主题：主色预设 + 深浅色。持久化在 localStorage，切换即时生效。
  const [themePref, setThemePref] = useState<ThemePref>(() => loadThemePref())
  const updateTheme = (next: ThemePref) => {
    setThemePref(next)
    saveThemePref(next)
    applyDocumentTheme(next)
  }
  const [projects, setProjects] = useState<ProjectWithRole[]>([])
  const [selection, setSelection] = useState<Selection>({})
  const [collapsed, setCollapsed] = useState(false)
  const [tree, setTree] = useState<RequirementTree | null>(null)
  const [fields, setFields] = useState<FieldDef[]>([])
  const [loading, setLoading] = useState(false)
  const [q, setQ] = useState('')
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(10)
  const [total, setTotal] = useState(0)
  const [totalCases, setTotalCases] = useState(0)
  const [pageCaseIds, setPageCaseIds] = useState<number[]>([])
  const [pageSceneIds, setPageSceneIds] = useState<number[]>([])
  const [pageSceneCount, setPageSceneCount] = useState(0)
  const [pageCaseCount, setPageCaseCount] = useState(0)
  const [sortBy, setSortBy] = useState<'code' | 'updated_at' | 'created_at' | undefined>()
  const [sortOrder, setSortOrder] = useState<'asc' | 'desc' | undefined>()
  const [filterFieldId, setFilterFieldId] = useState<number | undefined>()
  const [filterValues, setFilterValues] = useState<string[]>([])
  const [expandDepth, setExpandDepth] = useState<ExpandDepth>('all')
  const [auditOpen, setAuditOpen] = useState(false)
  const [previewOpen, setPreviewOpen] = useState(false)
  const [importOpen, setImportOpen] = useState(false)
  const [importTargetOpen, setImportTargetOpen] = useState(false)
  const [importRequirementId, setImportRequirementId] = useState<number>()
  const [exportScope, setExportScope] = useState<ExportScope>({})
  const [fieldMgrOpen, setFieldMgrOpen] = useState(false)
  const [recycleOpen, setRecycleOpen] = useState(false)
  const [sideNavKey, setSideNavKey] = useState(0)
  // 顶层视图：用例库（编写）与执行（批次 / 台账）是两种不同的心智，
  // 用一级切换分开，而不是塞进同一个页面的更多按钮里。
  const [mainView, setMainView] = useState<'library' | 'exec'>('library')
  const [requirements, setRequirements] = useState<Requirement[]>([])
  const [projectNav, setProjectNav] = useState<ProjectNav | null>(null)
  // 执行库 → 用例库跳转定位：{caseId, sceneId, nonce}，nonce 保证重复跳转也触发
  const [focusCase, setFocusCase] = useState<{
    caseId: number
    sceneId?: number | null
    checkpointId?: number | null
    nonce: number
  } | null>(null)
  const [focusRowKey, setFocusRowKey] = useState<{
    rowKey: string
    sceneId?: number | null
    checkpointId?: number | null
    nonce: number
  } | null>(null)
  // 滚动进度条不走 state：每帧写 DOM 即可。用 state 会让每个 scroll 事件都重渲染
  // 整棵组件树（含整张用例表），这是滚动卡顿的主因。
  const progressFillRef = useRef<HTMLDivElement>(null)
  // 首次进入：项目列表 + 自动打开工作台完成前先显示 loading，避免误闪欢迎页/空态
  const [bootstrapping, setBootstrapping] = useState(true)
  const initialBootstrapRef = useRef(true)

  // 窄屏自动收起侧栏：进入窄屏收起、回到宽屏展开；
  // 手动开合在下次跨断点前优先生效（窄屏下点折叠按钮仍可临时展开查看）
  useEffect(() => {
    const mq = window.matchMedia(SIDER_NARROW_QUERY)
    let narrow = mq.matches
    setCollapsed(narrow)
    const onChange = (e: MediaQueryListEvent) => {
      if (e.matches === narrow) return
      narrow = e.matches
      setCollapsed(e.matches)
    }
    mq.addEventListener('change', onChange)
    return () => mq.removeEventListener('change', onChange)
  }, [])

  // 顶部滚动进度条：读取主内容区（表格滚动容器）的纵向滚动位置。
  // 只做「写 DOM」，不 setState —— 否则每个滚动事件都会重渲染整张表。
  // 用 rAF 合并同一帧内的多次 scroll，避免高频写样式。
  useEffect(() => {
    let frame = 0
    const onScroll = (e: Event) => {
      const el = e.target
      if (!(el instanceof Element)) return
      if (el.scrollHeight <= el.clientHeight + 1) return
      if (frame) return
      frame = requestAnimationFrame(() => {
        frame = 0
        const max = el.scrollHeight - el.clientHeight
        const ratio = max > 0 ? el.scrollTop / max : 0
        const fill = progressFillRef.current
        if (fill) fill.style.width = `${(ratio * 100).toFixed(2)}%`
      })
    }
    document.addEventListener('scroll', onScroll, true)
    return () => {
      document.removeEventListener('scroll', onScroll, true)
      if (frame) cancelAnimationFrame(frame)
    }
  }, [])

  const isAllCases = selection.view === 'allCases' && !!selection.projectId
  const workbenchActive = isAllCases || !!selection.requirementId
  const queryActive =
    !!q.trim() || (filterFieldId != null && filterValues.length > 0)

  const clearQuery = () => {
    setQ('')
    setFilterFieldId(undefined)
    setFilterValues([])
    setPage(1)
  }
  const loadColumns = useCallback(async () => {
    const res = await api.getColumnSettings()
    setFields(res.fields.filter((f) => !f.hidden))
  }, [])

  const finishBootstrap = useCallback(() => {
    if (!initialBootstrapRef.current) return
    initialBootstrapRef.current = false
    setBootstrapping(false)
  }, [])

  const loadProjects = useCallback(async () => {
    try {
      const list = await api.listProjects()
      setProjects(list)
      setSelection((prev) => {
        if (prev.projectId && list.some((p) => p.id === prev.projectId)) return prev
        return { projectId: list[0]?.id }
      })
      // 一个项目都没有时，自动打开工作台的逻辑不会触发，这里直接结束初始化
      if (list.length === 0) finishBootstrap()
    } catch (e) {
      message.error(e instanceof Error ? e.message : '加载项目失败')
      finishBootstrap()
    }
  }, [finishBootstrap])

  useEffect(() => {
    if (!user) {
      setProjects([])
      return
    }
    void loadProjects()
    void loadColumns().catch((e: Error) => message.error(e.message))
  }, [user, loadProjects, loadColumns])

  const refreshProjectNav = useCallback(async () => {
    if (!selection.projectId) {
      setProjectNav(null)
      setRequirements([])
      return null
    }
    const data = await api.getProjectNav(selection.projectId)
    setProjectNav(data)
    const pid = selection.projectId
    const reqs: Requirement[] = [
      ...data.groups.flatMap((g) =>
        g.requirements.map((r) => ({ id: r.id, name: r.name, project_id: pid })),
      ),
      ...data.ungrouped.map((r) => ({ id: r.id, name: r.name, project_id: pid })),
    ]
    setRequirements(reqs)
    return data
  }, [selection.projectId])

  useEffect(() => {
    void refreshProjectNav().catch(() => {
      setProjectNav(null)
      setRequirements([])
    })
  }, [refreshProjectNav, sideNavKey])

  // 进入项目后默认打开工作台（nav 只拉一次，侧栏与工作台共用）
  useEffect(() => {
    if (!selection.projectId) return
    if (selection.view === 'allCases' || selection.requirementId) {
      finishBootstrap()
      return
    }
    if (!projectNav) return
    if (projectNav.totalCaseCount > 0) {
      setSelection({ projectId: selection.projectId, view: 'allCases' })
    } else {
      const first =
        projectNav.groups.flatMap((g) => g.requirements)[0] ?? projectNav.ungrouped[0]
      if (first) {
        setSelection({
          projectId: selection.projectId,
          requirementId: first.id,
          view: 'requirement',
        })
      }
    }
    finishBootstrap()
  }, [
    selection.projectId,
    selection.view,
    selection.requirementId,
    projectNav,
    finishBootstrap,
  ])

  const reloadWorkbench = useCallback(async () => {
    if (!isAllCases && !selection.requirementId) {
      setTree(null)
      setTotal(0)
      setTotalCases(0)
      setPageCaseIds([])
      setPageSceneIds([])
      setPageSceneCount(0)
      setPageCaseCount(0)
      return { total: 0, caseIds: [] as number[] }
    }
    setLoading(true)
    try {
      const listParams = {
        q: q || undefined,
        page,
        pageSize,
        sortBy,
        sortOrder,
        filterFieldId,
        filterValues: filterFieldId != null && filterValues.length ? filterValues : undefined,
      }
      const treeP = isAllCases
        ? api.getProjectTree(selection.projectId!)
        : api.getTree(selection.requirementId!)
      const listP = isAllCases
        ? api.listProjectCases(selection.projectId!, listParams)
        : api.listCases(selection.requirementId!, listParams)
      const [t, listed] = await Promise.all([treeP, listP])
      setTree(t)
      setTotal(listed.totalScenes ?? listed.total)
      setTotalCases(listed.totalCases ?? listed.items.length)
      setPageCaseIds(listed.items.map((i) => i.id))
      setPageSceneIds(listed.pageSceneIds ?? [])
      setPageSceneCount(listed.pageSceneCount ?? listed.pageSceneIds?.length ?? 0)
      setPageCaseCount(listed.pageCaseCount ?? listed.items.length)
      const caseIds: number[] = []
      for (const s of t.scenes) {
        for (const cp of s.checkpoints) {
          for (const c of cp.cases) caseIds.push(c.id)
        }
      }
      return { total: listed.total, caseIds }
    } catch (e) {
      message.error(e instanceof Error ? e.message : '加载失败')
      return { total: 0, caseIds: [] as number[] }
    } finally {
      setLoading(false)
    }
  }, [
    isAllCases,
    selection.projectId,
    selection.requirementId,
    q,
    page,
    pageSize,
    sortBy,
    sortOrder,
    filterFieldId,
    filterValues,
  ])

  useEffect(() => {
    void reloadWorkbench()
  }, [reloadWorkbench])

  // 传给 CaseTable 的回调必须保持稳定身份，否则 React.memo 失效，
  // 任意 App 级状态变化（打开抽屉 / 切菜单）都会让整张表重渲染。
  const handleSortChange = useCallback(
    (nextSortBy?: 'code' | 'updated_at' | 'created_at', nextSortOrder?: 'asc' | 'desc') => {
      setPage(1)
      setSortBy(nextSortBy)
      setSortOrder(nextSortOrder)
    },
    [],
  )
  const handleFilterChange = useCallback((nextFieldId: number | undefined, nextValues: string[]) => {
    setPage(1)
    setFilterFieldId(nextFieldId)
    setFilterValues(nextValues)
  }, [])
  const handleReload = useCallback(async () => {
    const result = await reloadWorkbench()
    setSideNavKey((k) => k + 1)
    return result
  }, [reloadWorkbench])
  const handleOpenFields = useCallback(() => setFieldMgrOpen(true), [])

  /**
   * 执行库 → 用例库跳转：切回用例库视图、定位到目标需求，
   * 再翻到用例所在场景的那一页（按场景分页），最后由 CaseTable 滚动高亮。
   */
  const jumpToCase = useCallback(
    async (targetRequirementId: number, caseId: number, sceneId?: number | null) => {
      setMainView('library')
      setSelection({ projectId: selection.projectId, requirementId: targetRequirementId, view: 'requirement' })
      setQ('')
      setFilterFieldId(undefined)
      setFilterValues([])
      let targetPage = 1
      if (sceneId != null) {
        // 场景分页的页码未知，逐页找（pageSceneIds 是权威）；上限防御 500 页
        for (let p = 1; p <= 500; p++) {
          try {
            const listed = await api.listCases(targetRequirementId, { page: p, pageSize })
            const ids = listed.pageSceneIds ?? []
            if (ids.includes(sceneId)) {
              targetPage = p
              break
            }
            const pageCount = listed.pageCount ?? Math.ceil((listed.total || 0) / pageSize)
            if (p >= pageCount) break
          } catch {
            break
          }
        }
      }
      setPage(targetPage)
      setExpandDepth('all')
      setFocusCase({ caseId, sceneId: sceneId ?? null, nonce: Date.now() })
    },
    [selection.projectId, pageSize],
  )

  const revealInTable = useCallback(
    async (opts: {
      sceneId: number
      checkpointId?: number
      caseId?: number
      rowKey?: string
    }) => {
      if (!selection.requirementId) return
      let targetPage = 1
      for (let p = 1; p <= 500; p++) {
        try {
          const listed = await api.listCases(selection.requirementId, { page: p, pageSize })
          const ids = listed.pageSceneIds ?? []
          if (ids.includes(opts.sceneId)) {
            targetPage = p
            break
          }
          const pageCount = listed.pageCount ?? Math.ceil((listed.total || 0) / pageSize)
          if (p >= pageCount) break
        } catch {
          break
        }
      }
      setPage(targetPage)
      setExpandDepth('all')
      if (opts.caseId != null) {
        setFocusCase({
          caseId: opts.caseId,
          sceneId: opts.sceneId,
          checkpointId: opts.checkpointId ?? null,
          nonce: Date.now(),
        })
      } else if (opts.rowKey) {
        setFocusRowKey({
          rowKey: opts.rowKey,
          sceneId: opts.sceneId,
          checkpointId: opts.checkpointId ?? null,
          nonce: Date.now(),
        })
      }
    },
    [selection.requirementId, pageSize],
  )

  const currentProject = projects.find((p) => p.id === selection.projectId)
  const projectPermSet = new Set(currentProject?.permissions ?? [])
  const canEdit = projectPermSet.has('case:write')
  const canImportExport = projectPermSet.has('import_export')
  const canManageMembers = projectPermSet.has('member:manage')
  const canManageProject = projectPermSet.has('project:manage')
  const canRecycle = projectPermSet.has('recycle:manage')

  if (authBooting) {
    return (
      <ConfigProvider locale={zhCN} theme={buildAntdTheme(themePref)}>
        <div className="login-page">
          <Spin size="large" />
        </div>
      </ConfigProvider>
    )
  }

  if (!user) {
    return (
      <ConfigProvider locale={zhCN} theme={buildAntdTheme(themePref)}>
        <LoginPage />
      </ConfigProvider>
    )
  }

  const createProject = () => {
    let n = ''
    Modal.confirm({
      title: '新建项目',
      content: <Input placeholder="项目名称（全局唯一）" onChange={(e) => { n = e.target.value }} />,
      onOk: async () => {
        if (!n.trim()) throw new Error('请输入名称')
        const p = await api.createProject(n.trim())
        message.success('已创建项目')
        await loadProjects()
        setSelection({ projectId: p.id })
      },
    })
  }

  const renameProject = () => {
    if (!selection.projectId) return
    let n = currentProject?.name ?? ''
    Modal.confirm({
      title: '重命名项目',
      content: (
        <Input
          defaultValue={n}
          placeholder="新名称"
          onChange={(e) => {
            n = e.target.value
          }}
        />
      ),
      onOk: async () => {
        if (!n.trim()) throw new Error('请输入名称')
        await api.patchProject(selection.projectId!, n.trim())
        message.success('已重命名')
        await loadProjects()
      },
    })
  }

  const duplicateProject = async () => {
    if (!selection.projectId) return
    try {
      const p = await api.duplicateProject(selection.projectId)
      message.success('已复制项目')
      await loadProjects()
      setSelection({ projectId: p.id })
    } catch (e) {
      message.error(e instanceof Error ? e.message : '复制失败')
    }
  }

  const deleteProject = () => {
    if (!selection.projectId) return
    Modal.confirm({
      title: '删除项目到回收站？',
      content: '将级联回收该项目下需求/场景/验证点/用例，可在回收站恢复。',
      okType: 'danger',
      onOk: async () => {
        await api.deleteProject(selection.projectId!)
        message.success('已移入回收站')
        setSelection({})
        await loadProjects()
      },
    })
  }

  return (
    <ConfigProvider locale={zhCN} theme={buildAntdTheme(themePref)}>
    <Layout className="app-shell">
      <div className="scroll-progress-bar" role="presentation">
        <div className="scroll-progress-fill" ref={progressFillRef} />
      </div>
      <Sider
        width={SIDER_WIDTH}
        collapsedWidth={0}
        collapsed={collapsed}
        theme="light"
        className="app-sider"
      >
        <div className="app-sider-brand">
          <BrandLogo size={34} />
          <div className="app-sider-brand-text">
            <Typography.Title level={5} className="app-sider-brand-title">
              测试用例管理平台
            </Typography.Title>
            <span className="app-sider-brand-sub">Test Case Hub</span>
          </div>
        </div>
        <div className="app-sider-project">
          <Select
            style={{ flex: 1, minWidth: 0 }}
            placeholder="切换项目"
            value={selection.projectId}
            options={projects.map((p) => ({ value: p.id, label: p.name }))}
            onChange={(projectId) => setSelection({ projectId })}
            dropdownRender={(menu) => (
              <>
                {menu}
                <Divider style={{ margin: '4px 0' }} />
                <div style={{ padding: '4px 8px' }}>
                  <Button type="text" block icon={<PlusOutlined />} onClick={createProject}>
                    新建项目
                  </Button>
                </div>
              </>
            )}
          />
          <Dropdown
            menu={{
              items: [
                {
                  key: 'members',
                  label: '项目与权限',
                  disabled: !canManageMembers,
                  onClick: () => setMembersOpen(true),
                },
                { key: 'rename', label: '重命名', disabled: !canManageProject, onClick: renameProject },
                {
                  key: 'dup',
                  label: '复制项目',
                  disabled: !canEdit,
                  onClick: () => void duplicateProject(),
                },
                {
                  key: 'del',
                  label: '删除到回收站',
                  danger: true,
                  disabled: !canManageProject,
                  onClick: deleteProject,
                },
              ],
            }}
          >
            <Button size="small" icon={<MoreOutlined />} disabled={!selection.projectId} />
          </Dropdown>
        </div>
        <div className="app-sider-scroll">
          <SideNav
            projectId={selection.projectId}
            nav={projectNav}
            refreshNav={refreshProjectNav}
            selection={selection}
            onSelect={(s) => {
              setPage(1)
              setSelection(s)
            }}
            reloadKey={sideNavKey}
            onCreateProject={createProject}
            canEditStructure={canEdit}
          />
        </div>
        <div className="app-sider-recycle">
          <Button
            type="text"
            block
            icon={<DeleteOutlined />}
            className="app-sider-recycle-btn"
            onClick={() => setRecycleOpen(true)}
            disabled={!canRecycle}
          >
            回收站
          </Button>
        </div>
      </Sider>
      <Layout className="app-main-column">
        <Header className="app-main-header">
          <div className="app-main-header-left">
            <Button
              type="text"
              className="app-main-header-icon-btn"
              icon={collapsed ? <MenuUnfoldOutlined /> : <MenuFoldOutlined />}
              onClick={() => setCollapsed((v) => !v)}
            />
            <Segmented
              size="small"
              className="app-main-view-switch"
              value={mainView}
              onChange={(v) => setMainView(v as 'library' | 'exec')}
              options={[
                { label: '用例库', value: 'library' },
                { label: '执行', value: 'exec' },
              ]}
            />
            {mainView === 'library' ? (
              <>
                <Typography.Text className="app-main-header-title" ellipsis={{ tooltip: true }}>
                  {currentProject?.name || '未选项目'}
                  {isAllCases
                    ? ' / 全部用例'
                    : tree
                      ? ` / ${tree.requirement.name}`
                      : ''}
                </Typography.Text>
                <Input
                  allowClear
                  size="middle"
                  prefix={<SearchOutlined />}
                  placeholder="搜索名称 / 所属模块 / 备注"
                  className="app-main-header-search"
                  value={q}
                  onChange={(e) => {
                    setPage(1)
                    setQ(e.target.value)
                  }}
                />
              </>
            ) : (
              <Typography.Text className="app-main-header-title" ellipsis={{ tooltip: true }}>
                {currentProject?.name || '未选项目'} / 测试执行
              </Typography.Text>
            )}
          </div>
          <div className="app-main-header-right">
            {mainView === 'library' ? (
              <Dropdown
                disabled={!workbenchActive}
                menu={{
                  selectable: true,
                  selectedKeys: [expandDepth],
                  items: (['none', 'checkpoint', 'all'] as ExpandDepth[]).map((k) => ({
                    key: k,
                    label: EXPAND_DEPTH_LABEL[k],
                    onClick: () => setExpandDepth(k),
                  })),
                }}
              >
                <Button size="small" disabled={!workbenchActive}>
                  {EXPAND_DEPTH_LABEL[expandDepth]}
                </Button>
              </Dropdown>
            ) : null}
            <Dropdown
              menu={{
                items: [
                  {
                    key: 'mode',
                    label: themePref.mode === 'dark' ? '切换浅色模式' : '切换深色电竞模式',
                    onClick: () =>
                      updateTheme({
                        ...themePref,
                        mode: themePref.mode === 'dark' ? 'light' : 'dark',
                      }),
                  },
                  { type: 'divider' as const },
                  ...THEME_PRESETS.map((p) => ({
                    key: `preset-${p.key}`,
                    label: (
                      <Space size={8}>
                        <span
                          className="theme-swatch"
                          style={{
                            color: p.primary,
                            background: `linear-gradient(135deg, ${p.primary}, ${p.accent})`,
                          }}
                        />
                        <span>{p.name}</span>
                        {themePref.primary === p.primary ? (
                          <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                            当前
                          </Typography.Text>
                        ) : null}
                      </Space>
                    ),
                    onClick: () => updateTheme({ ...themePref, primary: p.primary }),
                  })),
                ],
              }}
            >
              <Button size="small" icon={<BgColorsOutlined />} title="切换游戏主题" />
            </Dropdown>
            <Button size="small" icon={<HistoryOutlined />} onClick={() => setAuditOpen(true)}>
              变更记录
            </Button>
            {canManageMembers ? (
              <Button size="small" icon={<TeamOutlined />} onClick={() => setMembersOpen(true)}>
                项目与权限
              </Button>
            ) : null}
            <Dropdown
              menu={{
                items: [
                  { key: 'u', label: `${user.displayName}（${user.login}）`, disabled: true },
                  { key: 'profile', label: '修改用户名', onClick: () => setProfileOpen(true) },
                  { type: 'divider' as const },
                  { key: 'out', label: '退出登录', icon: <LogoutOutlined />, onClick: logout },
                ],
              }}
            >
              <Button size="small" icon={<UserOutlined />}>
                {user.displayName}
              </Button>
            </Dropdown>
            {mainView === 'library' ? (
              <Dropdown
              disabled={!workbenchActive || !canImportExport}
              menu={{
                items: [
                  {
                    key: 'template',
                    label: '下载导入模板',
                    onClick: () => {
                      const run = async (rid: number) => {
                        try {
                          const blob = await api.downloadImportTemplate(rid)
                          const url = URL.createObjectURL(blob)
                          const a = document.createElement('a')
                          a.href = url
                          a.download = 'case-import-template.xlsx'
                          a.click()
                          URL.revokeObjectURL(url)
                          message.success('模板已下载')
                        } catch (e) {
                          message.error(e instanceof Error ? e.message : '下载失败')
                        }
                      }
                      if (isAllCases) {
                        if (!selection.projectId) return
                        setImportTargetOpen(true)
                        return
                      }
                      if (selection.requirementId) void run(selection.requirementId)
                    },
                  },
                  {
                    key: 'import',
                    icon: <ImportOutlined />,
                    label: '导入用例',
                    onClick: () => {
                      if (!selection.projectId) return
                      if (isAllCases) {
                        setImportRequirementId(undefined)
                      } else if (selection.requirementId) {
                        setImportRequirementId(selection.requirementId)
                      } else {
                        return
                      }
                      setImportOpen(true)
                    },
                  },
                  {
                    key: 'export',
                    icon: <ExportOutlined />,
                    label: '导出用例',
                    onClick: () => setPreviewOpen(true),
                  },
                ],
              }}
            >
              <Button
                type="primary"
                size="small"
                icon={<ExportOutlined />}
                disabled={!workbenchActive || !canImportExport}
              >
                导入 / 导出
              </Button>
              </Dropdown>
            ) : null}
          </div>
        </Header>
        <Content className="app-main-content">
          <div className="app-main-scroll">
            {mainView === 'exec' ? (
              selection.projectId ? (
                <Suspense
                  fallback={
                    <div className="app-main-empty">
                      <Spin />
                    </div>
                  }
                >
                  <ExecutionView
                    projectId={selection.projectId}
                    requirements={requirements}
                    fields={fields}
                    onGoWorkbench={() => setMainView('library')}
                    onGoToCase={jumpToCase}
                  />
                </Suspense>
              ) : (
                <div className="app-main-empty">
                  <div className="empty-state">
                    <div className="empty-state-icon">
                      <AppstoreOutlined />
                    </div>
                    <Typography.Title level={4} className="empty-state-title">
                      先选一个项目
                    </Typography.Title>
                    <Typography.Text type="secondary" className="empty-state-desc">
                      测试执行是按项目隔离的 —— 在左上角选一个项目后即可建批次。
                    </Typography.Text>
                  </div>
                </div>
              )
            ) : !workbenchActive ? (
              bootstrapping ? (
                <div className="app-main-empty">
                  <Spin />
                </div>
              ) : selection.projectId ? (
                <div className="app-main-empty">
                  <div className="empty-state">
                    <div className="empty-state-icon">
                      <AppstoreOutlined />
                    </div>
                    <Typography.Title level={4} className="empty-state-title">
                      这个项目还没有需求
                    </Typography.Title>
                    <Typography.Text type="secondary" className="empty-state-desc">
                      点击左侧「新建需求」开始编写用例，或通过右上角「导入 / 导出」导入 Excel
                      用例表。
                    </Typography.Text>
                  </div>
                </div>
              ) : (
                <div className="app-main-empty">
                  <div className="empty-hero">
                    <div className="empty-hero-badge">
                      <BrandLogo size={56} />
                    </div>
                    <Typography.Title level={3} className="empty-hero-title">
                      欢迎使用测试用例管理平台
                    </Typography.Title>
                    <Typography.Text type="secondary" className="empty-hero-sub">
                      这里还是空的 —— 先创建一个项目，再建立需求、编写用例，一切从这里开始。
                    </Typography.Text>
                    <Button
                      type="primary"
                      size="large"
                      icon={<PlusOutlined />}
                      className="empty-hero-cta"
                      onClick={createProject}
                    >
                      新建第一个项目
                    </Button>
                    <Typography.Text type="secondary" className="empty-hero-tip">
                      也可以点击左上角「切换项目」下拉中的「新建项目」
                    </Typography.Text>
                  </div>
                </div>
              )
            ) : (
              <div className="case-table-viewport">
                <Spin spinning={loading} wrapperClassName="case-table-spin">
                  <CaseTable
                    requirementId={
                      isAllCases ? selection.projectId! : selection.requirementId!
                    }
                    tree={tree}
                    fields={fields}
                    q={q}
                    page={page}
                    pageSize={pageSize}
                    pageCaseIds={pageCaseIds}
                    pageSceneIds={pageSceneIds}
                    expandDepth={expandDepth}
                    sortBy={sortBy}
                    sortOrder={sortOrder}
                    filterFieldId={filterFieldId}
                    filterValues={filterValues}
                    onSortChange={handleSortChange}
                    onFilterChange={handleFilterChange}
                    onReload={handleReload}
                    onGoToPage={setPage}
                    onOpenFields={
                      canManageProject
                        ? handleOpenFields
                        : () => message.warning('表头设置需要项目管理员权限')
                    }
                    onSelectionChange={setExportScope}
                    focusCase={focusCase}
                    focusRowKey={focusRowKey}
                    onRevealInTable={revealInTable}
                    readOnly={!canEdit}
                  />
                </Spin>
              </div>
            )}
          </div>
          {mainView === 'library' ? (
            <div className="app-main-footer">
              {selection.requirementId && !isAllCases ? (
              <Button
                type="dashed"
                block
                className="app-main-footer-add"
                icon={<PlusOutlined />}
                disabled={!canEdit}
                onClick={() => {
                  let name = ''
                  Modal.confirm({
                    title: '新建测试场景',
                    content: (
                      <Input
                        placeholder="场景名称"
                        onChange={(e) => {
                          name = e.target.value
                        }}
                      />
                    ),
                    onOk: async () => {
                      const n = name.trim()
                      if (!n) {
                        message.warning('请输入名称')
                        throw new Error('empty')
                      }
                      const scene = await api.createScene(selection.requirementId!, n)
                      message.success(`已创建场景 ${scene.code ?? ''}「${scene.name}」`)
                      await reloadWorkbench()
                      setSideNavKey((k) => k + 1)
                      setPage(1)
                      setExpandDepth('all')
                      void revealInTable({ sceneId: scene.id, rowKey: `s-${scene.id}` })
                    },
                  })
                }}
              >
                新建场景
              </Button>
            ) : null}
            <div className="app-main-footer-bar">
              <Space size="middle" wrap>
                {queryActive ? (
                  <>
                    <Typography.Text type="secondary">
                      共 {total} 个场景符合 · {totalCases} 条用例符合
                    </Typography.Text>
                    <Button type="link" size="small" onClick={clearQuery} style={{ padding: 0 }}>
                      清除筛选
                    </Button>
                  </>
                ) : (
                  <Typography.Text type="secondary">
                    本页 {pageSceneCount} 个场景 · {pageCaseCount} 条用例 · 共 {total} 个场景 · 共{' '}
                    {totalCases} 条用例
                  </Typography.Text>
                )}
              </Space>
              <Pagination
                size="small"
                current={page}
                pageSize={pageSize}
                total={total}
                pageSizeOptions={['10', '20']}
                showSizeChanger
                onChange={(p, ps) => {
                  setPage(p)
                  setPageSize(ps)
                }}
              />
            </div>
          </div>
          ) : null}
        </Content>
      </Layout>

      {fieldMgrOpen ? (
        <Suspense fallback={null}>
          <ColumnSettings
            open={fieldMgrOpen}
            onClose={() => setFieldMgrOpen(false)}
            onChanged={() => {
              void loadColumns()
              void reloadWorkbench()
            }}
          />
        </Suspense>
      ) : null}
      {auditOpen ? (
        <Suspense fallback={null}>
          <AuditDrawer
            open={auditOpen}
            onClose={() => setAuditOpen(false)}
            fields={fields}
            scope={{
              projectId: selection.projectId,
              projectName: currentProject?.name,
              requirementId: isAllCases ? undefined : selection.requirementId,
              requirementName: tree?.requirement?.name,
            }}
          />
        </Suspense>
      ) : null}
      {previewOpen ? (
        <Suspense fallback={null}>
          <ExcelPreviewModal
            open={previewOpen}
            requirementId={isAllCases ? undefined : selection.requirementId}
            projectId={isAllCases ? selection.projectId : undefined}
            scope={
              (exportScope.sceneIds?.length ||
                exportScope.checkpointIds?.length ||
                exportScope.caseIds?.length)
                ? exportScope
                : undefined
            }
            onClose={() => setPreviewOpen(false)}
          />
        </Suspense>
      ) : null}
      {selection.projectId && importTargetOpen ? (
        <Suspense fallback={null}>
          <ImportTargetModal
            open={importTargetOpen}
            projectId={selection.projectId}
            onCancel={() => setImportTargetOpen(false)}
            onPicked={(rid) => {
              setImportTargetOpen(false)
              void (async () => {
                try {
                  const blob = await api.downloadImportTemplate(rid)
                  const url = URL.createObjectURL(blob)
                  const a = document.createElement('a')
                  a.href = url
                  a.download = 'case-import-template.xlsx'
                  a.click()
                  URL.revokeObjectURL(url)
                  message.success('模板已下载')
                } catch (e) {
                  message.error(e instanceof Error ? e.message : '下载失败')
                }
              })()
              setSideNavKey((k) => k + 1)
            }}
          />
        </Suspense>
      ) : null}
      {importOpen ? (
        <Suspense fallback={null}>
          <ImportPreviewModal
            open={importOpen}
            projectId={selection.projectId}
            requirementId={importRequirementId}
            onClose={() => setImportOpen(false)}
            onDone={() => {
              void reloadWorkbench()
              setSideNavKey((k) => k + 1)
            }}
          />
        </Suspense>
      ) : null}
      {recycleOpen ? (
        <Suspense fallback={null}>
          <RecycleDrawer
            open={recycleOpen}
            onClose={() => setRecycleOpen(false)}
            onChanged={() => {
              void loadProjects()
              void reloadWorkbench()
              setSideNavKey((k) => k + 1)
            }}
          />
        </Suspense>
      ) : null}
      <ProfileModal open={profileOpen} onClose={() => setProfileOpen(false)} />
      <ProjectPermissionsModal
        open={membersOpen}
        projectId={selection.projectId}
        onClose={() => setMembersOpen(false)}
      />
    </Layout>
    </ConfigProvider>
  )
}
