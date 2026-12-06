/**
 * 全站换肤：主色预设 + 浅色/深色模式。
 *
 * 分两层协作：
 * - antd 组件：ConfigProvider 的 theme（algorithm 切深色，token 定主色）；
 * - 自定义 CSS：`<html data-theme="dark">` + `--brand-primary / --brand-accent`
 *   两个 CSS 变量 —— index.css 里所有品牌色/面板色都从这两个变量派生，
 *   换预设或切深色时自定义部分与 antd 同步变色，不需要再改任何样式。
 */
import { theme as antdTheme, type ThemeConfig } from 'antd'

export type ThemeMode = 'light' | 'dark'

export type ThemePref = {
  mode: ThemeMode
  /** 主色（取 THEME_PRESETS 里的 primary，保证 accent 同步） */
  primary: string
}

export const THEME_PRESETS = [
  { key: 'blue', name: '星蓝', primary: '#3D7BFF', accent: '#7A5AF8' },
  { key: 'indigo', name: '靛紫', primary: '#6366F1', accent: '#A855F7' },
  { key: 'teal', name: '青碧', primary: '#0FB5AE', accent: '#22C55E' },
  { key: 'green', name: '翡翠', primary: '#16A34A', accent: '#0D9488' },
  { key: 'sunset', name: '橙霞', primary: '#F57912', accent: '#F43F5E' },
  { key: 'rose', name: '玫红', primary: '#EB2F96', accent: '#8B5CF6' },
] as const

const STORAGE_KEY = 'tc-hub-theme'

export function presetOf(primary: string) {
  return THEME_PRESETS.find((t) => t.primary === primary) ?? THEME_PRESETS[0]
}

export function loadThemePref(): ThemePref {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    if (raw) {
      const p = JSON.parse(raw) as { mode?: string; primary?: string }
      return {
        mode: p.mode === 'dark' ? 'dark' : 'light',
        primary: presetOf(p.primary ?? '').primary,
      }
    }
  } catch {
    // 坏数据直接回落默认，不值得为它中断启动
  }
  return { mode: 'light', primary: THEME_PRESETS[0].primary }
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

/** antd 侧的主题配置：深浅用算法，品牌色用 token */
export function buildAntdTheme(pref: ThemePref): ThemeConfig {
  const dark = pref.mode === 'dark'
  return {
    algorithm: dark ? antdTheme.darkAlgorithm : antdTheme.defaultAlgorithm,
    token: {
      colorPrimary: pref.primary,
      colorInfo: pref.primary,
      borderRadius: 8,
      colorBgLayout: dark ? '#0d1119' : '#f5f7fb',
      colorText: dark ? '#e9edf7' : '#1f2533',
      colorBorderSecondary: dark ? '#232b3e' : '#eef0f5',
    },
  }
}
