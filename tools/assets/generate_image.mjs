#!/usr/bin/env node
/**
 * 《跑完这单就回家》项目通用 AI 生图脚本（OpenAI Images API 格式，零外部依赖，Node.js >= 22）
 *
 * 支持双渠道（严禁将真实 API Key 硬编码进仓库）：
 *   - 渠道 1（--channel orbitix，默认）：
 *       优先级：IMAGE_API_KEY / OPENAI_IMAGE_API_KEY -> .env.image/.env.local -> ~/.cc-switch/cc-switch.db (new.orbitix.site)
 *       默认模型：gpt-image-2.6-flare
 *   - 渠道 2（--channel yeelo，或直接运行 tools/assets/generate_image_yeelo.mjs）：
 *       优先级：YEELO_IMAGE_API_KEY -> .env.image/.env.local -> 仓库根目录 api.txt (已被 .gitignore 忽略)
 *       默认接口：https://demo.yeelo.fun/v1/images/generations
 *       默认模型：gpt-image-2.6（该渠道目前仅支持此模型，返回 R2 图片 URL 自动下载保存）
 *
 * 常用命令（供协作者与 AI Agent 调用）：
 *   1. 查看远端可用生图模型（连通性检查）：
 *      node tools/assets/generate_image.mjs --models [--channel orbitix|yeelo]
 *   2. 列出 docs/美术资源需求表.md 中所有「待生图」资产：
 *      node tools/assets/generate_image.mjs --list-pending [--json]
 *   3. 按资产 ID 自动读取需求表提示词生图，并自动归档登记到 registry.json：
 *      node tools/assets/generate_image.mjs --asset gz-scooter-03 --register [--channel yeelo] [--json]
 *   4. 自由提示词生图到指定路径（用于 UI 图 / 概念图 / 多角度补充参考图）：
 *      node tools/assets/generate_image.mjs --prompt "..." --out .data/art/generated/demo.png [--channel yeelo] [--size 1024x1024] [--json]
 *   5. 仅演练不扣费（检查将要发送的渠道、模型、提示词和输出路径）：
 *      node tools/assets/generate_image.mjs --asset gz-scooter-03 --register --channel yeelo --dry-run
 */

