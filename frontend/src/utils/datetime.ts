/**
 * 时间显示的单一出口。
 *
 * 约定：后端所有时间戳都按 **UTC** 存（SQLite 的 DATETIME 不保存 tzinfo，
 * 写进去的 UTC 时刻读回来是 naive），接口为了兼容老数据可能给出两种形态：
 *   - "2026-09-23T09:35:55.647419"        ← 不带时区标记（老形态）
 *   - "2026-09-23T09:35:55.647419+00:00"  ← 带 UTC 标记（新形态）
 *
 * 这里把「不带标记的」一律按 UTC 解释，再转成浏览器本地时区显示。
 * 如果直接切片展示，等于把 UTC 当成本地时间，整列会早 8 小时。
 */

const TZ_SUFFIX_RE = /(?:Z|[+-]\d{2}:?\d{2})$/i

/** 解析成 Date；无法解析时返回 null。 */
function parseUtc(v?: string | null): Date | null {
  if (v == null) return null
  let s = String(v).trim()
  if (!s) return null
  // SQLite 风格的空格分隔 → ISO（Safari 对空格分隔的解析不一致）
  s = s.replace(' ', 'T')
  // 只有「带时间部分」且没有时区标记时，才补 UTC 标记；
  // 纯日期串补 Z 会整体位移，反而错。
  if (/\d{2}:\d{2}/.test(s) && !TZ_SUFFIX_RE.test(s)) s += 'Z'
  const d = new Date(s)
  return Number.isNaN(d.getTime()) ? null : d
}

const pad = (n: number, w = 2) => String(n).padStart(w, '0')

/** UTC 时间串 → 本地时区的 `YYYY-MM-DD HH:mm:ss`。 */
export function formatLocalDateTime(v?: string | null): string {
  const d = parseUtc(v)
  if (!d) {
    // 解析不了就退回原样切片，至少不显示 "Invalid Date"
    const trimmed = v ? String(v).trim() : ''
    return trimmed ? trimmed.replace('T', ' ').slice(0, 19) : ''
  }
  return (
    `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ` +
    `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`
  )
}

/** UTC 时间串 → 本地时区的 `MM-DD HH:mm`（列表里省地方的短格式）。 */
export function formatLocalShort(v?: string | null): string {
  const full = formatLocalDateTime(v)
  return full ? full.slice(5, 16) : ''
}
