(async () => {
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
  const qa = (s) => Array.from(document.querySelectorAll(s))
  const out = {}

  for (let i = 0; i < 80; i++) {
    if (qa('.ant-table-tbody > tr').some((r) => !r.classList.contains('ant-table-measure-row')))
      break
    await sleep(250)
  }

  const heads = qa('.ant-table-thead > tr > th').map((th) => (th.textContent || '').trim())
  const idxOf = (l) => heads.findIndex((h) => h.startsWith(l))
  const upIdx = idxOf('更新时间')
  const prIdx = idxOf('优先级')
  out.upIdx = upIdx
  out.prIdx = prIdx
  if (upIdx < 0 || prIdx < 0) {
    out.error = '找不到 更新时间 / 优先级 列'
    return out
  }

  const rowByCode = (code) =>
    qa('.ant-table-tbody > tr')
      .filter((r) => !r.classList.contains('ant-table-measure-row'))
      .find((r) => (r.textContent || '').includes(code))

  const TARGET = 'TC-0005'
  const row = rowByCode(TARGET)
  if (!row) {
    out.error = `${TARGET} 不在当前页`
    return out
  }

  const txt = (r, i) => (r && r.children[i] ? (r.children[i].textContent || '').trim() : null)
  out.beforeUpdated = txt(row, upIdx)
  out.beforePriority = txt(row, prIdx)

  // 1) 进编辑态：点「优先级」单元格
  const prCell = row.children[prIdx]
  const opener = prCell.querySelector('.select-cell') || prCell
  opener.click()
  await sleep(900)
  out.editorMounted = !!prCell.querySelector('.ant-select')
  out.openerClass = opener.className

  // 2) 下拉挂在 body 下（portal），取可见的那个
  const dd = qa('.ant-select-dropdown')
    .filter((d) => !d.className.includes('hidden'))
    .pop()
  out.dropdownFound = !!dd
  if (!dd) return out

  const opts = Array.from(dd.querySelectorAll('.ant-select-item-option'))
  out.options = opts.map((o) => (o.textContent || '').trim())
  const other = opts.find((o) => (o.textContent || '').trim() !== out.beforePriority)
  out.picked = other ? (other.textContent || '').trim() : null
  if (!other) return out

  // 3) 点一个「不同的」选项
  other.click()
  await sleep(1100)

  // 4) 重新 query（React 会整行重挂，沿用旧引用读到的是过期节点）
  out.afterUpdated = txt(rowByCode(TARGET), upIdx)
  out.afterPriority = txt(rowByCode(TARGET), prIdx)
  out.updatedCellChanged = out.afterUpdated !== out.beforeUpdated
  out.priorityChanged = out.afterPriority === out.picked

  const d = new Date()
  const p = (n) => String(n).padStart(2, '0')
  out.clientNow = `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`
  return out
})()
