import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  AutoComplete,
  Button,
  Checkbox,
  Divider,
  Drawer,
  Empty,
  Input,
  Modal,
  Progress,
  Segmented,
  Select,
  Space,
  Table,
  Tabs,
  Tag,
  Tooltip,
  Typography,
  message,
} from 'antd'
import type { TableProps } from 'antd'
import {
  CheckCircleOutlined,
  CloseCircleOutlined,
  DeleteOutlined,
  EditOutlined,
  ExclamationCircleOutlined,
  MinusCircleOutlined,
  PlusOutlined,
  ReloadOutlined,
  SearchOutlined,
  SettingOutlined,
  StopOutlined,
} from '@ant-design/icons'
import { api } from '../api'
import { formatLocalDateTime } from '../utils/datetime'
import type {
  CaseListItem,
  Environment,
  FieldDef,
  Requirement,
  RunDetail,
  RunDiff,
  RunItem,
  RunStats,
  RunStatsRunItem,
  TestRun,
  VersionBrief,
} from '../types'

const RESULT_META: Record<
  string,
  { color: string; icon: React.ReactNode; label: string }
> = {
  通过: { color: 'success', icon: <CheckCircleOutlined />, label: '通过' },
  失败: { color: 'error', icon: <CloseCircleOutlined />, label: '失败' },
  阻塞: { color: 'warning', icon: <ExclamationCircleOutlined />, label: '阻塞' },
  跳过: { color: 'default', icon: <MinusCircleOutlined />, label: '跳过' },
  未测: { color: 'default', icon: <StopOutlined />, label: '未测' },
}

/** 环境的常见类型，给「新建环境」当候选，也允许自己写 */
const ENV_TYPE_OPTIONS = ['测试', '预发', '生产', '本地'].map((v) => ({ value: v, label: v }))

/** 执行端的常见选项，给「执行端」多选当候选，也允许自己输入 */
const PLATFORM_OPTIONS = ['Web', 'Android', 'iOS', '小程序', '桌面客户端'].map((v) => ({
  value: v,
  label: v,
}))

// 后端时间戳是 UTC，交给统一格式化入口换算成本地时区（否则整列早 8 小时）
const fmtTime = (v?: string | null) => formatLocalDateTime(v) || '—'

type Props = {
  projectId: number
  requirements: Requirement[]
  /** 全局字段定义：建批次时按单选/多选字段筛选用例 */
  fields: FieldDef[]
  onGoWorkbench: () => void
  /** 点击台账里的用例 → 跳到用例库并定位该行 */
  onGoToCase: (requirementId: number, caseId: number, sceneId?: number | null) => void
}

