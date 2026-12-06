import { useEffect, useMemo, useState } from 'react'
import {
  Modal,
  Table,
  Button,
  Space,
  Upload,
  Typography,
  message,
  Checkbox,
  Alert,
  Select,
  Input,
  Divider,
  TreeSelect,
  Tabs,
} from 'antd'
import type { TreeSelectProps } from 'antd'

type GroupTreeNode = NonNullable<TreeSelectProps['treeData']>[number]
import { InboxOutlined } from '@ant-design/icons'
import { api } from '../api'
import type {
  ImportPreview,
  ImportSheetInfo,
  MultiImportPreview,
  NavGroup,
  ProjectNav,
} from '../types'

type Props = {
  open: boolean
  projectId?: number
  /** 单 sheet 时写入该需求；多 sheet 时忽略 */
  requirementId?: number
  onClose: () => void
  onDone: () => void
}

type Phase = 'upload' | 'multi-setup' | 'single-pick-req' | 'preview-single' | 'preview-multi'

export function ImportPreviewModal({
  open,
  projectId,
  requirementId,
  onClose,
  onDone,
}: Props) {
  const [phase, setPhase] = useState<Phase>('upload')
  const [file, setFile] = useState<File | null>(null)
  const [sheets, setSheets] = useState<ImportSheetInfo[]>([])
  const [selectedSheets, setSelectedSheets] = useState<string[]>([])
  const [preview, setPreview] = useState<ImportPreview | null>(null)
  const [multiPreview, setMultiPreview] = useState<MultiImportPreview | null>(null)
  const [loading, setLoading] = useState(false)
  const [committing, setCommitting] = useState(false)
  const [overwriteAll, setOverwriteAll] = useState(false)
  const [selectedIds, setSelectedIds] = useState<number[]>([])

  const [nav, setNav] = useState<ProjectNav | null>(null)
  const [groupId, setGroupId] = useState<number | null>(null)
  const [newGroupName, setNewGroupName] = useState('')
  const [pickRequirementId, setPickRequirementId] = useState<number>()

  const reset = () => {
    setPhase('upload')
    setFile(null)
    setSheets([])
    setSelectedSheets([])
    setPreview(null)
    setMultiPreview(null)
    setOverwriteAll(false)
    setSelectedIds([])
    setGroupId(null)
    setNewGroupName('')
    setPickRequirementId(undefined)
    setNav(null)
  }

  useEffect(() => {
    if (!open) reset()
  }, [open])

  const loadNav = async (pid: number) => {
    const n = await api.getProjectNav(pid)
    setNav(n)
    const first = n.groups.flatMap((g) => g.requirements)[0] ?? n.ungrouped[0]
    if (first) setPickRequirementId(first.id)
  }

  const runSinglePreview = async (rid: number, f: File) => {
    setLoading(true)
    try {
      const data = await api.previewImport(rid, f)
      setPreview(data)
      setMultiPreview(null)
      setOverwriteAll(false)
      setSelectedIds([])
      setPhase('preview-single')
    } catch (e) {
      message.error(e instanceof Error ? e.message : '预览失败')
      reset()
    } finally {
      setLoading(false)
    }
  }

  const onFile = async (f: File) => {
    if (!projectId) {
      message.error('请先选择项目')
      return
    }
    setLoading(true)
    setFile(f)
    try {
      const { sheets: list } = await api.inspectProjectImport(projectId, f)
      setSheets(list)
      if (list.length <= 1) {
        const rid = requirementId
        if (rid) {
          await runSinglePreview(rid, f)
        } else {
          await loadNav(projectId)
          setPhase('single-pick-req')
        }
        return
      }
      await loadNav(projectId)
      setSelectedSheets(list.map((s) => s.name))
      setPhase('multi-setup')
      message.info(`文件包含 ${list.length} 个工作表，请勾选要导入的表并选择分组`)
    } catch (e) {
      message.error(e instanceof Error ? e.message : '读取失败')
      reset()
    } finally {
      setLoading(false)
    }
  }

  const runMultiPreview = async () => {
    if (!projectId || !file) return
    const names = selectedSheets.filter(Boolean)
    if (!names.length) {
      message.warning('请至少勾选一个工作表')
      return
    }
    setLoading(true)
    try {
      const data = await api.previewProjectMultiImport(projectId, file, {
        sheetNames: names,
        groupId: newGroupName.trim() ? undefined : groupId,
        newGroupName: newGroupName.trim() || undefined,
      })
      setMultiPreview(data)
      setPreview(null)
      setPhase('preview-multi')
    } catch (e) {
      message.error(e instanceof Error ? e.message : '预览失败')
    } finally {
      setLoading(false)
    }
  }

  const conflicts = useMemo(
    () => (preview?.rows ?? []).filter((r) => r.status === 'conflict' && r.existingCaseId != null),
    [preview],
  )
  const errors = useMemo(
    () => (preview?.rows ?? []).filter((r) => r.status === 'error'),
    [preview],
  )
  const creates = useMemo(
    () => (preview?.rows ?? []).filter((r) => r.status === 'create'),
    [preview],
  )

  const commitSingle = async () => {
    const rid = requirementId ?? pickRequirementId
    if (!rid || !file) return
    setCommitting(true)
    try {
      const mode = overwriteAll ? 'all' : selectedIds.length ? 'selected' : 'none'
      const res = await api.commitImport(rid, file, {
        overwriteMode: mode,
        overwriteCaseIds: mode === 'selected' ? selectedIds : [],
      })
      message.success(
        `导入完成：新建用例 ${res.createdCases}，覆盖 ${res.overwritten}，跳过 ${res.skipped}，失败 ${res.failed}`,
      )
      reset()
      onDone()
      onClose()
    } catch (e) {
      message.error(e instanceof Error ? e.message : '导入失败')
    } finally {
      setCommitting(false)
    }
  }

  const commitMulti = async () => {
    if (!projectId || !file || !multiPreview) return
    const names = multiPreview.sheets.filter((s) => s.ok).map((s) => s.sheetName)
    if (!names.length) {
      message.warning('没有可导入的工作表')
      return
    }
    setCommitting(true)
    try {
      const res = await api.commitProjectMultiImport(projectId, file, {
        sheetNames: names,
        groupId: newGroupName.trim() ? undefined : groupId,
        newGroupName: newGroupName.trim() || undefined,
      })
      const n = res.createdRequirements.length
      const skip = res.skipped.length
      message.success(`已新建 ${n} 个需求` + (skip ? `，跳过 ${skip} 个工作表` : ''))
      reset()
      onDone()
      onClose()
    } catch (e) {
      message.error(e instanceof Error ? e.message : '导入失败')
    } finally {
      setCommitting(false)
    }
  }

  const groupById = useMemo(
    () => new Map((nav?.groups ?? []).map((g) => [g.id, g])),
    [nav],
  )
  /** 分组完整路径（含祖先）：嵌套后不同层可能同名，靠路径区分 */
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

  // 多表导入的分组选择：TreeSelect 呈现嵌套层级，可导入到任意深度的分组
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

  const canConfirmSingle =
    !!preview && (preview.summary.createCases > 0 || conflicts.length > 0 || preview.summary.createScenes > 0)
  const canConfirmMulti =
    !!multiPreview && multiPreview.sheets.some((s) => s.ok && (s.summary?.createCases || s.summary?.createScenes))

  const footer = (
    <Space>
      <Button
        onClick={() => {
          reset()
          onClose()
        }}
      >
        取消
      </Button>
      {phase === 'multi-setup' && (
        <Button type="primary" loading={loading} onClick={() => void runMultiPreview()}>
          下一步：预览
        </Button>
      )}
      {phase === 'single-pick-req' && (
        <Button
          type="primary"
          loading={loading}
          onClick={() => {
            if (!pickRequirementId || !file) {
              message.warning('请选择要导入到的需求')
              return
            }
            void runSinglePreview(pickRequirementId, file)
          }}
        >
          下一步：预览
        </Button>
      )}
      {phase === 'preview-single' && (
        <Button
          type="primary"
          disabled={!canConfirmSingle}
          loading={committing}
          onClick={() => void commitSingle()}
        >
          确认导入
        </Button>
      )}
      {phase === 'preview-multi' && (
        <>
          <Button onClick={() => setPhase('multi-setup')}>返回设置</Button>
          <Button
            type="primary"
            disabled={!canConfirmMulti}
            loading={committing}
            onClick={() => void commitMulti()}
          >
            确认导入（新建需求）
          </Button>
        </>
      )}
    </Space>
  )

  return (
    <Modal
      title="导入用例"
      open={open}
      onCancel={() => {
        reset()
        onClose()
      }}
      width={920}
      destroyOnClose
      footer={footer}
    >
      {(phase === 'upload' || phase === 'multi-setup' || phase === 'single-pick-req') && (
        <Upload.Dragger
          accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
          maxCount={1}
          showUploadList={!!file}
          beforeUpload={(f) => {
            void onFile(f)
            return false
          }}
          onRemove={() => {
            reset()
            return true
          }}
          disabled={loading || phase === 'multi-setup' || phase === 'single-pick-req'}
        >
          <p className="ant-upload-drag-icon">
            <InboxOutlined />
          </p>
          <p className="ant-upload-text">点击或拖拽上传 Excel（.xlsx）</p>
          <p className="ant-upload-hint">
            单工作表写入目标需求；多工作表将按表名新建需求（可先勾选并指定分组）
          </p>
        </Upload.Dragger>
      )}

      {phase === 'single-pick-req' && (
        <div style={{ marginTop: 16 }}>
          <Alert
            type="info"
            showIcon
            style={{ marginBottom: 12 }}
            message="文件仅含 1 个工作表，请选择要写入的需求"
          />
          <Select
            style={{ width: '100%' }}
            placeholder={reqOptions.length ? '按分组选择需求' : '暂无需求'}
            options={reqOptions}
            value={pickRequirementId}
            onChange={setPickRequirementId}
            showSearch
            optionFilterProp="label"
          />
        </div>
      )}

      {phase === 'multi-setup' && (
        <div style={{ marginTop: 16 }}>
          <Alert
            type="warning"
            showIcon
            style={{ marginBottom: 12 }}
            message={`文件包含 ${sheets.length} 个工作表。每个勾选的表将新建一个需求（需求名=表名；重名自动加后缀）。`}
          />
          <Typography.Text strong>选择工作表</Typography.Text>
          <div style={{ marginTop: 8, marginBottom: 16 }}>
            <Checkbox
              indeterminate={
                selectedSheets.length > 0 && selectedSheets.length < sheets.length
              }
              checked={selectedSheets.length === sheets.length && sheets.length > 0}
              onChange={(e) =>
                setSelectedSheets(e.target.checked ? sheets.map((s) => s.name) : [])
              }
            >
              全选
            </Checkbox>
            <Checkbox.Group
              style={{ display: 'flex', flexDirection: 'column', gap: 6, marginTop: 8 }}
              value={selectedSheets}
              onChange={(v) => setSelectedSheets(v as string[])}
              options={sheets.map((s) => ({
                value: s.name,
                label: (
                  <span>
                    {s.name}
                    {!s.ok && (
                      <Typography.Text type="danger" style={{ marginLeft: 8 }}>
                        （{s.error || '无法解析'}）
                      </Typography.Text>
                    )}
                    {s.ok && (
                      <Typography.Text type="secondary" style={{ marginLeft: 8 }}>
                        {s.dataRowCount ?? 0} 行
                      </Typography.Text>
                    )}
                  </span>
                ),
              }))}
            />
          </div>
          <Typography.Text strong>需求所属分组（支持嵌套分组）</Typography.Text>
          <TreeSelect
            style={{ width: '100%', marginTop: 8 }}
            treeData={groupTreeData}
            treeDefaultExpandAll
            placeholder="未分组"
            value={groupId ?? -1}
            onChange={(v) => {
              setGroupId(typeof v === 'number' && v !== -1 ? v : null)
              setNewGroupName('')
            }}
            disabled={!!newGroupName.trim()}
          />
          <Divider style={{ margin: '12px 0' }}>或新建分组</Divider>
          <Input
            placeholder="新分组名称（填写则创建并归入该组，忽略上方选择）"
            value={newGroupName}
            onChange={(e) => setNewGroupName(e.target.value)}
          />
        </div>
      )}

      {phase === 'preview-single' && preview && (
        <div style={{ marginTop: 16 }}>
          <Alert
            type="info"
            showIcon
            style={{ marginBottom: 12 }}
            message={`将新建：场景 ${preview.summary.createScenes} · 验证点 ${preview.summary.createCheckpoints} · 用例 ${preview.summary.createCases}；冲突 ${preview.summary.conflicts}；错误行 ${preview.summary.errors}`}
          />

          {conflicts.length > 0 && (
            <>
              <Space style={{ marginBottom: 8 }} wrap>
                <Typography.Text strong>重复用例（可覆盖）</Typography.Text>
                <Checkbox
                  checked={overwriteAll}
                  onChange={(e) => {
                    setOverwriteAll(e.target.checked)
                    if (e.target.checked) setSelectedIds([])
                  }}
                >
                  全部覆盖
                </Checkbox>
                {!overwriteAll && (
                  <Button
                    size="small"
                    type="link"
                    onClick={() =>
                      setSelectedIds(
                        conflicts.map((c) => c.existingCaseId!).filter(Boolean),
                      )
                    }
                  >
                    全选冲突行
                  </Button>
                )}
                <Typography.Text type="secondary">未勾选则跳过重复，不覆盖</Typography.Text>
              </Space>
              <Table
                size="small"
                pagination={false}
                scroll={{ y: 200 }}
                rowKey={(r) => `c-${r.rowIndex}`}
                rowSelection={
                  overwriteAll
                    ? undefined
                    : {
                        selectedRowKeys: selectedIds.map((id) => {
                          const row = conflicts.find((c) => c.existingCaseId === id)
                          return row ? `c-${row.rowIndex}` : ''
                        }),
                        onChange: (_keys, rows) => {
                          setSelectedIds(
                            rows
                              .map((r) => r.existingCaseId)
                              .filter((id): id is number => id != null),
                          )
                        },
                      }
                }
                columns={[
                  { title: '行', dataIndex: 'rowIndex', width: 56 },
                  { title: '测试场景', dataIndex: 'scene', ellipsis: true },
                  { title: '验证点', dataIndex: 'checkpoint', ellipsis: true },
                  { title: '用例名称', dataIndex: 'case', ellipsis: true },
                ]}
                dataSource={conflicts}
              />
            </>
          )}

          {errors.length > 0 && (
            <>
              <Typography.Text strong type="danger" style={{ display: 'block', margin: '12px 0 8px' }}>
                错误行（将跳过）
              </Typography.Text>
              <Table
                size="small"
                pagination={false}
                scroll={{ y: 160 }}
                rowKey={(r) => `e-${r.rowIndex}`}
                columns={[
                  { title: '行', dataIndex: 'rowIndex', width: 56 },
                  { title: '原因', dataIndex: 'error', ellipsis: true },
                  { title: '场景', dataIndex: 'scene', width: 120, ellipsis: true },
                  { title: '验证点', dataIndex: 'checkpoint', width: 120, ellipsis: true },
                  { title: '用例', dataIndex: 'case', width: 120, ellipsis: true },
                ]}
                dataSource={errors}
              />
            </>
          )}

          {creates.length > 0 && (
            <Typography.Text type="secondary" style={{ display: 'block', marginTop: 12 }}>
              将新增 {creates.length} 条用例路径（含新场景/验证点时一并创建）。
            </Typography.Text>
          )}
        </div>
      )}

      {phase === 'preview-multi' && multiPreview && (
        <div style={{ marginTop: 8 }}>
          <Alert
            type="info"
            showIcon
            style={{ marginBottom: 12 }}
            message={`将新建 ${multiPreview.summary.createRequirements} 个需求；用例 ${multiPreview.summary.createCases}；跳过工作表 ${multiPreview.summary.skipSheets}；错误行 ${multiPreview.summary.errors}（确认导入时错误行会跳过，其余照常写入）`}
          />
          <Tabs
            items={multiPreview.sheets.map((s) => {
              const sheetErrors = (s.rows ?? []).filter((r) => r.status === 'error')
              const sheetCreates = (s.rows ?? []).filter((r) => r.status === 'create')
              return {
                key: s.sheetName,
                label: s.ok
                  ? `${s.sheetName} → ${s.requirementName}`
                  : `${s.sheetName}（跳过）`,
                children: !s.ok ? (
                  <Typography.Text type="danger">{s.error || '无法导入'}</Typography.Text>
                ) : (
                  <div>
                    <Typography.Paragraph type="secondary" style={{ marginBottom: 8 }}>
                      场景 {s.summary?.createScenes ?? 0} · 验证点 {s.summary?.createCheckpoints ?? 0} ·
                      用例 {s.summary?.createCases ?? 0} · 错误 {s.summary?.errors ?? 0}
                      {sheetCreates.length > 0
                        ? `；将新增 ${sheetCreates.length} 条用例路径`
                        : ''}
                    </Typography.Paragraph>
                    {sheetErrors.length > 0 ? (
                      <>
                        <Typography.Text
                          strong
                          type="danger"
                          style={{ display: 'block', marginBottom: 8 }}
                        >
                          错误行（将跳过，可按「行」号回 Excel 核对）
                        </Typography.Text>
                        <Table
                          size="small"
                          pagination={false}
                          scroll={{ y: 220 }}
                          rowKey={(r) => `me-${s.sheetName}-${r.rowIndex}`}
                          columns={[
                            { title: '行', dataIndex: 'rowIndex', width: 56 },
                            { title: '原因', dataIndex: 'error', ellipsis: true },
                            { title: '场景', dataIndex: 'scene', width: 140, ellipsis: true },
                            { title: '验证点', dataIndex: 'checkpoint', width: 120, ellipsis: true },
                            { title: '用例', dataIndex: 'case', width: 140, ellipsis: true },
                          ]}
                          dataSource={sheetErrors}
                        />
                      </>
                    ) : (
                      <Typography.Text type="secondary">本表无错误行。</Typography.Text>
                    )}
                  </div>
                ),
              }
            })}
          />
        </div>
      )}
    </Modal>
  )
}
