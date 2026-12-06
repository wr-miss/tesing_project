// 探针2 断言：无选项字段的下拉应给出「去表头设置」的引导，且不提"新增"。
;(() => {
  const out = {}
  const dd = document.querySelector('.ant-select-dropdown')
  const txt = dd ? dd.innerText || '' : ''
  out.dropdownFound = !!dd
  out.dropdownVisible = !!dd && !dd.classList.contains('ant-select-dropdown-hidden')
  out.guideBoxPresent = !!document.querySelector('.select-no-option')
  out.saysNoOption = txt.includes('该字段暂无选项')
  out.hasGoToFieldsBtn = txt.includes('表头设置')
  out.hasInlineAdd = txt.includes('新增选项') || txt.includes('输入文字即可新增选项')
  out.dropdownText = txt.replace(/\s+/g, ' ').slice(0, 160)
  out.PASS = out.dropdownVisible && out.guideBoxPresent && out.saysNoOption && out.hasGoToFieldsBtn && !out.hasInlineAdd
  return out
})()
