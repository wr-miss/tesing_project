/**
 * Attachment UI probe: confirms the screenshot strips render inside the
 * 备注 / 测试数据 cells, that stored thumbnails actually load, and scrolls the
 * table to the far right so the follow-up screenshot shows those columns.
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
  if (!(await waitFor('.case-table-body-host', 30000))) {
    return { error: 'case-table-body-host not found within 30s' }
  }
  await waitFor('.case-table-body-host tbody tr, .case-table-body-host .ant-table-row', 30000)
  // 附件条会立刻出现（空条也有上传按钮），缩略图要等异步取附件回来才算数
  await waitFor('.attach-strip', 20000)
  await waitFor('.case-table-body-host .attach-thumb img', 20000)

  const headers = [...document.querySelectorAll('.case-table-body-host .ant-table-thead th')].map(
    (th) => (th.innerText || '').trim(),
  )
  const strips = document.querySelectorAll('.case-table-body-host .attach-strip')
  const adds = document.querySelectorAll('.case-table-body-host .attach-add')
  const thumbs = [...document.querySelectorAll('.case-table-body-host .attach-thumb img')]

  // 等图片真正解码完成，才能判断缩略图是否加载成功
  await Promise.all(
    thumbs.map(
      (img) =>
        new Promise((resolve) => {
          if (img.complete && img.naturalWidth > 0) return resolve()
          img.addEventListener('load', resolve, { once: true })
          img.addEventListener('error', resolve, { once: true })
          setTimeout(resolve, 3000)
        }),
    ),
  )

  const imageStates = thumbs.slice(0, 6).map((img) => ({
    src: img.getAttribute('src'),
    naturalWidth: img.naturalWidth,
    naturalHeight: img.naturalHeight,
    renderedW: Math.round(img.getBoundingClientRect().width),
    renderedH: Math.round(img.getBoundingClientRect().height),
  }))

  // 横向滚到最右，让截图列进入截图范围
  const body = document.querySelector('.case-table-body-host .ant-table-body')
  if (body) {
    body.scrollLeft = body.scrollWidth
    await new Promise((r) => setTimeout(r, 700))
  }

  return {
    headers,
    stripCount: strips.length,
    addButtonCount: adds.length,
    thumbCount: thumbs.length,
    imageStates,
    scrolledLeft: body ? Math.round(body.scrollLeft) : null,
    attachHeaderIndex: headers.findIndex((h) => h === '备注'),
    testDataHeaderIndex: headers.findIndex((h) => h === '测试数据'),
  }
})()