export function ExecutionView({ projectId, requirements, fields, onGoWorkbench, onGoToCase }: Props) {
  const [tab, setTab] = useState<'batches' | 'overview'>('batches')

  const [runs, setRuns] = useState<TestRun[]>([])
  const [runsLoading, setRunsLoading] = useState(false)
  const [envs, setEnvs] = useState<Environment[]>([])
  const [filterReq, setFilterReq] = useState<number | undefined>()
  const [filterEnv, setFilterEnv] = useState<number | undefined>()
  const [filterStatus, setFilterStatus] = useState<'running' | 'done' | undefined>()

  const [selectedRunId, setSelectedRunId] = useState<number | undefined>()
  const [detail, setDetail] = useState<RunDetail | undefined>()
  const [detailLoading, setDetailLoading] = useState(false)

  const [createOpen, setCreateOpen] = useState(false)
  const [editOpen, setEditOpen] = useState(false)
  const [configOpen, setConfigOpen] = useState(false)
  const [stats, setStats] = useState<RunStats | undefined>()

  const [diffItem, setDiffItem] = useState<RunItem | undefined>()
  const [diffData, setDiffData] = useState<RunDiff | undefined>()

  // ---------------------------------------------------------------------------
  // 数据加载
  // ---------------------------------------------------------------------------
  const loadEnvs = useCallback(async () => {
    if (!projectId) return
    try {
      setEnvs(await api.listEnvironments(projectId))
    } catch (e) {
      message.error(e instanceof Error ? e.message : '加载环境失败')
    }
  }, [projectId])

  const loadRuns = useCallback(async () => {
    if (!projectId) return
    setRunsLoading(true)
    try {
      const data = await api.listRuns(projectId, {
        requirementId: filterReq,
        environmentId: filterEnv,
        status: filterStatus,
      })
      setRuns(data)
      setSelectedRunId((cur) => {
        if (cur && data.some((r) => r.id === cur)) return cur
        return data[0]?.id
      })
    } catch (e) {
      message.error(e instanceof Error ? e.message : '加载批次失败')
    } finally {
      setRunsLoading(false)
    }
  }, [projectId, filterReq, filterEnv, filterStatus])

  const loadDetail = useCallback(async (runId: number) => {
    setDetailLoading(true)
    try {
      setDetail(await api.getRun(runId))
    } catch (e) {
      message.error(e instanceof Error ? e.message : '加载台账失败')
      setDetail(undefined)
    } finally {
      setDetailLoading(false)
    }
  }, [])

  const loadStats = useCallback(async () => {
    if (!projectId) return
    try {
      setStats(await api.getRunStats(projectId))
    } catch {
      setStats(undefined)
    }
  }, [projectId])

  useEffect(() => {
    void loadEnvs()
  }, [loadEnvs])

  useEffect(() => {
    void loadRuns()
  }, [loadRuns])

  useEffect(() => {
    if (selectedRunId) void loadDetail(selectedRunId)
    else setDetail(undefined)
  }, [selectedRunId, loadDetail])

  useEffect(() => {
    if (tab === 'overview') void loadStats()
  }, [tab, loadStats])

  const refreshAll = useCallback(async () => {
    await loadRuns()
    if (selectedRunId) await loadDetail(selectedRunId)
  }, [loadRuns, loadDetail, selectedRunId])

  // ---------------------------------------------------------------------------
  // 台账写入
  // ---------------------------------------------------------------------------
  const run = detail?.run
  const locked = run?.status === 'done'

  const setResult = async (item: RunItem, result: string | null) => {
    if (!run) return
    try {
      const next = await api.putRunItem(run.id, item.caseId, { result })
      setDetail(next)
    } catch (e) {
      message.error(e instanceof Error ? e.message : '保存结论失败')
    }
  }

  const setRemark = async (item: RunItem, remark: string) => {
    if (!run) return
    if ((item.remark || '') === remark) return
    try {
      const next = await api.putRunItem(run.id, item.caseId, { remark })
      setDetail(next)
    } catch (e) {
      message.error(e instanceof Error ? e.message : '保存备注失败')
    }
  }

  const openDiff = async (item: RunItem) => {
    setDiffItem(item)
    setDiffData(undefined)
    if (!run) return
    try {
      setDiffData(await api.getRunDiff(run.id, item.caseId))
    } catch (e) {
      message.error(e instanceof Error ? e.message : '加载差异失败')
    }
  }

  // ---------------------------------------------------------------------------
  // 批次操作
  // ---------------------------------------------------------------------------
  const doFinish = () => {
    if (!run) return
    Modal.confirm({
      title: '收尾这一轮？',
      content: '收尾后不能再改结论；需要继续填写可以先「重新打开」。',
      onOk: async () => {
        const next = await api.finishRun(run.id)
        setDetail(next)
        await loadRuns()
        message.success('已收尾')
      },
    })
  }

  const doReopen = async () => {
    if (!run) return
    const next = await api.reopenRun(run.id)
    setDetail(next)
    await loadRuns()
    message.success('已重新打开')
  }

  const doDelete = () => {
    if (!run) return
    Modal.confirm({
      title: '删除这一轮批次？',
      content: '批次是「一次执行活动」，删掉即不在台账里；删错了重开一轮即可。',
      okButtonProps: { danger: true },
      onOk: async () => {
        await api.deleteRun(run.id)
        message.success('已删除批次')
        await loadRuns()
      },
    })
  }

  // ---------------------------------------------------------------------------
  // 列定义
  // ---------------------------------------------------------------------------
  // 列宽预算：台账面板宽度有限，若每列都给死宽度，antd 会把没给宽度的
  // 「用例 / 备注」压到几十像素 —— 那正是测试员最需要看清的两列。
  const columns: TableProps<RunItem>['columns'] = useMemo(
    () => [
      {
        title: '编号',
        dataIndex: 'code',
        width: 96,
        render: (v: string | null, r) => (
          <Space size={4}>
            <Typography.Text strong className="exec-code">
              {v || '—'}
            </Typography.Text>
            {r.caseDeleted ? <Tag color="default">已删</Tag> : null}
          </Space>
        ),
      },
      {
        title: '用例',
        dataIndex: 'name',
        width: 230,
        render: (v: string | null, r) => {
          const path = [r.sceneName, r.checkpointName].filter(Boolean).join(' / ')
          return (
            <div className="exec-cell-main">
              <div className="exec-cell-line1">
                <Typography.Text
                  ellipsis={{ tooltip: v || '' }}
                  style={{ maxWidth: 150 }}
                  className={r.caseDeleted ? undefined : 'exec-case-link'}
                  onClick={
                    r.caseDeleted || !run
                      ? undefined
                      : () => onGoToCase(run.requirementId, r.caseId, r.sceneId)
                  }
                >
                  {v || '—'}
                </Typography.Text>
                {r.stale ? (
                  <Tooltip title="这条用例在测完之后被改过 —— 结论仍然有效，但它对应的是当时那份快照正文。点「变更」看差异。">
                    <Button size="small" type="link" danger onClick={() => void openDiff(r)}>
                      变更{r.changedFields?.length ? ` ${r.changedFields.length}` : ''}
                    </Button>
                  </Tooltip>
                ) : null}
              </div>
              {path ? (
                <Typography.Text
                  type="secondary"
                  className="exec-cell-sub"
                  ellipsis={{ tooltip: path }}
                >
                  {path}
                </Typography.Text>
              ) : null}
            </div>
          )
        },
      },
      {
        title: '优先级',
        dataIndex: 'priority',
        width: 84,
        render: (v: unknown) =>
          v == null || v === '' ? (
            <Typography.Text type="secondary">—</Typography.Text>
          ) : (
            <Tag color={String(v).startsWith('P0') ? 'red' : String(v).startsWith('P1') ? 'orange' : 'default'}>
              {Array.isArray(v) ? v.join('、') : String(v)}
            </Tag>
          ),
      },
      {
        title: '结论',
        dataIndex: 'result',
        width: 116,
        render: (v: string | null, r) => (
          <div className="exec-cell-main">
            <Select
              size="small"
              style={{ width: 104 }}
              value={v || undefined}
              placeholder="未测"
              allowClear
              disabled={locked}
              onChange={(val: string | undefined) => void setResult(r, val ?? null)}
              options={Object.keys(RESULT_META).map((k) => ({ value: k, label: k }))}
              labelRender={({ value }) => {
                if (value == null) return <span style={{ color: 'rgba(0,0,0,.35)' }}>未测</span>
                const meta = RESULT_META[String(value)]
                return meta ? (
                  <Tag color={meta.color} style={{ marginInlineEnd: 0 }}>
                    {meta.label}
                  </Tag>
                ) : (
                  <span>{String(value)}</span>
                )
              }}
            />
            {r.executedAt ? (
              <Typography.Text type="secondary" className="exec-cell-sub">
                {fmtTime(r.executedAt).slice(5, 16)}
              </Typography.Text>
            ) : null}
          </div>
        ),
      },
      {
        title: '备注',
        dataIndex: 'remark',
        width: 200,
        render: (v: string | null, r) => (
          <Input
            size="small"
            defaultValue={v || ''}
            disabled={locked}
            placeholder="—"
            onBlur={(e) => void setRemark(r, e.target.value)}
            onPressEnter={(e) => void setRemark(r, (e.target as HTMLInputElement).value)}
          />
        ),
      },
    ],
    // setResult / openDiff 依赖 detail.run，故随 detail 一起失效
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [locked, detail, run, onGoToCase],
  )

  // ---------------------------------------------------------------------------
  // 渲染
  // ---------------------------------------------------------------------------
  if (!requirements.length) {
    return (
      <div className="app-main-empty">
        <div className="empty-state">
          <div className="empty-state-icon">
            <SettingOutlined />
          </div>
          <Typography.Title level={4} className="empty-state-title">
            还没有可执行的需求
          </Typography.Title>
          <Typography.Text type="secondary" className="empty-state-desc">
            先到「用例库」创建需求并编写用例，再回来开批次执行。
          </Typography.Text>
          <div style={{ marginTop: 16 }}>
            <Button type="primary" onClick={onGoWorkbench}>
              去用例库
            </Button>
          </div>
        </div>
      </div>
    )
  }

  return (
    <div className="exec-view">
      <div className="exec-toolbar">
        <Space size={8} wrap>
          <Segmented
            value={tab}
            onChange={(v) => setTab(v as 'batches' | 'overview')}
            options={[
              { label: '批次执行', value: 'batches' },
              { label: '执行概览', value: 'overview' },
            ]}
          />
          {tab === 'batches' ? (
            <>
              <Select
                allowClear
                size="small"
                style={{ width: 180 }}
                placeholder="全部需求"
                value={filterReq}
                onChange={setFilterReq}
                options={requirements.map((r) => ({ value: r.id, label: r.name }))}
              />
              <Select
                allowClear
                size="small"
                style={{ width: 150 }}
                placeholder="全部环境"
                value={filterEnv}
                onChange={setFilterEnv}
                options={envs.map((e) => ({ value: e.id, label: e.name }))}
              />
              <Select
                allowClear
                size="small"
                style={{ width: 120 }}
                placeholder="全部状态"
                value={filterStatus}
                onChange={setFilterStatus}
                options={[
                  { value: 'running', label: '进行中' },
                  { value: 'done', label: '已完成' },
                ]}
              />
            </>
          ) : null}
        </Space>
        <Space size={8}>
          <Button size="small" icon={<SettingOutlined />} onClick={() => setConfigOpen(true)}>
            环境与版本
          </Button>
          <Button size="small" icon={<ReloadOutlined />} onClick={() => void refreshAll()}>
            刷新
          </Button>
          <Button
            type="primary"
            size="small"
            icon={<PlusOutlined />}
            onClick={() => setCreateOpen(true)}
          >
            新建批次
          </Button>
        </Space>
      </div>

      {tab === 'overview' ? (
        <OverviewPanel
          stats={stats}
          onReload={() => void loadStats()}
          onSelectRun={(id) => {
            setTab('batches')
            setSelectedRunId(id)
          }}
        />
      ) : (
        <div className="exec-body">
          {/* 左：批次列表 */}
          <div className="exec-runs">
            {runsLoading ? (
              <div className="exec-runs-empty">
                <Typography.Text type="secondary">加载中…</Typography.Text>
              </div>
            ) : runs.length === 0 ? (
              <div className="exec-runs-empty">
                <Empty
                  image={Empty.PRESENTED_IMAGE_SIMPLE}
                  description="还没有批次"
                  style={{ marginTop: 40 }}
                >
                  <Button
                    type="primary"
                    size="small"
                    icon={<PlusOutlined />}
                    onClick={() => setCreateOpen(true)}
                  >
                    新建批次
                  </Button>
                </Empty>
              </div>
            ) : (
              runs.map((r) => (
                <div
                  key={r.id}
                  className={`exec-run-item${r.id === selectedRunId ? ' active' : ''}`}
                  onClick={() => setSelectedRunId(r.id)}
                >
                  <div className="exec-run-item-top">
                    <Typography.Text strong ellipsis={{ tooltip: r.title || '' }}>
                      {r.title || `批次 #${r.id}`}
                    </Typography.Text>
                    {r.status === 'done' ? (
                      <Tag color="default">已完成</Tag>
                    ) : (
                      <Tag color="processing">进行中</Tag>
                    )}
                  </div>
                  <div className="exec-run-item-meta">
                    <span>第 {r.round} 轮</span>
                    {r.owner ? <span>· {r.owner}</span> : null}
                    {r.platforms?.length ? <span>· {r.platforms.join(' / ')}</span> : null}
                  </div>
                  <div className="exec-run-item-bar">
                    <Progress
                      percent={r.counts.passRate}
                      size="small"
                      strokeColor={r.counts.failed ? '#ff4d4f' : '#52c41a'}
                      format={(p) => `${p}%`}
                    />
                  </div>
                  <div className="exec-run-item-counts">
                    <span>共 {r.counts.total}</span>
                    <span className="c-pass">通过 {r.counts.passed}</span>
                    <span className="c-fail">失败 {r.counts.failed}</span>
                    <span className="c-untested">未测 {r.counts.untested}</span>
                  </div>
                </div>
              ))
            )}
          </div>

          {/* 右：台账 */}
          <div className="exec-detail">
            {!run ? (
              <div className="app-main-empty" style={{ minHeight: 320 }}>
                <Empty
                  image={Empty.PRESENTED_IMAGE_SIMPLE}
                  description="从左侧选一个批次，或新建一批开始执行"
                />
              </div>
            ) : (
              <>
                <div className="exec-detail-head">
                  <div className="exec-detail-title">
                    <Typography.Title level={5} style={{ margin: 0 }}>
                      {run.title || `批次 #${run.id}`}
                    </Typography.Title>
                    <Space size={6} wrap style={{ marginTop: 6 }}>
                      {run.version ? <Tag>版本 {run.version.name}</Tag> : null}
                      {run.environment ? <Tag>环境 {run.environment.name}</Tag> : null}
                      {(run.platforms || []).length ? (
                        <Tooltip title="执行端">
                          <Space size={4}>
                            {run.platforms!.map((p) => (
                              <Tag key={p} color="blue">
                                {p}
                              </Tag>
                            ))}
                          </Space>
                        </Tooltip>
                      ) : null}
                      <Tag color={run.status === 'done' ? 'default' : 'processing'}>
                        {run.status === 'done' ? '已完成' : '进行中'}
                      </Tag>
                      <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                        第 {run.round} 轮 · 负责人 {run.owner || '—'} · 开始 {fmtTime(run.startedAt)}
                        {run.finishedAt ? ` · 完成 ${fmtTime(run.finishedAt)}` : ''}
                      </Typography.Text>
                    </Space>
                  </div>
                  <Space size={8}>
                    {run.status === 'running' ? (
                      <Button size="small" type="primary" onClick={doFinish}>
                        收尾
                      </Button>
                    ) : (
                      <Button size="small" onClick={() => void doReopen()}>
                        重新打开
                      </Button>
                    )}
                    <Tooltip title={locked ? '批次已收尾，先「重新打开」再编辑' : '改负责人 / 执行端 / 说明，或追加用例'}>
                      <Button
                        size="small"
                        icon={<EditOutlined />}
                        disabled={locked}
                        onClick={() => setEditOpen(true)}
                      >
                        编辑
                      </Button>
                    </Tooltip>
                    <Button size="small" danger icon={<DeleteOutlined />} onClick={doDelete}>
                      删除批次
                    </Button>
                  </Space>
                </div>

                <div className="exec-detail-stats">
                  <Stat label="用例" value={run.counts.total} />
                  <Stat label="已测" value={run.counts.tested} />
                  <Stat label="通过" value={run.counts.passed} tone="pass" />
                  <Stat label="失败" value={run.counts.failed} tone="fail" />
                  <Stat label="阻塞" value={run.counts.blocked} tone="block" />
                  <Stat label="跳过" value={run.counts.skipped} />
                  <Stat label="未测" value={run.counts.untested} />
                  <div className="exec-detail-rate">
                    <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                      通过率（仅已测）
                    </Typography.Text>
                    <div className="exec-detail-rate-value">{run.counts.passRate}%</div>
                  </div>
                </div>

                {run.note ? (
                  <div className="exec-detail-note">
                    <Typography.Text type="secondary">说明：{run.note}</Typography.Text>
                  </div>
                ) : null}

                <div className="exec-detail-table">
                  <Table<RunItem>
                    rowKey="caseId"
                    size="small"
                    loading={detailLoading}
                    columns={columns}
                    dataSource={detail?.items || []}
                    pagination={false}
                    scroll={{ y: 'calc(100vh - 430px)', x: 740 }}
                    rowClassName={(r) => (r.stale ? 'exec-row-stale' : '')}
                    expandable={{
                      // 执行者要对照正文打结论：展开行给出这条用例的全部字段
                      expandedRowRender: (r) => <ItemFields item={r} labels={detail?.fieldLabels} />,
                      rowExpandable: (r) =>
                        !!(r.caseDeleted ? r.snapshot?.fields : r.liveBody) &&
                        Object.keys((r.caseDeleted ? r.snapshot?.fields : r.liveBody) || {}).length > 0,
                    }}
                    locale={{
                      emptyText: (
                        <Empty
                          image={Empty.PRESENTED_IMAGE_SIMPLE}
                          description="这一批还没有用例"
                        />
                      ),
                    }}
                  />
                </div>
              </>
            )}
          </div>
        </div>
      )}

      <CreateRunModal
        open={createOpen}
        requirements={requirements}
        envs={envs}
        fields={fields}
        ownerOptions={[...new Set(runs.map((r) => r.owner).filter((v): v is string => !!v))]}
        defaultRequirementId={filterReq}
        onClose={() => setCreateOpen(false)}
        onCreated={async (runId) => {
          setCreateOpen(false)
          await loadEnvs()
          await loadRuns()
          setSelectedRunId(runId)
        }}
      />

      <EditRunModal
        open={editOpen}
        detail={detail}
        fields={fields}
        ownerOptions={[...new Set(runs.map((r) => r.owner).filter((v): v is string => !!v))]}
        onClose={() => setEditOpen(false)}
        onChanged={async (d) => {
          setDetail(d)
          await loadRuns()
        }}
      />

      <ConfigManagerModal
        open={configOpen}
        projectId={projectId}
        requirements={requirements}
        envs={envs}
        onClose={() => setConfigOpen(false)}
        onChanged={async () => {
          await loadEnvs()
          await loadRuns()
        }}
      />

      <Drawer
        open={!!diffItem}
        width={620}
        title={diffItem ? `变更对比 · ${diffItem.code || ''}` : '变更对比'}
        onClose={() => {
          setDiffItem(undefined)
          setDiffData(undefined)
        }}
      >
        {diffItem ? (
          <>
            <Typography.Paragraph type="secondary" style={{ fontSize: 12 }}>
              左边是「当时测的那份」，右边是「现在库里的」。结论本身不用改 ——
              这一条告诉你它当初测的是什么。
            </Typography.Paragraph>
            <div style={{ marginBottom: 12 }}>
              <Space size={6} wrap>
                <Tag>快照版本 r{diffData?.snapshotRevision ?? diffItem.snapshotRevision ?? 1}</Tag>
                <Tag color={diffItem.stale ? 'warning' : 'default'}>
                  当前版本 r{diffData?.liveRevision ?? diffItem.revision ?? 1}
                </Tag>
                {diffItem.caseDeleted ? <Tag color="error">用例已被删除</Tag> : null}
              </Space>
            </div>
            <Table
              rowKey="key"
              size="small"
              pagination={false}
              dataSource={(diffData?.rows || []).filter((r) => r.changed)}
              locale={{ emptyText: '没有差异 —— 用例自测完之后未改动' }}
              columns={[
                { title: '字段', dataIndex: 'label', width: 120 },
                {
                  title: '当时（快照）',
                  dataIndex: 'snapshot',
                  render: (v) => <CellText value={v} />,
                },
                {
                  title: '现在（库里）',
                  dataIndex: 'live',
                  render: (v) => <CellText value={v} />,
                },
              ]}
            />
          </>
        ) : null}
      </Drawer>
    </div>
  )
}

