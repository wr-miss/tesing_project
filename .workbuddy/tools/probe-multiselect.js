/**
 * 多选单元格的行为验证（验证完自动把原值写回，不留痕迹）。
 *
 * 改这里的原因：旧实现每次 onChange 都 saveValue → setEditing(null)，
 * 于是多选字段「选一个编辑器就被关掉」，用户得反复点开同一个格子。
 * 现在 onChange 带 { keepOpen: true }，要验证的正是：
 *   选完一项后下拉还在、编辑器还在、能继续选第二项。
 *
 * 顺带守住一个陷阱：open 是受控的，若在 onBlur 里把它置 false，
 * 单元格会卡在一个「打不开的下拉」上。所以这里也断言收起后编辑器确实退出了。
 */
(async () => {
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
  const out = {}

  const row = document.querySelector('.ant-table-tbody tr.ant-table-row[data-row-key^="c-"]')
  if (!row) return { error: 'no case row found' }
  const rowKey = row.getAttribute('data-row-key')
  const caseId = Number(String(rowKey).replace(/^c-/, ''))
  out.rowKey = rowKey
  out.caseId = caseId

  const cols = await (await fetch('/api/column-settings')).json()
  const multi = cols.fields.find((f) => f.type === 'multi' || f.type === 'multi_select')
  if (!multi) return { error: 'no multi field' }
  out.field = { id: multi.id, name: multi.name, options: multi.options }

  // 用表头文字定位列下标，比按 fields 顺序硬数更稳
  const ths = Array.from(document.querySelectorAll('.ant-table-thead > tr > th'))
  const idx = ths.findIndex((th) => (th.textContent || '').includes(multi.name))
  if (idx < 0) return { error: 'column not found: ' + multi.name, headers: ths.map((t) => t.textContent) }
  out.columnIndex = idx
  const cell = row.children[idx]?.querySelector('.select-cell')
  if (!cell) return { error: 'no select-cell in column ' + multi.name }

  const chips = () => Array.from(cell.querySelectorAll('.select-chip')).map((e) => e.textContent)
  const original = await (await fetch(`/api/nodes/case/${caseId}/values`)).json()
  const originalMulti = (original.find((v) => v.fieldId === multi.id) || {}).value ?? null
  out.before = { chips: chips(), apiValue: originalMulti }

  // —— 打开编辑器（等价于点一下单元格）——
  cell.click()
  await sleep(500)
  const dd = () => document.querySelector('.ant-select-dropdown')
  out.opened = {
    dropdown: !!dd(),
    options: dd() ? dd().querySelectorAll('.ant-select-item-option').length : 0,
  }

  // 挑一个「当前没选中」的选项：选已选中的会被 antd 当成取消勾选，
  // 那样断言就分不清「保存成功」和「值恰好变成空数组」了。
  const pickUnselected = async () => {
    const opts = dd() ? Array.from(dd().querySelectorAll('.ant-select-item-option')) : []
    const target = opts.find((o) => !o.classList.contains('ant-select-item-option-selected'))
    if (!target) return null
    const label = target.textContent?.trim() ?? null
    target.click()
    await sleep(600)
    return label
  }
  const apiValue = async () =>
    (await (await fetch(`/api/nodes/case/${caseId}/values`)).json()).find(
      (v) => v.fieldId === multi.id,
    )?.value

  // —— 关键断言：选完一项，下拉与编辑器都还在 ——
  out.pickedLabel = await pickUnselected()
  out.afterPick = {
    dropdownStillOpen: !!dd(),
    editorStillMounted: !!document.querySelector('.ant-select-selector'),
    selectedTagsInEditor: document.querySelectorAll('.ant-select-selection-item').length,
    selectionSaved: await apiValue(),
  }

  // —— 再选第二项，证明「不用重开」——
  out.pickedLabel2 = await pickUnselected()
  out.afterSecondPick = {
    dropdownStillOpen: !!dd(),
    selectedTagsInEditor: document.querySelectorAll('.ant-select-selection-item').length,
    selectionSaved: await apiValue(),
  }

  // —— 点外面收起：编辑器必须退出（否则会卡在「打不开的下拉」上）——
  document.body.dispatchEvent(new MouseEvent('mousedown', { bubbles: true }))
  document.body.click()
  await sleep(700)
  // 重新查一遍 DOM：React 重渲染会把旧节点整棵换掉，沿用旧引用会读到过期的内容
  const freshRow = document.querySelector(`.ant-table-tbody tr.ant-table-row[data-row-key="${rowKey}"]`)
  const freshCell = freshRow?.children[idx]?.querySelector('.select-cell')
  out.afterClose = {
    dropdownGone: !dd() || getComputedStyle(dd()).display === 'none',
    editorUnmounted: !document.querySelector('.ant-select-selector'),
    chipsInCell: freshCell
      ? Array.from(freshCell.querySelectorAll('.select-chip')).map((e) => e.textContent)
      : null,
    matchesApi: freshCell
      ? JSON.stringify(
          Array.from(freshCell.querySelectorAll('.select-chip')).map((e) => e.textContent),
        ) === JSON.stringify(await apiValue())
      : null,
  }

  // —— 把原值写回 ——
  const restore = await fetch(`/api/nodes/case/${caseId}/values`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify([{ fieldId: multi.id, value: originalMulti }]),
  })
  const verify = (await (await fetch(`/api/nodes/case/${caseId}/values`)).json()).find(
    (v) => v.fieldId === multi.id,
  )?.value
  out.restored = { status: restore.status, value: verify }

  return out
})()
