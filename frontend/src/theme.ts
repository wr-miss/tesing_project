/**
 * 全站游戏主题换肤：3 套电竞霓虹配色预设 + 深色/浅色模式（默认深色电竞态）。
 *
 * 分两层协作：
 * - antd 组件：ConfigProvider 的 theme（algorithm 切深色，token 定主色与面板色）；
 * - 自定义 CSS：`<html data-theme="dark|light">` + `--brand-primary / --brand-accent`
 *   两个 CSS 变量 —— index.css 里所有霓虹光晕、渐变、标签与边框都从这两个变量派生。
 */
import { theme as antdTheme, type ThemeConfig } from 'antd'

export type ThemeMode = 'light' | 'dark'

export type ThemePref = {
  mode: ThemeMode
  /** 主色（取 THEME_PRESETS 里的 primary，保证 accent 同步） */
  primary: string
}

/** 电竞游戏主题预设 */
export const THEME_PRESETS = [
  { key: 'cyber', name: '霓虹电紫', primary: '#7C5CFF', accent: '#00E5FF' },
  { key: 'emerald', name: '赛博翠刃', primary: '#10B981', accent: '#00E5FF' },
  { key: 'crimson', name: '熔岩战神', primary: '#F43F5E', accent: '#FF9F1C' },
] as const

const STORAGE_KEY = 'tc-hub-theme-v2'

export function presetOf(primary: string) {
  return THEME_PRESETS.find((t) => t.primary === primary) ?? THEME_PRESETS[0]
}

export function loadThemePref(): ThemePref {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    if (raw) {
      const p = JSON.parse(raw) as { mode?: string; primary?: string }
      return {
        mode: p.mode === 'light' ? 'light' : 'dark',
        primary: presetOf(p.primary ?? '').primary,
      }
    }
  } catch {
    // 坏数据直接回落默认，不值得为它中断启动
  }
  return { mode: 'dark', primary: THEME_PRESETS[0].primary }
}

export function saveThemePref(p: ThemePref) {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(p))
  } catch {
    // 隐私模式等场景写不进就算了，主题不持久化无伤大雅
  }
}

/** 把主题落到 document 上：data-theme 驱动深浅色，品牌色变量驱动换肤 */
export function applyDocumentTheme(pref: ThemePref) {
  const preset = presetOf(pref.primary)
  const root = document.documentElement
  root.dataset.theme = pref.mode
  root.style.setProperty('--brand-primary', preset.primary)
  root.style.setProperty('--brand-accent', preset.accent)
}

/** antd 侧的主题配置：深浅用算法，品牌色与电竞底色用 token */
export function buildAntdTheme(pref: ThemePref): ThemeConfig {
  const dark = pref.mode === 'dark'
  const preset = presetOf(pref.primary)
  return {
    algorithm: dark ? antdTheme.darkAlgorithm : antdTheme.defaultAlgorithm,
    token: {
      colorPrimary: preset.primary,
      colorInfo: preset.accent,
      borderRadius: 10,
      colorBgLayout: dark ? '#090B14' : '#EEF2FA',
      colorBgContainer: dark ? '#111629' : '#FFFFFF',
      colorBgElevated: dark ? '#161D35' : '#FFFFFF',
      colorText: dark ? '#E8EEFF' : '#182036',
      colorTextSecondary: dark ? '#8E9CC0' : '#5E6B8A',
      colorBorder: dark ? '#253052' : '#D9E1F2',
      colorBorderSecondary: dark ? '#1D2642' : '#E6ECF7',
    },
  }
}