/** 展开行：这条用例的全部字段（执行时对照正文）。用例已删时退回快照正文。 */
function ItemFields({ item, labels }: { item: RunItem; labels?: Record<string, string> }) {
  const source = item.caseDeleted ? (item.snapshot?.fields ?? {}) : (item.liveBody ?? {})
  const entries = Object.entries(source).filter(([, v]) => v !== null && v !== undefined && v !== '' && !(Array.isArray(v) && v.length === 0))
  if (!entries.length) {
    return <Typography.Text type="secondary">这条用例没有填写任何字段</Typography.Text>
  }
  return (
    <div style={{ display: 'flex', flexWrap: 'wrap', gap: '4px 24px', padding: '4px 0' }}>
      {entries.map(([k, v]) => (
        <span key={k} style={{ fontSize: 12 }}>
          <Typography.Text type="secondary">{labels?.[k] || k}：</Typography.Text>
          <Typography.Text>{Array.isArray(v) ? v.join('、') : String(v)}</Typography.Text>
        </span>
      ))}
    </div>
  )
}

function CellText({ value }: { value: unknown }) {
  if (value === null || value === undefined || value === '') {
    return <Typography.Text type="secondary">（空）</Typography.Text>
  }
  const text = Array.isArray(value) ? value.join('、') : String(value)
  return <Typography.Text>{text}</Typography.Text>
}

