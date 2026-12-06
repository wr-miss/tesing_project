import { useEffect, useState } from 'react'
import {
  Drawer,
  Timeline,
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
} from 'antd'
import { api } from '../api'
import { formatLocalDateTime } from '../utils/datetime'
import type { AuditLog } from '../types'

type Props = {
  open: boolean
  onClose: () => void
}

const TYPES = [
  { value: '', label: '全部类型' },
  { value: 'project', label: 'project' },
  { value: 'requirement', label: 'requirement' },
  { value: 'scene', label: 'scene' },
  { value: 'checkpoint', label: 'checkpoint' },
  { value: 'case', label: 'case' },
]

const CLEAR_ITEMS = [
  { key: 'week', label: '清空近一周' },
  { key: 'month', label: '清空近一个月' },
  { key: 'quarter', label: '清空近三个月' },
  { key: 'all', label: '全部清空' },
] as const

export function AuditDrawer({ open, onClose }: Props) {
  const [logs, setLogs] = useState<AuditLog[]>([])
  const [loading, setLoading] = useState(false)
  const [entityType, setEntityType] = useState<string>('')
  const [page, setPage] = useState(1)
  const [total, setTotal] = useState(0)

  const reload = () => {
    setLoading(true)
    api
      .listAudits({ entityType: entityType || undefined, page, pageSize: 20 })
      .then((res) => {
        setLogs(res.items)
        setTotal(res.total)
      })
      .finally(() => setLoading(false))
  }

  useEffect(() => {
    if (!open) return
    reload()
  }, [open, entityType, page])

  const clearRange = (range: 'week' | 'month' | 'quarter' | 'all') => {
    const label = CLEAR_ITEMS.find((x) => x.key === range)?.label ?? '清空'
    Modal.confirm({
      title: `${label}？此操作不可恢复`,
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
    <Drawer title="全局编辑记录" width={460} open={open} onClose={onClose}>
      <Space style={{ marginBottom: 12 }} wrap>
        <Select
          style={{ width: 200 }}
          value={entityType}
          options={TYPES}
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
          <Button danger>清空</Button>
        </Dropdown>
      </Space>
      <Spin spinning={loading}>
        {logs.length === 0 ? (
          <Empty description="暂无记录" />
        ) : (
          <Timeline
            items={logs.map((l) => ({
              children: (
                <div>
                  <Typography.Text strong>
                    [{l.entity_type}#{l.entity_id}] {l.action}
                  </Typography.Text>
                  <div>
                    <Typography.Text type="secondary">
                      {l.actor || 'system'} · {formatLocalDateTime(l.created_at) || `#${l.id}`}
                    </Typography.Text>
                  </div>
                  {l.after != null && (
                    <pre style={{ fontSize: 12, whiteSpace: 'pre-wrap', margin: '4px 0 0' }}>
                      {JSON.stringify(l.after, null, 2)}
                    </pre>
                  )}
                </div>
              ),
            }))}
          />
        )}
      </Spin>
      <Pagination
        size="small"
        style={{ marginTop: 12 }}
        current={page}
        pageSize={20}
        total={total}
        onChange={setPage}
      />
    </Drawer>
  )
}
