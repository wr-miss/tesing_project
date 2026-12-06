/**
 * Regression probe for the CopyableCell refactor:
 *  - clicking an editable cell still opens the inline editor
 *  - the copy affordance still exists (now a native title instead of antd Tooltip)
 *  - the attachment strip does not swallow the click
 */
(async () => {
  const waitFor = async (sel, timeoutMs) => {
    const t0 = Date.now()
    while (Date.now() - t0 < timeoutMs) {
      if (document.querySelector(sel)) return true
      await new Promise((r) => setTimeout(r, 200))
    }
    return false
  }
  if (!(await waitFor('.case-table-body-host', 30000))) return { error: 'no table' }
  await waitFor('.case-table-body-host .attach-strip', 20000)

  const host = document.querySelector('.case-table-body-host')
  const clickable = (el) => {
    el.dispatchEvent(new MouseEvent('mousedown', { bubbles: true }))
    el.dispatchEvent(new MouseEvent('mouseup', { bubbles: true }))
    el.click()
  }

  // 用例行的「备注」单元格：.attach-cell 只有用例行才有，用它定位保证是 case 行
  const strip = host.querySelector('.attach-strip')
  const attachCell = strip && strip.closest('.attach-cell')
  const copyable = attachCell && attachCell.querySelector('.copyable-cell')

  const out = {
    foundAttachCell: !!attachCell,
    copyIconCount: host.querySelectorAll('.copy-icon').length,
    copyIconHasTitle: (() => {
      const ic = host.querySelector('.copy-icon')
      return ic ? ic.getAttribute('title') : null
    })(),
    antdTooltipNodes: host.querySelectorAll('.ant-tooltip').length,
  }

  // 1) 点可编辑单元格 → 应出现输入控件（文本域或下拉）
  if (copyable) {
    clickable(copyable)
    await new Promise((r) => setTimeout(r, 500))
    out.editorOpened = !!(
      host.querySelector('.ant-input') || host.querySelector('.ant-select')
    )
    out.editorTag = (() => {
      const ta = host.querySelector('.ant-input')
      const se = host.querySelector('.ant-select')
      return ta ? 'input/textarea' : se ? 'select' : null
    })()
    // 点空白处收起，避免影响后续
    document.body.click()
    await new Promise((r) => setTimeout(r, 200))
  }

  // 2) 点附件条里的上传按钮不应触发表格编辑
  const addBtn = attachCell && attachCell.querySelector('.attach-add')
  if (addBtn) {
    const before = host.querySelector('.ant-input') || host.querySelector('.ant-select')
    addBtn.click()
    await new Promise((r) => setTimeout(r, 300))
    const after = host.querySelector('.ant-input') || host.querySelector('.ant-select')
    out.uploadClickOpensEditor = !!after && !before
  }

  return out
})()
