(async () => {
  // 中和 antd 入场动画，避免 headless 卡在第一帧导致误判
  const st = document.createElement('style')
  st.textContent = `
    .ant-select-dropdown, .ant-modal, .ant-drawer, .ant-segmented-thumb {
      animation: none !important; transition: none !important; opacity: 1 !important;
    }`
  document.head.appendChild(st)

  const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
  await sleep(600)

  // 这一步只为「把页面切到执行视图」——用它当 setup，不是为了验证可点性。
  // 可点性由后面那次真实鼠标点击（--click 内层「执行概览」）来证明。
  const outer = Array.from(document.querySelectorAll('.app-main-header .ant-segmented-item')).find(
    (e) => (e.textContent || '').trim() === '执行',
  )
  if (outer) outer.click()

  // 等 React 挂上执行视图，后面的 --click 才解析得到内层分段控件
  await sleep(2500)

  return {
    switchedToExec: !!document.querySelector('.exec-view'),
    innerTabLabels: Array.from(
      document.querySelectorAll('.exec-toolbar .ant-segmented-item'),
    ).map((e) => (e.textContent || '').trim()),
  }
})()