function Stat({ label, value, tone }: { label: string; value: number; tone?: string }) {
  return (
    <div className="exec-stat">
      <div className="exec-stat-label">{label}</div>
      <div className={`exec-stat-value${tone ? ` tone-${tone}` : ''}`}>{value}</div>
    </div>
  )
}

function OverviewPanel({
  stats,
  onReload,
  onSelectRun,
}: {
  stats?: RunStats
  onReload: () => void
  /** 点概览桶里的批次 → 切回批次页签并打开该批次详情 */
  onSelectRun: (runId: number) => void
}) {
  const buckets = stats?.buckets || []
  if (!buckets.length) {
    return (
      <div className="app-main-empty" style={{ minHeight: 320 }}>
        <Empty
          image={Empty.PRESENTED_IMAGE_SIMPLE}
          description="还没有执行数据 —— 先建一批跑起来"
        >
          <Button size="small" onClick={onReload}>
            刷新
          </Button>
        </Empty>
      </div>
    )
  }
  return (
    <div className="exec-overview">
      <Typography.Paragraph type="secondary" style={{ fontSize: 12 }}>
        按「版本 × 环境」汇总，共 {stats?.totalRuns ?? 0} 个批次。通过率只对已测求比；
        展开一行可看到桶内批次，点批次可跳到对应执行详情。
      </Typography.Paragraph>
      <Table
        rowKey={(r) => `${r.version}__${r.environment}`}
        size="small"
        pagination={false}
        dataSource={buckets}
        expandable={{
          expandedRowRender: (r) => (
            <Table<RunStatsRunItem>
              rowKey="id"
              size="small"
              pagination={false}
              dataSource={r.runItems}
              locale={{ emptyText: '这一组没有批次' }}
              onRow={(ri) => ({
                onClick: () => onSelectRun(ri.id),
                style: { cursor: 'pointer' },
              })}
              columns={[
                { title: '批次', dataIndex: 'title', ellipsis: true },
                { title: '轮次', dataIndex: 'round', width: 70, render: (v: number) => `第 ${v} 轮` },
                { title: '负责人', dataIndex: 'owner', width: 100, render: (v: string | null) => v || '—' },
                {
                  title: '状态',
                  dataIndex: 'status',
                  width: 90,
                  render: (v: string) =>
                    v === 'done' ? <Tag color="default">已完成</Tag> : <Tag color="processing">进行中</Tag>,
                },
                { title: '通过', width: 70, render: (_, ri) => <span className="c-pass">{ri.counts.passed}</span> },
                { title: '失败', width: 70, render: (_, ri) => <span className="c-fail">{ri.counts.failed}</span> },
                {
                  title: '未测',
                  width: 70,
                  render: (_, ri) => <span className="c-untested">{ri.counts.untested}</span>,
                },
                {
                  title: '通过率',
                  width: 130,
                  render: (_, ri) => (
                    <Progress
                      percent={ri.counts.passRate}
                      size="small"
                      strokeColor={ri.counts.failed ? '#ff4d4f' : '#52c41a'}
                    />
                  ),
                },
              ]}
            />
          ),
          rowExpandable: (r) => (r.runItems?.length ?? 0) > 0,
        }}
        columns={[
          { title: '版本', dataIndex: 'version', width: 180 },
          {
            title: '环境',
            dataIndex: 'environment',
            width: 180,
            render: (v: string, r) => (
              <Space size={6}>
                <span>{v}</span>
                {r.environmentType ? <Tag>{r.environmentType}</Tag> : null}
              </Space>
            ),
          },
          { title: '批次', dataIndex: 'runs', width: 80 },
          { title: '用例', width: 80, render: (_, r) => r.counts.total },
          { title: '已测', width: 80, render: (_, r) => r.counts.tested },
          {
            title: '通过',
            width: 80,
            render: (_, r) => <span className="c-pass">{r.counts.passed}</span>,
          },
          {
            title: '失败',
            width: 80,
            render: (_, r) => <span className="c-fail">{r.counts.failed}</span>,
          },
          {
            title: '未测',
            width: 80,
            render: (_, r) => <span className="c-untested">{r.counts.untested}</span>,
          },
          {
            title: '通过率',
            width: 160,
            render: (_, r) => (
              <Progress
                percent={r.counts.passRate}
                size="small"
                strokeColor={r.counts.failed ? '#ff4d4f' : '#52c41a'}
              />
            ),
          },
        ]}
      />
    </div>
  )
}

