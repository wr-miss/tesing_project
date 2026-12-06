import { useEffect, useState } from 'react'
import { Drawer, Table, Button, Space, Select, message, Popconfirm, Typography } from 'antd'
import { api } from '../api'
import { formatLocalDateTime } from '../utils/datetime'
import type { RecycleItem } from '../types'

type Props = {
  open: boolean
  onClose: () => void
  onChanged: () => void
}

const TYPES = [
  { value: '', label: '全部' },
  { value: 'project', label: '项目' },
  { value: 'requirement', label: '需求' },
  { value: 'scene', label: '场景' },
  { value: 'checkpoint', label: '验证点' },
  { value: 'case', label: '用例' },
]

export function RecycleDrawer({ open, onClose, onChanged }: Props) {
  const [items, setItems] = useState<RecycleItem[]>([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [entityType, setEntityType] = useState('')
  const [selected, setSelected] = useState<RecycleItem[]>([])
  const [loading, setLoading] = useState(false)

  const reload = async () => {
    setLoading(true)
    try {
      const res = await api.listRecycle({
        entityType: entityType || undefined,
        page,
        pageSize: 50,
      })
      setItems(res.items)
      setTotal(res.total)
      setSelected([])
    } catch (e) {
      message.error(e instanceof Error ? e.message : '加载失败')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    if (open) void reload()
  }, [open, entityType, page])

  return (
    <Drawer title="回收站" width={720} open={open} onClose={onClose}>
      <Space style={{ marginBottom: 12 }} wrap>
        <Select
          style={{ width: 160 }}
          value={entityType}
          options={TYPES}
          onChange={(v) => {
            setPage(1)
            setEntityType(v)
          }}
        />
        <Button
          disabled={!selected.length}
          onClick={async () => {
            try {
              await api.restoreRecycleBatch(
                selected.map((i) => ({ entityType: i.entityType, id: i.id })),
              )
              message.success('已恢复')
              await reload()
              onChanged()
            } catch (e) {
              message.error(e instanceof Error ? e.message : '恢复失败')
            }
          }}
        >
          恢复所选
        </Button>
        <Popconfirm
          title="彻底删除所选？不可恢复"
          disabled={!selected.length}
          onConfirm={async () => {
            try {
              await api.purgeRecycleBatch(
                selected.map((i) => ({ entityType: i.entityType, id: i.id })),
              )
              message.success('已彻底删除')
              await reload()
              onChanged()
            } catch (e) {
              message.error(e instanceof Error ? e.message : '彻底删除失败')
            }
          }}
        >
          <Button danger disabled={!selected.length}>
            彻底删除所选
          </Button>
        </Popconfirm>
        <Typography.Text type="secondary">共 {total} 条</Typography.Text>
      </Space>
      <div className="recycle-table">
        <Table
          size="small"
          loading={loading}
          rowKey={(r) => `${r.entityType}-${r.id}`}
          dataSource={items}
          tableLayout="fixed"
          scroll={{ x: 900 }}
          pagination={{
            current: page,
            pageSize: 50,
            total,
            onChange: setPage,
          }}
          rowSelection={{
            selectedRowKeys: selected.map((i) => `${i.entityType}-${i.id}`),
            onChange: (_keys, rows) => setSelected(rows),
          }}
          columns={[
            { title: '类型', dataIndex: 'entityType', width: 100 },
            {
              title: '编号',
              dataIndex: 'code',
              width: 100,
              ellipsis: true,
              render: (v) => (
                <Typography.Text ellipsis style={{ whiteSpace: 'nowrap' }}>
                  {v || ''}
                </Typography.Text>
              ),
            },
            {
              title: '名称',
              dataIndex: 'name',
              width: 220,
              ellipsis: true,
              render: (v) => (
                <Typography.Text ellipsis style={{ whiteSpace: 'nowrap' }} title={String(v ?? '')}>
                  {v || ''}
                </Typography.Text>
              ),
            },
            {
              title: '项目',
              dataIndex: 'projectName',
              width: 140,
              ellipsis: true,
              render: (v) => (
                <Typography.Text ellipsis style={{ whiteSpace: 'nowrap' }}>
                  {v || ''}
                </Typography.Text>
              ),
            },
            {
              title: '删除时间',
              dataIndex: 'deletedAt',
              width: 180,
              ellipsis: true,
              // 后端给 UTC，统一换算成本地时区，别让「删除时间」比实际早 8 小时
              render: (v) => (
                <span style={{ whiteSpace: 'nowrap' }}>{formatLocalDateTime(v)}</span>
              ),
            },
            {
              title: '操作',
              width: 160,
              render: (_, r) => (
                <Space>
                  <Button
                    type="link"
                    size="small"
                    onClick={async () => {
                      try {
                        await api.restoreRecycleItem(r.entityType, r.id)
                        message.success('已恢复')
                        await reload()
                        onChanged()
                      } catch (e) {
                        message.error(e instanceof Error ? e.message : '恢复失败')
                      }
                    }}
                  >
                    恢复
                  </Button>
                  <Popconfirm
                    title="彻底删除？"
                    onConfirm={async () => {
                      try {
                        await api.purgeRecycleItem(r.entityType, r.id)
                        message.success('已彻底删除')
                        await reload()
                        onChanged()
                      } catch (e) {
                        message.error(e instanceof Error ? e.message : '彻底删除失败')
                      }
                    }}
                  >
                    <Button type="link" size="small" danger>
                      彻底删除
                    </Button>
                  </Popconfirm>
                </Space>
              ),
            },
          ]}
        />
      </div>
    </Drawer>
  )
}
