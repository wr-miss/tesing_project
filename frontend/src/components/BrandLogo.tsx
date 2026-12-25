import { useId } from 'react'

/**
 * 品牌图标：电竞六边形护盾 + 赛博手柄与能量闪电对勾，
 * 兼具游戏感与「测试用例平台」的精准校验属性。
 */
export function BrandLogo({ size = 32 }: { size?: number }) {
  const uid = useId().replace(/:/g, '')
  const outerGrad = `tc-hex-outer-${uid}`
  const coreGrad = `tc-hex-core-${uid}`
  const neonGrad = `tc-neon-${uid}`
  const shineGrad = `tc-shine-${uid}`

  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 64 64"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      style={{ display: 'block', flexShrink: 0 }}
      aria-hidden
    >
      <defs>
        <linearGradient id={outerGrad} x1="8" y1="4" x2="56" y2="60" gradientUnits="userSpaceOnUse">
          <stop stopColor="#7C5CFF" />
          <stop offset="0.52" stopColor="#3B82F6" />
          <stop offset="1" stopColor="#00E5FF" />
        </linearGradient>
        <linearGradient id={coreGrad} x1="12" y1="8" x2="52" y2="56" gradientUnits="userSpaceOnUse">
          <stop stopColor="#141B34" />
          <stop offset="1" stopColor="#090D1C" />
        </linearGradient>
        <linearGradient id={neonGrad} x1="18" y1="22" x2="46" y2="42" gradientUnits="userSpaceOnUse">
          <stop stopColor="#00E5FF" />
          <stop offset="0.55" stopColor="#8B5CF6" />
          <stop offset="1" stopColor="#00E5FF" />
        </linearGradient>
        <linearGradient id={shineGrad} x1="32" y1="6" x2="32" y2="30" gradientUnits="userSpaceOnUse">
          <stop stopColor="#FFFFFF" stopOpacity="0.32" />
          <stop offset="1" stopColor="#FFFFFF" stopOpacity="0" />
        </linearGradient>
      </defs>

      {/* 外层霓虹六边形护盾 */}
      <path
        d="M32 3L55.5 16.5V43.5L32 57L8.5 43.5V16.5L32 3Z"
        fill={`url(#${outerGrad})`}
      />

      {/* 底部尖锋能源翼 */}
      <path
        d="M23 53.5L32 61L41 53.5L32 57L23 53.5Z"
        fill="#00E5FF"
        fillOpacity="0.9"
      />

      {/* 内核深空装甲板 */}
      <path
        d="M32 7.5L51.5 18.8V41.2L32 52.5L12.5 41.2V18.8L32 7.5Z"
        fill={`url(#${coreGrad})`}
      />

      {/* 顶部斜切高光 */}
      <path
        d="M32 7.5L51.5 18.8L32 25.5L12.5 18.8L32 7.5Z"
        fill={`url(#${shineGrad})`}
      />

      {/* 赛博手柄轮廓 */}
      <path
        d="M21 24H43C46.3 24 48.8 26.8 48.4 30.1L47.3 38.2C47 40.5 44.5 41.8 42.5 40.6L38.3 38H25.7L21.5 40.6C19.5 41.8 17 40.5 16.7 38.2L15.6 30.1C15.2 26.8 17.7 24 21 24Z"
        stroke={`url(#${neonGrad})`}
        strokeWidth="2.4"
        strokeLinejoin="round"
        fill="#0D1530"
      />

      {/* 左侧十字方向键 (D-Pad) */}
      <path
        d="M23 28.5V34.5M20 31.5H26"
        stroke="#00E5FF"
        strokeWidth="2.6"
        strokeLinecap="round"
      />

      {/* 右侧菱形按键组 */}
      <circle cx="41" cy="29.3" r="1.8" fill="#A78BFA" />
      <circle cx="44" cy="32.2" r="1.8" fill="#00E5FF" />
      <circle cx="38" cy="32.2" r="1.8" fill="#38BDF8" />
      <circle cx="41" cy="35" r="1.8" fill="#C4B5FD" />

      {/* 中心能量对勾（融合 QA 通过 & 游戏通关） */}
      <path
        d="M28.5 31.8L31.2 34.6L35.8 28.8"
        stroke="#FFFFFF"
        strokeWidth="2.4"
        strokeLinecap="round"
        strokeLinejoin="round"
      />

      {/* 顶部雷达小灯 */}
      <rect x="28" y="16" width="8" height="2.4" rx="1.2" fill="#00E5FF" fillOpacity="0.95" />
    </svg>
  )
}
