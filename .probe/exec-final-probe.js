(() => {
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
  const results = {}
  const byText = (sel, txt) =>
    [...document.querySelectorAll(sel)].find((el) => (el.textContent || '').includes(txt))
  const btnExact = (txt) =>
    [...document.querySelectorAll('button')].find(
      (el) => (el.textContent || '').trim() === txt,
    )

  async function run() {
    // 1. 选项目：侧栏第一个 Select（placeholder=切换项目）
    const projSelect = document.querySelector('.ant-select')
    projSelect.dispatchEvent(new MouseEvent('mousedown', { bubbles: true }))
    await sleep(600)
    const opt = document.querySelector('.ant-select-item-option')
    if (!opt) return { error: 'no project option' }
    const projName = opt.textContent
    opt.dispatchEvent(new MouseEvent('mousedown', { bubbles: true }))
    opt.dispatchEvent(new MouseEvent('click', { bubbles: true }))
    await sleep(1500)
    results.projectSelected = projName

    // 2. 切到执行
    const segExec = byText('.ant-segmented-item', '执行')
    if (!segExec) return { error: 'no exec segmented' }
    ;(segExec.querySelector('input') || segExec).click()
    await sleep(1500)

    // 3. 「环境与版本」按钮存在并打开
    const cfgBtn = byText('button', '环境与版本')
    results.configBtnExists = !!cfgBtn
    cfgBtn.click()
    await sleep(800)
    results.configModalOpen = !!byText('.ant-modal-title', '环境与版本管理')
    results.envTabContent = !!byText('.ant-tabs-tab-pane .ant-table', '环境') || !!document.querySelector('.ant-tabs-tabpane-active .ant-table')
    const verTab = byText('.ant-tabs-tab', '版本')
    verTab.click()
    await sleep(800)
    results.versionTabActive = byText('.ant-tabs-tab-active', '版本') != null
    results.versionPane = !!document.querySelector('.ant-tabs-tabpane-active')
    document.querySelector('.ant-modal-close').click()
    await sleep(500)

    // 4. 切到执行概览，展开第一行，点击桶内批次
    const segOverview = byText('.ant-segmented-item', '执行概览')
    ;(segOverview.querySelector('input') || segOverview).click()
    await sleep(1200)
    const overviewTable = document.querySelector('.exec-overview .ant-table-tbody')
    results.overviewRows = overviewTable ? overviewTable.querySelectorAll('.ant-table-row').length : 0
    const expandIcon = document.querySelector('.exec-overview .ant-table-row-expand-icon')
    results.expandIconExists = !!expandIcon
    if (expandIcon) {
      expandIcon.click()
      await sleep(800)
      const innerRows = document.querySelectorAll('.exec-overview .ant-table-tbody .ant-table-row')
      // 找到内层表里含「第 1 轮」的行并点击
      const runRow = [...document.querySelectorAll('.exec-overview .ant-table-row')].find((r) =>
        (r.textContent || '').includes('第 1 轮'),
      )
      results.innerRunRowFound = !!runRow
      if (runRow) {
        runRow.dispatchEvent(new MouseEvent('click', { bubbles: true }))
        await sleep(1200)
      }
    }
    // 断言：已切回批次页签，且台账详情展示对应批次
    results.backToBatches = !!byText('.ant-segmented-item-selected', '批次执行')
    results.detailTitleShown = (document.body.textContent || '').includes('长辈版搜索功能问题修复 · V8.7.0 · 冒烟测试 · 第1轮')

    // 5. 台账不再有「执行人」列
    results.executorColumnGone = !byText('.ant-table-thead th', '执行人')

    // 6. 编辑弹窗（批次详情里的「编辑」按钮，精确匹配避免点到顶栏「编辑记录」）：执行端字段存在
    const editBtn = btnExact('编辑')
    if (editBtn && !editBtn.disabled) {
      editBtn.click()
      await sleep(800)
      results.editModalOpen = !!byText('.ant-modal-title', '编辑批次')
      const labels = [...document.querySelectorAll('.ant-modal .exec-form-row label')].map((l) => l.textContent)
      results.editFormLabels = labels
      document.querySelector('.ant-modal-close')?.click()
      await sleep(400)
    }

    // 7. 新建批次弹窗：有执行端字段，无执行人
    const createBtn = btnExact('新建批次')
    createBtn.click()
    await sleep(800)
    results.createModalOpen = !!byText('.ant-modal-title', '新建执行批次')
    const createLabels = [...document.querySelectorAll('.ant-modal .exec-form-row label')].map((l) => l.textContent)
    results.createFormLabels = createLabels
    document.querySelector('.ant-modal-close')?.click()
    await sleep(400)

    return results
  }
  return run()
})()
