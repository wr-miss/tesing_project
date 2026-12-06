/**
 * Probe: switch the sidebar project selector to a given project name, then
 * report how many table rows are rendered.
 *
 * Expects `window.__PROBE_PROJECT` to be set, or falls back to '__perf__'.
 * Used to point the perf probe at the fixture project without manual clicking.
 */
(async () => {
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
  const want = window.__PROBE_PROJECT || '__perf__'

  const label = () =>
    (document.querySelector('.app-sider-project .ant-select-selection-item')?.textContent || '').trim()

  if (label() === want) return { switched: false, alreadyOn: want, rows: document.querySelectorAll('.case-table-body-host tbody tr').length }

  const selector = document.querySelector('.app-sider-project .ant-select-selector')
  if (!selector) return { error: 'project selector not found' }

  const mouse = (type) => new MouseEvent(type, { bubbles: true, cancelable: true, view: window, button: 0 })

  selector.dispatchEvent(mouse('mousedown'))
  selector.dispatchEvent(mouse('mouseup'))
  selector.dispatchEvent(mouse('click'))
  await sleep(400)

  const options = [...document.querySelectorAll('.ant-select-item-option')]
  const optionTexts = options.map((o) => (o.textContent || '').trim())
  const target = options.find((o) => (o.textContent || '').trim() === want)
  if (!target) return { error: 'option not found', optionTexts }

  target.dispatchEvent(mouse('mousedown'))
  target.dispatchEvent(mouse('mouseup'))
  target.dispatchEvent(mouse('click'))
  await sleep(1200)

  // wait for the table to settle (fixture has >100 rows)
  for (let i = 0; i < 30; i++) {
    if (document.querySelectorAll('.case-table-body-host tbody tr').length > 50) break
    await sleep(300)
  }

  return {
    switched: true,
    nowOn: label(),
    rows: document.querySelectorAll('.case-table-body-host tbody tr').length,
    cells: document.querySelectorAll('.case-table-body-host tbody td').length,
  }
})()
