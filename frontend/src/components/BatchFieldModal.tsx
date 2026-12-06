import { useEffect, useMemo, useState } from 'react'
import { Modal, Form, Select, Typography, Tag, Alert, message } from 'antd'
import { api } from '../api'
import type { FieldDef } from '../types'

type Props = {
  open: boolean
  /** 勾选的用例 id（仅用例级） */
  caseIds: number[]
  fields: FieldDef[]
  onClose: () => void
  onDone: () => void
}

/** 可筛选的字段类型（与后端 batch-values 的校验保持一致） */
const SELECT_FIELD_TYPES = new Set(['single', 'multi', 'single_select', 'multi_select'])

function isMultiField(field?: FieldDef): boolean {
  return field?.type === 'multi' || field?.type === 'multi_select'
}

/**
 * 批量修改：把所选用例的某个单/多选字段统一覆盖为选项里的值。
 * 单选取一个值；多选取一组值（整体替换，不是追加）；清空则置空。
 */
export function BatchFieldModal({ open, caseIds, fields, onClose, onDone }: Props) {
  const selectFields = useMemo(
    () => fields.filter((f) => SELECT_FIELD_TYPES.has(f.type)),
    [fields],
  )
  const [fieldId, setFieldId] = useState<number>()
  const [value, setValue] = useState<unknown>(undefined)
  const [saving, setSaving] = useState(false)

  // 每次打开：默认选第一个可用字段，值清空
  useEffect(() => {
    if (!open) return
    setFieldId(selectFields[0]?.id)
    setValue(undefined)
  }, [open, selectFields])

  const currentField = selectFields.find((f) => f.id === fieldId)
  const multi = isMultiField(currentField)
  const options = ((currentField?.options as string[] | null) ?? []).filter(Boolean)
  const noField = selectFields.length === 0

  const apply = async () => {
    if (!fieldId) return
    setSaving(true)
    try {
      const res = await api.batchUpdateCaseValues({
        caseIds,
        fieldId,
        value: value ?? null,
      })
      message.success(
        res.skipped > 0
          ? `已更新 ${res.updated} 条用例（跳过 ${res.skipped} 条无效）`
          : `已更新 ${res.updated} 条用例`,
      )
      onDone()
      onClose()
    } catch (e) {
      message.error(e instanceof Error ? e.message : '批量修改失败')
    } finally {
      setSaving(false)
    }
  }

  return (
    <Modal
      title="批量修改用例字段"
      open={open}
      onCancel={onClose}
      onOk={() => void apply()}
      okText="应用"
      confirmLoading={saving}
      okButtonProps={{ disabled: noField || !fieldId }}
      destroyOnHidden
    >
      {noField ? (
        <Alert
          type="warning"
          showIcon
          message="没有可批量修改的字段"
          description="只有单选 / 多选字段支持批量修改，可在「表头设置」中检查字段类型与选项。"
        />
      ) : (
        <>
          <Typography.Paragraph type="secondary" style={{ marginBottom: 12 }}>
            把所选用例的该字段<strong>统一覆盖</strong>为下面选定的值；不选（清空）则置空。
            多选字段是整体替换，不是追加。
          </Typography.Paragraph>
          <Form layout="vertical">
            <Form.Item label="字段">
              <Select
                placeholder="选择字段"
                value={fieldId}
                options={selectFields.map((f) => ({ value: f.id, label: f.name }))}
                onChange={(next) => {
                  setFieldId(next)
                  setValue(undefined)
                }}
              />
            </Form.Item>
            <Form.Item
              label="值"
              extra={
                options.length
                  ? multi
                    ? '多选字段：可多选，整体替换原值'
                    : '单选字段：选一个值，清空则置空'
                  : '该字段还没有选项，请先到「表头设置」里添加'
              }
            >
              <Select
                mode={multi ? 'multiple' : undefined}
                allowClear
                placeholder={options.length ? '从选项中选择' : '暂无选项'}
                value={multi ? ((value as string[]) ?? []) : (value as string | undefined)}
                options={options.map((option) => ({ value: option, label: option }))}
                onChange={setValue}
                disabled={options.length === 0}
              />
            </Form.Item>
          </Form>
          <Typography.Text type="secondary">
            已选用例：<Tag>{caseIds.length}</Tag>
          </Typography.Text>
        </>
      )}
    </Modal>
  )
}
