/**
 * 图片格「拖入 / 粘贴」端到端验证。
 *
 * 走完整链路：合成 drop / paste 事件 → React 回调 → /api/attachments 上传 →
 * 缩略图回填到该单元格 → 再从 <img src> 反解出附件 id → 调 DELETE 清场并确认 404。
 * 验证完自动清理，不留测试数据。
 */
(async () => {
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
  const B64 =
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8DwHwAFAAH/q842iQAAAABJRU5ErkJggg=='
  const bytes = Uint8Array.from(atob(B64), (c) => c.charCodeAt(0))
  const makeFile = (name) => new File([bytes], name, { type: 'image/png' })

  const out = {}
  const cell = document.querySelector('.attach-cell')
  if (!cell) return { error: 'no .attach-cell found' }
  const zone = cell.querySelector('.attach-zone')
  if (!zone) return { error: 'no .attach-zone found' }

  const thumbIds = () =>
    Array.from(zone.querySelectorAll('.attach-thumb img')).map((img) =>
      Number((img.getAttribute('src') || '').match(/attachments\/(\d+)\//)?.[1] ?? 0),
    )
  const waitUntil = async (fn, ms = 4000) => {
    const t0 = Date.now()
    while (Date.now() - t0 < ms) {
      if (fn()) return true
      await sleep(100)
    }
    return false
  }

  out.before = { thumbs: thumbIds().length }

  // —— 1. 拖拽 ——
  const dtDrop = new DataTransfer()
  dtDrop.items.add(makeFile('probe-drop.png'))
  zone.dispatchEvent(
    new DragEvent('dragenter', { bubbles: true, cancelable: true, dataTransfer: dtDrop }),
  )
  zone.dispatchEvent(
    new DragEvent('dragover', { bubbles: true, cancelable: true, dataTransfer: dtDrop }),
  )
  await sleep(80)
  // 悬停高亮层应当出现，用户才知道「可以松手了」
  const overlay = cell.querySelector('.attach-drop-overlay')
  out.dragoverHighlight = overlay ? getComputedStyle(overlay).display : null

  zone.dispatchEvent(new DragEvent('drop', { bubbles: true, cancelable: true, dataTransfer: dtDrop }))
  out.dropUploaded = await waitUntil(() => thumbIds().length > out.before.thumbs)
  out.afterDrop = { thumbs: thumbIds().length, ids: thumbIds() }
  // 落点高亮应当已经收起
  out.dragoverCleared = overlay ? getComputedStyle(overlay).display : null

  // —— 2. 粘贴 ——
  // 先聚焦这一格：焦点 = 「当前粘贴目标」，粘贴处理器靠它决定贴到哪
  zone.focus()
  await sleep(60)
  out.focusedZone = document.activeElement?.className ?? null

  const dtPaste = new DataTransfer()
  dtPaste.items.add(makeFile('probe-paste.png'))
  document.dispatchEvent(
    new ClipboardEvent('paste', { bubbles: true, cancelable: true, clipboardData: dtPaste }),
  )
  out.pasteUploaded = await waitUntil(() => thumbIds().length > out.afterDrop.thumbs)
  out.afterPaste = { thumbs: thumbIds().length, ids: thumbIds() }

  // —— 3. 服务端确实落库（不只是前端乐观更新）——
  const ids = thumbIds()
  if (ids.length) {
    const res = await fetch(`/api/attachments/${ids[0]}/file`)
    out.fileServed = { status: res.status, type: res.headers.get('content-type') }
  }

  // —— 4. 清场：删除本次上传的两个附件，并确认文件也已消失 ——
  out.cleanup = []
  for (const id of ids) {
    const del = await fetch(`/api/attachments/${id}`, { method: 'DELETE' })
    const after = await fetch(`/api/attachments/${id}/file`)
    out.cleanup.push({ id, deleteStatus: del.status, refetchStatus: after.status })
  }
  out.finalThumbs = thumbIds().length
  return out
})()
