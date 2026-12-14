import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  Table,
  Button,
  Space,
  Input,
  Empty,
  Dropdown,
  message,
  Typography,
  Modal,
  Tooltip,
  Select,
  Checkbox,
  Image,
  Divider,
} from 'antd'
import {
  CopyOutlined,
  MoreOutlined,
  DownOutlined,
  RightOutlined,
  HolderOutlined,
  DeleteOutlined,
  EditOutlined,
  PlusOutlined,
  ClearOutlined,
  SettingOutlined,
  FilterOutlined,
  CaretUpOutlined,
  CaretDownOutlined,
} from '@ant-design/icons'
import type { ColumnsType } from 'antd/es/table'
import type { TableProps } from 'antd'
import { api, attachmentFileUrl } from '../api'
import type { Attachment, FieldDef, RequirementTree } from '../types'
import { buildCollapsedMap, type ExpandDepth } from '../utils/expandDepth'
import { formatLocalDateTime } from '../utils/datetime'
import { BatchFieldModal } from './BatchFieldModal'

type Row = {
  key: string
  level: 'scene' | 'checkpoint' | 'case'
  id: number
  code?: string
  name: string
  caseId?: number
  values?: Record<number, unknown>
  parentSceneId?: number
  parentCheckpointId?: number
  createdAt?: string
  updatedAt?: string
  requirementName?: string
}

/** 系统时间列：后端给的是 UTC，这里换算成本地时区再显示。 */
function formatDateTime(v?: string): string {
  return formatLocalDateTime(v)
}

/**
 * 判断字段值是否真的变了，语义对齐后端的 `before != value`。
 *
 * 必须和它一致，否则「更新时间」会在前端显示成没变、后端其实记了一笔
 * （或者反过来），用户看到的和库里存的就分家了。
 * 只把 `undefined` 视同 `null`（都表示「这个字段还没有值」），其余按严格相等比。
 */
function sameFieldValue(a: unknown, b: unknown): boolean {
  const norm = (v: unknown) => (v === undefined ? null : v)
  const x = norm(a)
  const y = norm(b)
  if (Array.isArray(x) || Array.isArray(y)) {
    if (!Array.isArray(x) || !Array.isArray(y)) return false
    return x.length === y.length && x.every((v, i) => v === y[i])
  }
  return x === y
}

type SortBy = 'code' | 'updated_at' | 'created_at'

type Props = {
  requirementId: number
  tree: RequirementTree | null
  fields: FieldDef[]
  q: string
  page: number
  pageSize: number
  pageCaseIds: number[]
  /** 本页场景 id（按场景分页）；有则优先按场景白名单展示 */
  pageSceneIds?: number[]
  expandDepth: ExpandDepth
  sortBy?: SortBy
  sortOrder?: 'asc' | 'desc'
  filterFieldId?: number
  filterValues: string[]
  onSortChange: (sortBy: SortBy | undefined, sortOrder: 'asc' | 'desc' | undefined) => void
  onFilterChange: (fieldId: number | undefined, values: string[]) => void
  onReload: () => Promise<{ total: number; caseIds?: number[] } | void>
  onGoToPage: (page: number) => void
  onOpenFields: () => void
  onSelectionChange?: (sel: {
    sceneIds: number[]
    checkpointIds: number[]
    caseIds: number[]
  }) => void
  /** 从执行库跳转过来：定位并高亮这条用例（sceneId 用于展开所在场景） */
  focusCase?: {
    caseId: number
    sceneId?: number | null
    checkpointId?: number | null
    nonce: number
  } | null
  /** 高亮场景 / 验证点等非用例行 */
  focusRowKey?: {
    rowKey: string
    sceneId?: number | null
    checkpointId?: number | null
    nonce: number
  } | null
  onRevealInTable?: (opts: {
    sceneId: number
    checkpointId?: number
    caseId?: number
    rowKey?: string
  }) => void | Promise<void>
  /** 仅查看：禁止改单元格、批量操作等 */
  readOnly?: boolean
}

function cycleSort(
  currentBy: SortBy | undefined,
  currentOrder: 'asc' | 'desc' | undefined,
  nextBy: SortBy,
): { sortBy: SortBy | undefined; sortOrder: 'asc' | 'desc' | undefined } {
  if (currentBy !== nextBy) return { sortBy: nextBy, sortOrder: 'asc' }
  if (currentOrder === 'asc') return { sortBy: nextBy, sortOrder: 'desc' }
  return { sortBy: undefined, sortOrder: undefined }
}

function SortMarks({ active, order }: { active: boolean; order?: 'asc' | 'desc' }) {
  return (
    <span
      style={{
        display: 'inline-flex',
        flexDirection: 'column',
        marginLeft: 4,
        fontSize: 10,
        lineHeight: 1,
        verticalAlign: 'middle',
      }}
    >
      <CaretUpOutlined style={{ color: active && order === 'asc' ? '#1677ff' : '#bbb' }} />
      <CaretDownOutlined style={{ color: active && order === 'desc' ? '#1677ff' : '#bbb' }} />
    </span>
  )
}

function SelectFilterTitle({
  label,
  options,
  active,
  selected,
  onApply,
  onReset,
}: {
  label: string
  options: string[]
  active: boolean
  selected: string[]
  onApply: (values: string[]) => void
  onReset: () => void
}) {
  const [open, setOpen] = useState(false)
  const [draft, setDraft] = useState<string[]>(selected)

  useEffect(() => {
    if (open) setDraft(selected)
  }, [open, selected])

  return (
    <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4, whiteSpace: 'nowrap' }}>
      {label}
      <Dropdown
        trigger={['click']}
        open={open}
        onOpenChange={setOpen}
        popupRender={() => (
          <div
            style={{
              padding: 12,
              background: '#fff',
              borderRadius: 8,
              boxShadow: '0 6px 16px rgba(0,0,0,0.08)',
              minWidth: 180,
              maxWidth: 260,
            }}
            onClick={(e) => e.stopPropagation()}
          >
            {options.length === 0 ? (
              <Typography.Text type="secondary">暂无选项</Typography.Text>
            ) : (
              <Checkbox.Group
                style={{ display: 'flex', flexDirection: 'column', gap: 6, marginBottom: 12 }}
                options={options.map((o) => ({ label: o, value: o }))}
                value={draft}
                onChange={(v) => setDraft(v as string[])}
              />
            )}
            <Space>
              <Button
                size="small"
                onClick={() => {
                  onReset()
                  setDraft([])
                  setOpen(false)
                }}
              >
                重置
              </Button>
              <Button
                size="small"
                type="primary"
                disabled={options.length === 0 || draft.length === 0}
                onClick={() => {
                  onApply(draft)
                  setOpen(false)
                }}
              >
                确定
              </Button>
            </Space>
          </div>
        )}
      >
        <FilterOutlined
          style={{ color: active ? '#1677ff' : '#bbb', cursor: 'pointer' }}
          onClick={(e) => e.stopPropagation()}
        />
      </Dropdown>
    </span>
  )
}

async function copyText(text: string) {
  try {
    await navigator.clipboard.writeText(text ?? '')
    message.success('已复制')
  } catch {
    message.error('复制失败')
  }
}

/** 稳定身份的空 props，避免 antd 因对象换新而重算勾选框。 */
const CHECKBOX_PLAIN: { indeterminate: boolean } = { indeterminate: false }
const CHECKBOX_INDETERMINATE: { indeterminate: boolean } = { indeterminate: true }

// memo + 原生 title：此前每格都挂一个 antd Tooltip（rc-trigger 实例），
// 196 行 × 15 列 ≈ 2900 个触发器，是首屏渲染与虚拟滚动重建行的主要开销。
// 改为原生 title 提示后无需 Trigger 实例；props 全为原始值 + 稳定回调，
// 因此 memo 能真正拦住无关重渲染。
const CopyableCell = React.memo(function CopyableCell({
  text,
  editable,
  rowKey,
  fieldId,
  onEditCell,
  showCopy = true,
  multiline = false,
}: {
  text: string
  editable?: boolean
  /** 用例行 key（c-12），供编辑回调反解用例 id，避免传入行对象破坏 memo */
  rowKey?: string
  fieldId?: number
  onEditCell?: (rowKey: string, fieldId: number) => void
  showCopy?: boolean
  /** 文本字段：保留换行并完整展示（与 Excel 多行一致） */
  multiline?: boolean
}) {
  const clickable = !!editable && !!onEditCell && rowKey != null && fieldId != null
  const blank = !text
  return (
    <div
      className={`copyable-cell${clickable ? ' is-editable' : ''}${blank ? ' is-blank' : ''}`}
      style={{
        display: 'flex',
        alignItems: multiline ? 'flex-start' : 'center',
        gap: 6,
        minHeight: 22,
        // 可编辑格用 pointer（手型）而不是 text（工字），光标的形状本身就是「能点」的信号
        cursor: clickable ? 'pointer' : 'default',
      }}
      onClick={clickable ? () => onEditCell!(rowKey!, fieldId!) : undefined}
      // 文本被截断时，原生 title 让用户能看到完整内容；空格则提示可以填
      title={text || (clickable ? '单击填写' : undefined)}
    >
      <span
        style={
          multiline
            ? {
                flex: 1,
                whiteSpace: 'pre-wrap',
                wordBreak: 'break-word',
                lineHeight: 1.55,
                maxHeight: 220,
                overflow: 'auto',
              }
            : {
                flex: 1,
                overflow: 'hidden',
                textOverflow: 'ellipsis',
                whiteSpace: 'nowrap',
              }
        }
      >
        {text ||
          (clickable ? (
            <span className="cell-blank-hint">单击填写</span>
          ) : (
            <Typography.Text type="secondary"> </Typography.Text>
          ))}
      </span>
      {/* 铅笔只在悬停时浮现：一眼看清「这格能编辑」，又不给整屏加噪点 */}
      {clickable ? <EditOutlined className="edit-icon" title="单击编辑" /> : null}
      {showCopy && text ? (
        <CopyOutlined
          className="copy-icon"
          title="复制整格"
          style={{ color: '#1677ff', flexShrink: 0, marginTop: multiline ? 3 : 0 }}
          onClick={(e) => {
            e.stopPropagation()
            void copyText(text)
          }}
        />
      ) : null}
    </div>
  )
})

