import type { AuditLog, FieldDef } from '../types'
import { formatLocalDateTime } from './datetime'

const ENTITY_LABEL: Record<string, string> = {
  project: '项目',
  requirement: '需求',
  scene: '场景',
  checkpoint: '验证点',
  case: '用例',
  version: '版本',
}

const ACTION_LABEL: Record<string, string> = {
  create: '新建',
  update: '修改',
  delete: '删除',
  duplicate: '复制',
  update_values: '修改字段',
  reorder_scenes: '调整场景顺序',
  reorder_checkpoints: '调整验证点顺序',
  reorder_cases: '调整用例顺序',
}

function fieldLabel(fieldId: number | string, fieldsById: Map<number, FieldDef>): string {
  if (typeof fieldId === 'number') {
    const f = fieldsById.get(fieldId)
    if (f) return f.name
    return `字段#${fieldId}`
  }
  const key = String(fieldId)
  const byKey = [...fieldsById.values()].find((f) => f.key === key)
  return byKey?.name ?? key
}

function formatValue(v: unknown): string {
  if (v == null || v === '') return '（空）'
  if (Array.isArray(v)) return v.map(String).join('、') || '（空）'
  if (typeof v === 'object') return JSON.stringify(v)
  return String(v)
}

function pickName(obj: Record<string, unknown> | null | undefined): string | null {
  if (!obj || typeof obj !== 'object') return null
  if (typeof obj.name === 'string' && obj.name) return obj.name
  return null
}

function pickCode(obj: Record<string, unknown> | null | undefined): string | null {
  if (!obj || typeof obj !== 'object') return null
  if (typeof obj.code === 'string' && obj.code) return obj.code
  return null
}

export type AuditLine = {
  id: number
  time: string
  dayKey: string
  actor: string
  title: string
  details: string[]
}

export function auditDayLabel(dayKey: string): string {
  const today = new Date()
  const pad = (d: Date) =>
    `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
  const todayKey = pad(today)
  const y = new Date(today)
  y.setDate(y.getDate() - 1)
  if (dayKey === todayKey) return '今天'
  if (dayKey === pad(y)) return '昨天'
  return dayKey
}

function dayKeyFromIso(iso?: string): string {
  if (!iso) return '未知日期'
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return '未知日期'
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

function diffPayload(
  before: unknown,
  after: unknown,
  fieldsById: Map<number, FieldDef>,
): string[] {
  const b = (before && typeof before === 'object' ? before : {}) as Record<string, unknown>
  const a = (after && typeof after === 'object' ? after : {}) as Record<string, unknown>
  const keys = new Set([...Object.keys(b), ...Object.keys(a)])
  const lines: string[] = []
  for (const k of keys) {
    const id = /^\d+$/.test(k) ? Number(k) : k
    const label = fieldLabel(id, fieldsById)
    const bv = b[k]
    const av = a[k]
    if (JSON.stringify(bv) === JSON.stringify(av)) continue
    if (k in b && k in a) {
      lines.push(`${label}：${formatValue(bv)} → ${formatValue(av)}`)
    } else if (k in a) {
      lines.push(`${label}：设为 ${formatValue(av)}`)
    } else {
      lines.push(`${label}：清空（原为 ${formatValue(bv)}）`)
    }
  }
  return lines
}

/** 把一条审计日志转成产品可读摘要 */
export function presentAuditLog(
  log: AuditLog,
  fields: FieldDef[],
): AuditLine {
  const fieldsById = new Map(fields.map((f) => [f.id, f]))
  const entity = ENTITY_LABEL[log.entity_type] ?? log.entity_type
  const action = ACTION_LABEL[log.action] ?? log.action
  const afterObj =
    log.after && typeof log.after === 'object' ? (log.after as Record<string, unknown>) : null
  const beforeObj =
    log.before && typeof log.before === 'object' ? (log.before as Record<string, unknown>) : null
  const name = pickName(afterObj) ?? pickName(beforeObj)
  const code = pickCode(afterObj) ?? pickCode(beforeObj)
  const who = log.actor?.trim() || '系统'
  const time = formatLocalDateTime(log.created_at) || ''
  const dayKey = dayKeyFromIso(log.created_at)

  let title = `${who} ${action}${entity}`
  if (code && name) title = `${who} ${action}${entity} ${code}「${name}」`
  else if (name) title = `${who} ${action}${entity}「${name}」`
  else if (code) title = `${who} ${action}${entity} ${code}`

  const details: string[] = []
  if (log.action === 'update_values') {
    details.push(...diffPayload(log.before, log.after, fieldsById))
  } else if (log.action === 'update' && beforeObj && afterObj) {
    const nameBefore = pickName(beforeObj)
    const nameAfter = pickName(afterObj)
    if (nameBefore && nameAfter && nameBefore !== nameAfter) {
      details.push(`名称：${nameBefore} → ${nameAfter}`)
    }
    const codeBefore = pickCode(beforeObj)
    const codeAfter = pickCode(afterObj)
    if (codeBefore && codeAfter && codeBefore !== codeAfter) {
      details.push(`编号：${codeBefore} → ${codeAfter}`)
    }
  } else if (log.action === 'duplicate' && afterObj?.from != null) {
    details.push(`来源 #${afterObj.from}`)
  } else if (log.action === 'delete' && beforeObj) {
    const n = pickName(beforeObj)
    const c = pickCode(beforeObj)
    if (n || c) details.push(`已删除：${[c, n].filter(Boolean).join(' ')}`)
  } else if (details.length === 0 && afterObj && log.action === 'create') {
    if (pickName(afterObj) || pickCode(afterObj)) {
      /* 已写在 title */
    } else {
      details.push('已创建')
    }
  }

  return { id: log.id, time, dayKey, actor: who, title, details }
}