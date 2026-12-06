import { useEffect, useState } from 'react'
import {
  Drawer,
  Table,
  Switch,
  Button,
  Modal,
  Input,
  message,
  Typography,
} from 'antd'
import { HolderOutlined } from '@ant-design/icons'
import { api } from '../api'
import type { FieldDef } from '../types'

type Props = {
  open: boolean
  onClose: () => void
  onChanged: () => void
}

export function ColumnSettings({ open, onClose, onChanged }: Props) {
  const [fields, setFields] = useState<FieldDef[]>([])
  const [dragId, setDragId] = useState<number | null>(null)
  const [optField, setOptField] = useState<FieldDef | null>(null)
  const [optText, setOptText] = useState('')

  const reload = async () => {
    const res = await api.getColumnSettings()
    setFields(res.fields)
  }

  useEffect(() => {
    if (open) void reload().catch((e: Error) => message.error(e.message))
  }, [open])

  const persistOrder = async (ordered: FieldDef[]) => {
    await api.patchColumnSettings({
      order: ordered.map((f, i) => ({ id: f.id, sort: i })),
    })
    await reload()
    onChanged()
  }

  const toggleHidden = async (f: FieldDef, hidden: boolean) => {
    await api.patchColumnSettings({ hidden: [{ id: f.id, hidden }] })
    await reload()
    onChanged()
  }

  const saveOptions = async () => {
    if (!optField) return
    const options = optText
      .split(/[,，\n]/)
      .map((s) => s.trim())
      .filter(Boolean)
    await api.patchColumnSettings({ options: [{ id: optField.id, options }] })
    setOptField(null)
    message.success('选项已更新')
    await reload()
    onChanged()
  }

  return (
    <Drawer title="表头设置" width={520} open={open} onClose={onClose}>
      <Typography.Paragraph type="secondary">
        全平台共用固定 {fields.length || 14} 列；可排序、隐藏、编辑单/多选选项
        （这里是选项的<strong>唯一入口</strong>：表格里的下拉只做选择，不再就地新增）。不可新增或删除列类型。
      </Typography.Paragraph>
      <Table
        size="small"
        rowKey="id"
        pagination={false}
        dataSource={fields}
        columns={[
          {
            title: '',
            width: 36,
            render: (_, f) => (
              <HolderOutlined
                style={{ cursor: 'grab', color: '#bbb' }}
                draggable
                onDragStart={() => setDragId(f.id)}
                onDragOver={(e) => e.preventDefault()}
                onDrop={() => {
                  if (dragId == null || dragId === f.id) return
                  const from = fields.findIndex((x) => x.id === dragId)
                  const to = fields.findIndex((x) => x.id === f.id)
                  if (from < 0 || to < 0) return
                  const next = [...fields]
                  const [item] = next.splice(from, 1)
                  next.splice(to, 0, item)
                  setFields(next)
                  void persistOrder(next)
                  setDragId(null)
                }}
              />
            ),
          },
          { title: '字段', dataIndex: 'name' },
          { title: '类型', dataIndex: 'type', width: 120 },
          {
            title: '显示',
            width: 80,
            render: (_, f) => (
              <Switch
                checked={!f.hidden}
                onChange={(v) => void toggleHidden(f, !v)}
              />
            ),
          },
          {
            title: '选项',
            width: 100,
            render: (_, f) =>
              f.type === 'single' || f.type === 'multi' ? (
                <Button
                  type="link"
                  size="small"
                  onClick={() => {
                    setOptField(f)
                    setOptText(((f.options as string[]) || []).join('\n'))
                  }}
                >
                  编辑
                </Button>
              ) : (
                '—'
              ),
          },
        ]}
      />
      <Modal
        title={`编辑选项 · ${optField?.name ?? ''}`}
        open={!!optField}
        onCancel={() => setOptField(null)}
        onOk={() => void saveOptions()}
      >
        <Typography.Paragraph type="secondary">
          每行一个选项；删除已有选项后，已填该值的单元格将置空。
        </Typography.Paragraph>
        <Input.TextArea rows={8} value={optText} onChange={(e) => setOptText(e.target.value)} />
      </Modal>
    </Drawer>
  )
}
