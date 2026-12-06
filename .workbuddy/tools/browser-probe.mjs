#!/usr/bin/env node
/**
 * Minimal Chrome DevTools Protocol probe for verifying the frontend.
 *
 * Why this exists: installing agent-browser / Playwright pulls ~500 MB of
 * Chromium. Windows already ships Edge, and Node 22 has a built-in WebSocket
 * client, so a few dozen lines of CDP is enough to render the page, measure
 * geometry, evaluate probe scripts and take screenshots.
 *
 * Usage:
 *   node browser-probe.mjs --url <url> [--width 1400] [--height 900]
 *                          [--wait 2500] [--eval-file probe.js]
 *                          [--init-file early.js] [--post-eval-file after.js]
 *                          [--hover "<selector>"] [--click "<selector>"]
 *                          [--screenshot out.png]
 *                          [--out report.json] [--port 9333]
 *
 * --eval-file must contain a JS expression (an async IIFE is fine). It is
 * evaluated in the page with awaitPromise + returnByValue.
 * --init-file is injected BEFORE any page script runs, so it can observe the
 * whole startup (use it to timestamp when selectors first appear).
 * --hover / --click send REAL mouse input over CDP (Input.dispatchMouseEvent).
 *   Page-level synthetic events cannot reproduce CSS :hover, and element.click()
 *   bypasses hit-testing entirely — so "can the user actually click/hover this"
 *   must be answered with real input, not with .click().
 * --post-eval-file runs after hover/click, so it can assert the resulting state.
 *
 * A JSON report is printed to stdout and, with --out, also written to a file
 * (prefer --out on Windows: piping node's stdout through PowerShell mangles
 * non-ASCII output).
 */

import { spawn } from 'node:child_process'
import { existsSync, mkdtempSync, rmSync, writeFileSync, readFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

const BROWSER_CANDIDATES = [
  'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
  'C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe',
  'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
  'C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe',
]

function parseArgs(argv) {
  const out = {}
  for (let i = 0; i < argv.length; i++) {
    const arg = argv[i]
    if (!arg.startsWith('--')) continue
    const body = arg.slice(2)
    const eq = body.indexOf('=')
    if (eq >= 0) out[body.slice(0, eq)] = body.slice(eq + 1)
    else out[body] = argv[++i]
  }
  return out
}

const args = parseArgs(process.argv.slice(2))
const url = args.url
if (!url) {
  console.error('ERROR: --url is required')
  process.exit(2)
}
const viewportWidth = Number(args.width ?? 1400)
const viewportHeight = Number(args.height ?? 900)
const settleMs = Number(args.wait ?? 2500)
const port = Number(args.port ?? 9333)

const browserPath = BROWSER_CANDIDATES.find((p) => existsSync(p))
if (!browserPath) {
  console.error('ERROR: no Edge/Chrome found')
  process.exit(2)
}

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms))

const profileDir = mkdtempSync(join(tmpdir(), 'wb-probe-'))
const browser = spawn(
  browserPath,
  [
    '--headless=new',
    `--remote-debugging-port=${port}`,
    `--user-data-dir=${profileDir}`,
    '--no-first-run',
    '--no-default-browser-check',
    '--disable-gpu',
    '--no-sandbox',
    '--disable-extensions',
    '--mute-audio',
    `--window-size=${viewportWidth},${viewportHeight}`,
    'about:blank',
  ],
  { stdio: 'ignore' },
)

let ws
let rpcId = 0
const pending = new Map()
const eventWaiters = []

function rpc(method, params = {}, sessionId) {
  const id = ++rpcId
  const payload = { id, method, params }
  if (sessionId) payload.sessionId = sessionId
  ws.send(JSON.stringify(payload))
  return new Promise((resolve, reject) => pending.set(id, { resolve, reject }))
}

function waitForEvent(method, sessionId, timeoutMs = 30000) {
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error(`timeout waiting ${method}`)), timeoutMs)
    eventWaiters.push({ method, sessionId, resolve, timer })
  })
}

function handleMessage(raw) {
  let msg
  try {
    msg = JSON.parse(raw)
  } catch {
    return
  }
  if (msg.id) {
    const entry = pending.get(msg.id)
    if (!entry) return
    pending.delete(msg.id)
    if (msg.error) entry.reject(new Error(`${msg.error.message} (${msg.error.code})`))
    else entry.resolve(msg.result)
    return
  }
  if (!msg.method) return
  for (let i = eventWaiters.length - 1; i >= 0; i--) {
    const waiter = eventWaiters[i]
    if (waiter.method !== msg.method) continue
    if (waiter.sessionId && msg.sessionId && waiter.sessionId !== msg.sessionId) continue
    clearTimeout(waiter.timer)
    eventWaiters.splice(i, 1)
    waiter.resolve(msg.params)
  }
}

async function openSocket() {
  for (let attempt = 0; attempt < 120; attempt++) {
    try {
      const res = await fetch(`http://127.0.0.1:${port}/json/version`)
      if (res.ok) {
        const info = await res.json()
        const socket = new WebSocket(info.webSocketDebuggerUrl)
        await new Promise((resolve, reject) => {
          socket.addEventListener('open', resolve, { once: true })
          socket.addEventListener('error', () => reject(new Error('ws error')), { once: true })
        })
        socket.addEventListener('message', (ev) => handleMessage(ev.data))
        return socket
      }
    } catch {
      /* browser not up yet */
    }
    await sleep(150)
  }
  throw new Error('devtools endpoint not reachable')
}