// ---------------------------------------------------------------------------
// 新建批次：必填校验 + 版本/负责人下拉（可创建） + 用例筛选勾选
// ---------------------------------------------------------------------------

function CreateRunModal({
  open,
  requirements,
  envs,
  fields,
  ownerOptions,
  defaultRequirementId,
  onClose,
  onCreated,
}: {
  open: boolean
  requirements: Requirement[]
  envs: Environment[]
  fields: FieldDef[]
  /** 历史批次的负责人 → 新批次负责人下拉候选 */
  ownerOptions: string[]
  defaultRequirementId?: number
  onClose: () => void
  onCreated: (runId: number) => void | Promise<void>
}) {
  const [requirementId, setRequirementId] = useState<number | undefined>()
  const [versionId, setVersionId] = useState<number | undefined>()
  const [versions, setVersions] = useState<VersionBrief[]>([])
  const [envName, setEnvName] = useState('')
  const [envType, setEnvType] = useState<string>('测试')
  const [owner, setOwner] = useState('')
  const [platforms, setPlatforms] = useState<string[]>(['Web'])
  const [note, setNote] = useState('')
  const [submitting, setSubmitting] = useState(false)

  // 用例选择：在独立的选择抽屉里勾选。
  // null = 没动过（默认全量，交给后端取全部存活用例）；数组 = 明确勾选过的集合
  const [selectedCaseIds, setSelectedCaseIds] = useState<number[] | null>(null)
  const [pickerOpen, setPickerOpen] = useState(false)

  useEffect(() => {
    if (!open) return
    setRequirementId(defaultRequirementId ?? requirements[0]?.id)
    setVersionId(undefined)
    setVersions([])
    setEnvName('')
    setEnvType('测试')
    setOwner('')
    setPlatforms(['Web'])
    setNote('')
    setSelectedCaseIds(null)
    setPickerOpen(false)
  }, [open, defaultRequirementId, requirements])

  // 版本列表：随需求变化（下拉选择 + 「新建版本」入口）
  useEffect(() => {
    if (!open || !requirementId) {
      setVersions([])
      return
    }
    api
      .listVersions(requirementId)
      .then((vs) => setVersions(vs))
      .catch(() => setVersions([]))
  }, [open, requirementId])

  const quickCreateVersion = async () => {
    if (!requirementId) {
      message.warning('先选择需求')
      return
    }
    let name = ''
    Modal.confirm({
      title: '新建版本',
      content: (
        <Input
          autoFocus
          placeholder="版本名称，如 V1.2.0"
          onChange={(e) => {
            name = e.target.value
          }}
        />
      ),
      onOk: async () => {
        const n = name.trim()
        if (!n) {
          message.warning('请输入版本名称')
          throw new Error('empty')
        }
        const v = await api.createVersion(requirementId, n)
        setVersions((prev) => [...prev, v])
        setVersionId(v.id)
        message.success('已创建版本')
      },
    })
  }

  const submit = async () => {
    // 必填项：需求 / 版本 / 环境 / 负责人 —— 后端同样校验，这里提前拦住
    if (!requirementId) {
      message.warning('请选择需求（必填）')
      return
    }
    if (versionId == null) {
      message.warning('请选择版本（必填）；没有就点「新建版本」')
      return
    }
    if (!envName.trim()) {
      message.warning('请选择或输入环境（必填）')
      return
    }
    if (!owner.trim()) {
      message.warning('请填写负责人（必填）')
      return
    }
    if (selectedCaseIds !== null && selectedCaseIds.length === 0) {
      message.warning('至少选择一条用例；要执行全部请点「选择用例」后全选')
      return
    }
    setSubmitting(true)
    try {
      const detail = await api.createRun(requirementId, {
        versionId,
        environmentName: envName.trim(),
        environmentType: envName.trim() ? envType : undefined,
        owner: owner.trim(),
        platforms: platforms.length ? platforms : undefined,
        note: note.trim() || undefined,
        // 没打开过选择器 = 全量；选过就按勾选来
        caseIds: selectedCaseIds ?? undefined,
      })
      message.success(
        `已建第 ${detail.run.round} 轮 · 共 ${detail.run.counts.total} 条用例`,
      )
      await onCreated(detail.run.id)
    } catch (e) {
      message.error(e instanceof Error ? e.message : '建批次失败')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <>
      <Modal
      open={open}
      title="新建执行批次"
      onCancel={onClose}
      onOk={() => void submit()}
      okText="创建"
      confirmLoading={submitting}
      width={720}
      destroyOnHidden
    >
      <div className="exec-form">
        <div className="exec-form-row">
          <label>需求 *</label>
          <Select
            showSearch
            optionFilterProp="label"
            style={{ width: '100%' }}
            placeholder="选择需求"
            value={requirementId}
            onChange={setRequirementId}
            options={requirements.map((r) => ({ value: r.id, label: r.name }))}
          />
        </div>
        <div className="exec-form-row">
          <label>版本 *</label>
          <Space.Compact style={{ width: '100%' }}>
            <Select
              style={{ flex: 1 }}
              placeholder="选择版本（必填）"
              value={versionId}
              onChange={setVersionId}
              options={versions.map((v) => ({ value: v.id, label: v.name }))}
              notFoundContent={
                <Button type="link" size="small" icon={<PlusOutlined />} onClick={() => void quickCreateVersion()}>
                  还没有版本，去新建
                </Button>
              }
            />
            <Button icon={<PlusOutlined />} onClick={() => void quickCreateVersion()}>
              新建版本
            </Button>
          </Space.Compact>
        </div>
        <div className="exec-form-row">
          <label>环境 *</label>
          <Space.Compact style={{ width: '100%' }}>
            <AutoComplete
              style={{ flex: 1 }}
              placeholder="选择已有环境，或直接输入新环境名（必填）"
              value={envName}
              onChange={setEnvName}
              options={envs.map((e) => ({ value: e.name }))}
              allowClear
            />
            <Select
              style={{ width: 110 }}
              value={envType}
              onChange={setEnvType}
              options={ENV_TYPE_OPTIONS}
              disabled={!envName.trim()}
            />
          </Space.Compact>
        </div>
        <div className="exec-form-row">
          <label>负责人 *</label>
          <AutoComplete
            style={{ width: '100%' }}
            placeholder="谁负责这一轮（必填；可下拉选历史负责人）"
            value={owner}
            onChange={setOwner}
            options={ownerOptions.map((o) => ({ value: o }))}
            allowClear
          />
        </div>
        <div className="exec-form-row">
          <label>执行端</label>
          <Select
            mode="tags"
            style={{ width: '100%' }}
            placeholder="这一轮在哪些端上跑（可多选，可自定义输入）"
            value={platforms}
            onChange={setPlatforms}
            options={PLATFORM_OPTIONS}
            maxTagCount="responsive"
            tokenSeparators={[',']}
          />
        </div>
        <div className="exec-form-row">
          <label>说明</label>
          <Input
            placeholder="这一轮的范围 / 目的（可留空）"
            value={note}
            onChange={(e) => setNote(e.target.value)}
          />
        </div>

        <Divider style={{ margin: '12px 0 8px' }} />
        <div className="exec-form-row" style={{ alignItems: 'center' }}>
          <label>执行用例</label>
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              gap: 12,
            }}
          >
            {selectedCaseIds === null ? (
              <Typography.Text type="secondary">
                默认执行该需求下全部存活用例
              </Typography.Text>
            ) : (
              <Typography.Text>已选 {selectedCaseIds.length} 条用例</Typography.Text>
            )}
            <Button size="small" onClick={() => setPickerOpen(true)}>
              选择用例
            </Button>
          </div>
        </div>
      </div>
      </Modal>
      <CaseSelectDrawer
        open={pickerOpen}
        requirementId={requirementId}
        fields={fields}
        defaultSelection="all"
        title="选择执行用例"
        onClose={() => setPickerOpen(false)}
        onConfirm={(ids) => {
          setSelectedCaseIds(ids)
          setPickerOpen(false)
        }}
      />
    </>
  )
}

