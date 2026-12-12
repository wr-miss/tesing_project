import { useEffect, useMemo, useState } from 'react'
import {
  Drawer,
  Empty,
  Spin,
  Typography,
  Select,
  Space,
  Pagination,
  Button,
  Dropdown,
  Modal,
  message,
  Segmented,
} from 'antd'
import { api } from '../api'
import type { AuditLog, FieldDef } from '../types'
import { auditDayLabel, presentAuditLog } from '../utils/auditPresentation'

export type AuditScope = {
  projectId?: number
  projectName?: string
  requirementId?: number
  requirementName?: string
}

type Props = {
  open: boolean
  onClose: () => void
  fields: FieldDef[]
  scope: AuditScope
}

const TYPE_OPTIONS = [
  { value: '', label: '全部对象' },
  { value: 'requirement', label: '需求' },
  { value: 'scene', label: '场景' },
  { value: 'checkpoint', label: '验证点' },
  { value: 'case', label: '用例' },
]

const CLEAR_ITEMS = [
  { key: 'week', label: '清空近一周' },
  { key: 'month', label: '清空近一个月' },
  { key: 'quarter', label: '清空近三个月' },
  { key: 'all', label: '全部清空' },
] as const

export function AuditDrawer({ open, onClose, fields, scope }: Props) {
  const [logs, setLogs] = useState<AuditLog[]>([])
  const [loading, setLoading] = useState(false)
  const [entityType, setEntityType] = useState<string>('')
  const [page, setPage] = useState(1)
  const [total, setTotal] = useState(0)
  const hasRequirement = scope.requirementId != null
  const [rangeMode, setRangeMode] = useState<'context' | 'all'>(
    hasRequirement ? 'context' : 'all',
  )

  useEffect(() => {
    if (open && hasRequirement) setRangeMode('context')
    if (open && !hasRequirement) setRangeMode('all')
  }, [open, hasRequirement, scope.requirementId])

  const reload = () => {
    setLoading(true)
    const params: {
      entityType?: string
      page: number
      pageSize: number
      requirementId?: number
      projectId?: number
    } = { page, pageSize: 20 }
    if (entityType) params.entityType = entityType
    if (rangeMode === 'context' && scope.requirementId != null) {
      params.requirementId = scope.requirementId
    } else if (rangeMode === 'context' && scope.projectId != null && !hasRequirement) {
      params.projectId = scope.projectId
    }
    api
      .listAudits(params)
      .then((res) => {
        setLogs(res.items)
        setTotal(res.total)
      })
      .finally(() => setLoading(false))
  }

  useEffect(() => {
    if (!open) return
    reload()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, entityType, page, rangeMode, scope.requirementId, scope.projectId])

  const presented = useMemo(
    () => logs.map((l) => presentAuditLog(l, fields)),
    [logs, fields],
  )

  const grouped = useMemo(() => {
    const map = new Map<string, typeof presented>()
    for (const row of presented) {
      const list = map.get(row.dayKey) ?? []
      list.push(row)
      map.set(row.dayKey, list)
    }
    return [...map.entries()]
  }, [presented])

  const drawerTitle = useMemo(() => {
    if (rangeMode === 'context' && scope.requirementName) {
      return `变更记录 · ${scope.requirementName}`
    }
    if (rangeMode === 'context' && scope.projectName) {
      return `变更记录 · ${scope.projectName}`
    }
    return '变更记录 · 全平台'
  }, [rangeMode, scope.requirementName, scope.projectName])

  const clearRange = (range: 'week' | 'month' | 'quarter' | 'all') => {
    const label = CLEAR_ITEMS.find((x) => x.key === range)?.label ?? '清空'
    Modal.confirm({
      title: `${label}？`,
      content: '仅删除变更记录，不会动用例数据。此操作不可恢复。',
      okType: 'danger',
      onOk: async () => {
        await api.clearAudits(range)
        message.success('已清空')
        setPage(1)
        reload()
      },
    })
  }

  return (
    <Drawer title={drawerTitle} width={520} open={open} onClose={onClose}>
      <Space direction="vertical" size="middle" style={{ width: '100%', marginBottom: 12 }}>
        {hasRequirement ? (
          <Segmented
            block
            value={rangeMode}
            options={[
              { label: '当前需求', value: 'context' },
              { label: '全平台', value: 'all' },
            ]}
            onChange={(v) => {
              setPage(1)
              setRangeMode(v as 'context' | 'all')
            }}
          />
        ) : scope.projectId ? (
          <Segmented
            block
            value={rangeMode}
            options={[
              { label: '当前项目', value: 'context' },
              { label: '全平台', value: 'all' },
            ]}
            onChange={(v) => {
              setPage(1)
              setRangeMode(v as 'context' | 'all')
            }}
          />
        ) : null}
        <Space wrap>
          <Select
            style={{ minWidth: 140 }}
            value={entityType}
            options={TYPE_OPTIONS}
            onChange={(v) => {
              setPage(1)
              setEntityType(v)
            }}
          />
          <Dropdown
            menu={{
              items: CLEAR_ITEMS.map((i) => ({
                key: i.key,
                label: i.label,
                danger: true,
                onClick: () => clearRange(i.key),
              })),
            }}
          >
            <Button type="text" danger size="small">
              维护：清空记录
            </Button>
          </Dropdown>
        </Space>
        <Typography.Text type="secondary" style={{ fontSize: 12 }}>
          按时间倒序；字段变更会显示修改前后，便于对照表格。
        </Typography.Text>
      </Space>
      <Spin spinning={loading}>
        {presented.length === 0 ? (
          <Empty description="暂无变更" />
        ) : (
          <div className="audit-feed">
            {grouped.map(([dayKey, items]) => (
              <section key={dayKey} className="audit-day-group">
                <h4 className="audit-day-title">{auditDayLabel(dayKey)}</h4>
                <ul className="audit-day-list">
                  {items.map((row) => (
                    <li key={row.id} className="audit-entry">
                      <div className="audit-entry-head">
                        <Typography.Text className="audit-entry-title">{row.title}</Typography.Text>
                        <Typography.Text type="secondary" className="audit-entry-time">
                          {row.time}
                        </Typography.Text>
                      </div>
                      {row.details.length > 0 ? (
                        <ul className="audit-entry-details">
                          {row.details.map((d, i) => (
                            <li key={i}>{d}</li>
                          ))}
                        </ul>
                      ) : null}
                    </li>
                  ))}
                </ul>
              </section>
            ))}
          </div>
        )}
      </Spin>
      <Pagination
        size="small"
        style={{ marginTop: 16 }}
        current={page}
        pageSize={20}
        total={total}
        showSizeChanger={false}
        onChange={setPage}
      />
    </Drawer>
  )
}