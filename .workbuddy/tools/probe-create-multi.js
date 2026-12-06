/**
 * 多选字段的「就地新增选项」闭环（涉及版本，key=versions，基线选项为 []）。
 *
 * 与单选不同的地方：新增后**下拉必须继续开着**，否则用户选完一个就得重开一次。
 * 同样自己还原：末尾把 options 提交回基线。
 */
(async () => {
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
  const out = {}
  const NEW = ['自动化多选A', '自动化多选B']

  const getCols = async () => (await (await fetch('/api/column-settings')).json()).fields
  const dd = () =>
    Array.from(document.querySelectorAll('.ant-select-dropdown')).find(
      (d) => !d.classList.contains('ant-select-dropdown-hidden'),
    )
  const colIndex = () =>
    Array.from(document.querySelectorAll('.ant-table-thead th')).findIndex((th) =>
      (th.innerText || '').trim().startsWith('涉及版本'),
    )

  const f0 = (await getCols()).find((f) => f.key === 'versions')
  out.baseline = { fieldId: f0.id, type: f0.type, options: f0.options }

  const idx = colIndex()
  out.colIndex = idx
  const row = Array.from(document.querySelectorAll('.ant-table-tbody tr.ant-table-row')).find(
    (tr) => {
      const c = tr.querySelectorAll('td')[idx]?.querySelector('.select-cell')
      return c && c.classList.contains('is-editable')
    },
  )
  if (!row) return { ...out, error: '找不到可编辑的「涉及版本」单元格' }
  out.rowKey = row.getAttribute('data-row-key')
  const caseId = Number(String(out.rowKey).replace(/^[a-z]+-/, ''))
  row.querySelectorAll('td')[idx].querySelector('.select-cell').click()
  await sleep(700)

  // antd 6 的类名和 5.x 不同（搜索框是 .ant-select-input，已无 .ant-select-selector）。
  // 两个坑：
  //   1) 别全文档 query —— 页面上还有侧栏「示例项目」等其它 Select，会取错；
  //   2) 别按 .select-cell 定位 —— 那是「查看态」的类，编辑态下根本没有，
  //      范围会取空（连带 tagsInEditor 永远是空数组，看起来像漏选）。
  // 唯一稳定的锚点是单元格 td 本身。
  const cellTd = () =>
    document
      .querySelector(`tr[data-row-key="${out.rowKey}"]`)
      ?.querySelectorAll('td')[colIndex()]
  const searchInput = () =>
    cellTd()?.querySelector('input') ||
    (document.activeElement?.tagName === 'INPUT' ? document.activeElement : null)

  const type = async (v) => {
    const input = searchInput()
    if (!input) return false
    const setter = Object.getOwnPropertyDescriptor(
      window.HTMLInputElement.prototype,
      'value',
    ).set
    setter.call(input, v)
    input.dispatchEvent(new Event('input', { bubbles: true }))
    await sleep(500)
    return true
  }
  const clickCreate = async () => {
    const b = dd()?.querySelector('.select-create .ant-btn')
    if (!b) return false
    b.dispatchEvent(new MouseEvent('mousedown', { bubbles: true }))
    b.dispatchEvent(new MouseEvent('mouseup', { bubbles: true }))
    b.click()
    await sleep(1200)
    return true
  }

  out.typedFirst = await type(NEW[0])
  out.createdFirst = await clickCreate()
  const tagsInEditor = () =>
    Array.from(cellTd()?.querySelectorAll('.ant-select-selection-item') || []).map((t) =>
      (t.textContent || '').trim().replace(/^[^:]*:/, ''),
    )

  out.afterFirst = {
    dropdownStillOpen: !!dd(),
    editorStillMounted: !!searchInput(),
    searchCleared: (searchInput()?.value ?? null) === '',
    tagsInEditor: tagsInEditor(),
  }

  out.typedSecond = await type(NEW[1])
  out.createdSecond = await clickCreate()
  out.afterSecond = {
    dropdownStillOpen: !!dd(),
    tagsInEditor: tagsInEditor(),
  }

  // 关掉编辑器（点空白处）
  document.body.dispatchEvent(new MouseEvent('mousedown', { bubbles: true }))
  await sleep(600)

  const f1 = (await getCols()).find((f) => f.key === 'versions')
  out.pool = { options: f1.options, bothAdded: NEW.every((v) => (f1.options || []).includes(v)) }
  out.savedValue = (await (
    await fetch(`/api/nodes/case/${caseId}/values`)
  ).json()).find((v) => v.fieldId === f0.id)?.value
  const fresh = document
    .querySelector(`tr[data-row-key="${out.rowKey}"]`)
    ?.querySelectorAll('td')[colIndex()]?.querySelector('.select-cell')
  out.chipsInCell = Array.from(fresh?.querySelectorAll('.select-chip') || []).map((c) =>
    (c.textContent || '').trim(),
  )

  // 还原
  await fetch('/api/column-settings', {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ options: [{ id: f0.id, options: out.baseline.options }] }),
  })
  const f2 = (await getCols()).find((f) => f.key === 'versions')
  out.restored = {
    options: f2.options,
    matchesBaseline: JSON.stringify(f2.options) === JSON.stringify(out.baseline.options),
  }
  out.valueAfterRestore = (await (
    await fetch(`/api/nodes/case/${caseId}/values`)
  ).json()).find((v) => v.fieldId === f0.id)?.value

  return out
})()