// ---------------------------------------------------------------------------
// 用例选择抽屉：建批次 / 追加用例共用 —— 筛选、搜索、勾选、优先级都在这里
// ---------------------------------------------------------------------------

/** 后端 list_cases 的 pageSize 上限是 100（le=100），超了整单 422 ——
 *  之前建批次一次请求 200 被拒掉，「执行用例」因此一直空表。
 *  这里按 100 翻页取全；totalScenes 是分页的真实分母（分页按场景切）。 */
async function fetchAllCases(requirementId: number): Promise<CaseListItem[]> {
  const pageSize = 100
  const collected: CaseListItem[] = []
  for (let p = 1; p <= 500; p++) {
    const listed = await api.listCases(requirementId, { page: p, pageSize })
    collected.push(...listed.items)
    const totalPages = Math.ceil((listed.totalScenes ?? listed.total ?? 0) / pageSize)
    if (p >= Math.max(totalPages, 1)) break
  }
  return collected
}

/** 从用例的字段值里取优先级（key=priority 的字段，P0/P1/P2/P3） */
function priorityOf(c: CaseListItem, priorityFieldId?: number): string | undefined {
  if (priorityFieldId == null) return undefined
  const v = c.values?.find((x) => x.fieldId === priorityFieldId)?.value
  if (v == null || v === '') return undefined
  return Array.isArray(v) ? v.map(String).join('、') : String(v)
}

function PriorityTag({ value }: { value?: string }) {
  if (!value) return <Typography.Text type="secondary">—</Typography.Text>
  const color = value.startsWith('P0') ? 'red' : value.startsWith('P1') ? 'orange' : 'default'
  return <Tag color={color}>{value}</Tag>
}

function CaseSelectDrawer({
  open,
  requirementId,
  fields,
  excludeCaseIds,
  defaultSelection,
  title,
  onClose,
  onConfirm,
}: {
  open: boolean
  requirementId: number | undefined
  fields: FieldDef[]
  /** 这些用例不出现也不可选（追加场景：已在批次里的不重复选） */
  excludeCaseIds?: number[]
  /** 打开时的初始勾选：建批次默认全选，追加用例默认不选 */
  defaultSelection: 'all' | 'none'
  title: string
  onClose: () => void
  onConfirm: (ids: number[]) => void
}) {
  const [allCases, setAllCases] = useState<CaseListItem[]>([])
  const [loading, setLoading] = useState(false)
  const [selectedIds, setSelectedIds] = useState<number[]>([])
  const [filterFieldId, setFilterFieldId] = useState<number | undefined>()
  const [filterValues, setFilterValues] = useState<string[]>([])
  const [search, setSearch] = useState('')

  const filterableFields = useMemo(
    () => fields.filter((f) => f.type === 'single_select' || f.type === 'multi_select'),
    [fields],
  )
  const filterField = fields.find((f) => f.id === filterFieldId)
  const filterFieldOptions = useMemo(
    () =>
      ((filterField?.options as string[] | null) ?? []).map((o) => ({
        value: String(o),
        label: String(o),
      })),
    [filterField],
  )
  const priorityFieldId = useMemo(() => fields.find((f) => f.key === 'priority')?.id, [fields])

  useEffect(() => {
    if (!open || !requirementId) {
      setAllCases([])
      setSelectedIds([])
      setFilterFieldId(undefined)
      setFilterValues([])
      setSearch('')
      return
    }
    let cancelled = false
    setLoading(true)
    void (async () => {
      try {
        const collected = await fetchAllCases(requirementId)
        if (cancelled) return
        const exclude = new Set(excludeCaseIds ?? [])
        const usable = collected.filter((c) => !exclude.has(c.id))
        setAllCases(usable)
        setSelectedIds(defaultSelection === 'all' ? usable.map((c) => c.id) : [])
      } catch {
        if (!cancelled) setAllCases([])
      } finally {
        if (!cancelled) setLoading(false)
      }
    })()
    return () => {
      cancelled = true
    }
    // excludeCaseIds 由父组件用 useMemo 保证稳定，避免打开期间反复重载
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, requirementId, defaultSelection])

  const matchesFilter = (c: CaseListItem) => {
    if (filterFieldId == null) return true
    if (!filterValues.length) return true
    const v = c.values?.find((x) => x.fieldId === filterFieldId)?.value
    const arr = Array.isArray(v) ? v.map(String) : v != null ? [String(v)] : []
    return filterValues.some((x) => arr.includes(x))
  }
  const matchesSearch = (c: CaseListItem) => {
    const q = search.trim().toLowerCase()
    if (!q) return true
    return (
      (c.name || '').toLowerCase().includes(q) ||
      (c.code || '').toLowerCase().includes(q) ||
      (c.sceneName || '').toLowerCase().includes(q) ||
      (c.checkpointName || '').toLowerCase().includes(q)
    )
  }
  const visibleCases = useMemo(
    () => allCases.filter((c) => matchesFilter(c) && matchesSearch(c)),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [allCases, filterFieldId, filterValues, search],
  )

  const selectedSet = useMemo(() => new Set(selectedIds), [selectedIds])
  const visibleAllSelected =
    visibleCases.length > 0 && visibleCases.every((c) => selectedSet.has(c.id))

  const toggleVisibleAll = (checked: boolean) => {
    setSelectedIds((prev) => {
      const set = new Set(prev)
      for (const c of visibleCases) {
        if (checked) set.add(c.id)
        else set.delete(c.id)
      }
      return [...set]
    })
  }

  return (
    <Drawer
      open={open}
      width={880}
      title={title}
      onClose={onClose}
      footer={
        <div
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
          }}
        >
          <Typography.Text type="secondary" style={{ fontSize: 12 }}>
            已选 {selectedIds.length} / 共 {allCases.length} 条（筛选出 {visibleCases.length} 条）
          </Typography.Text>
          <Space>
            <Button onClick={onClose}>取消</Button>
            <Button
              type="primary"
              disabled={loading || selectedIds.length === 0}
              onClick={() => onConfirm([...selectedIds])}
            >
              确定
            </Button>
          </Space>
        </div>
      }
    >
      <Space size={6} wrap style={{ marginBottom: 8 }}>
        <Select
          allowClear
          size="small"
          style={{ width: 180 }}
          placeholder="按字段筛选（可选）"
          value={filterFieldId}
          onChange={(v) => {
            setFilterFieldId(v)
            setFilterValues([])
          }}
          options={filterableFields.map((f) => ({ value: f.id, label: f.name }))}
        />
        {filterFieldId != null ? (
          <Select
            mode="multiple"
            allowClear
            size="small"
            style={{ minWidth: 220 }}
            placeholder={`筛选「${filterField?.name}」的值`}
            value={filterValues}
            onChange={setFilterValues}
            options={filterFieldOptions}
            maxTagCount="responsive"
          />
        ) : null}
        <Input
          size="small"
          allowClear
          style={{ width: 180 }}
          prefix={<SearchOutlined style={{ color: 'rgba(0,0,0,.35)' }} />}
          placeholder="搜编号 / 名称 / 场景"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
        <Checkbox
          checked={visibleAllSelected}
          indeterminate={
            !visibleAllSelected && visibleCases.some((c) => selectedSet.has(c.id))
          }
          onChange={(e) => toggleVisibleAll(e.target.checked)}
          disabled={loading}
        >
          本列表全选
        </Checkbox>
      </Space>
      <Table<CaseListItem>
        rowKey="id"
        size="small"
        loading={loading}
        dataSource={visibleCases}
        pagination={false}
        scroll={{ y: 'calc(100vh - 330px)' }}
        locale={{ emptyText: '该需求下没有符合条件的用例' }}
        rowSelection={{
          selectedRowKeys: selectedIds,
          onSelect: (row, selected) =>
            setSelectedIds((prev) =>
              selected ? [...new Set([...prev, row.id])] : prev.filter((x) => x !== row.id),
            ),
          onSelectAll: (selected, _rows, changeRows) => {
            setSelectedIds((prev) => {
              const set = new Set(prev)
              for (const r of changeRows) {
                if (selected) set.add(r.id)
                else set.delete(r.id)
              }
              return [...set]
            })
          },
        }}
        columns={[
          { title: '编号', dataIndex: 'code', width: 96, render: (v: string) => v || '—' },
          {
            title: '用例',
            dataIndex: 'name',
            ellipsis: true,
            render: (v: string) => (
              <Typography.Text ellipsis={{ tooltip: v }}>{v}</Typography.Text>
            ),
          },
          { title: '场景', dataIndex: 'sceneName', width: 150, ellipsis: true },
          { title: '验证点', dataIndex: 'checkpointName', width: 150, ellipsis: true },
          {
            title: '优先级',
            width: 90,
            render: (_: unknown, c: CaseListItem) => (
              <PriorityTag value={priorityOf(c, priorityFieldId)} />
            ),
          },
        ]}
      />
      <Typography.Text type="secondary" style={{ fontSize: 12, marginTop: 8, display: 'block' }}>
        建批次 / 追加时会对每条选中用例做一次正文快照，之后用例被改动也只会在台账上标记「已变更」。
      </Typography.Text>
    </Drawer>
  )
}

