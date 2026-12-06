/**
 * 只拍不改：打开「所属模块」单元格 → 输入一个值 → 停在下拉展开态，交给截图。
 * 全程不写入任何数据。
 */
(async () => {
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

  // headless 里 antd 弹层会停在入场动画的第一帧（opacity:0），先冻结动画才拍得到
  const st = document.createElement('style')
  st.textContent = `
    .ant-select-dropdown, .ant-slide-up-appear, .ant-slide-up-enter, .ant-slide-up {
      animation: none !important;
      opacity: 1 !important;
      transform: none !important;
    }`
  document.head.appendChild(st)

  const idx = Array.from(document.querySelectorAll('.ant-table-thead th')).findIndex((th) =>
    (th.innerText || '').trim().startsWith('所属模块'),
  )
  const cell = Array.from(document.querySelectorAll('.ant-table-tbody tr.ant-table-row'))
    .map((tr) => tr.querySelectorAll('td')[idx]?.querySelector('.select-cell.is-editable'))
    .find(Boolean)
  if (!cell) return { error: '找不到「所属模块」可编辑单元格' }

  cell.click()
  await sleep(800)
  const dd = Array.from(document.querySelectorAll('.ant-select-dropdown')).find(
    (d) => !d.classList.contains('ant-select-dropdown-hidden'),
  )
  // 搜索框长在单元格里的选择器上，不在弹层里
  const input =
    document.querySelector('.ant-select-selection-search-input') ||
    (document.activeElement?.tagName === 'INPUT' ? document.activeElement : null)
  if (input) {
    const setter = Object.getOwnPropertyDescriptor(
      window.HTMLInputElement.prototype,
      'value',
    ).set
    setter.call(input, '登录模块')
    input.dispatchEvent(new Event('input', { bubbles: true }))
    await sleep(700)
  }
  const btn = dd?.querySelector('.select-create .ant-btn')
  return {
    dropdown: !!dd,
    createButton: btn?.textContent?.trim() ?? null,
    rect: dd ? dd.getBoundingClientRect().toJSON() : null,
    opacity: dd ? getComputedStyle(dd).opacity : null,
  }
})()
