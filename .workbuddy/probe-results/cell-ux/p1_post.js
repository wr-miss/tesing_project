// 探针1 断言：优先级下拉里应当有「清空选择」、**没有**「新增选项」。
;(() => {
  const out = {}
  const dd = document.querySelector('.ant-select-dropdown')
  const txt = dd ? dd.innerText || '' : ''
  out.dropdownFound = !!dd
  out.dropdownVisible = !!dd && !dd.classList.contains('ant-select-dropdown-hidden')
  out.hasClearAction = txt.includes('清空选择')
  out.hasInlineAdd = txt.includes('新增选项') || txt.includes('输入文字即可新增选项')
  out.optionCount = dd ? dd.querySelectorAll('.ant-select-item-option').length : 0
  out.optionTexts = dd
    ? [...dd.querySelectorAll('.ant-select-item-option')].map((o) => (o.textContent || '').trim())
    : []
  out.dropdownText = txt.replace(/\s+/g, ' ').slice(0, 160)
  // 断言：有选项的字段，下拉里不该出现任何新增入口
  out.PASS = out.dropdownVisible && out.hasClearAction && !out.hasInlineAdd && out.optionCount > 0
  return out
})()