// ---------------------------------------------------------------------------
// 编辑批次：改负责人 / 说明 + 追加用例（已在批次里的用例不重复出现）
// ---------------------------------------------------------------------------

function EditRunModal({
  open,
  detail,
  fields,
  ownerOptions,
  onClose,
  onChanged,
}: {
  open: boolean
  detail?: RunDetail
  fields: FieldDef[]
  ownerOptions: string[]
  onClose: () => void
  onChanged: (d: RunDetail) => void | Promise<void>
}) {
  const run = detail?.run
  const [owner, setOwner] = useState('')
  const [platforms, setPlatforms] = useState<string[]>([])
  const [note, setNote] = useState('')
  const [saving, setSaving] = useState(false)
  const [pickerOpen, setPickerOpen] = useState(false)
  const [appending, setAppending] = useState(false)

  // 已在批次里的用例：追加选择器里不出现，避免重复
  const haveCaseIds = useMemo(
    () => (detail?.items ?? []).map((i) => i.caseId),
    [detail],
  )

  useEffect(() => {
    if (open && run) {
      setOwner(run.owner || '')
      setPlatforms(run.platforms || [])
      setNote(run.note || '')
      setPickerOpen(false)
    }
  }, [open, run])

  const save = async () => {
    if (!run) return
    setSaving(true)
    try {
      const next = await api.patchRun(run.id, {
        owner: owner.trim(),
        platforms,
        note,
      })
      message.success('已保存批次信息')
      await onChanged(next)
    } catch (e) {
      message.error(e instanceof Error ? e.message : '保存批次信息失败')
    } finally {
      setSaving(false)
    }
  }

  const appendCases = async (ids: number[]) => {
    if (!run) return
    setAppending(true)
    try {
      const res = await api.addRunItems(run.id, ids)
      message.success(`已追加 ${res.added} 条用例`)
      setPickerOpen(false)
      await onChanged(res)
    } catch (e) {
      message.error(e instanceof Error ? e.message : '追加用例失败')
    } finally {
      setAppending(false)
    }
  }

  return (
    <>
      <Modal
        open={open}
        title="编辑批次"
        onCancel={onClose}
        onOk={() => void save()}
        okText="保存修改"
        confirmLoading={saving}
        width={560}
        destroyOnHidden
      >
        <div className="exec-form">
          <div className="exec-form-row">
            <label>负责人 *</label>
            <AutoComplete
              style={{ width: '100%' }}
              placeholder="谁负责这一轮（可下拉选历史负责人）"
              value={owner}
              onChange={setOwner}
              options={ownerOptions.map((o) => ({ value: o }))}
              allowClear
            />
          </div>
          <div className="exec-form-row">
            <label>执行端</label>
            <Select
              mode="tags"
              style={{ width: '100%' }}
              placeholder="这一轮在哪些端上跑（可多选，可自定义输入）"
              value={platforms}
              onChange={setPlatforms}
              options={PLATFORM_OPTIONS}
              maxTagCount="responsive"
              tokenSeparators={[',']}
            />
          </div>
          <div className="exec-form-row">
            <label>说明</label>
            <Input
              placeholder="这一轮的范围 / 目的（可留空）"
              value={note}
              onChange={(e) => setNote(e.target.value)}
            />
          </div>
          <Divider style={{ margin: '12px 0 8px' }} />
          <div className="exec-form-row" style={{ alignItems: 'center' }}>
            <label>追加用例</label>
            <div
              style={{
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                gap: 12,
              }}
            >
              <Typography.Text type="secondary">
                当前 {detail?.items.length ?? 0} 条用例；新补的按「未测」进台账
              </Typography.Text>
              <Button
                size="small"
                loading={appending}
                disabled={run?.status === 'done'}
                onClick={() => setPickerOpen(true)}
              >
                追加用例
              </Button>
            </div>
          </div>
        </div>
      </Modal>
      <CaseSelectDrawer
        open={pickerOpen}
        requirementId={run?.requirementId}
        fields={fields}
        excludeCaseIds={haveCaseIds}
        defaultSelection="none"
        title={`追加用例 · ${run?.title || ''}`}
        onClose={() => setPickerOpen(false)}
        onConfirm={(ids) => void appendCases(ids)}
      />
    </>
  )
}