/**
 * 单/多选字段的「非编辑态」展示。
 *
 * 这里以前只渲染一行纯文本，空值时甚至只有一个空格 —— 于是：
 * 看不出这是下拉（没有箭头）、看不出能点（工字光标 + 无悬停反馈），
 * 用户唯一的结论就是「选不了」。现在把值渲染成标签、常显一个下拉箭头，
 * 空值给出「请选择 / 未设置选项」的占位文案，悬停再加一层高亮。
 */
const SelectCellDisplay = React.memo(function SelectCellDisplay({
  values,
  optionCount,
  editable,
  rowKey,
  fieldId,
  onEditCell,
}: {
  values: string[]
  optionCount: number
  editable?: boolean
  rowKey?: string
  fieldId?: number
  onEditCell?: (rowKey: string, fieldId: number) => void
}) {
  const clickable = !!editable && !!onEditCell && rowKey != null && fieldId != null
  const empty = values.length === 0
  const configured = optionCount > 0
  // 标签最多铺 3 个，其余折叠成 +N，避免撑高行
  const shown = values.slice(0, 3)
  const rest = values.length - shown.length
  const tip = !clickable
    ? undefined
    : configured
      ? '单击选择'
      : '单击查看：该字段还没有选项，可在「表头设置」里添加'
  return (
    <div
      className={`select-cell${clickable ? ' is-editable' : ''}${empty ? ' is-empty' : ''}`}
      title={tip}
      onClick={clickable ? () => onEditCell!(rowKey!, fieldId!) : undefined}
    >
      <span className="select-cell-values">
        {empty ? (
          <span className="select-cell-placeholder">
            {clickable ? (configured ? '请选择' : '未设置选项') : ''}
          </span>
        ) : (
          <>
            {shown.map((v) => (
              <span className="select-chip" key={v}>
                {v}
              </span>
            ))}
            {rest > 0 ? <span className="select-chip select-chip-more">+{rest}</span> : null}
          </>
        )}
      </span>
      {clickable ? <DownOutlined className="select-cell-caret" /> : null}
    </div>
  )
})

/**
 * 单/多选字段的编辑态。
 *
 * 这里叠了三件事，每一件都是踩出来的：
 *
 * 1. **进入编辑就展开下拉**（`open` 初始为 true）。此前只 autoFocus，结果是「点一下
 *    单元格 → 冒出一个闭合的空壳 → 还得再点一次箭头」，中间那步零反馈，体感像「没反应」。
 * 2. **值改成受控**（`current`），落库后编辑器里的显示要立刻跟上。
 * 3. **下拉底部给一个显式的「清空选择」**。单/多选都没有天然的取消方式：单选要悬停才
 *    露出叉，多选更是只能逐项回下拉里点掉。「取消选择」是一条正常操作，不该藏在悬停里。
 *
 * 选项池在这里**只读**：增删选项一律去「表头设置」。选项池是**全局共享**的，
 * 随手在某个单元格里新增会污染所有用例的下拉，而且删选项会连带清空别人的已填值 ——
 * 这种事必须在集中入口做、必须看得见影响面。字段一个选项都没有时，
 * 由 `notFoundContent` 负责把用户引导去表头设置。
 */
function SelectCellEditor({
  mode,
  options,
  value,
  notFoundContent,
  level,
  rowId,
  fieldId,
  onSave,
  onCancel,
}: {
  mode: 'single' | 'multi'
  options: string[]
  value: unknown
  notFoundContent?: React.ReactNode
  level: Row['level']
  rowId: number
  fieldId: number
  onSave: (
    level: Row['level'],
    id: number,
    fieldId: number,
    value: unknown,
    opts?: { keepOpen?: boolean },
  ) => void
  /** 收起下拉 / 失焦时退出编辑态 */
  onCancel: () => void
}) {
  const [open, setOpen] = useState(true)
  const [query, setQuery] = useState('')
  const [current, setCurrent] = useState<unknown>(value)
  const empty = options.length === 0
  const opts = options.map((o) => ({ value: o, label: o }))
  const hasValue =
    mode === 'single'
      ? typeof current === 'string' && current !== ''
      : Array.isArray(current) && current.length > 0

  const clearAll = () => {
    if (mode === 'single') {
      setCurrent(undefined)
      // 不给 keepOpen：清空单选是一次完整操作，连同编辑器一起收起
      onSave(level, rowId, fieldId, null)
      return
    }
    setCurrent([])
    onSave(level, rowId, fieldId, [], { keepOpen: true })
  }

  // 下拉底部：只在**确实有值**时出现，给「取消选择」一个一眼能看见的出口。
  const popupRender = (menu: React.ReactElement) => (
    <>
      {menu}
      {hasValue ? (
        <>
          <Divider style={{ margin: '4px 0' }} />
          <div className="select-clear-row">
            <Button
              type="link"
              size="small"
              style={{ padding: 0, height: 'auto' }}
              // 不阻止 mousedown，下拉会先因失焦收起来，这个按钮就永远点不到
              onMouseDown={(e) => {
                e.preventDefault()
                e.stopPropagation()
              }}
              onClick={clearAll}
            >
              <ClearOutlined /> 清空选择
            </Button>
          </div>
        </>
      ) : null}
    </>
  )

  if (mode === 'single') {
    return (
      <Select
        autoFocus
        allowClear
        style={{ width: '100%' }}
        placeholder="请选择"
        options={opts}
        value={typeof current === 'string' ? current : undefined}
        open={open}
        // 下拉一旦收起就退出编辑态，否则单元格会一直停在一个「闭合的下拉」上
        onDropdownVisibleChange={(o) => {
          setOpen(o)
          if (!o) onCancel()
        }}
        showSearch
        // 搜索匹配显示文本，而不是匹配 value
        optionFilterProp="label"
        searchValue={query}
        onSearch={setQuery}
        onSelect={() => setQuery('')}
        popupRender={popupRender}
        onChange={(v) => onSave(level, rowId, fieldId, v ?? null)}
        notFoundContent={notFoundContent}
        // 引导文案别被单元格宽度挤成两行
        popupMatchSelectWidth={empty ? false : undefined}
      />
    )
  }
  return (
    <Select
      mode="multiple"
      autoFocus
      // 单选一直有 allowClear，多选却没有 —— 于是「全不要了」只能逐个回下拉里点掉，
      // 值一多就成了体力活。既然支持多选，就得同样支持一次清空。
      allowClear
      style={{ width: '100%' }}
      placeholder="可多选"
      options={opts}
      value={Array.isArray(current) ? (current as string[]) : []}
      open={open}
      // 下拉开合是唯一的编辑态判据：收起即退出。
      // 这里不能用 onBlur —— open 是受控的，一旦在失焦时把 open 置为 false，
      // 单元格会停在一个「打不开的下拉」上，用户就卡住了。
      onDropdownVisibleChange={(o) => {
        setOpen(o)
        if (!o) onCancel()
      }}
      showSearch
      optionFilterProp="label"
      searchValue={query}
      onSearch={setQuery}
      onSelect={() => setQuery('')}
      popupRender={popupRender}
      // 多选每选一项都要落库，但不能把编辑器关掉，否则选一个就得重开一次。
      // 下拉里点「已选中」的那一项 = 取消该项，antd 原生就支持，不必额外做。
      onChange={(v) => {
        setCurrent(v)
        onSave(level, rowId, fieldId, v, { keepOpen: true })
      }}
      notFoundContent={notFoundContent}
      popupMatchSelectWidth={empty ? false : undefined}
    />
  )
}

// 与后端 ATTACHABLE_FIELD_KEYS 保持一致：只有「备注 / 测试数据」能挂截图
const ATTACHABLE_FIELD_KEYS = new Set(['remark', 'test_data'])
// 稳定空数组：让 memo 的 items 比较不会每次都因新数组而失效
const EMPTY_ATTACHMENTS: Attachment[] = []

/**
 * 单元格截图条：缩略图 + 上传入口（数量不限）。
 * 三种投递方式：点「＋」选文件、把图片拖进这一格、或 Ctrl+V 粘贴。
 * 点缩略图走 antd Image 的灯箱预览；删除按钮仅在可编辑（用例行）时出现。
 *
 * 这一层只管「展示 + 点击」。**拖拽落点与粘贴目标由外层 AttachableCell 负责** ——
 * 落点必须覆盖整个单元格，而不是只有这条窄窄的截图条。
 */
