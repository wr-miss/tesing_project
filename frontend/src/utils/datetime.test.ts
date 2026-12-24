import { describe, expect, it } from 'vitest'
import { formatLocalDateTime, formatLocalShort } from './datetime'

describe('datetime utils', () => {
  it('returns empty string for nullish or blank inputs', () => {
    expect(formatLocalDateTime(null)).toBe('')
    expect(formatLocalDateTime(undefined)).toBe('')
    expect(formatLocalDateTime('   ')).toBe('')
    expect(formatLocalShort(null)).toBe('')
  })

  it('treats naive timestamps as UTC and matches explicit Z suffix', () => {
    const naive = formatLocalDateTime('2026-09-23T09:35:55')
    const explicit = formatLocalDateTime('2026-09-23T09:35:55Z')
    const offset = formatLocalDateTime('2026-09-23T09:35:55+00:00')
    expect(naive).toBe(explicit)
    expect(offset).toBe(explicit)
    expect(naive).toMatch(/^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$/)
  })

  it('formats short string as MM-DD HH:mm', () => {
    const short = formatLocalShort('2026-09-23T09:35:55Z')
    expect(short).toMatch(/^\d{2}-\d{2} \d{2}:\d{2}$/)
  })

  it('falls back safely on unparseable strings instead of Invalid Date', () => {
    const res = formatLocalDateTime('not-a-date')
    expect(res).not.toContain('Invalid Date')
    expect(res).toBe('not-a-date')
  })
})
