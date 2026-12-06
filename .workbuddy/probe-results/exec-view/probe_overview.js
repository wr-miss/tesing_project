(async () => {
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
  await sleep(1800)

  const q = (s) => document.querySelector(s)
  const qa = (s) => Array.from(document.querySelectorAll(s))
  const txt = (el) => (el ? (el.textContent || '').trim() : null)
  const out = {}

  out.overviewVisible = !!q('.exec-overview')
  out.batchesPanelGone = !q('.exec-body')

  const rows = qa('.exec-overview .ant-table-tbody > tr').filter(
    (r) => !r.classList.contains('ant-table-measure-row'),
  )
  out.bucketRows = rows.length
  out.headers = qa('.exec-overview .ant-table-thead th').map((e) => txt(e))
  out.firstBucket = rows[0] ? (rows[0].textContent || '').replace(/\s+/g, ' ').trim() : null

  // 空态文案（有数据时不该出现）
  out.emptyText = txt(q('.exec-overview .ant-empty-description'))

  return out
})()
