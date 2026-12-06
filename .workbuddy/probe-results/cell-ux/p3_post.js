// 探针3 断言：点过备注格之后
//  (a) 恰好一格处于「粘贴目标」选中态；角标文案可见；
//  (b) 截图条在**文本编辑态**下依然存在（这条是这轮修的核心问题）。
;(() => {
  const out = {}
  const targets = [...document.querySelectorAll('.attach-cell.is-target')]
  out.targetCount = targets.length
  out.targetIsTheClickedCell = !!document.querySelector('#probe-target.attach-cell.is-target')
  out.chipText = (document.querySelector('.attach-target-chip')?.textContent || '').trim()

  const cell = document.querySelector('#probe-target')
  out.textareaPresent = !!cell?.querySelector('textarea')
  out.stripStillThereWhileEditing = !!cell?.querySelector('.attach-zone')
  out.addBtnPresent = !!cell?.querySelector('.attach-empty-drop, .attach-add')

  // 选中环真的画出来了吗（computed outline-color 不能是透明的）
  const oc = cell ? getComputedStyle(cell).outlineColor : ''
  out.outlineColor = oc
  out.outlineVisible = !!oc && !/rgba\(0,\s*0,\s*0,\s*0\)/.test(oc) && oc !== 'transparent'

  out.PASS =
    out.targetCount === 1 &&
    out.targetIsTheClickedCell &&
    out.chipText.includes('粘贴目标') &&
    out.stripStillThereWhileEditing &&
    out.outlineVisible
  return out
})()