// ---------------------------------------------------------------------------
// 环境与版本：一个弹窗、两个页签 —— 执行相关的配置都聚集在这一处
// ---------------------------------------------------------------------------

function ConfigManagerModal({
  open,
  projectId,
  requirements,
  envs,
  onClose,
  onChanged,
}: {
  open: boolean
  projectId: number
  requirements: Requirement[]
  envs: Environment[]
  onClose: () => void
  onChanged: () => void | Promise<void>
}) {
  return (
    <Modal
      open={open}
      title="环境与版本管理"
      onCancel={onClose}
      footer={null}
      width={640}
      destroyOnHidden
    >
      <Tabs
        defaultActiveKey="envs"
        items={[
          {
            key: 'envs',
            label: '环境',
            children: <EnvManagerContent projectId={projectId} envs={envs} onChanged={onChanged} />,
          },
          {
            key: 'versions',
            label: '版本',
            children: <VersionManagerContent requirements={requirements} />,
          },
        ]}
      />
    </Modal>
  )
}

function EnvManagerContent({
  projectId,
  envs,
  onChanged,
}: {
  projectId: number
  envs: Environment[]
  onChanged: () => void | Promise<void>
}) {
  const [name, setName] = useState('')
  const [type, setType] = useState('测试')
  const [baseUrl, setBaseUrl] = useState('')
  const [busy, setBusy] = useState(false)

  const add = async () => {
    if (!name.trim()) {
      message.warning('请输入环境名称')
      return
    }
    setBusy(true)
    try {
      await api.createEnvironment(projectId, {
        name: name.trim(),
        type: type || undefined,
        baseUrl: baseUrl.trim() || undefined,
      })
      message.success('已新增环境')
      setName('')
      setBaseUrl('')
      await onChanged()
    } catch (e) {
      message.error(e instanceof Error ? e.message : '新增环境失败')
    } finally {
      setBusy(false)
    }
  }

  const remove = (env: Environment) => {
    Modal.confirm({
      title: `删除环境「${env.name}」？`,
      content: '环境是配置，删除后历史批次仍保留该环境的记录，但新建批次时不再可选。',
      okButtonProps: { danger: true },
      onOk: async () => {
        await api.deleteEnvironment(env.id)
        message.success('已删除环境')
        await onChanged()
      },
    })
  }

  return (
    <>
      <Typography.Paragraph type="secondary" style={{ fontSize: 12 }}>
        环境是「在哪测」。同一需求在不同环境上各自成一条轮次序列，互不干扰。
      </Typography.Paragraph>
      <Space.Compact style={{ width: '100%', marginBottom: 12 }}>
        <Input
          style={{ flex: 1 }}
          placeholder="环境名称，如 测试环境 / 预发"
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
        <Select style={{ width: 100 }} value={type} onChange={setType} options={ENV_TYPE_OPTIONS} />
        <Input
          style={{ flex: 1 }}
          placeholder="地址（可选）"
          value={baseUrl}
          onChange={(e) => setBaseUrl(e.target.value)}
        />
        <Button type="primary" loading={busy} onClick={() => void add()}>
          新增
        </Button>
      </Space.Compact>
      <Table<Environment>
        rowKey="id"
        size="small"
        pagination={false}
        dataSource={envs}
        locale={{ emptyText: '还没有环境' }}
        columns={[
          { title: '名称', dataIndex: 'name' },
          {
            title: '类型',
            dataIndex: 'type',
            width: 90,
            render: (v: string | null) => (v ? <Tag>{v}</Tag> : '—'),
          },
          {
            title: '地址',
            dataIndex: 'baseUrl',
            ellipsis: true,
            render: (v: string | null) => v || '—',
          },
          {
            title: '',
            width: 70,
            render: (_, r) => (
              <Button size="small" type="link" danger onClick={() => remove(r)}>
                删除
              </Button>
            ),
          },
        ]}
      />
    </>
  )
}

function VersionManagerContent({ requirements }: { requirements: Requirement[] }) {
  const [requirementId, setRequirementId] = useState<number | undefined>(requirements[0]?.id)
  const [versions, setVersions] = useState<VersionBrief[]>([])
  const [loading, setLoading] = useState(false)
  const [name, setName] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (!requirementId) {
      setVersions([])
      return
    }
    let cancelled = false
    setLoading(true)
    api
      .listVersions(requirementId)
      .then((vs) => {
        if (!cancelled) setVersions(vs)
      })
      .catch(() => {
        if (!cancelled) setVersions([])
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [requirementId])

  const add = async () => {
    const n = name.trim()
    if (!requirementId) {
      message.warning('请先选择需求')
      return
    }
    if (!n) {
      message.warning('请输入版本名称')
      return
    }
    setBusy(true)
    try {
      const v = await api.createVersion(requirementId, n)
      setVersions((prev) => [...prev, v])
      setName('')
      message.success('已新增版本')
    } catch (e) {
      message.error(e instanceof Error ? e.message : '新增版本失败')
    } finally {
      setBusy(false)
    }
  }

  const remove = (v: VersionBrief) => {
    Modal.confirm({
      title: `删除版本「${v.name}」？`,
      content: '版本被执行批次引用时无法删除；删除后历史批次的版本名仍会保留展示。',
      okButtonProps: { danger: true },
      onOk: async () => {
        try {
          await api.deleteVersion(v.id)
          setVersions((prev) => prev.filter((x) => x.id !== v.id))
          message.success('已删除版本')
        } catch (e) {
          message.error(e instanceof Error ? e.message : '删除版本失败')
        }
      },
    })
  }

  return (
    <>
      <Typography.Paragraph type="secondary" style={{ fontSize: 12 }}>
        版本是「测的是哪个产物」，挂在需求下。新建批次时的版本下拉与这里共用同一份数据。
      </Typography.Paragraph>
      <div className="exec-form-row">
        <label>需求</label>
        <Select
          showSearch
          optionFilterProp="label"
          style={{ width: '100%' }}
          placeholder="选择需求"
          value={requirementId}
          onChange={setRequirementId}
          options={requirements.map((r) => ({ value: r.id, label: r.name }))}
        />
      </div>
      <Space.Compact style={{ width: '100%', margin: '12px 0' }}>
        <Input
          style={{ flex: 1 }}
          placeholder="版本名称，如 V1.2.0"
          value={name}
          onChange={(e) => setName(e.target.value)}
          onPressEnter={() => void add()}
        />
        <Button type="primary" loading={busy} onClick={() => void add()}>
          新增
        </Button>
      </Space.Compact>
      <Table<VersionBrief>
        rowKey="id"
        size="small"
        loading={loading}
        pagination={false}
        dataSource={versions}
        locale={{ emptyText: '该需求下还没有版本' }}
        columns={[
          { title: '版本名称', dataIndex: 'name' },
          {
            title: '',
            width: 70,
            render: (_, r) => (
              <Button size="small" type="link" danger onClick={() => remove(r)}>
                删除
              </Button>
            ),
          },
        ]}
      />
    </>
  )
}
