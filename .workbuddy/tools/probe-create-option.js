/**
 * 验证「下拉底部就地新增选项」的完整闭环。
 *
 * 这个探针会**真的写入**一个选项（这是唯一能证明功能可用的方式），
 * 所以它必须自己还原：末尾把该字段的 options 提交回基线值。
 * 后端 _clear_removed_options 会在选项被移除时清空使用了它的单元格值，
 * 所以还原选项池 = 连带把探针写进单元格的值也一并清掉。
 */
(async () => {
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
  const out = {}
  const NEW = '自动化冒烟'

  const getCols = async () => (await (await fetch('/api/column-settings')).json()).fields
  const activeDropdown = () =>
    Array.from(document.querySelectorAll('.ant-select-dropdown')).find(
      (d) => !d.classList.contains('ant-select-dropdown-hidden'),
    )

  // 0) 基线
  const f0 = (await getCols()).find((f) => f.key === 'module')
  out.baseline = { fieldId: f0.id, options: f0.options }

  // 1) 定位「所属模块」列 → 第一行可编辑的用例单元格
  const colIndex = () =>
    Array.from(document.querySelectorAll('.ant-table-thead th')).findIndex((th) =>
      (th.innerText || '').trim().startsWith('所属模块'),
    )
  const idx = colIndex()
  out.colIndex = idx
  if (idx < 0) return { ...out, error: '表头里找不到「所属模块」' }

  const editableCells = () =>
    Array.from(document.querySelectorAll('.ant-table-tbody tr.ant-table-row'))
      .map((tr) => ({
        tr,
        cell: tr.querySelectorAll('td')[idx]?.querySelector('.select-cell'),
      }))
      .filter((x) => x.cell && x.cell.classList.contains('is-editable'))

  const first = editableCells()[0]
  if (!first) return { ...out, error: '找不到可编辑的「所属模块」单元格' }
  out.rowKey = first.tr.getAttribute('data-row-key')
  const caseId = Number(String(out.rowKey).replace(/^[a-z]+-/, ''))

  // 2) 打开编辑器
  first.cell.click()
  await sleep(700)
  out.opened = {
    dropdown: !!activeDropdown(),
    createFooter: !!activeDropdown()?.querySelector('.select-create'),
    hint: activeDropdown()?.querySelector('.select-create-hint')?.textContent?.trim() ?? null,
    noOptionGuide:
      activeDropdown()?.querySelector('.select-no-option')?.textContent?.trim() ?? null,
  }

  // 3) 在搜索框里输入一个还不存在的值
  //    注意：搜索框长在**单元格里的选择器**上，不在下拉弹层里
  const input =
    document.querySelector('.ant-select-selection-search-input') ||
    (document.activeElement?.tagName === 'INPUT' ? document.activeElement : null)
  out.hasSearchInput = !!input
  if (input) {
    const setter = Object.getOwnPropertyDescriptor(
      window.HTMLInputElement.prototype,
      'value',
    ).set
    setter.call(input, NEW)
    input.dispatchEvent(new Event('input', { bubbles: true }))
    await sleep(600)
  }
  const btn = activeDropdown()?.querySelector('.select-create .ant-btn')
  out.afterType = {
    createButton: btn?.textContent?.trim() ?? null,
    visibleOptions: activeDropdown()?.querySelectorAll('.ant-select-item-option').length ?? 0,
  }
  if (!btn) return { ...out, error: '输入后没出现「新增选项」按钮' }

  // 4) 点「新增选项」——补齐真实事件序列，别只靠 .click()
  btn.dispatchEvent(new MouseEvent('mousedown', { bubbles: true }))
  btn.dispatchEvent(new MouseEvent('mouseup', { bubbles: true }))
  btn.click()
  await sleep(1500)

  // 5) 断言：选项池 + 单元格值 + 编辑器是否收起
  const f1 = (await getCols()).find((f) => f.key === 'module')
  out.persisted = { options: f1.options, addedToPool: (f1.options || []).includes(NEW) }
  out.savedValue = (await (
    await fetch(`/api/nodes/case/${caseId}/values`)
  ).json()).find((v) => v.fieldId === f0.id)?.value
  // 必须重新查询：编辑态一开一关，React 会把单元格节点整个换掉，
  // 沿用编辑前抓到的引用只会读到陈旧 DOM（上一轮就是这么误判的）
  const freshCell = document
    .querySelector(`tr[data-row-key="${out.rowKey}"]`)
    ?.querySelectorAll('td')[colIndex()]?.querySelector('.select-cell')
  out.cellChip = freshCell?.querySelector('.select-chip')?.textContent?.trim() ?? null
  out.cellText = (freshCell?.textContent || '').trim()
  out.editorClosed = !activeDropdown()

  // 6) 另一格是否已能直接选到新选项（证明是「沉淀进池」，不只是写进本格）
  const second = editableCells()[1]
  if (second) {
    second.cell.click()
    await sleep(700)
    out.secondCellOptions = Array.from(
      activeDropdown()?.querySelectorAll('.ant-select-item-option') || [],
    ).map((o) => (o.textContent || '').trim())
    document.body.dispatchEvent(new MouseEvent('mousedown', { bubbles: true }))
    await sleep(400)
  }

  // 7) 还原：选项池回基线（后端会连带清掉单元格里刚写入的值）
  await fetch('/api/column-settings', {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ options: [{ id: f0.id, options: out.baseline.options }] }),
  })
  const f2 = (await getCols()).find((f) => f.key === 'module')
  out.restored = {
    options: f2.options,
    matchesBaseline: JSON.stringify(f2.options) === JSON.stringify(out.baseline.options),
  }
  out.valueAfterRestore = (await (
    await fetch(`/api/nodes/case/${caseId}/values`)
  ).json()).find((v) => v.fieldId === f0.id)?.value

  return out
})()
