(() => {
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
  const byText = (sel, txt) =>
    [...document.querySelectorAll(sel)].find((el) => (el.textContent || '').includes(txt))
  async function run() {
    const projSelect = document.querySelector('.ant-select')
    projSelect.dispatchEvent(new MouseEvent('mousedown', { bubbles: true }))
    await sleep(600)
    const opt = document.querySelector('.ant-select-item-option')
    opt.dispatchEvent(new MouseEvent('mousedown', { bubbles: true }))
    opt.dispatchEvent(new MouseEvent('click', { bubbles: true }))
    await sleep(1500)
    const segExec = byText('.ant-segmented-item', '执行')
    ;(segExec.querySelector('input') || segExec).click()
    await sleep(1500)
    const cfgBtn = [...document.querySelectorAll('button')].find(
      (el) => (el.textContent || '').trim() === '环境与版本',
    )
    cfgBtn.click()
    await sleep(800)
    // 环境页签信息
    const envPane = document.querySelector('.ant-tabs-tabpane-active')
    const envRows = envPane ? envPane.querySelectorAll('.ant-table-row').length : 0
    const envHasAdd = envPane ? !!byText('.ant-tabs-tabpane-active button', '新增') : false
    // 切到版本页签
    byText('.ant-tabs-tab', '版本').click()
    await sleep(900)
    const verPane = [...document.querySelectorAll('.ant-tabs-tabpane')].find(
      (p) => p.style.display !== 'none' && p.offsetParent !== null,
    )
    const verInfo = {
      verPaneFound: !!verPane,
      verHasReqSelect: verPane ? !!verPane.querySelector('.ant-select') : false,
      verRows: verPane ? verPane.querySelectorAll('.ant-table-row').length : 0,
      verHasAdd: verPane ? !!byText('.ant-tabs-tabpane button', '新增') : false,
    }
    return { envRows, envHasAdd, ...verInfo }
  }
  return run()
})()
