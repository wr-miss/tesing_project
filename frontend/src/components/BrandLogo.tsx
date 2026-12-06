/**
 * 品牌图标：渐变圆角方块 + 白色清单/对勾，代表「测试用例」。
 * 内联 SVG，替代原位图 logo，任意尺寸缩放不糊。
 */
export function BrandLogo({ size = 32 }: { size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 48 48"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      style={{ display: 'block', flexShrink: 0 }}
      aria-hidden
    >
      <defs>
        <linearGradient id="tc-brand-gradient" x1="4" y1="4" x2="44" y2="44" gradientUnits="userSpaceOnUse">
          <stop stopColor="#3D7BFF" />
          <stop offset="1" stopColor="#7A5AF8" />
        </linearGradient>
      </defs>
      <rect x="2" y="2" width="44" height="44" rx="13" fill="url(#tc-brand-gradient)" />
      <rect x="13.5" y="12" width="21" height="25" rx="5" fill="#fff" fillOpacity="0.96" />
      <rect x="19" y="9.5" width="10" height="5.5" rx="2.75" fill="#fff" />
      <path
        d="M17.6 22.6l2.1 2.1 3.6-3.9"
        stroke="#3D7BFF"
        strokeWidth="2.2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M26.5 22.4h5"
        stroke="#C3CDF5"
        strokeWidth="2.4"
        strokeLinecap="round"
      />
      <path
        d="M17.6 30.6l2.1 2.1 3.6-3.9"
        stroke="#3D7BFF"
        strokeWidth="2.2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M26.5 30.4h5"
        stroke="#C3CDF5"
        strokeWidth="2.4"
        strokeLinecap="round"
      />
    </svg>
  )
}