import { createHash } from 'node:crypto'
import { copyFileSync, existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { homedir } from 'node:os'
import { dirname, extname, join, relative, resolve } from 'node:path'
import { pathToFileURL } from 'node:url'

// 静音 Node 22 node:sqlite 的 ExperimentalWarning，保证 --json 输出与 stderr 干净
const _origEmitWarning = process.emitWarning.bind(process)
process.emitWarning = (warning, ...args) => {
  const msg = typeof warning === 'string' ? warning : warning?.message || ''
  if (msg.includes('SQLite is an experimental feature')) return
  return _origEmitWarning(warning, ...args)
}

const REPO_ROOT = resolve(import.meta.dirname, '..', '..')
const REGISTRY_PATH = join(REPO_ROOT, 'tools', 'assets', 'registry.json')
const ART_TABLE_PATH = join(REPO_ROOT, 'docs', '美术资源需求表.md')
const REF_ROOT = join(REPO_ROOT, '.data', 'art', 'references')
const ART_ROOT = join(REPO_ROOT, '.data', 'art')
const GENERATED_ROOT = join(REPO_ROOT, '.data', 'art', 'generated')
const DEFAULT_YEELO_API_FILE = join(REPO_ROOT, 'api.txt')

const DEFAULT_PROVIDER_MATCH = 'new.orbitix.site'
const DEFAULT_BASE_URL = 'https://new.orbitix.site/v1'
const DEFAULT_MODEL = 'gpt-image-2.6-flare'

const YEELO_DEFAULT_ENDPOINT = 'https://demo.yeelo.fun/v1/images/generations'
const YEELO_DEFAULT_MODEL = 'gpt-image-2.6'

// 实测 new.orbitix.site 对 openai-python/* UA 会超时，OpenAI/JS 4.0 与 curl 正常
const DEFAULT_USER_AGENT = 'OpenAI/JS 4.0'

function toPosix(p) {
  return p.split('\\').join('/')
}

function sha256Of(buf) {
  return createHash('sha256').update(buf).digest('hex')
}

function maskKey(key) {
  if (!key || key.length < 10) return '***'
  return `${key.slice(0, 7)}...${key.slice(-4)}`
}

function formatDate(d = new Date()) {
  const yyyy = d.getFullYear()
  const mm = String(d.getMonth() + 1).padStart(2, '0')
  const dd = String(d.getDate()).padStart(2, '0')
  return `${yyyy}-${mm}-${dd}`
}

function formatTimestamp(d = new Date()) {
  const pad = n => String(n).padStart(2, '0')
  return `${d.getFullYear()}${pad(d.getMonth() + 1)}${pad(d.getDate())}-${pad(d.getHours())}${pad(d.getMinutes())}${pad(d.getSeconds())}`
}

/** 轻量读取 PNG / JPEG / WebP 像素宽高与扩展名 */
function inspectImageBuffer(buf) {
  let ext = '.png'
  let width = null
  let height = null

  if (buf.length >= 24 && buf[0] === 0x89 && buf.toString('ascii', 1, 4) === 'PNG') {
    ext = '.png'
    width = buf.readUInt32BE(16)
    height = buf.readUInt32BE(20)
  } else if (buf.length >= 4 && buf[0] === 0xff && buf[1] === 0xd8) {
    ext = '.jpg'
    let offset = 2
    while (offset + 9 < buf.length) {
      if (buf[offset] !== 0xff) break
      const marker = buf[offset + 1]
      const len = buf.readUInt16BE(offset + 2)
      if (
        (marker >= 0xc0 && marker <= 0xc3) ||
        (marker >= 0xc5 && marker <= 0xc7) ||
        (marker >= 0xc9 && marker <= 0xcb) ||
        (marker >= 0xcd && marker <= 0xcf)
      ) {
        height = buf.readUInt16BE(offset + 5)
        width = buf.readUInt16BE(offset + 7)
        break
      }
      if (len < 2) break
      offset += 2 + len
    }
  } else if (
    buf.length >= 30 &&
    buf.toString('ascii', 0, 4) === 'RIFF' &&
    buf.toString('ascii', 8, 12) === 'WEBP'
  ) {
    ext = '.webp'
    const chunk = buf.toString('ascii', 12, 16)
    if (chunk === 'VP8X') {
      width = 1 + (buf[24] | (buf[25] << 8) | (buf[26] << 16))
      height = 1 + (buf[27] | (buf[28] << 8) | (buf[29] << 16))
    } else if (chunk === 'VP8 ') {
      width = buf.readUInt16LE(26) & 0x3fff
      height = buf.readUInt16LE(28) & 0x3fff
    } else if (chunk === 'VP8L') {
      const bits = buf.readUInt32LE(21)
      width = (bits & 0x3fff) + 1
      height = ((bits >> 14) & 0x3fff) + 1
    }
  }
  return { ext, width, height }
}

/** 解析简单的 .env 文件（不覆盖已有环境变量） */
function loadDotEnvFile(filePath) {
  const out = {}
  if (!existsSync(filePath)) return out
  const text = readFileSync(filePath, 'utf8')
  for (const rawLine of text.split(/\r?\n/)) {
    const line = rawLine.trim()
    if (!line || line.startsWith('#')) continue
    const eq = line.indexOf('=')
    if (eq <= 0) continue
    const k = line.slice(0, eq).trim()
    let v = line.slice(eq + 1).trim()
    if ((v.startsWith('"') && v.endsWith('"')) || (v.startsWith("'") && v.endsWith("'"))) {
      v = v.slice(1, -1)
    }
    out[k] = v
  }
  return out
}

/** 从本机 ~/.cc-switch/cc-switch.db 只读提取 provider 配置 */
async function loadFromCcSwitch(providerMatch = DEFAULT_PROVIDER_MATCH) {
  const dbPath = join(homedir(), '.cc-switch', 'cc-switch.db')
  if (!existsSync(dbPath)) return null

  const { DatabaseSync } = await import('node:sqlite')
  const db = new DatabaseSync(dbPath, { readOnly: true })
  try {
    const like = `%${providerMatch}%`
    const row = db
      .prepare(
        `SELECT id, app_type, name, website_url, settings_config
         FROM providers
         WHERE (website_url LIKE ? OR name LIKE ? OR id LIKE ?)
           AND app_type = 'codex'
         LIMIT 1`
      )
      .get(like, like, like)

    if (!row || !row.settings_config) return null
    const parsed = JSON.parse(row.settings_config)
    const apiKey = parsed?.auth?.OPENAI_API_KEY || ''
    const toml = String(parsed?.config || '')

    const baseUrlMatch = /^\s*base_url\s*=\s*"([^"]+)"/m.exec(toml)
    const modelMatch = /^\s*model\s*=\s*"([^"]+)"/m.exec(toml)

    return {
      source: `cc-switch(${row.id})`,
      apiKey,
      baseUrl: (baseUrlMatch?.[1] || `${String(row.website_url || '').replace(/\/+$/, '')}/v1`).replace(/\/+$/, ''),
      model: modelMatch?.[1] || DEFAULT_MODEL,
    }
  } finally {
    db.close()
  }
}

/** 解析本地 api.txt（支持中文冒号或英文冒号：key：xxx / url：https://...） */
function loadYeeloApiFile(filePath = DEFAULT_YEELO_API_FILE) {
  const abs = resolve(filePath)
  if (!existsSync(abs)) return null
  const text = readFileSync(abs, 'utf8')
  const keyMatch = /^\s*(?:api_?)?key\s*[：:=]\s*(\S+)/im.exec(text)
  const urlMatch = /^\s*(?:base_?)?url\s*[：:=]\s*(\S+)/im.exec(text)
  const modelMatch = /^\s*model\s*[：:=]\s*(\S+)/im.exec(text)
  if (!keyMatch && !urlMatch) return null
  return {
    source: `file(${toPosix(relative(REPO_ROOT, abs))})`,
    apiKey: keyMatch?.[1]?.trim() || '',
    endpoint: urlMatch?.[1]?.trim() || '',
    model: modelMatch?.[1]?.trim() || '',
  }
}

