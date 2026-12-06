import { useEffect, useMemo, useState } from 'react'
import {
  Modal,
  Table,
  Button,
  Space,
  message,
  Spin,
  Typography,
  Select,
  Tabs,
  Empty,
} from 'antd'
import { DownloadOutlined } from '@ant-design/icons'
import { api } from '../api'
import type { ExportPreview, ExportScope, ExportSheet, Requirement } from '../types'

type Props = {
  open: boolean
  requirementId?: number
  projectId?: number
  /** 勾选导出；空则导出全部 */
  scope?: ExportScope
  onClose: () => void
}

/** 按列类型给预览一个合适的初始宽度，观感贴近导出后的 Excel */
function previewColumnWidth(col: { key: string; type?: string }): number {
  if (col.key === 'case') return 200
  if (col.key === 'scene' || col.key === 'checkpoint') return 132
  switch (col.type) {
    case 'text':
      return 220
    case 'system_datetime':
      return 158
    case 'single':
    case 'multi':
      return 108
    default:
      return 120
  }
}

/** 单个 sheet 的预览表格（按场景分组做隔行底色） */
function PreviewSheetTable({ sheet }: { sheet: ExportSheet }) {
  const rowBands = useMemo(() => {
    const bands: number[] = []
    let band = 0
    let lastScene = ''
    for (const row of sheet.rows) {
      const scene = String(row.scene ?? '')
      if (scene) {
        if (lastScene && scene !== lastScene) band = band === 0 ? 1 : 0
        lastScene = scene
      }
      bands.push(band)
    }
    return bands
  }, [sheet.rows])

  return (
    <Table
      className="excel-preview-table"
      size="small"
      scroll={{ x: true, y: 400 }}
      pagination={false}
      rowKey={(_, i) => String(i)}
      rowClassName={(_, i) => (rowBands[i] === 1 ? 'excel-preview-band' : '')}
      columns={sheet.columns.map((c) => ({
        title: c.name,
        dataIndex: c.key,
        width: previewColumnWidth(c),
        onCell: () => ({ style: { verticalAlign: 'top' } }),
        render: (v: unknown) => {
          if (v == null || v === '') return ''
          const text = typeof v === 'object' ? JSON.stringify(v) : String(v)
          return <div style={{ whiteSpace: 'pre-wrap', wordBreak: 'break-word' }}>{text}</div>
        },
      }))}
      dataSource={sheet.rows}
    />
  )
}

