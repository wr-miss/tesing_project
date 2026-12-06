(async () => {
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
  // React 切视图 + 拉数据需要几拍；断言前必须重新 query（旧引用会被整棵换掉）
  await sleep(2500)

  const q = (s) => document.querySelector(s)
  const qa = (s) => Array.from(document.querySelectorAll(s))
  const txt = (el) => (el ? (el.textContent || '').trim() : null)
  const out = {}

  const view = q('.exec-view')
  out.execVisible = !!view
  out.libraryTableGone = !q('.case-table-viewport')

  out.runCount = qa('.exec-run-item').length
  out.activeRunTitle = txt(q('.exec-run-item.active .ant-typography'))

  out.detailVisible = !!q('.exec-detail')
  out.detailTitle = txt(q('.exec-detail-title h5'))
  out.rateValue = txt(q('.exec-detail-rate-value'))

  // 汇总卡：读每一格的 label + value
  out.stats = qa('.exec-stat').map((s) => ({
    label: txt(s.querySelector('.exec-stat-label')),
    value: txt(s.querySelector('.exec-stat-value')),
  }))

  // 台账行数 + 结论编辑器是否真的挂上了（antd6：用 .ant-select，别用 .ant-select-selector）
  // 注意：antd Table 会插一行隐藏的 measure row，必须先剔掉，否则「第一行」永远是空行。
  const rows = qa('.exec-detail-table .ant-table-tbody > tr').filter(
    (r) => !r.classList.contains('ant-table-measure-row'),
  )
  out.ledgerRows = rows.length
  out.resultEditors = qa('.exec-detail-table .ant-table-tbody .ant-select').length

  // 第一行：结论 + 备注。
  // 关键：一行的第一个 <input> 是「结论」Select 内部的搜索框，不是备注输入框 ——
  // 用 row.querySelector('input') 会稳定取错（拿到空值），从而误判「备注没回填」。
  // 所以必须按单元格下标定位：0=编号 1=用例 2=结论 3=备注 4=执行人。
  const first = rows[0]
  if (first) {
    out.firstCode = txt(first.querySelector('.exec-code'))
    out.firstResultCellText = txt(first.children[2])
    const inp = first.children[3] ? first.children[3].querySelector('input') : null
    out.firstRowRemark = inp ? inp.value : null
  }

  // 「失败」那一行的备注是否原样回填（端到端：写库 → 回填）
  const failRow = rows.find((r) => txt(r.children[2]) === '失败')
  out.failRowFound = !!failRow
  if (failRow) {
    const inp = failRow.children[3] ? failRow.children[3].querySelector('input') : null
    out.failRowRemark = inp ? inp.value : null
    out.failRowResult = txt(failRow.children[2])
  }

  // 列表 + 详情面板的实际可用宽度，用来判断列宽预算是否合理
  out.detailWidth = q('.exec-detail') ? Math.round(q('.exec-detail').getBoundingClientRect().width) : null
  out.tableWidth = q('.exec-detail-table .ant-table') ? Math.round(q('.exec-detail-table .ant-table').getBoundingClientRect().width) : null
  // 备注列是否被压扁（真正要能看清的一列）
  const remarkCell = first ? first.children[3] : null
  out.remarkColWidth = remarkCell ? Math.round(remarkCell.getBoundingClientRect().width) : null

  out.rateIs50 = out.rateValue === '50%'

  return out
})()