const AttachmentStrip = React.memo(function AttachmentStrip({
  entityId,
  fieldId,
  items,
  editable,
  onUpload,
  onRemove,
}: {
  entityId: number
  fieldId: number
  items: Attachment[]
  editable: boolean
  onUpload: (entityId: number, fieldId: number, files: FileList | File[]) => void
  onRemove: (entityId: number, fieldId: number, id: number) => void
}) {
  const inputRef = useRef<HTMLInputElement>(null)
  const has = items.length > 0
  if (!has && !editable) return null

  const pickFiles = () => inputRef.current?.click()

  return (
    <div className={`attach-zone${editable ? ' is-editable' : ''}${has ? '' : ' is-empty'}`}>
      <div className="attach-strip">
        {has ? (
          <Image.PreviewGroup>
            {items.map((a) => (
              <span key={a.id} className="attach-thumb" title={a.filename}>
                <Image
                  src={attachmentFileUrl(a.id)}
                  width={40}
                  height={40}
                  style={{ objectFit: 'cover', borderRadius: 4 }}
                />
                {editable ? (
                  <button
                    className="attach-thumb-del"
                    type="button"
                    title="删除截图"
                    onClick={(e) => {
                      e.stopPropagation()
                      onRemove(entityId, fieldId, a.id)
                    }}
                  >
                    <DeleteOutlined />
                  </button>
                ) : null}
              </span>
            ))}
          </Image.PreviewGroup>
        ) : null}
        {editable ? (
          <>
            {has ? (
              <button
                className="attach-add"
                type="button"
                title="添加截图（可多选）—— 也可以把图片直接拖进来，或按 Ctrl+V 粘贴"
                onClick={(e) => {
                  e.stopPropagation()
                  pickFiles()
                }}
              >
                <PlusOutlined />
              </button>
            ) : (
              // 空态直接写成一句话，把「能拖、能粘、能点」三件事讲清楚 —— 
              // 原来只有一个孤零零的「＋」，用户根本不知道还支持拖拽和粘贴。
              <button
                className="attach-empty-drop"
                type="button"
                title="点击选择图片，也可以拖入或按 Ctrl+V 粘贴"
                onClick={(e) => {
                  e.stopPropagation()
                  pickFiles()
                }}
              >
                <span className="attach-empty-main">
                  <PlusOutlined /> 添加截图
                </span>
                <span className="attach-empty-sub">拖入图片或按 Ctrl+V 粘贴</span>
              </button>
            )}
            <input
              ref={inputRef}
              type="file"
              accept="image/*"
              multiple
              hidden
              onChange={(e) => {
                const files = e.target.files
                if (files && files.length) onUpload(entityId, fieldId, files)
                // 清空 value，允许连续选择同一张图
                e.target.value = ''
              }}
            />
          </>
        ) : null}
      </div>
    </div>
  )
})

/**
 * 「可挂截图」的单元格：正文（备注 / 测试数据的文本或下拉）+ 截图条，
 * 并把两件**全局性**的事收拢到一层里 —— 拖入落点、粘贴目标。两个都是实际反馈出来的问题：
 *
 * 1. **落点太小**：拖拽原先只挂在截图条上，用户把图拖到单元格的文字部分毫无反应，
 *    可视觉上「这一格」明明就是落点。现在整格都是落点，拖上去整格高亮。
 * 2. **粘贴目标看不见**：Ctrl+V 原先只认一个隐藏的 ref，界面上零反馈，用户不知道会贴进
 *    哪一格。**贴错比贴不进去更糟。** 现在选中态 = 明确的外圈 + 角标，一眼可见。
 */
const AttachableCell = React.memo(function AttachableCell({
  entityId,
  fieldId,
  items,
  selected,
  onSelect,
  onUpload,
  onRemove,
  children,
}: {
  entityId: number
  fieldId: number
  items: Attachment[]
  selected: boolean
  onSelect: (entityId: number, fieldId: number) => void
  onUpload: (entityId: number, fieldId: number, files: FileList | File[]) => void
  onRemove: (entityId: number, fieldId: number, id: number) => void
  children: React.ReactNode
}) {
  const [dragOver, setDragOver] = useState(false)
  const select = () => onSelect(entityId, fieldId)

  return (
    <div
      className={`attach-cell${selected ? ' is-target' : ''}${dragOver ? ' is-dragover' : ''}`}
      // 整格可聚焦：键盘用户也能把它设为粘贴目标（focus 事件会从内部控件冒泡上来）
      tabIndex={0}
      onFocus={select}
      // 点一下就选中。点正文去编辑文字也是同一个动作，两者不冲突 ——
      // 「我现在在这格里操作」本来就包含「往这格里贴一张图」。
      onClick={select}
      onDragEnter={(e) => {
        e.preventDefault()
        if (!dragOver) setDragOver(true)
      }}
      onDragOver={(e) => {
        // 不 preventDefault 的话浏览器不会把这里当成合法落点，drop 永远不会触发
        e.preventDefault()
        e.stopPropagation()
        if (e.dataTransfer) e.dataTransfer.dropEffect = 'copy'
        if (!dragOver) setDragOver(true)
      }}
      onDragLeave={(e) => {
        // 在格子内部移动时也会触发 dragleave，只有真正离开整格才收起高亮
        if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setDragOver(false)
      }}
      onDrop={(e) => {
        e.preventDefault()
        e.stopPropagation()
        setDragOver(false)
        const files = e.dataTransfer?.files
        if (files && files.length) onUpload(entityId, fieldId, files)
      }}
    >
      {children}
      <AttachmentStrip
        entityId={entityId}
        fieldId={fieldId}
        items={items}
        editable
        onUpload={onUpload}
        onRemove={onRemove}
      />
      {selected && !dragOver ? (
        <span className="attach-target-chip">粘贴目标 · 可拖入或 Ctrl+V</span>
      ) : null}
      <span className="attach-drop-overlay">松开即可添加图片</span>
    </div>
  )
})

function colResizeProps(
  key: string,
  defaultWidth: number,
  widths: Record<string, number>,
  setWidths: React.Dispatch<React.SetStateAction<Record<string, number>>>,
) {
  return {
    width: widths[key] ?? defaultWidth,
    onHeaderCell: () => ({
      style: { cursor: 'col-resize', userSelect: 'none' as const },
      onMouseDown: (e: React.MouseEvent) => {
        e.preventDefault()
        const startX = e.clientX
        const startW = widths[key] ?? defaultWidth
        const onMove = (ev: MouseEvent) => {
          setWidths((prev) => ({ ...prev, [key]: Math.max(72, startW + ev.clientX - startX) }))
        }
        const onUp = () => {
          window.removeEventListener('mousemove', onMove)
          window.removeEventListener('mouseup', onUp)
        }
        window.addEventListener('mousemove', onMove)
        window.addEventListener('mouseup', onUp)
      },
    }),
  }
}

function InlineName({
  value,
  onSave,
  readOnly = false,
}: {
  value: string
  onSave: (name: string) => Promise<void>
  readOnly?: boolean
}) {
  const [editing, setEditing] = useState(false)
  const [draft, setDraft] = useState(value)
  useEffect(() => setDraft(value), [value])
  if (readOnly || !editing) {
    return (
      <span
        style={{ cursor: readOnly ? 'default' : 'text', flex: 1 }}
        onClick={
          readOnly
            ? undefined
            : (e) => {
                e.stopPropagation()
                setEditing(true)
              }
        }
        title={readOnly ? undefined : '单击编辑'}
      >
        {value}
      </span>
    )
  }
  return (
    <Input
      size="small"
      autoFocus
      style={{ width: '100%' }}
      value={draft}
      onChange={(e) => setDraft(e.target.value)}
      onClick={(e) => e.stopPropagation()}
      onPressEnter={() => {
        void (async () => {
          if (draft.trim() && draft.trim() !== value) await onSave(draft.trim())
          setEditing(false)
        })()
      }}
      onBlur={() => {
        void (async () => {
          if (draft.trim() && draft.trim() !== value) {
            try {
              await onSave(draft.trim())
            } catch {
              setDraft(value)
            }
          }
          setEditing(false)
        })()
      }}
    />
  )
}


function applyCascade(
  tree: RequirementTree,
  prev: React.Key[],
  record: Row,
  selected: boolean,
  pageCaseIds?: number[],
): React.Key[] {
  const set = new Set(prev.map(String))
  const add = (k: string) => set.add(k)
  const remove = (k: string) => set.delete(k)
  const op = selected ? add : remove
  const pageSet = pageCaseIds && pageCaseIds.length > 0 ? new Set(pageCaseIds) : null
  const caseOnPage = (id: number) => !pageSet || pageSet.has(id)

  if (record.level === 'scene') {
    op(`s-${record.id}`)
    const scene = tree.scenes.find((s) => s.id === record.id)
    for (const cp of scene?.checkpoints ?? []) {
      const visible = cp.cases.filter((c) => caseOnPage(c.id))
      // 分页时：本页无用例的非空验证点不联动；空验证点仍勾选
      if (pageSet && cp.cases.length > 0 && visible.length === 0) continue
      op(`cp-${cp.id}`)
      for (const c of visible) op(`c-${c.id}`)
    }
  } else if (record.level === 'checkpoint') {
    op(`cp-${record.id}`)
    const scene = tree.scenes.find((s) => s.id === record.parentSceneId)
    const cp = scene?.checkpoints.find((x) => x.id === record.id)
    for (const c of cp?.cases ?? []) {
      if (caseOnPage(c.id)) op(`c-${c.id}`)
    }
    if (!selected && scene) remove(`s-${scene.id}`)
  } else {
    op(`c-${record.id}`)
    if (!selected) {
      if (record.parentCheckpointId) remove(`cp-${record.parentCheckpointId}`)
      if (record.parentSceneId) remove(`s-${record.parentSceneId}`)
    }
  }
  return [...set]
}