function normalizeEndpoints(rawUrl, fallbackEndpoint) {
  const cleaned = String(rawUrl || fallbackEndpoint || '').trim().replace(/\/+$/, '')
  if (/\/images\/generations$/i.test(cleaned)) {
    return {
      endpoint: cleaned,
      baseUrl: cleaned.replace(/\/images\/generations$/i, ''),
    }
  }
  return {
    endpoint: `${cleaned}/images/generations`,
    baseUrl: cleaned,
  }
}

async function resolveApiConfig(opts) {
  const channel = (opts.channel || 'orbitix').toLowerCase()
  const envFile = {
    ...loadDotEnvFile(join(REPO_ROOT, '.env.local')),
    ...loadDotEnvFile(join(REPO_ROOT, '.env.image')),
  }

  if (channel === 'yeelo' || channel === '2' || channel === 'secondary') {
    const fileCfg = loadYeeloApiFile(opts.apiFile || DEFAULT_YEELO_API_FILE)
    let apiKey =
      process.env.YEELO_IMAGE_API_KEY ||
      envFile.YEELO_IMAGE_API_KEY ||
      fileCfg?.apiKey ||
      ''
    let rawUrl =
      opts.baseUrl ||
      process.env.YEELO_IMAGE_API_URL ||
      envFile.YEELO_IMAGE_API_URL ||
      fileCfg?.endpoint ||
      YEELO_DEFAULT_ENDPOINT
    let model =
      opts.model ||
      process.env.YEELO_IMAGE_API_MODEL ||
      envFile.YEELO_IMAGE_API_MODEL ||
      fileCfg?.model ||
      YEELO_DEFAULT_MODEL
    const source = process.env.YEELO_IMAGE_API_KEY
      ? 'env(YEELO_IMAGE_API_KEY)'
      : envFile.YEELO_IMAGE_API_KEY
        ? 'env-file(YEELO_IMAGE_API_KEY)'
        : fileCfg?.source || 'none'

    if (!apiKey) {
      throw new Error(
        `未找到 yeelo 渠道 API Key。请设置环境变量 YEELO_IMAGE_API_KEY，或在 ${toPosix(relative(REPO_ROOT, resolve(opts.apiFile || DEFAULT_YEELO_API_FILE)))} 中配置 key 与 url。`
      )
    }

    const { endpoint, baseUrl } = normalizeEndpoints(rawUrl, YEELO_DEFAULT_ENDPOINT)
    return {
      channel: 'yeelo',
      apiKey,
      baseUrl,
      endpoint,
      model,
      source,
      knownModels: [YEELO_DEFAULT_MODEL],
    }
  }

  if (channel !== 'orbitix' && channel !== '1' && channel !== 'primary') {
    throw new Error(`不支持的渠道: ${opts.channel}（可选：orbitix | yeelo）`)
  }

  let apiKey =
    process.env.IMAGE_API_KEY ||
    process.env.OPENAI_IMAGE_API_KEY ||
    envFile.IMAGE_API_KEY ||
    envFile.OPENAI_IMAGE_API_KEY ||
    ''
  let rawUrl =
    opts.baseUrl ||
    process.env.IMAGE_API_BASE_URL ||
    envFile.IMAGE_API_BASE_URL ||
    ''
  let model =
    opts.model ||
    process.env.IMAGE_API_MODEL ||
    envFile.IMAGE_API_MODEL ||
    ''
  let source = apiKey ? 'env' : ''

  if (!apiKey || !rawUrl || !model) {
    const cc = await loadFromCcSwitch(opts.provider || DEFAULT_PROVIDER_MATCH)
    if (cc) {
      if (!apiKey && cc.apiKey) {
        apiKey = cc.apiKey
        source = cc.source
      }
      if (!rawUrl && cc.baseUrl) rawUrl = cc.baseUrl
      if (!model && cc.model) model = cc.model
    }
  }

  const { endpoint, baseUrl } = normalizeEndpoints(rawUrl || DEFAULT_BASE_URL, `${DEFAULT_BASE_URL}/images/generations`)
  model = model || DEFAULT_MODEL

  if (!apiKey) {
    throw new Error(
      '未找到 orbitix 渠道生图 API Key。请设置环境变量 IMAGE_API_KEY，或在 ~/.cc-switch/cc-switch.db 中配置 new.orbitix.site 的 codex provider。'
    )
  }

  return {
    channel: 'orbitix',
    apiKey,
    baseUrl,
    endpoint,
    model,
    source,
    knownModels: [],
  }
}

