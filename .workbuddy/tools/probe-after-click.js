/**
 * 「真实鼠标点一下单/多选单元格」之后的状态断言（配合 --click 使用）。
 *
 * 这一步的意义：此前用 element.click() 验证过「点得通」，但合成点击会绕过命中测试，
 * 证明不了真鼠标点得动。这里由 CDP 派发真正的 mousePressed/mouseReleased，
 * 再看下拉是不是**当场就展开**了 —— 旧实现只 autoFocus 不展开，
 * 用户点完只看到一个空壳，观感就是「点了没反应」。
 */
(() => {
  const dd = document.querySelector('.ant-select-dropdown')
  const cs = dd ? getComputedStyle(dd) : null
  const r = dd ? dd.getBoundingClientRect() : null

  // headless 下 antd 弹层常卡在入场动画第一帧（opacity: 0），DOM 正常但截图拍不到。
  // 为让截图如实反映布局，这里只关掉动画/透明度，不动任何尺寸与颜色。
  const st = document.createElement('style')
  st.id = 'probe-neutralise-motion'
  st.textContent =
    '.ant-select-dropdown{animation:none !important;transition:none !important;opacity:1 !important;}'
  document.head.appendChild(st)

  return {
    dropdownInDom: !!dd,
    dropdownVisible: !!r && r.width > 0 && r.height > 0,
    dropdownOpacity: cs ? cs.opacity : null,
    dropdownRect: r ? { w: Math.round(r.width), h: Math.round(r.height) } : null,
    dropdownClass: dd ? String(dd.className) : null,
    options: dd ? dd.querySelectorAll('.ant-select-item-option').length : 0,
    optionLabels: dd
      ? Array.from(dd.querySelectorAll('.ant-select-item-option-content'))
          .slice(0, 6)
          .map((e) => e.textContent?.trim())
      : [],
    // 编辑态本身是否已挂上（.ant-select-selector 是 Select 的宿主）
    editorMounted: !!document.querySelector('.ant-select-selector'),
    guideText: dd ? dd.textContent?.replace(/\s+/g, ' ').trim().slice(0, 40) : null,
  }
})()