export function CaseTable({
  requirementId,
  tree,
  fields,
  page,
  pageSize: _pageSize,
  pageCaseIds,
  pageSceneIds = [],
  expandDepth,
  sortBy,
  sortOrder,
  filterFieldId,
  filterValues,
  onSortChange,
  onFilterChange,
  onReload,
  onGoToPage,
  onOpenFields,
  onSelectionChange,
  focusCase,
  focusRowKey,
  onRevealInTable,
  readOnly = false,
}: Props) {
  const [valuesMap, setValuesMap] = useState<Record<string, Record<number, unknown>>>({})
  // saveValue 的身份必须稳定（多选会连着提交好几次），不能把 valuesMap 放进它的依赖里，
  // 于是用 ref 读「提交前的值」，用来判断这次是不是真改了。
  const valuesMapRef = useRef(valuesMap)
  /**
   * 刚存过的行 → 本地先推一个「更新时间」，key = `${level}:${id}`。
   *
   * 为什么要有它：存完字段值后这里只更新 valuesMap，不会重新拉整棵树，
   * 于是「更新时间」列会一直显示旧值 —— 前一秒刚改完，时间却没动，看着就像没生效。
   * 整树重取又太重（会连带刷侧边栏、翻页、列表，多选每勾一下就闪一次）。
   * 所以只补这一格：只要值真的变了（判据与后端一致）就本地记当前时刻。
   * 一旦树重新加载，这里整体丢弃，以服务端为准。
   */
  const [updatedAtMap, setUpdatedAtMap] = useState<Record<string, string>>({})
  const [editing, setEditing] = useState<{
    level: Row['level']
    id: number
    fieldId: number
  } | null>(null)
  const [collapsed, setCollapsed] = useState<Record<string, boolean>>({})
  // 从执行库跳转定位用例：展开目标场景（防手动折叠过）、滚动到行并闪烁高亮。
  // nonce 保证同一行再次跳转也能重新触发。

  const flashDomRow = useCallback((rowKey: string) => {
    const timer = setTimeout(() => {
      const el = document.querySelector(`[data-row-key="${rowKey}"]`)
      if (el instanceof HTMLElement) {
        el.scrollIntoView({ block: 'center', behavior: 'smooth' })
        el.classList.add('row-flash')
        setTimeout(() => el.classList.remove('row-flash'), 2400)
      }
    }, 350)
    return timer
  }, [])

  useEffect(() => {
    if (!focusCase) return
    if (focusCase.sceneId != null) {
      setCollapsed((prev) => ({ ...prev, [`s-${focusCase.sceneId}`]: false }))
    }
    if (focusCase.checkpointId != null) {
      setCollapsed((prev) => ({ ...prev, [`cp-${focusCase.checkpointId}`]: false }))
    }
    const timer = flashDomRow(`c-${focusCase.caseId}`)
    return () => clearTimeout(timer)
  }, [focusCase, flashDomRow])

  useEffect(() => {
    if (!focusRowKey) return
    if (focusRowKey.sceneId != null) {
      setCollapsed((prev) => ({ ...prev, [`s-${focusRowKey.sceneId}`]: false }))
    }
    if (focusRowKey.checkpointId != null) {
      setCollapsed((prev) => ({ ...prev, [`cp-${focusRowKey.checkpointId}`]: false }))
    }
    const timer = flashDomRow(focusRowKey.rowKey)
    return () => clearTimeout(timer)
  }, [focusRowKey, flashDomRow])

  const [colWidths, setColWidths] = useState<Record<string, number>>({})
  const [selectedKeys, setSelectedKeys] = useState<React.Key[]>([])
  const [batchFieldOpen, setBatchFieldOpen] = useState(false)
  const [dragKey, setDragKey] = useState<string | null>(null)
  const [scrollY, setScrollY] = useState(240)
  const bodyHostRef = useRef<HTMLDivElement>(null)
  // 截图附件：key = `${entityType}:${entityId}:${fieldId}`
  const [attachmentsMap, setAttachmentsMap] = useState<Record<string, Attachment[]>>({})

  useEffect(() => {
    const el = bodyHostRef.current
    if (!el) return
    const measure = () => {
      const thead = el.querySelector('.ant-table-thead') as HTMLElement | null
      const headH = thead?.offsetHeight || 39
      // scroll.y = 表体高度；只量「表格宿主」，不再猜工具条/新建按钮高度
      setScrollY(Math.max(160, el.clientHeight - headH))
    }
    measure()
    const ro = new ResizeObserver(() => measure())
    ro.observe(el)
    return () => ro.disconnect()
  }, [tree, fields.length])

  useEffect(() => {
    setCollapsed(buildCollapsedMap(tree, expandDepth))
  }, [expandDepth, tree])

  useEffect(() => {
    if (!tree) return
    const next: Record<string, Record<number, unknown>> = {}
    const pack = (level: string, id: number, values?: { fieldId: number; value: unknown }[]) => {
      next[`${level}:${id}`] = Object.fromEntries((values ?? []).map((v) => [v.fieldId, v.value]))
    }
    for (const s of tree.scenes) {
      pack('scene', s.id, s.values)
      for (const cp of s.checkpoints) {
        pack('checkpoint', cp.id, cp.values)
        for (const c of cp.cases) pack('case', c.id, c.values)
      }
    }
    valuesMapRef.current = next
    setValuesMap(next)
    // 树是权威版本：本地「刚推的更新时间」到此为止，避免和服务端长期分家。
    // 空表返回原引用，省掉一次无意义的整表重渲染。
    setUpdatedAtMap((prev) => (Object.keys(prev).length ? {} : prev))
  }, [tree])

  const pageSet = useMemo(() => new Set(pageCaseIds), [pageCaseIds])
  const pageSceneSet = useMemo(() => new Set(pageSceneIds), [pageSceneIds])

  useEffect(() => {
    setSelectedKeys([])
  }, [page, pageCaseIds, pageSceneIds])

  const rows: Row[] = useMemo(() => {
    if (!tree) return []
    const out: Row[] = []

    const pushCaseBranch = (
      s: (typeof tree.scenes)[0],
      cp: (typeof tree.scenes)[0]['checkpoints'][0],
      c: (typeof tree.scenes)[0]['checkpoints'][0]['cases'][0],
      seenScenes: Set<number>,
      seenCps: Set<number>,
    ) => {
      if (!seenScenes.has(s.id)) {
        seenScenes.add(s.id)
        out.push({
          key: `s-${s.id}`,
          level: 'scene',
          id: s.id,
          code: s.code,
          name: s.name,
          values: valuesMap[`scene:${s.id}`] ?? {},
          createdAt: s.createdAt,
          updatedAt: s.updatedAt,
          requirementName: s.requirementName,
        })
      }
      if (collapsed[`s-${s.id}`]) return
      if (!seenCps.has(cp.id)) {
        seenCps.add(cp.id)
        out.push({
          key: `cp-${cp.id}`,
          level: 'checkpoint',
          id: cp.id,
          name: cp.name,
          parentSceneId: s.id,
          values: valuesMap[`checkpoint:${cp.id}`] ?? {},
          createdAt: cp.createdAt,
          updatedAt: cp.updatedAt,
        })
      }
      if (collapsed[`cp-${cp.id}`]) return
      out.push({
        key: `c-${c.id}`,
        level: 'case',
        id: c.id,
        code: c.code,
        name: c.name,
        caseId: c.id,
        parentSceneId: s.id,
        parentCheckpointId: cp.id,
        values: valuesMap[`case:${c.id}`] ?? {},
        createdAt: c.createdAt,
        updatedAt: c.updatedAt,
      })
    }

    // 有排序时：按本页用例 API 顺序铺行（case-centric）
    if (sortBy && pageCaseIds.length > 0) {
      const seenScenes = new Set<number>()
      const seenCps = new Set<number>()
      for (const caseId of pageCaseIds) {
        let found = false
        for (const s of tree.scenes) {
          for (const cp of s.checkpoints) {
            const c = cp.cases.find((x) => x.id === caseId)
            if (!c) continue
            pushCaseBranch(s, cp, c, seenScenes, seenCps)
            found = true
            break
          }
          if (found) break
        }
      }
      return out
    }

    const treeHasCases = tree.scenes.some((s) =>
      s.checkpoints.some((cp) => cp.cases.length > 0),
    )
    const hasScenePage = pageSceneIds.length > 0
    // 列表 API 已返回本页；空数组且树里有用例 = 筛/搜无命中（无场景页）
    if (!hasScenePage && pageCaseIds.length === 0 && treeHasCases) {
      return out
    }

    // 按场景分页：只展示 pageSceneIds；用例用 pageCaseIds 过滤（无筛时 API 已给本页全部用例）
    if (hasScenePage) {
      for (const s of tree.scenes) {
        if (!pageSceneSet.has(s.id)) continue
        const cps: {
          cp: (typeof tree.scenes)[0]['checkpoints'][0]
          cases: (typeof tree.scenes)[0]['checkpoints'][0]['cases']
        }[] = []
        for (const cp of s.checkpoints) {
          const cases =
            pageCaseIds.length > 0
              ? cp.cases.filter((c) => pageSet.has(c.id))
              : cp.cases.filter(() => false)
          const emptyCp = cp.cases.length === 0
          // 无筛排时 pageCaseIds 含本页全部用例；空验证点仍展示
          if (pageCaseIds.length > 0 && cases.length === 0 && !emptyCp) continue
          if (pageCaseIds.length === 0 && !emptyCp) continue
          cps.push({ cp, cases: pageCaseIds.length > 0 ? cases : [] })
        }

        out.push({
          key: `s-${s.id}`,
          level: 'scene',
          id: s.id,
          code: s.code,
          name: s.name,
          values: valuesMap[`scene:${s.id}`] ?? {},
          createdAt: s.createdAt,
          updatedAt: s.updatedAt,
          requirementName: s.requirementName,
        })
        if (collapsed[`s-${s.id}`]) continue
        for (const { cp, cases } of cps) {
          out.push({
            key: `cp-${cp.id}`,
            level: 'checkpoint',
            id: cp.id,
            name: cp.name,
            parentSceneId: s.id,
            values: valuesMap[`checkpoint:${cp.id}`] ?? {},
            createdAt: cp.createdAt,
            updatedAt: cp.updatedAt,
          })
          if (collapsed[`cp-${cp.id}`]) continue
          for (const c of cases) {
            out.push({
              key: `c-${c.id}`,
              level: 'case',
              id: c.id,
              code: c.code,
              name: c.name,
              caseId: c.id,
              parentSceneId: s.id,
              parentCheckpointId: cp.id,
              values: valuesMap[`case:${c.id}`] ?? {},
              createdAt: c.createdAt,
              updatedAt: c.updatedAt,
            })
          }
        }
      }
      return out
    }

    // 兼容旧：无 pageSceneIds 时按用例范围推场景
    let rangeStart = 0
    let rangeEnd = tree.scenes.length - 1
    if (pageCaseIds.length > 0) {
      const idxs: number[] = []
      let firstCaseSceneIdx = -1
      let lastCaseSceneIdx = -1
      tree.scenes.forEach((s, i) => {
        const hasAnyCase = s.checkpoints.some((cp) => cp.cases.length > 0)
        if (hasAnyCase) {
          if (firstCaseSceneIdx < 0) firstCaseSceneIdx = i
          lastCaseSceneIdx = i
        }
        if (s.checkpoints.some((cp) => cp.cases.some((c) => pageSet.has(c.id)))) idxs.push(i)
      })
      if (idxs.length > 0) {
        rangeStart = idxs[0]
        rangeEnd = idxs[idxs.length - 1]
        if (firstCaseSceneIdx >= 0 && rangeStart <= firstCaseSceneIdx) rangeStart = 0
        if (lastCaseSceneIdx >= 0 && rangeEnd >= lastCaseSceneIdx) rangeEnd = tree.scenes.length - 1
      }
    }

    tree.scenes.forEach((s, si) => {
      if (pageCaseIds.length > 0 && (si < rangeStart || si > rangeEnd)) return

      const cps: {
        cp: (typeof tree.scenes)[0]['checkpoints'][0]
        cases: (typeof tree.scenes)[0]['checkpoints'][0]['cases']
      }[] = []
      for (const cp of s.checkpoints) {
        const cases =
          pageCaseIds.length > 0 ? cp.cases.filter((c) => pageSet.has(c.id)) : []
        const emptyCp = cp.cases.length === 0
        if (pageCaseIds.length > 0 && cases.length === 0 && !emptyCp) continue
        cps.push({ cp, cases })
      }

      out.push({
        key: `s-${s.id}`,
        level: 'scene',
        id: s.id,
        code: s.code,
        name: s.name,
        values: valuesMap[`scene:${s.id}`] ?? {},
        createdAt: s.createdAt,
        updatedAt: s.updatedAt,
        requirementName: s.requirementName,
      })
      if (collapsed[`s-${s.id}`]) return
      for (const { cp, cases } of cps) {
        out.push({
          key: `cp-${cp.id}`,
          level: 'checkpoint',
          id: cp.id,
          name: cp.name,
          parentSceneId: s.id,
          values: valuesMap[`checkpoint:${cp.id}`] ?? {},
          createdAt: cp.createdAt,
          updatedAt: cp.updatedAt,
        })
        if (collapsed[`cp-${cp.id}`]) continue
        for (const c of cases) {
          out.push({
            key: `c-${c.id}`,
            level: 'case',
            id: c.id,
            code: c.code,
            name: c.name,
            caseId: c.id,
            parentSceneId: s.id,
            parentCheckpointId: cp.id,
            values: valuesMap[`case:${c.id}`] ?? {},
            createdAt: c.createdAt,
            updatedAt: c.updatedAt,
          })
        }
      }
    })
    return out
  }, [tree, valuesMap, collapsed, pageSet, pageSceneSet, sortBy, pageCaseIds, pageSceneIds])

  const selectedKeySet = useMemo(() => new Set(selectedKeys.map(String)), [selectedKeys])

  // 「父级半选」判定。原实现在 getCheckboxProps 里对每一行都重建一次 Set 并全量扫描
  // rows，复杂度 O(n²)（本页 196 行 ≈ 196 个 Set + 7.7 万次比较），是勾选卡顿的来源。
  // 改为一次遍历预计算：父子关系建表 + 单趟统计。
  const checkboxPropsMap = useMemo(() => {
    const childrenOf = new Map<string, string[]>()
    const add = (parentKey: string, childKey: string) => {
      const list = childrenOf.get(parentKey)
      if (list) list.push(childKey)
      else childrenOf.set(parentKey, [childKey])
    }
    for (const r of rows) {
      if (r.level === 'case') {
        if (r.parentSceneId != null) add(`s-${r.parentSceneId}`, r.key)
        if (r.parentCheckpointId != null) add(`cp-${r.parentCheckpointId}`, r.key)
      } else if (r.level === 'checkpoint' && r.parentSceneId != null) {
        add(`s-${r.parentSceneId}`, r.key)
      }
    }
    const map = new Map<string, { indeterminate: boolean }>()
    for (const r of rows) {
      if (r.level === 'case') {
        map.set(r.key, CHECKBOX_PLAIN)
        continue
      }
      const childKeys = childrenOf.get(r.key)
      if (!childKeys?.length) {
        map.set(r.key, CHECKBOX_PLAIN)
        continue
      }
      let hit = 0
      for (const k of childKeys) if (selectedKeySet.has(k)) hit++
      const parentChecked = selectedKeySet.has(String(r.key))
      map.set(r.key, !parentChecked && hit > 0 && hit < childKeys.length ? CHECKBOX_INDETERMINATE : CHECKBOX_PLAIN)
    }
    return map
  }, [rows, selectedKeySet])

  // CopyableCell 走 React.memo，回调必须是稳定引用，否则每格都会重渲染。
  // 用例行 key 形如 c-12，直接反解用例 id，回调无需依赖 rows / editing，可长期稳定。
  const startEditCell = useCallback((rowKey: string, fieldId: number) => {
    const id = Number(rowKey.slice(rowKey.indexOf('-') + 1))
    if (!Number.isFinite(id)) return
    setEditing({ level: 'case', id, fieldId })
  }, [])

  // 「Ctrl+V 粘贴图片」得知道贴到哪一格。**点击 / 聚焦**某个可上传单元格即把它设为目标，
  // 再由下面那一个 document 级 paste 监听统一处理 —— 每格各挂一个监听器会白搭几百个。
  //
  // 同时维护 state（驱动选中样式）与 ref（供 paste 监听读取，避免闭包拿到旧值）。
  // 以前只有 ref：粘贴目标在界面上完全不可见，用户不知道图会落进哪一格。
  const [attachTarget, setAttachTarget] = useState<{ entityId: number; fieldId: number } | null>(
    null,
  )
  const attachTargetRef = useRef<{ entityId: number; fieldId: number } | null>(null)
  const markAttachTarget = useCallback((entityId: number, fieldId: number) => {
    attachTargetRef.current = { entityId, fieldId }
    setAttachTarget((prev) =>
      prev && prev.entityId === entityId && prev.fieldId === fieldId ? prev : { entityId, fieldId },
    )
  }, [])

  // 附件：本页用例的截图一次性取回（只问「备注 / 测试数据」两个字段），
  // 避免 196 行 × 2 列逐个请求。依赖用字符串 key，防止数组身份变化导致重复请求。
  const pageCaseIdKey = pageCaseIds.join(',')
  useEffect(() => {
    const ids = pageCaseIdKey ? pageCaseIdKey.split(',').map(Number) : []
    if (!ids.length) {
      setAttachmentsMap({})
      return
    }
    let cancelled = false
    api
      .queryAttachments({
        entityType: 'case',
        entityIds: ids,
        fieldKeys: [...ATTACHABLE_FIELD_KEYS],
      })
      .then((list) => {
        if (cancelled) return
        const next: Record<string, Attachment[]> = {}
        for (const a of list) {
          const k = `${a.entityType}:${a.entityId}:${a.fieldId}`
          const bucket = next[k]
          if (bucket) bucket.push(a)
          else next[k] = [a]
        }
        setAttachmentsMap(next)
      })
      .catch(() => {
        // 附件是增强信息，取不到不应影响用例表格本身
        if (!cancelled) setAttachmentsMap({})
      })
    return () => {
      cancelled = true
    }
  }, [pageCaseIdKey])

  const uploadAttachments = useCallback(
    (entityId: number, fieldId: number, files: FileList | File[]) => {
      const key = `case:${entityId}:${fieldId}`
      void (async () => {
        for (const file of Array.from(files)) {
          if (!file.type.startsWith('image/')) {
            message.error(`「${file.name}」不是图片，已跳过`)
            continue
          }
          try {
            const created = await api.uploadAttachment('case', entityId, fieldId, file)
            setAttachmentsMap((prev) => ({
              ...prev,
              [key]: [...(prev[key] ?? []), created],
            }))
          } catch (err) {
            message.error(err instanceof Error ? err.message : '截图上传失败')
          }
        }
      })()
    },
    [],
  )

  const removeAttachment = useCallback((entityId: number, fieldId: number, id: number) => {
    const key = `case:${entityId}:${fieldId}`
    void (async () => {
      try {
        await api.deleteAttachment(id)
        setAttachmentsMap((prev) => ({
          ...prev,
          [key]: (prev[key] ?? []).filter((a) => a.id !== id),
        }))
      } catch (err) {
        message.error(err instanceof Error ? err.message : '删除截图失败')
      }
    })()
  }, [])

  // 附件是「全格投递」的：拖进来、粘进来都算。
  useEffect(() => {
    // 图片被拖到页面空白处时，浏览器默认会直接导航到那张图 —— 整页跳走、未保存的编辑全丢。
    // 这里全局吞掉默认行为，真正的落点处理在各单元格自己的 drop 上。
    const blockDefault = (e: DragEvent) => e.preventDefault()
    const onPaste = (e: ClipboardEvent) => {
      const files = Array.from(e.clipboardData?.files ?? []).filter((f) =>
        f.type.startsWith('image/'),
      )
      // 剪贴板里没有图片 → 这是一次普通文本粘贴，别碰
      if (!files.length) return
      const el = document.activeElement as HTMLElement | null
      const target = attachTargetRef.current
      // 焦点落在「可挂图单元格」内部 → 这正是「选中该格后粘贴」最常见的姿势：
      // 点一下备注格就进了文本编辑态，此时 Ctrl+V 贴图必须贴给这一格，
      // 而不是被下面那条「焦点在输入框里就别抢」的规则挡掉。
      if (target && el && typeof el.closest === 'function' && el.closest('.attach-cell')) {
        e.preventDefault()
        uploadAttachments(target.entityId, target.fieldId, files)
        return
      }
      // 焦点在普通输入框里 → 用户是在往正文里粘东西，交给浏览器默认行为
      if (el && (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA' || el.isContentEditable)) return
      if (!target) {
        // 以前这里是静默 return：用户按了 Ctrl+V，界面毫无反应，只能靠猜。
        // 既然剪贴板里确实有图，就把「先选格子」这一步明确讲出来。
        message.info('粘贴到哪一格？先点一下「备注 / 测试数据」单元格，再按 Ctrl+V')
        return
      }
      e.preventDefault()
      uploadAttachments(target.entityId, target.fieldId, files)
    }
    // Esc 取消「粘贴目标」选中态 —— 否则高亮会一直留在某一格上，用户不知道它还生效
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && attachTargetRef.current) {
        attachTargetRef.current = null
        setAttachTarget(null)
      }
    }
    document.addEventListener('dragover', blockDefault)
    document.addEventListener('drop', blockDefault)
    document.addEventListener('paste', onPaste)
    document.addEventListener('keydown', onKeyDown)
    return () => {
      document.removeEventListener('dragover', blockDefault)
      document.removeEventListener('drop', blockDefault)
      document.removeEventListener('paste', onPaste)
      document.removeEventListener('keydown', onKeyDown)
    }
  }, [uploadAttachments])

  // 稳定引用：要传给 SelectCellEditor（多选会连续提交多次），身份一变就白重渲染
  const saveValue = useCallback(
    async (
      level: Row['level'],
      id: number,
      fieldId: number,
      value: unknown,
      opts?: { keepOpen?: boolean },
    ) => {
      try {
        await api.putNodeValues(level, id, [{ fieldId, value }])
        const mapKey = `${level}:${id}`
        // 提交前的值：后端只在「真变了」的时候才刷更新时间，前端要跟上同一个判据
        const changed = !sameFieldValue(valuesMapRef.current[mapKey]?.[fieldId], value)
        const nextRow = { ...(valuesMapRef.current[mapKey] ?? {}), [fieldId]: value }
        const nextMap = { ...valuesMapRef.current, [mapKey]: nextRow }
        valuesMapRef.current = nextMap
        setValuesMap(nextMap)
        if (changed) {
          setUpdatedAtMap((prev) => ({ ...prev, [mapKey]: new Date().toISOString() }))
        }
        // 多选场景要连着点好几项，不能选一次就退出编辑态
        if (!opts?.keepOpen) setEditing(null)
      } catch (e) {
        message.error(e instanceof Error ? e.message : '保存失败')
      }
    },
    [],
  )

  const renameRow = async (row: Row, name: string) => {
    try {
      if (row.level === 'scene') await api.patchScene(row.id, name)
      else if (row.level === 'checkpoint') await api.patchCheckpoint(row.id, name)
      else await api.patchCase(row.id, name)
      message.success('已更新')
      onReload()
    } catch (e) {
      message.error(e instanceof Error ? e.message : '重命名失败')
      throw e
    }
  }

  const promptCreate = (
    title: string,
    onOk: (name: string) => Promise<number | void>,
    opts?: {
      reveal?: 'top' | 'case' | 'checkpoint'
      sceneId?: number
      checkpointId?: number
      parentSceneId?: number
    },
  ) => {
    let name = ''
    Modal.confirm({
      title,
      content: <Input placeholder="名称" autoFocus onChange={(e) => { name = e.target.value }} />,
      onOk: async () => {
        const trimmed = name.trim()
        if (!trimmed) {
          message.warning('请输入名称')
          throw new Error('请输入名称')
        }
        try {
          const createdId = await onOk(trimmed)
          await onReload()
        if (opts?.reveal === 'top') {
          if (page !== 1) onGoToPage(1)
          return
        }
        if (opts?.reveal === 'checkpoint' && typeof createdId === 'number' && opts.sceneId != null) {
          if (onRevealInTable) {
            await onRevealInTable({
              sceneId: opts.sceneId,
              rowKey: `cp-${createdId}`,
              checkpointId: createdId,
            })
          }
          return
        }
        if (opts?.reveal === 'case' && typeof createdId === 'number' && opts.sceneId != null) {
          if (onRevealInTable) {
            await onRevealInTable({
              sceneId: opts.sceneId,
              checkpointId: opts.checkpointId,
              caseId: createdId,
            })
          }
        }
        } catch (e) {
          message.error(e instanceof Error ? e.message : '操作失败')
          throw e
        }
      },
    })
  }

  const deleteRow = (row: Row) => {
    const label = row.level === 'scene' ? '场景' : row.level === 'checkpoint' ? '验证点' : '用例'
    Modal.confirm({
      title: `删除${label}「${row.name}」？`,
      okType: 'danger',
      onOk: async () => {
        try {
          if (row.level === 'scene') await api.deleteScene(row.id)
          else if (row.level === 'checkpoint') await api.deleteCheckpoint(row.id)
          else await api.deleteCase(row.id)
          message.success('已删除')
          onReload()
        } catch (e) {
          message.error(e instanceof Error ? e.message : '删除失败')
        }
      },
    })
  }

  const menuItems = (row: Row) => {
    if (row.level === 'scene') {
      return [
        {
          key: 'add-cp',
          icon: <PlusOutlined />,
          label: '添加验证点',
          onClick: () =>
            promptCreate('新建验证点', async (n) => {
              const cp = await api.createCheckpoint(row.id, n)
              message.success(`已创建验证点「${cp.name}」`)
              return cp.id
            }, { reveal: 'checkpoint', sceneId: row.id }),
        },
        {
          key: 'dup',
          icon: <CopyOutlined />,
          label: '复制场景',
          onClick: async () => {
            await api.duplicateScene(row.id)
            message.success('已复制场景')
            await onReload()
            if (page !== 1) onGoToPage(1)
          },
        },
        {
          key: 'del',
          icon: <DeleteOutlined />,
          danger: true,
          label: '删除场景',
          onClick: () => deleteRow(row),
        },
      ]
    }
    if (row.level === 'checkpoint') {
      return [
        {
          key: 'add-case',
          icon: <PlusOutlined />,
          label: '添加用例',
          onClick: () =>
            promptCreate('新建用例', async (n) => {
              const created = await api.createCase(row.id, n)
              message.success(
                `已创建用例 ${created.code ?? ''}「${created.name}」`,
              )
              return created.id
            }, {
              reveal: 'case',
              sceneId: row.parentSceneId ?? undefined,
              checkpointId: row.id,
            }),
        },
        {
          key: 'dup',
          icon: <CopyOutlined />,
          label: '复制验证点',
          onClick: async () => {
            await api.duplicateCheckpoint(row.id)
            message.success('已复制验证点')
            onReload()
          },
        },
        {
          key: 'del',
          icon: <DeleteOutlined />,
          danger: true,
          label: '删除验证点',
          onClick: () => deleteRow(row),
        },
      ]
    }
    return [
      {
        key: 'dup',
        icon: <CopyOutlined />,
        label: '复制用例',
        onClick: async () => {
          await api.duplicateCase(row.id)
          message.success('已复制用例')
          onReload()
        },
      },
      {
        key: 'del',
        icon: <DeleteOutlined />,
        danger: true,
        label: '删除用例',
        onClick: () => deleteRow(row),
      },
    ]
  }

  const reorderAfterDrop = async (targetKey: string) => {
    if (!tree || !dragKey || dragKey === targetKey) {
      setDragKey(null)
      return
    }
    const drag = rows.find((r) => r.key === dragKey)
    const target = rows.find((r) => r.key === targetKey)
    if (!drag || !target || drag.level !== target.level) {
      setDragKey(null)
      message.warning('仅支持同级在需求内拖拽排序')
      return
    }
    try {
      if (drag.level === 'scene') {
        const ids = tree.scenes.map((s) => s.id)
        const from = ids.indexOf(drag.id)
        const to = ids.indexOf(target.id)
        const next = [...ids]
        next.splice(from, 1)
        next.splice(to, 0, drag.id)
        await api.orderScenes(
          requirementId,
          next.map((id, sort) => ({ id, sort })),
        )
      } else if (drag.level === 'checkpoint') {
        const sceneId = target.parentSceneId!
        const scene = tree.scenes.find((s) => s.id === sceneId)
        if (!scene) return
        const ids = scene.checkpoints.map((c) => c.id)
        const from = ids.indexOf(drag.id)
        const to = ids.indexOf(target.id)
        if (from < 0 || to < 0) {
          message.warning('跨场景拖拽请拖到目标场景下的验证点行')
          setDragKey(null)
          return
        }
        const next = [...ids]
        next.splice(from, 1)
        next.splice(to, 0, drag.id)
        await api.orderCheckpoints(
          sceneId,
          next.map((id, sort) => ({ id, sort, sceneId })),
        )
      } else {
        const checkpointId = target.parentCheckpointId!
        const scene = tree.scenes.find((s) => s.id === target.parentSceneId)
        const cp = scene?.checkpoints.find((c) => c.id === checkpointId)
        if (!cp) return
        const ids = cp.cases.map((c) => c.id)
        const from = ids.indexOf(drag.id)
        const to = ids.indexOf(target.id)
        if (from < 0 || to < 0) {
          message.warning('跨验证点拖拽暂请在同一验证点内排序')
          setDragKey(null)
          return
        }
        const next = [...ids]
        next.splice(from, 1)
        next.splice(to, 0, drag.id)
        await api.orderCases(
          checkpointId,
          next.map((id, sort) => ({ id, sort, checkpointId })),
        )
      }
      message.success('已更新顺序')
      onReload()
    } catch (e) {
      message.error(e instanceof Error ? e.message : '排序失败')
    } finally {
      setDragKey(null)
    }
  }

  const selectedCaseIds = useMemo(
    () =>
      selectedKeys
        .map(String)
        .filter((k) => k.startsWith('c-'))
        .map((k) => Number(k.slice(2))),
    [selectedKeys],
  )
  const selectedCaseCount = selectedCaseIds.length
  const selectedNodeCount = selectedKeys.length

  useEffect(() => {
    if (!onSelectionChange) return
    const sceneIds: number[] = []
    const checkpointIds: number[] = []
    const caseIds: number[] = []
    for (const k of selectedKeys.map(String)) {
      if (k.startsWith('s-')) sceneIds.push(Number(k.slice(2)))
      else if (k.startsWith('cp-')) checkpointIds.push(Number(k.slice(3)))
      else if (k.startsWith('c-')) caseIds.push(Number(k.slice(2)))
    }
    onSelectionChange({ sceneIds, checkpointIds, caseIds })
  }, [selectedKeys, onSelectionChange])

  const batchDelete = () => {
    if (!selectedNodeCount) return
    const sceneIds: number[] = []
    const checkpointIds: number[] = []
    const caseIds: number[] = []
    for (const k of selectedKeys.map(String)) {
      if (k.startsWith('s-')) sceneIds.push(Number(k.slice(2)))
      else if (k.startsWith('cp-')) checkpointIds.push(Number(k.slice(3)))
      else if (k.startsWith('c-')) caseIds.push(Number(k.slice(2)))
    }
    const title =
      selectedCaseCount > 0
        ? `删除所选？将删除勾选节点（其中用例 ${selectedCaseCount} 条）。仅删除明确勾选的节点，不会推断父级。`
        : `删除所选空场景/验证点（${selectedNodeCount}）？仅删除明确勾选的节点。`
    Modal.confirm({
      title,
      okType: 'danger',
      onOk: async () => {
        try {
          await api.batchRecycle({ sceneIds, checkpointIds, caseIds })
          setSelectedKeys([])
          message.success('已删除并重编号')
          onReload()
        } catch (e) {
          message.error(e instanceof Error ? e.message : '删除失败')
        }
      },
    })
  }

  const codeCol = colResizeProps('code', 110, colWidths, setColWidths)
  const nameCol = colResizeProps('name', 300, colWidths, setColWidths)

  const applySortClick = (key: SortBy) => {
    const next = cycleSort(sortBy, sortOrder, key)
    onSortChange(next.sortBy, next.sortOrder)
  }

  const fieldColumns: ColumnsType<Row> = fields.map((f) => {
    const isSingle = f.type === 'single' || f.type === 'single_select'
    const isMulti = f.type === 'multi' || f.type === 'multi_select'
    const isSelect = isSingle || isMulti
    const isSystem = f.type === 'system_datetime'
    const isText = f.type === 'text' || (!isSingle && !isMulti && !isSystem)
    const resize = colResizeProps(`f-${f.id}`, isSystem ? 178 : isText ? 220 : 160, colWidths, setColWidths)
    const sortableKey: SortBy | null =
      f.key === 'updated_at' || f.key === 'created_at' ? f.key : null
    const options = ((f.options as string[] | null) ?? []).filter(Boolean)

    let title: React.ReactNode = f.name
    if (sortableKey) {
      title = (
        <span
          style={{ cursor: 'pointer', userSelect: 'none', whiteSpace: 'nowrap' }}
          onClick={(e) => {
            e.stopPropagation()
            applySortClick(sortableKey)
          }}
        >
          {f.name}
          <SortMarks active={sortBy === sortableKey} order={sortOrder} />
        </span>
      )
    } else if (isSelect) {
      title = (
        <SelectFilterTitle
          label={f.name}
          options={options}
          active={filterFieldId === f.id}
          selected={filterFieldId === f.id ? filterValues : []}
          onApply={(vals) => onFilterChange(f.id, vals)}
          onReset={() => onFilterChange(undefined, [])}
        />
      )
    }

    return {
      title,
      dataIndex: ['values', f.id],
      ...resize,
      render: (_: unknown, row) => {
        if (isSystem) {
          // 创建时间永远是行自己的；更新时间优先用「本地刚推的」，
          // 这样改完字段值不必整页刷新，时间也会当场动起来
          const ts =
            f.key === 'created_at'
              ? row.createdAt
              : (updatedAtMap[`${row.level}:${row.id}`] ?? row.updatedAt)
          return <Typography.Text type="secondary">{formatDateTime(ts)}</Typography.Text>
        }
        const raw = row.values?.[f.id]
        const val = Array.isArray(raw) ? raw.join(', ') : String(raw ?? '')
        const isEdit =
          row.level === 'case' &&
          editing?.level === row.level &&
          editing.id === row.id &&
          editing.fieldId === f.id
        // 选项只在「表头设置」里配置（用例侧不临时加选项），所以字段还没配选项时
        // 下拉是个死胡同：只有一句「暂无数据」，用户不知道下一步该做什么。
        // 这里把空状态换成可点击的引导，把用户直接送去表头设置。
        // （交给 SelectCellEditor 作为 notFoundContent 渲染）
        const noOptionGuide =
          options.length === 0 ? (
            <div className="select-no-option">
              <Typography.Text type="secondary">该字段暂无选项</Typography.Text>
              <Button
                type="link"
                size="small"
                style={{ padding: 0, height: 'auto' }}
                // 不阻止 mousedown，下拉会先因失焦收起来，这个按钮就永远点不到
                onMouseDown={(e) => {
                  e.preventDefault()
                  e.stopPropagation()
                }}
                onClick={(e) => {
                  e.stopPropagation()
                  setEditing(null)
                  onOpenFields()
                }}
              >
                去「表头设置」添加
              </Button>
            </div>
          ) : undefined
        // 正文。**先算出 body，再决定要不要套附件外壳** —— 顺序很关键，见下方说明。
        let body: React.ReactNode
        if (isEdit && isSelect) {
          body = (
            <SelectCellEditor
              mode={isMulti ? 'multi' : 'single'}
              options={options}
              value={raw}
              notFoundContent={noOptionGuide}
              level={row.level}
              rowId={row.id}
              fieldId={f.id}
              onSave={saveValue}
              onCancel={() => setEditing(null)}
            />
          )
        } else if (isEdit) {
          body = (
            <Input.TextArea
              autoFocus
              autoSize={{ minRows: 2, maxRows: 16 }}
              style={{ width: '100%', margin: 0, whiteSpace: 'pre-wrap' }}
              defaultValue={val}
              onClick={(e) => e.stopPropagation()}
              onBlur={(e) => void saveValue(row.level, row.id, f.id, e.target.value)}
              onPressEnter={(e) => {
                // Ctrl/⌘+Enter 保存；单独 Enter 换行
                if (e.ctrlKey || e.metaKey) {
                  e.preventDefault()
                  void saveValue(row.level, row.id, f.id, (e.target as HTMLTextAreaElement).value)
                }
              }}
            />
          )
        } else if (isSelect) {
          // 单/多选走「标签 + 常显箭头」展示，让「这里是下拉」一眼可见
          body = (
            <SelectCellDisplay
              values={Array.isArray(raw) ? raw.map(String) : raw ? [String(raw)] : []}
              optionCount={options.length}
              editable={row.level === 'case' && !readOnly}
              rowKey={row.key}
              fieldId={f.id}
              onEditCell={startEditCell}
            />
          )
        } else {
          // 其余文本字段走可编辑单元格（悬停浮出铅笔图标）
          body = (
            <CopyableCell
              text={val}
              editable={row.level === 'case' && !readOnly}
              multiline={isText}
              rowKey={row.key}
              fieldId={f.id}
              onEditCell={startEditCell}
            />
          )
        }
        // 备注 / 测试数据额外挂截图。只对用例行渲染：场景/验证点的 id 与用例 id
        // 属于不同表，混用 'case:<id>' 作为 key 会和同号用例的附件撞车。
        //
        // ⚠️ 附件外壳必须包住**编辑态**的正文。点一下备注格 = 进入文本编辑态；
        //    若此时把截图条一起卸载掉，用户就既看不到「这格已选中」、也点不到
        //    「添加截图」—— 而他此刻恰恰是想往这里贴图。之前就是这样丢的。
        if (row.level !== 'case' || !ATTACHABLE_FIELD_KEYS.has(f.key)) return body
        return (
          <AttachableCell
            entityId={row.id}
            fieldId={f.id}
            items={attachmentsMap[`case:${row.id}:${f.id}`] ?? EMPTY_ATTACHMENTS}
            // 选中态由点击/聚焦驱动（不跟随鼠标悬停）—— 跟随悬停会让高亮在网格上乱跳，
            // 反而看不出「按 Ctrl+V 会贴到哪」。点击/聚焦是一次明确的表态，高亮才立得住。
            selected={
              attachTarget?.entityId === row.id && attachTarget?.fieldId === f.id
            }
            onSelect={markAttachTarget}
            onUpload={uploadAttachments}
            onRemove={removeAttachment}
          >
            {body}
          </AttachableCell>
        )
      },
    }
  })

  const columns: ColumnsType<Row> = [
    {
      title: '',
      width: 36,
      render: (_, row) => (
        <HolderOutlined
          style={{ cursor: 'grab', color: '#bbb' }}
          draggable
          onDragStart={(e) => {
            e.stopPropagation()
            setDragKey(row.key)
          }}
          onDragOver={(e) => e.preventDefault()}
          onDrop={(e) => {
            e.preventDefault()
            void reorderAfterDrop(row.key)
          }}
        />
      ),
    },
    {
      title: (
        <span
          style={{ cursor: 'pointer', userSelect: 'none', whiteSpace: 'nowrap' }}
          onClick={() => applySortClick('code')}
        >
          编号
          <SortMarks active={sortBy === 'code'} order={sortOrder} />
        </span>
      ),
      dataIndex: 'code',
      ...codeCol,
      render: (code, row) => {
        if (row.level === 'scene' || row.level === 'case') {
          return <Typography.Text type="secondary">{code ? String(code) : ''}</Typography.Text>
        }
        return null
      },
    },
    {
      title: '场景 → 验证点 → 用例',
      dataIndex: 'name',
      ...nameCol,
      render: (name, row) => {
        const pad = row.level === 'scene' ? 0 : row.level === 'checkpoint' ? 16 : 32
        const tag =
          row.level === 'scene' ? '场景' : row.level === 'checkpoint' ? '验证点' : '用例'
        const folded = !!collapsed[row.key]
        const canFold = row.level !== 'case'
        return (
          <div style={{ paddingLeft: pad, display: 'flex', gap: 8, alignItems: 'center' }}>
            {canFold ? (
              <Button
                type="text"
                size="small"
                icon={folded ? <RightOutlined /> : <DownOutlined />}
                onClick={() => setCollapsed((prev) => ({ ...prev, [row.key]: !prev[row.key] }))}
              />
            ) : (
              <span style={{ width: 24 }} />
            )}
            <span className={`row-level-tag level-${row.level}`}>{tag}</span>
            <div style={{ display: 'flex', flexDirection: 'column', minWidth: 0, flex: 1 }}>
              <InlineName
                value={name}
                readOnly={readOnly}
                onSave={(n) => renameRow(row, n)}
              />
              {row.level === 'scene' && row.requirementName ? (
                <Typography.Text type="secondary" style={{ fontSize: 11, lineHeight: 1.2 }}>
                  {row.requirementName}
                </Typography.Text>
              ) : null}
            </div>
          </div>
        )
      },
    },
    ...fieldColumns,
    {
      title: (
        <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6, whiteSpace: 'nowrap' }}>
          操作
          <Tooltip title="表头设置">
            <SettingOutlined
              style={{ color: '#1677ff', cursor: 'pointer' }}
              onClick={(e) => {
                e.stopPropagation()
                onOpenFields()
              }}
            />
          </Tooltip>
        </span>
      ),
      fixed: 'right',
      width: 88,
      render: (_, row) =>
        readOnly ? null : (
          <Dropdown menu={{ items: menuItems(row) }}>
            <Button type="text" icon={<MoreOutlined />} />
          </Dropdown>
        ),
    },
  ]

  // 勾选配置整体记忆化：内联对象每次渲染都是新身份，会让 antd 全量重算勾选框状态。
  const rowSelection = useMemo<TableProps<Row>['rowSelection']>(
    () => ({
      fixed: true,
      columnWidth: 48,
      checkStrictly: true,
      selectedRowKeys: selectedKeys,
      getCheckboxProps: (row) => checkboxPropsMap.get(row.key) ?? CHECKBOX_PLAIN,
      onSelect: (record, selected) => {
        if (!tree) return
        setSelectedKeys((prev) => applyCascade(tree, prev, record, selected, pageCaseIds))
      },
      // 全选/取消：覆盖当前页可见的场景、验证点、用例；数量仍只统计用例
      onSelectAll: (selected) => {
        setSelectedKeys(selected ? rows.map((r) => r.key) : [])
      },
    }),
    [selectedKeys, checkboxPropsMap, tree, pageCaseIds, rows],
  )

  if (!tree || tree.scenes.length === 0) {
    return (
      <Empty
        description={
          tree?.requirement.name === '全部用例'
            ? '暂无测试场景'
            : '暂无测试场景，可点击底部「新建场景」'
        }
      />
    )
  }

  const treeHasCases = tree.scenes.some((s) =>
    s.checkpoints.some((cp) => cp.cases.length > 0),
  )
  const filterMiss = rows.length === 0 && treeHasCases

  return (
    <div className="case-table-wrap">
      {!readOnly && (selectedNodeCount > 0 || fields.length === 0) && (
        <Space className="case-table-toolbar" wrap>
          {selectedNodeCount > 0 && (
            <Button danger icon={<DeleteOutlined />} onClick={batchDelete}>
              {selectedCaseCount > 0
                ? `删除所选（${selectedCaseCount}）`
                : `删除所选（${selectedNodeCount}）`}
            </Button>
          )}
          {selectedCaseCount > 0 && (
            <Button icon={<EditOutlined />} onClick={() => setBatchFieldOpen(true)}>
              批量修改字段（{selectedCaseCount}）
            </Button>
          )}
          {fields.length === 0 && (
            <Button type="link" onClick={onOpenFields}>
              打开表头设置
            </Button>
          )}
        </Space>
      )}

      <div className="case-table-body-host" ref={bodyHostRef}>
        <Table
          size="small"
          rowKey="key"
          columns={columns}
          dataSource={rows}
          pagination={false}
          locale={
            filterMiss
              ? { emptyText: '没有符合条件的用例' }
              : undefined
          }
          scroll={{
            x: (colWidths.code ?? 110) + (colWidths.name ?? 300) + fields.length * 160 + 120,
            y: scrollY,
          }}
          bordered
          rowSelection={rowSelection}
        />
      </div>

      <BatchFieldModal
        open={batchFieldOpen}
        caseIds={selectedCaseIds}
        fields={fields}
        onClose={() => setBatchFieldOpen(false)}
        onDone={() => void onReload()}
      />
    </div>
  )
}