/** 清理 Markdown 单元格内的 HTML 换行与反引号 */
function stripMd(s) {
  return String(s || '')
    .replace(/<br\s*\/?>/gi, ' ')
    .replace(/`/g, '')
    .replace(/\s+/g, ' ')
    .trim()
}

function inferRefFolder(assetId, sectionHeader = '') {
  const h = sectionHeader.toLowerCase()
  if (h.includes('characters/')) return 'characters'
  if (h.includes('vehicles/')) return 'vehicles'
  if (h.includes('buildings/')) return 'buildings'
  if (h.includes('interiors/')) return 'interiors'
  if (h.includes('facilities/') && !h.includes('props/')) return 'facilities'

  const id = assetId.toLowerCase()
  if (
    id.includes('-char-') ||
    id.includes('-pax-') ||
    id.includes('-helmet-') ||
    id.includes('pedestrian') ||
    id.includes('scammer') ||
    id.includes('ebike-rider')
  ) {
    return 'characters'
  }
  if (
    id.includes('-shop-') ||
    id.includes('-charger-') ||
    id.includes('-guard-') ||
    id.includes('-locker') ||
    id.includes('supercharger') ||
    id.includes('shelter') ||
    id.includes('bus-stop')
  ) {
    return 'facilities'
  }
  if (id.includes('-scooter-') || id.includes('-car-') || id.includes('-bus-') || id.includes('-npc-cars')) {
    return 'vehicles'
  }
  if (id.includes('-home-')) return 'interiors'
  if (id.includes('-bldg-') || id.includes('-landmark-')) return 'buildings'
  return 'props'
}

function inferCategory(refFolder) {
  const map = {
    characters: 'character',
    vehicles: 'vehicle',
    interiors: 'interior',
    buildings: 'building',
    facilities: 'facility',
    props: 'prop',
  }
  return map[refFolder] || 'prop'
}

function guessAngleFromPrompt(prompt = '', explicitAngle = '') {
  if (explicitAngle) return explicitAngle
  const p = String(prompt)
  if (/A-Pose|正面自然站立|正面平视自然站姿/i.test(p)) return 'front-apose'
  if (/左前\s*45|左前方\s*45/i.test(p)) return 'front-left-3/4'
  if (/正面偏右|右前/i.test(p)) return 'front-right-3/4'
  if (/正面偏左/i.test(p)) return 'front-left-3/4'
  if (/正侧|侧面/i.test(p)) return 'side'
  if (/背面|后视图|正后/i.test(p)) return 'rear'
  if (/俯视|顶视|平面图/i.test(p)) return 'top-down'
  if (/正视|正面/i.test(p)) return 'front'
  return 'front-3/4'
}

/** 解析 docs/美术资源需求表.md，提取所有资产条目和完整 AI 提示词 */
function parseArtSpecTable() {
  if (!existsSync(ART_TABLE_PATH)) return new Map()
  const md = readFileSync(ART_TABLE_PATH, 'utf8')
  const lines = md.split(/\r?\n/)

  // 提取第二节示范样例（gz-scooter-02）的全文提示词
  let scooter02Prompt = ''
  for (const line of lines) {
    if (line.includes('**AI 提示词（一段话）**')) {
      const cells = line.split('|').map(c => c.trim())
      if (cells.length >= 4) scooter02Prompt = stripMd(cells[2])
    }
  }

  const map = new Map()
  let currentSection = ''
  let currentPriority = 'P1'

  for (const line of lines) {
    if (/^#{2,4}\s+/.test(line)) {
      currentSection = line.trim()
      if (/P0\b/.test(currentSection)) currentPriority = 'P0'
      else if (/P1\b/.test(currentSection)) currentPriority = 'P1'
      else if (/P2\b/.test(currentSection)) currentPriority = 'P2'
      continue
    }

    if (!line.startsWith('|')) continue
    const cells = line
      .split('|')
      .slice(1, -1)
      .map(c => c.trim())
    if (cells.length < 5) continue

    const idMatch = /`(gz-[a-z0-9-]+)`/i.exec(cells[0])
    if (!idMatch) continue
    const id = idMatch[1]
    const title = stripMd(cells[0].replace(idMatch[0], ''))
    const usage = stripMd(cells[1])
    const statusText = stripMd(cells[2])
    const pathsText = stripMd(cells[3])
    let prompt = stripMd(cells[4])

    if (id === 'gz-scooter-02' && prompt.includes('见第二节示范样例全文') && scooter02Prompt) {
      prompt = scooter02Prompt
    }
    // 跳过“已入库上线·广州四大片区”那种第5列不是提示词的概览表
    if (prompt.startsWith('分类：') || prompt.includes('已登记 ref-v')) {
      prompt = ''
    }

    const scriptMatch = /tools\/assets\/[a-z0-9_]+\.py/i.exec(pathsText)
    const refFolder = inferRefFolder(id, currentSection)

    map.set(id, {
      id,
      title,
      usage,
      statusText,
      isPendingImage: statusText.startsWith('待生图'),
      priority: currentPriority,
      section: currentSection,
      refFolder,
      script: scriptMatch ? scriptMatch[0] : '',
      prompt,
    })
  }
  return map
}

function loadRegistry() {
  return JSON.parse(readFileSync(REGISTRY_PATH, 'utf8'))
}

function saveRegistry(reg) {
  reg.updated_at = formatDate()
  writeFileSync(REGISTRY_PATH, JSON.stringify(reg, null, 2) + '\n', 'utf8')
}

/** 将生成的图片按项目规范归档至 .data/art/references/<folder>/ 与 .data/art/<id>/_ref/，并登记进 tools/assets/registry.json */
function archiveAndRegisterAsset(assetId, imageBuf, ext, { angle, model, prompt, revisedPrompt, spec }) {
  const reg = loadRegistry()
  let asset = reg.assets.find(a => a.id === assetId)

  if (!asset) {
    const refFolder = spec?.refFolder || inferRefFolder(assetId)
    asset = {
      id: assetId,
      title: spec?.title || assetId,
      category: inferCategory(refFolder),
      ref_folder: refFolder,
      priority: spec?.priority || 'P1',
      role: `${inferCategory(refFolder)}.${assetId.replace(/^gz-/, '')}`,
      style_version: 'pbr-v2',
      script: spec?.script || '',
      execution_doc: '',
      latest_draft_version: null,
      published_version: null,
      status: 'pending_reference',
      references: [],
    }
    reg.assets.push(asset)
  }

  asset.references ||= []
  const hash = sha256Of(imageBuf)
  const dims = inspectImageBuffer(imageBuf)

  const duplicate = asset.references.find(r => r.sha256 === hash)
  if (duplicate) {
    return {
      duplicate: true,
      refId: duplicate.id,
      path: duplicate.path,
      assetCopy: duplicate.asset_copy,
      sha256: hash,
      width: dims.width,
      height: dims.height,
    }
  }

  const nextNum =
    asset.references.reduce((max, r) => {
      const m = /^ref-v(\d+)$/.exec(r.id || '')
      return m ? Math.max(max, Number(m[1])) : max
    }, 0) + 1
  const refId = `ref-v${nextNum}`
  const refFolder = asset.ref_folder || spec?.refFolder || inferRefFolder(assetId)
  const canonicalName = `${assetId}-${refId}${ext}`

  const targetRefDir = join(REF_ROOT, refFolder)
  const targetRefPath = join(targetRefDir, canonicalName)
  const targetCopyDir = join(ART_ROOT, assetId, '_ref')
  const targetCopyPath = join(targetCopyDir, canonicalName)

  mkdirSync(targetRefDir, { recursive: true })
  mkdirSync(targetCopyDir, { recursive: true })

  writeFileSync(targetRefPath, imageBuf)
  copyFileSync(targetRefPath, targetCopyPath)

  const entry = {
    id: refId,
    angle: angle || guessAngleFromPrompt(prompt),
    path: toPosix(relative(REPO_ROOT, targetRefPath)),
    asset_copy: toPosix(relative(REPO_ROOT, targetCopyPath)),
    width: dims.width,
    height: dims.height,
    bytes: imageBuf.byteLength,
    sha256: hash,
    source: 'ai_api_generated_reference',
    model,
    usage: 'local_3d_modeling_reference_only',
  }

  asset.references.push(entry)
  if (asset.status === 'pending_reference') {
    asset.status = 'reference_ready_for_modeling'
  }
  saveRegistry(reg)

  // 旁路保存一份生成记录（仅存 .data/art/<id>/_ref/ 下，Git 忽略）
  const metaPath = join(targetCopyDir, `${assetId}-${refId}.meta.json`)
  writeFileSync(
    metaPath,
    JSON.stringify(
      {
        asset_id: assetId,
        ref_id: refId,
        created_at: new Date().toISOString(),
        model,
        angle: entry.angle,
        prompt,
        revised_prompt: revisedPrompt || null,
        width: dims.width,
        height: dims.height,
        bytes: imageBuf.byteLength,
        sha256: hash,
      },
      null,
      2
    ) + '\n',
    'utf8'
  )

  return {
    duplicate: false,
    refId,
    path: entry.path,
    assetCopy: entry.asset_copy,
    metaPath: toPosix(relative(REPO_ROOT, metaPath)),
    sha256: hash,
    width: dims.width,
    height: dims.height,
  }
}

async function fetchJson(url, { method = 'GET', headers = {}, body, timeoutMs = 180000 }) {
  const res = await fetch(url, {
    method,
    headers: {
      'User-Agent': DEFAULT_USER_AGENT,
      ...headers,
    },
    body,
    signal: AbortSignal.timeout(timeoutMs),
  })
  const text = await res.text()
  let json = null
  try {
    json = JSON.parse(text)
  } catch {
    // 非 JSON 响应
  }
  if (!res.ok) {
    const detail = json?.error?.message || json?.message || text.slice(0, 500)
    throw new Error(`HTTP ${res.status} ${res.statusText}: ${detail}`)
  }
  if (!json) {
    throw new Error(`接口未返回有效 JSON（前 300 字符）: ${text.slice(0, 300)}`)
  }
  return json
}

async function downloadImage(url, timeoutMs = 60000) {
  const res = await fetch(url, {
    headers: { 'User-Agent': DEFAULT_USER_AGENT },
    signal: AbortSignal.timeout(timeoutMs),
  })
  if (!res.ok) {
    throw new Error(`下载图片失败 HTTP ${res.status}: ${url}`)
  }
  return Buffer.from(await res.arrayBuffer())
}

function makeSlug(text) {
  return (
    String(text || 'image')
      .toLowerCase()
      .replace(/[^a-z0-9\u4e00-\u9fa5]+/g, '-')
      .replace(/^-+|-+$/g, '')
      .slice(0, 32) || 'image'
  )
}

function parseArgs(argv, defaults = {}) {
  const opts = {
    channel: defaults.defaultChannel || 'orbitix',
    n: 1,
    size: '1024x1024',
    timeout: 180,
    register: false,
    json: false,
    dryRun: false,
    models: false,
    listPending: false,
    help: false,
  }

  for (let i = 0; i < argv.length; i++) {
    const a = argv[i]
    if (a === '--help' || a === '-h') opts.help = true
    else if (a === '--models') opts.models = true
    else if (a === '--list-pending') opts.listPending = true
    else if (a === '--register') opts.register = true
    else if (a === '--no-register') opts.register = false
    else if (a === '--json') opts.json = true
    else if (a === '--dry-run') opts.dryRun = true
    else if (a === '--channel' || a === '-c') opts.channel = argv[++i]
    else if (a === '--api-file') opts.apiFile = argv[++i]
    else if (a === '--asset') opts.asset = argv[++i]
    else if (a === '--prompt' || a === '-p') opts.prompt = argv[++i]
    else if (a === '--prompt-file') opts.promptFile = argv[++i]
    else if (a === '--prompt-suffix') opts.promptSuffix = argv[++i]
    else if (a === '--out' || a === '-o') opts.out = argv[++i]
    else if (a === '--model' || a === '-m') opts.model = argv[++i]
    else if (a === '--size' || a === '-s') opts.size = argv[++i]
    else if (a === '--quality' || a === '-q') opts.quality = argv[++i]
    else if (a === '--n') opts.n = Math.max(1, Math.min(4, Number(argv[++i]) || 1))
    else if (a === '--angle') opts.angle = argv[++i]
    else if (a === '--provider') opts.provider = argv[++i]
    else if (a === '--base-url') opts.baseUrl = argv[++i]
    else if (a === '--timeout') opts.timeout = Math.max(10, Number(argv[++i]) || 180)
    else throw new Error(`未知参数: ${a}（使用 --help 查看用法）`)
  }
  return opts
}

function printHelp(scriptLabel = 'node tools/assets/generate_image.mjs') {
  console.log(`
《跑完这单就回家》AI 生图 CLI（OpenAI Images API 格式，支持双渠道）

用法:
  ${scriptLabel} --models [--channel orbitix|yeelo] [--json]
  ${scriptLabel} --list-pending [--json]
  ${scriptLabel} --asset <资产ID> [--register] [--channel orbitix|yeelo] [--angle <视角>] [--prompt-suffix <补充要求>] [--size 1024x1024] [--model <模型>] [--dry-run] [--json]
  ${scriptLabel} --prompt "<提示词>" [--out <输出路径>] [--channel orbitix|yeelo] [--size 1024x1024] [--model <模型>] [--n 1] [--quality <low|medium|high>] [--dry-run] [--json]

渠道说明:
  --channel, -c <name>     指定生图渠道：
                           - orbitix（渠道 1，默认）：读取 ~/.cc-switch/cc-switch.db 的 new.orbitix.site，默认模型 gpt-image-2.6-flare
                           - yeelo（渠道 2）：读取本地 api.txt 或 YEELO_IMAGE_API_KEY（demo.yeelo.fun），仅支持模型 gpt-image-2.6
  --api-file <path>        yeelo 渠道的 key/url 配置文件路径（默认仓库根 api.txt）

核心参数:
  --models                 查询远端 /v1/models 可用生图模型列表
  --list-pending           列出 docs/美术资源需求表.md 中全部「待生图」资产
  --asset <id>             按资产 ID 自动读取需求表中的完整 AI 提示词
  --register               将生成图自动归档至 .data/art/references/<分类>/ 并写入 tools/assets/registry.json（需配合 --asset）
  --prompt, -p <text>      自定义生图提示词（与 --asset 同用时覆盖需求表提示词）
  --prompt-file <path>     从 UTF-8 文本文件读取提示词（适合超长提示词，避免 shell 转义问题）
  --prompt-suffix <text>   在资产提示词末尾追加补充描述（例如切换正侧/背面视角）
  --out, -o <path>         指定输出图片路径（未指定时默认存至 .data/art/generated/）
  --model, -m <id>         指定生图模型（orbitix 默认 gpt-image-2.6-flare；yeelo 固定 gpt-image-2.6）
  --size, -s <WxH>         图片尺寸（默认 1024x1024，如 1536x1024 / 1024x1536）
  --quality, -q <level>    画质参数（可选，仅传入时附带给服务端）
  --n <1-4>                生成张数（默认 1）
  --angle <tag>            归档登记时的视角标签（如 front-3/4、front-apose、side、rear）
  --timeout <sec>          请求超时秒数（默认 180）
  --provider <keyword>     orbitix 渠道匹配 cc-switch.db provider 的关键词（默认 new.orbitix.site）
  --base-url <url>         显式覆盖 API Base URL 或完整生图接口 URL
  --dry-run                仅打印最终请求参数与目标路径，不发起生图请求
  --json                   输出结构化 JSON（推荐 AI Agent 调用时加上）
`.trim())
}

export async function runImageCli({ argv = process.argv.slice(2), defaultChannel = 'orbitix', scriptLabel } = {}) {
  const opts = parseArgs(argv, { defaultChannel })
  const label = scriptLabel || (defaultChannel === 'yeelo' ? 'node tools/assets/generate_image_yeelo.mjs' : 'node tools/assets/generate_image.mjs')

  if (opts.help) {
    printHelp(label)
    return
  }

  // 1. 列出待生图资产（无需访问网络）
  if (opts.listPending) {
    const specs = parseArtSpecTable()
    const pending = [...specs.values()].filter(s => s.isPendingImage)
    if (opts.json) {
      console.log(JSON.stringify({ ok: true, count: pending.length, assets: pending }, null, 2))
    } else {
      console.log(`\n=== docs/美术资源需求表.md 待生图资产（共 ${pending.length} 项） ===\n`)
      for (const a of pending) {
        console.log(
          `${a.priority.padEnd(3)} | ${a.refFolder.padEnd(11)} | ${a.id.padEnd(26)} | ${a.title}`
        )
      }
      console.log('\n示例生图命令:')
      if (pending[0]) {
        console.log(`  ${label} --asset ${pending[0].id} --register --json`)
      }
    }
    return
  }

  const cfg = await resolveApiConfig(opts)

  // 2. 查询可用模型
  if (opts.models) {
    let remoteModels = []
    let remoteNote = null
    try {
      const data = await fetchJson(`${cfg.baseUrl}/models`, {
        headers: { Authorization: `Bearer ${cfg.apiKey}` },
        timeoutMs: Math.min(opts.timeout * 1000, 30000),
      })
      remoteModels = (data.data || []).map(m => ({
        id: m.id,
        owned_by: m.owned_by,
        supported_endpoint_types: m.supported_endpoint_types || [],
      }))
    } catch (e) {
      remoteNote = `查询 /models 异常（${e.message}）`
    }

    const models =
      remoteModels.length > 0
        ? remoteModels
        : cfg.knownModels.map(id => ({
            id,
            owned_by: cfg.channel,
            supported_endpoint_types: ['image-generation'],
            note: '远端 /models 返回空列表，按渠道约定内置已知可用模型',
          }))

    if (opts.json) {
      console.log(
        JSON.stringify(
          {
            ok: true,
            channel: cfg.channel,
            base_url: cfg.baseUrl,
            endpoint: cfg.endpoint,
            default_model: cfg.model,
            config_source: cfg.source,
            api_key_masked: maskKey(cfg.apiKey),
            remote_model_count: remoteModels.length,
            note: remoteNote,
            models,
          },
          null,
          2
        )
      )
    } else {
      console.log(`Channel  : ${cfg.channel}`)
      console.log(`Endpoint : ${cfg.endpoint}`)
      console.log(`Source   : ${cfg.source} (${maskKey(cfg.apiKey)})`)
      console.log(`Default  : ${cfg.model}`)
      console.log(`Models (${models.length}):`)
      for (const m of models) {
        const types = m.supported_endpoint_types.length ? ` [${m.supported_endpoint_types.join(', ')}]` : ''
        const note = m.note ? ` (${m.note})` : ''
        console.log(`  - ${m.id}${types}${note}`)
      }
    }
    return
  }

  // 3. 组装生图 Prompt 与目标资产上下文
  const specs = parseArtSpecTable()
  let spec = null
  if (opts.asset) {
    spec = specs.get(opts.asset) || null
  }

  let prompt = ''
  if (opts.promptFile) {
    prompt = readFileSync(resolve(opts.promptFile), 'utf8').trim()
  } else if (opts.prompt) {
    prompt = opts.prompt.trim()
  } else if (spec?.prompt) {
    prompt = spec.prompt.trim()
  }

  if (opts.promptSuffix && prompt) {
    prompt = `${prompt} ${opts.promptSuffix.trim()}`
  }

  if (!prompt) {
    if (opts.asset) {
      throw new Error(
        `未在 docs/美术资源需求表.md 中找到资产 ${opts.asset} 的 AI 提示词，请通过 --prompt 或 --prompt-file 提供。`
      )
    }
    printHelp(label)
    process.exit(1)
  }

  if (opts.register && !opts.asset) {
    throw new Error('--register 必须与 --asset <资产ID> 一起使用')
  }

  const endpoint = cfg.endpoint
  const payload = {
    model: cfg.model,
    prompt,
    n: opts.n,
    size: opts.size,
  }
  if (opts.quality) payload.quality = opts.quality

  const angle = guessAngleFromPrompt(prompt, opts.angle)

  if (opts.dryRun) {
    const preview = {
      ok: true,
      dry_run: true,
      channel: cfg.channel,
      endpoint,
      config_source: cfg.source,
      api_key_masked: maskKey(cfg.apiKey),
      asset: opts.asset || null,
      register: opts.register,
      angle: opts.asset ? angle : null,
      out: opts.out ? toPosix(relative(REPO_ROOT, resolve(opts.out))) : null,
      payload,
    }
    if (opts.json) {
      console.log(JSON.stringify(preview, null, 2))
    } else {
      console.log('[DRY RUN] 未发送网络请求：')
      console.log(JSON.stringify(preview, null, 2))
    }
    return
  }

  // 4. 调用 OpenAI Images API 生图
  const startedAt = Date.now()
  const resp = await fetchJson(endpoint, {
    method: 'POST',
    headers: {
      Authorization: `Bearer ${cfg.apiKey}`,
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(payload),
    timeoutMs: opts.timeout * 1000,
  })
  const elapsedMs = Date.now() - startedAt

  const items = Array.isArray(resp.data) ? resp.data : []
  if (items.length === 0) {
    throw new Error(`服务端未返回图片数据: ${JSON.stringify(resp).slice(0, 500)}`)
  }

  const savedFiles = []
  const stamp = formatTimestamp()

  for (let i = 0; i < items.length; i++) {
    const item = items[i]
    let imgBuf = null
    if (item.b64_json) {
      imgBuf = Buffer.from(item.b64_json, 'base64')
    } else if (item.url) {
      imgBuf = await downloadImage(item.url, Math.min(opts.timeout * 1000, 60000))
    } else {
      throw new Error(`第 ${i + 1} 项响应缺少 b64_json 和 url 字段`)
    }

    const info = inspectImageBuffer(imgBuf)
    const hash = sha256Of(imgBuf)
    const fileResult = {
      index: i,
      width: info.width,
      height: info.height,
      bytes: imgBuf.byteLength,
      sha256: hash,
      url: item.url || null,
      revised_prompt: item.revised_prompt || null,
      path: null,
      registered: null,
    }

    if (opts.register && opts.asset) {
      const regRes = archiveAndRegisterAsset(opts.asset, imgBuf, info.ext, {
        angle,
        model: `${cfg.channel}:${cfg.model}`,
        prompt,
        revisedPrompt: item.revised_prompt,
        spec,
      })
      fileResult.path = regRes.path
      fileResult.registered = regRes
    }

    // 若用户显式指定了 --out，或者未开启 --register，则写入对应输出路径
    if (opts.out || !opts.register) {
      let targetPath
      if (opts.out) {
        const absOut = resolve(opts.out)
        const outExt = extname(absOut)
        if (items.length === 1) {
          targetPath = outExt ? absOut : `${absOut}${info.ext}`
        } else {
          const base = outExt ? absOut.slice(0, -outExt.length) : absOut
          targetPath = `${base}_${i + 1}${outExt || info.ext}`
        }
      } else {
        mkdirSync(GENERATED_ROOT, { recursive: true })
        const slug = opts.asset || makeSlug(prompt)
        const suffix = items.length > 1 ? `_${i + 1}` : ''
        targetPath = join(GENERATED_ROOT, `${stamp}-${cfg.channel}-${slug}${suffix}${info.ext}`)
      }

      mkdirSync(dirname(targetPath), { recursive: true })
      writeFileSync(targetPath, imgBuf)
      const rel = toPosix(relative(REPO_ROOT, targetPath))
      fileResult.path = fileResult.path || rel
      fileResult.output_path = rel

      // 在 .data/ 目录下额外保存一份 .meta.json 便于追溯（避免污染 client/ 等目录）
      if (rel.startsWith('.data/')) {
        const metaPath = `${targetPath}.meta.json`
        writeFileSync(
          metaPath,
          JSON.stringify(
            {
              created_at: new Date().toISOString(),
              channel: cfg.channel,
              model: cfg.model,
              size: opts.size,
              asset: opts.asset || null,
              task_id: resp.task_id || null,
              prompt,
              revised_prompt: item.revised_prompt || null,
              width: info.width,
              height: info.height,
              bytes: imgBuf.byteLength,
              sha256: hash,
              url: item.url || null,
              result_expires_at: resp.result_expires_at || null,
            },
            null,
            2
          ) + '\n',
          'utf8'
        )
      }
    }

    savedFiles.push(fileResult)
  }

  const output = {
    ok: true,
    channel: cfg.channel,
    endpoint,
    model: cfg.model,
    size: opts.size,
    elapsed_ms: elapsedMs,
    task_id: resp.task_id || null,
    result_expires_at: resp.result_expires_at || null,
    usage: resp.usage || null,
    credit: resp.credit
      ? {
          cost: resp.credit.cost ?? resp.credit.chargedCost ?? null,
          balance: resp.credit.balance ?? null,
          quota_key: resp.credit.quotaKey || null,
        }
      : null,
    asset: opts.asset || null,
    files: savedFiles,
  }

  if (opts.json) {
    console.log(JSON.stringify(output, null, 2))
  } else {
    console.log(`\n[生图成功] channel=${cfg.channel} | model=${cfg.model} | 耗时 ${(elapsedMs / 1000).toFixed(1)}s`)
    for (const f of savedFiles) {
      console.log(
        `  - ${f.path} (${f.width ?? '?'}x${f.height ?? '?'}, ${(f.bytes / 1024).toFixed(1)} KB, sha256:${f.sha256.slice(0, 12)})`
      )
      if (f.registered) {
        console.log(`    已归档登记: ${f.registered.refId} | 备份: ${f.registered.assetCopy}`)
      }
    }
    if (output.usage) {
      console.log(`  usage: total_tokens=${output.usage.total_tokens ?? '?'}`)
    }
    if (output.credit) {
      console.log(`  credit: 本次消耗=${output.credit.cost ?? '?'} | 剩余积分=${output.credit.balance ?? '?'}`)
    }
  }
}

const isDirectRun = process.argv[1] && import.meta.url === pathToFileURL(resolve(process.argv[1])).href
if (isDirectRun) {
  runImageCli().catch(err => {
    const isJson = process.argv.includes('--json')
    if (isJson) {
      console.log(JSON.stringify({ ok: false, error: err?.message || String(err) }, null, 2))
    } else {
      console.error(`[生图失败] ${err?.message || err}`)
    }
    process.exit(1)
  })
}