const report = { ok: false, url, viewport: { width: viewportWidth, height: viewportHeight } }

try {
  ws = await openSocket()

  const { targetId } = await rpc('Target.createTarget', { url: 'about:blank' })
  const { sessionId } = await rpc('Target.attachToTarget', { targetId, flatten: true })

  await rpc('Page.enable', {}, sessionId)
  await rpc('Runtime.enable', {}, sessionId)

  if (args['init-file']) {
    const source = readFileSync(args['init-file'], 'utf8')
    await rpc(
      'Page.addScriptToEvaluateOnNewDocument',
      { source, runImmediately: false },
      sessionId,
    )
  }

  await rpc(
    'Emulation.setDeviceMetricsOverride',
    {
      width: viewportWidth,
      height: viewportHeight,
      deviceScaleFactor: 1,
      mobile: false,
    },
    sessionId,
  )

  const loaded = waitForEvent('Page.loadEventFired', sessionId)
  await rpc('Page.navigate', { url }, sessionId)
  try {
    await loaded
  } catch {
    report.loadEventTimedOut = true
  }
  await sleep(settleMs)

  if (args['eval-file']) {
    const expression = readFileSync(args['eval-file'], 'utf8')
    const result = await rpc(
      'Runtime.evaluate',
      { expression, awaitPromise: true, returnByValue: true, allowUnsafeEvalBlockedByCSP: true },
      sessionId,
    )
    if (result.exceptionDetails) {
      report.probeError =
        result.exceptionDetails.exception?.description ??
        JSON.stringify(result.exceptionDetails)
    } else {
      report.probe = result.result?.value
    }
  }

  // 元素中心点的视口坐标（顺便滚进视野），供真实鼠标输入使用
  const pointOf = async (selector) => {
    const res = await rpc(
      'Runtime.evaluate',
      {
        expression: `(() => {
          const el = document.querySelector(${JSON.stringify(selector)});
          if (!el) return null;
          el.scrollIntoView({ block: 'center', inline: 'center' });
          const r = el.getBoundingClientRect();
          if (!r.width && !r.height) return null;
          return { x: Math.round(r.left + r.width / 2), y: Math.round(r.top + Math.min(r.height / 2, 14)) };
        })()`,
        returnByValue: true,
      },
      sessionId,
    )
    return res.result?.value ?? null
  }

  const moveMouse = async (x, y) => {
    await rpc('Input.dispatchMouseEvent', { type: 'mouseMoved', x, y, button: 'none' }, sessionId)
  }

  report.interactions = {}

  if (args.hover) {
    const pt = await pointOf(args.hover)
    if (!pt) {
      report.interactions.hoverMiss = args.hover
    } else {
      // 两次移动：某些实现只在坐标发生变化时才真正更新 hover 状态
      await moveMouse(pt.x, pt.y)
      await moveMouse(pt.x + 2, pt.y + 2)
      report.interactions.hover = { selector: args.hover, ...pt }
      await sleep(Number(args['hover-delay'] ?? 450))
    }
  }

  if (args.click) {
    const pt = await pointOf(args.click)
    if (!pt) {
      report.interactions.clickMiss = args.click
    } else {
      await moveMouse(pt.x, pt.y)
      for (const type of ['mousePressed', 'mouseReleased']) {
        await rpc(
          'Input.dispatchMouseEvent',
          { type, x: pt.x, y: pt.y, button: 'left', clickCount: 1, buttons: 1 },
          sessionId,
        )
      }
      report.interactions.click = { selector: args.click, ...pt }
      await sleep(Number(args['click-delay'] ?? 700))
    }
  }

  if (args['post-eval-file']) {
    const expression = readFileSync(args['post-eval-file'], 'utf8')
    const result = await rpc(
      'Runtime.evaluate',
      { expression, awaitPromise: true, returnByValue: true, allowUnsafeEvalBlockedByCSP: true },
      sessionId,
    )
    if (result.exceptionDetails) {
      report.postError =
        result.exceptionDetails.exception?.description ??
        JSON.stringify(result.exceptionDetails)
    } else {
      report.post = result.result?.value
    }
  }

  if (args.screenshot) {
    const shot = await rpc(
      'Page.captureScreenshot',
      { format: 'png', captureBeyondViewport: false },
      sessionId,
    )
    writeFileSync(args.screenshot, Buffer.from(shot.data, 'base64'))
    report.screenshot = args.screenshot
  }

  report.ok = !report.probeError
} catch (error) {
  report.error = error instanceof Error ? error.message : String(error)
} finally {
  try {
    if (ws) {
      await rpc('Browser.close')
      ws.close()
    }
  } catch {
    /* ignore */
  }
  browser.kill()
  await sleep(200)
  try {
    rmSync(profileDir, { recursive: true, force: true })
  } catch {
    /* ignore */
  }
  const serialised = JSON.stringify(report, null, 2)
  if (args.out) writeFileSync(args.out, serialised, 'utf8')
  console.log(serialised)
}
