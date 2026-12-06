(async () => {
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
  const qa = (s) => Array.from(document.querySelectorAll(s))
  const out = {}

  // 等表格真正挂上（antd 的测量行不算）
  for (let i = 0; i < 80; i++) {
    if (qa('.ant-table-tbody > tr').some((r) => !r.classList.contains('ant-table-measure-row'))) break
    await sleep(250)
  }

  const headCells = qa('.ant-table-thead > tr > th')
  const idxOf = (label) =>
    headCells.findIndex((th) => (th.textContent || '').trim().startsWith(label))
  out.updatedIdx = idxOf('更新时间')
  out.createdIdx = idxOf('创建时间')
  out.headers = headCells.map((th) => (th.textContent || '').trim())

  const rows = qa('.ant-table-tbody > tr').filter(
    (r) => !r.classList.contains('ant-table-measure-row'),
  )
  out.rowCount = rows.length

  const cell = (tr, i) =>
    i >= 0 && tr.children[i] ? (tr.children[i].textContent || '').trim() : null

  out.cases = []
  for (const tr of rows) {
    const m = (tr.textContent || '').match(/TC-\d+/)
    if (!m) continue
    out.cases.push({
      code: m[0],
      updatedAt: cell(tr, out.updatedIdx),
      createdAt: cell(tr, out.createdIdx),
    })
    if (out.cases.length >= 8) break
  }
  return out
})()