export function ExcelPreviewModal({
  open,
  requirementId,
  projectId,
  scope,
  onClose,
}: Props) {
  const [data, setData] = useState<ExportPreview | null>(null)
  const [loading, setLoading] = useState(false)
  const [requirements, setRequirements] = useState<Requirement[]>([])
  const [selectedReqIds, setSelectedReqIds] = useState<number[]>([])
  const [reqsLoading, setReqsLoading] = useState(false)

  // 项目级导出：加载需求列表并默认全选
  useEffect(() => {
    if (!open || !projectId) {
      setRequirements([])
      setSelectedReqIds([])
      return
    }
    let cancelled = false
    setReqsLoading(true)
    api
      .listRequirements(projectId)
      .then((list) => {
        if (cancelled) return
        setRequirements(list)
        setSelectedReqIds(list.map((r) => r.id))
      })
      .catch((e: Error) => message.error(e.message))
      .finally(() => {
        if (!cancelled) setReqsLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [open, projectId])

  const selectedKey = selectedReqIds.join(',')
  const scopeKey = [scope?.sceneIds, scope?.checkpointIds, scope?.caseIds]
    .map((ids) => (ids ?? []).join(','))
    .join('|')

  useEffect(() => {
    if (!open) return
    if (!requirementId && !projectId) return
    if (projectId && reqsLoading) return
    setLoading(true)
    api
      .previewExport({
        requirementId,
        projectId,
        requirementIds: projectId ? selectedReqIds : undefined,
        sceneIds: scope?.sceneIds,
        checkpointIds: scope?.checkpointIds,
        caseIds: scope?.caseIds,
      })
      .then(setData)
      .catch((e: Error) => message.error(e.message))
      .finally(() => setLoading(false))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, requirementId, projectId, reqsLoading, selectedKey, scopeKey])

  const nothingSelected = !!projectId && !reqsLoading && selectedReqIds.length === 0
  const sheetCount = data?.sheets.length ?? 0
  const totalRows = data?.sheets.reduce((sum, s) => sum + s.rows.length, 0) ?? 0

  const download = async () => {
    try {
      const blob = await api.downloadExcel({
        requirementId,
        projectId,
        requirementIds: projectId ? selectedReqIds : undefined,
        sceneIds: scope?.sceneIds,
        checkpointIds: scope?.checkpointIds,
        caseIds: scope?.caseIds,
      })
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = 'cases.xlsx'
      a.click()
      URL.revokeObjectURL(url)
      message.success('已导出')
    } catch (e) {
      message.error(e instanceof Error ? e.message : '导出失败')
    }
  }

  const hasSel =
    (scope?.sceneIds?.length ?? 0) +
      (scope?.checkpointIds?.length ?? 0) +
      (scope?.caseIds?.length ?? 0) >
    0

  return (
    <Modal
      title="Excel 预览"
      open={open}
      onCancel={onClose}
      width={1080}
      footer={
        <Space>
          <Button onClick={onClose}>关闭</Button>
          <Button
            type="primary"
            icon={<DownloadOutlined />}
            disabled={nothingSelected || sheetCount === 0}
            onClick={() => void download()}
          >
            确认导出
          </Button>
        </Space>
      }
    >
      <Typography.Paragraph type="secondary" style={{ marginBottom: 8 }}>
        每个需求一个 sheet（页名 = 需求名），不再导出「所属需求」列；层级留空、不含隐藏列。
        下载的 Excel 会带表头配色、冻结首行、自动列宽与行高，并把同组「场景 / 验证点」纵向合并
        {hasSel ? '；当前为勾选范围导出（已补全父级场景/验证点）' : ''}
      </Typography.Paragraph>

      {projectId ? (
        <div style={{ marginBottom: 12 }}>
          <Space style={{ marginBottom: 6 }} wrap>
            <Typography.Text type="secondary">选择要导出的需求：</Typography.Text>
            <Button
              size="small"
              type="link"
              disabled={!requirements.length}
              onClick={() => setSelectedReqIds(requirements.map((r) => r.id))}
            >
              全选
            </Button>
            <Button
              size="small"
              type="link"
              disabled={!selectedReqIds.length}
              onClick={() => setSelectedReqIds([])}
            >
              清空
            </Button>
            <Typography.Text type="secondary">
              已选 {selectedReqIds.length}/{requirements.length}
            </Typography.Text>
          </Space>
          <Select
            mode="multiple"
            style={{ width: '100%' }}
            placeholder="选择需求（默认全部）"
            loading={reqsLoading}
            value={selectedReqIds}
            options={requirements.map((r) => ({ value: r.id, label: r.name }))}
            onChange={setSelectedReqIds}
            maxTagCount="responsive"
          />
        </div>
      ) : null}

      <Spin spinning={loading}>
        {nothingSelected ? (
          <Empty description="请至少选择一个需求" />
        ) : sheetCount > 0 ? (
          <>
            {sheetCount > 1 ? (
              <Typography.Text type="secondary" style={{ display: 'block', marginBottom: 6 }}>
                共 {sheetCount} 个 sheet · {totalRows} 行
              </Typography.Text>
            ) : null}
            {sheetCount === 1 ? (
              <PreviewSheetTable sheet={data!.sheets[0]} />
            ) : (
              <Tabs
                items={data!.sheets.map((s, i) => ({
                  key: String(i),
                  label: s.name,
                  children: <PreviewSheetTable sheet={s} />,
                }))}
              />
            )}
          </>
        ) : (
          <Empty description={reqsLoading ? '加载中…' : '没有可导出的用例'} />
        )}
      </Spin>
    </Modal>
  )
}
