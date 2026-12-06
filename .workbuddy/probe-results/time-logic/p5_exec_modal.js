(async () => {
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
  const seg = Array.from(document.querySelectorAll('.ant-segmented-item')).find((s) =>
    (s.textContent || '').includes('执行'),
  )
  if (seg) {
    seg.querySelector('input')?.click()
    seg.click()
  }
  await sleep(1500)
  const btn = Array.from(document.querySelectorAll('button')).find((b) =>
    (b.textContent || '').includes('新建批次'),
  )
  if (btn) btn.click()
  await sleep(900)
  const labels = Array.from(document.querySelectorAll('.exec-form-row label')).map(
    (l) => l.textContent,
  )
  const modalTitle = document.querySelector('.ant-modal-title')?.textContent
  // 关掉弹窗，避免残留状态
  document.querySelector('.ant-modal-close')?.click()
  return { modalTitle, labels }
})()
