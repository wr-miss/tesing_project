/**
 * 交互可见性 + 视觉层次的静态体检。
 * 只读 DOM / computedStyle，不做任何修改，因此可以放心跑在任何一次改动之后。
 *
 * 对应本轮四个反馈：
 *   1 选择箭头看不到 / 点了没反应 → .select-cell-caret 是否存在、单击后下拉是否展开
 *   2 文本格点哪里编辑            → .copyable-cell.is-editable 与铅笔图标
 *   3 图片格的入口                → .attach-zone / 空态文案 / 拖放高亮层
 *   4 背景太白                    → 画布渐变、卡片投影、表头渐变、隔行底色
 */
(async () => {
  const q = (s) => document.querySelector(s)
  const qa = (s) => Array.from(document.querySelectorAll(s))
  const bgImage = (s) => {
    const el = q(s)
    return el ? getComputedStyle(el).backgroundImage.slice(0, 72) : null
  }
  const text = (s) => q(s)?.textContent?.replace(/\s+/g, ' ').trim() ?? null

  const out = {}

  // —— 1. 单/多选单元格 ——
  out.select = {
    cells: qa('.select-cell').length,
    editableCells: qa('.select-cell.is-editable').length,
    // 关键：箭头必须存在且可见，这是「这是个下拉」的唯一线索
    carets: qa('.select-cell-caret').length,
    visibleCarets: qa('.select-cell-caret').filter((el) => {
      const cs = getComputedStyle(el)
      const r = el.getBoundingClientRect()
      return cs.visibility !== 'hidden' && cs.display !== 'none' && r.width > 0 && r.height > 0
    }).length,
    chips: qa('.select-chip').length,
    placeholders: qa('.select-cell-placeholder').length,
    placeholderSamples: qa('.select-cell-placeholder').slice(0, 3).map((e) => e.textContent),
  }
  // 抽一个带值的单元格，确认标签渲染的是真实值
  const rich = qa('.select-cell:not(.is-empty)')[0]
  out.select.sampleChips = rich
    ? Array.from(rich.querySelectorAll('.select-chip')).map((e) => e.textContent)
    : null

  // —— 2. 文本单元格的编辑信号 ——
  out.text = {
    editableCells: qa('.copyable-cell.is-editable').length,
    // 铅笔图标必须存在于 DOM（可见性交给 :hover，由 --hover 截图确认）
    editIcons: qa('.copyable-cell .edit-icon').length,
    blankHints: qa('.cell-blank-hint').length,
    readOnlyCells: qa('.copyable-cell:not(.is-editable)').length,
    // 只读格不应该出现编辑图标
    editIconsInReadOnly: qa('.copyable-cell:not(.is-editable) .edit-icon').length,
  }

  // —— 3. 图片格 ——
  out.attach = {
    zones: qa('.attach-zone').length,
    emptyDrop: qa('.attach-empty-drop').length,
    emptyText: text('.attach-empty-drop'),
    addButtons: qa('.attach-add').length,
    overlays: qa('.attach-drop-overlay').length,
    thumbs: qa('.attach-thumb').length,
    // 提示条必须把「点哪编辑 / 能拖能粘」讲清楚
  }
  out.hint = text('.case-table-hint')

  // —— 4. 视觉层次 ——
  out.visual = {
    scrollBgImage: bgImage('.app-main-scroll'),
    viewportBgImage: bgImage('.case-table-viewport'),
    siderBgImage: bgImage('.app-sider'),
    headerBgImage: bgImage('.app-main-header'),
    theadBgImage: bgImage('.case-table-wrap .ant-table-thead > tr > th'),
    cardShadow: (() => {
      const el = q('.case-table-wrap .ant-table')
      return el ? getComputedStyle(el).boxShadow.slice(0, 60) : null
    })(),
    cardRadius: (() => {
      const el = q('.case-table-wrap .ant-table')
      return el ? getComputedStyle(el).borderRadius : null
    })(),
  }

  // 隔行底色 + 冻结列是否跟着变色（冻结列曾经被硬编码成 #fff，最容易漏）
  const rows = qa('.ant-table-tbody > tr.ant-table-row')
  const rowBg = (i) => {
    const tr = rows[i]
    if (!tr) return null
    return {
      td: getComputedStyle(tr.querySelector('td')).backgroundColor,
      fixed: tr.querySelector('.ant-table-cell-fix-left')
        ? getComputedStyle(tr.querySelector('.ant-table-cell-fix-left')).backgroundColor
        : null,
    }
  }
  out.rows = {
    count: rows.length,
    measureRows: qa('.ant-table-measure-row').length,
    first: rowBg(0),
    second: rowBg(1),
    third: rowBg(2),
  }

  return out
})()
