#!/usr/bin/env node
/**
 * 美术参考图自动分类归档与登记脚本（零外部依赖，Node.js >= 22）
 *
 * 用法：
 *   1. 查看全部资产与图片素材状态：
 *      node tools/assets/register_ref.mjs --list
 *   2. 扫描 .data/art/references/inbox/ 及各分类目录，按文件名中的资产 ID 自动归档并登记：
 *      node tools/assets/register_ref.mjs --scan
 *   3. 指定单张图片归档并登记到某资产：
 *      node tools/assets/register_ref.mjs --asset gz-char-male --file "D:/Downloads/male.png" --angle front-apose
 */

import { createHash } from 'node:crypto'
import { copyFileSync, existsSync, mkdirSync, readdirSync, readFileSync, renameSync, statSync, writeFileSync } from 'node:fs'
import { basename, extname, join, relative, resolve } from 'node:path'

const REPO_ROOT = resolve(import.meta.dirname, '..', '..')
const REGISTRY_PATH = join(REPO_ROOT, 'tools', 'assets', 'registry.json')
const REF_ROOT = join(REPO_ROOT, '.data', 'art', 'references')
const ART_ROOT = join(REPO_ROOT, '.data', 'art')

const ALLOWED_EXTS = new Set(['.png', '.jpg', '.jpeg', '.webp'])
const CATEGORY_FOLDERS = ['characters', 'vehicles', 'interiors', 'buildings', 'facilities', 'props']

function loadRegistry() {
  return JSON.parse(readFileSync(REGISTRY_PATH, 'utf8'))
}

function saveRegistry(reg) {
  const now = new Date()
  const yyyy = now.getFullYear()
  const mm = String(now.getMonth() + 1).padStart(2, '0')
  const dd = String(now.getDate()).padStart(2, '0')
  reg.updated_at = `${yyyy}-${mm}-${dd}`
  writeFileSync(REGISTRY_PATH, JSON.stringify(reg, null, 2) + '\n', 'utf8')
}

function sha256Of(buf) {
  return createHash('sha256').update(buf).digest('hex')
}

/** 轻量读取 PNG / JPEG / WebP 像素宽高，不依赖第三方库 */
function readImageDimensions(buf, ext) {
  try {
    if (ext === '.png' && buf.length >= 24 && buf.toString('ascii', 1, 4) === 'PNG') {
      return { width: buf.readUInt32BE(16), height: buf.readUInt32BE(20) }
    }
    if ((ext === '.jpg' || ext === '.jpeg') && buf.length >= 4 && buf[0] === 0xff && buf[1] === 0xd8) {
      let offset = 2
      while (offset + 9 < buf.length) {
        if (buf[offset] !== 0xff) break
        const marker = buf[offset + 1]
        const len = buf.readUInt16BE(offset + 2)
        if ((marker >= 0xc0 && marker <= 0xc3) || (marker >= 0xc5 && marker <= 0xc7) ||
            (marker >= 0xc9 && marker <= 0xcb) || (marker >= 0xcd && marker <= 0xcf)) {
          return { height: buf.readUInt16BE(offset + 5), width: buf.readUInt16BE(offset + 7) }
        }
        if (len < 2) break
        offset += 2 + len
      }
    }
    if (ext === '.webp' && buf.length >= 30 && buf.toString('ascii', 0, 4) === 'RIFF' && buf.toString('ascii', 8, 12) === 'WEBP') {
      const chunk = buf.toString('ascii', 12, 16)
      if (chunk === 'VP8X' && buf.length >= 30) {
        const w = 1 + (buf[24] | (buf[25] << 8) | (buf[26] << 16))
        const h = 1 + (buf[27] | (buf[28] << 8) | (buf[29] << 16))
        return { width: w, height: h }
      }
      if (chunk === 'VP8 ' && buf.length >= 30) {
        return { width: buf.readUInt16LE(26) & 0x3fff, height: buf.readUInt16LE(28) & 0x3fff }
      }
      if (chunk === 'VP8L' && buf.length >= 25) {
        const bits = buf.readUInt32LE(21)
        return { width: (bits & 0x3fff) + 1, height: ((bits >> 14) & 0x3fff) + 1 }
      }
    }
  } catch {
    // 忽略解析异常，回退 null
  }
  return { width: null, height: null }
}

function toPosix(p) {
  return p.split('\\').join('/')
}

function ensureReferenceFolders() {
  mkdirSync(join(REF_ROOT, 'inbox'), { recursive: true })
  for (const folder of CATEGORY_FOLDERS) {
    mkdirSync(join(REF_ROOT, folder), { recursive: true })
  }
}

function registerOneFile(reg, asset, srcPath, { angle = 'unspecified', moveFromInbox = false } = {}) {
  const absSrc = resolve(srcPath)
  if (!existsSync(absSrc) || !statSync(absSrc).isFile()) {
    throw new Error(`找不到图片文件: ${absSrc}`)
  }
  const ext = extname(absSrc).toLowerCase()
  if (!ALLOWED_EXTS.has(ext)) {
    throw new Error(`不支持的图片格式 (${ext})，仅支持 png/jpg/jpeg/webp`)
  }

  const buf = readFileSync(absSrc)
  const hash = sha256Of(buf)
  const dims = readImageDimensions(buf, ext)
  asset.references ||= []

  const duplicate = asset.references.find(r => r.sha256 === hash)
  if (duplicate) {
    console.log(`[跳过重复] ${asset.id} 已登记相同 SHA-256 (${hash.slice(0, 12)}) -> ${duplicate.path}`)
    return false
  }

  const nextNum = asset.references.reduce((max, r) => {
    const m = /^ref-v(\d+)$/.exec(r.id || '')
    return m ? Math.max(max, Number(m[1])) : max
  }, 0) + 1
  const refId = `ref-v${nextNum}`
  const refFolder = asset.ref_folder || 'props'
  const canonicalName = `${asset.id}-${refId}${ext}`

  const targetRefDir = join(REF_ROOT, refFolder)
  const targetRefPath = join(targetRefDir, canonicalName)
  const targetCopyDir = join(ART_ROOT, asset.id, '_ref')
  const targetCopyPath = join(targetCopyDir, canonicalName)

  mkdirSync(targetRefDir, { recursive: true })
  mkdirSync(targetCopyDir, { recursive: true })

  if (resolve(absSrc) !== resolve(targetRefPath)) {
    if (moveFromInbox) {
      renameSync(absSrc, targetRefPath)
    } else {
      copyFileSync(absSrc, targetRefPath)
    }
  }
  copyFileSync(targetRefPath, targetCopyPath)

  const entry = {
    id: refId,
    angle,
    path: toPosix(relative(REPO_ROOT, targetRefPath)),
    asset_copy: toPosix(relative(REPO_ROOT, targetCopyPath)),
    width: dims.width,
    height: dims.height,
    bytes: buf.byteLength,
    sha256: hash,
    source: 'user_supplied_ai_reference',
    usage: 'local_3d_modeling_reference_only',
  }

  asset.references.push(entry)
  if (asset.status === 'pending_reference') {
    asset.status = 'reference_ready_for_modeling'
  }

  console.log(
    `[已归档登记] ${asset.id} (${refId}) -> ${entry.path} | ${dims.width ?? '?'}x${dims.height ?? '?'} | ${(buf.byteLength / 1024).toFixed(1)} KB | sha256:${hash.slice(0, 12)}`
  )
  return true
}

function matchAssetByFilename(assets, fileName) {
  const lower = fileName.toLowerCase()
  // 按 ID 长度降序，避免前缀冲突
  const sorted = [...assets].sort((a, b) => b.id.length - a.id.length)
  for (const asset of sorted) {
    if (lower.startsWith(asset.id.toLowerCase()) || lower.includes(asset.id.toLowerCase())) {
      return asset
    }
  }
  return null
}

function guessAngleFromFilename(fileName) {
  const lower = fileName.toLowerCase()
  if (lower.includes('side')) return 'side'
  if (lower.includes('rear') || lower.includes('back')) return 'rear'
  if (lower.includes('front')) return 'front'
  if (lower.includes('apose') || lower.includes('a-pose')) return 'front-apose'
  if (lower.includes('top') || lower.includes('plan')) return 'top-down'
  return 'front-3/4'
}

function cmdScan() {
  ensureReferenceFolders()
  const reg = loadRegistry()
  let changed = 0
  const unmatched = []

  const scanDirs = [
    { dir: join(REF_ROOT, 'inbox'), isInbox: true },
    ...CATEGORY_FOLDERS.map(f => ({ dir: join(REF_ROOT, f), isInbox: false })),
  ]

  for (const { dir, isInbox } of scanDirs) {
    if (!existsSync(dir)) continue
    for (const dirent of readdirSync(dir, { withFileTypes: true })) {
      if (!dirent.isFile()) continue
      const ext = extname(dirent.name).toLowerCase()
      if (!ALLOWED_EXTS.has(ext)) continue
      const fullPath = join(dir, dirent.name)
      const asset = matchAssetByFilename(reg.assets, dirent.name)
      if (!asset) {
        unmatched.push(toPosix(relative(REPO_ROOT, fullPath)))
        continue
      }
      const angle = guessAngleFromFilename(dirent.name)
      if (registerOneFile(reg, asset, fullPath, { angle, moveFromInbox: isInbox })) {
        changed++
      }
    }
  }

  if (changed > 0) {
    saveRegistry(reg)
    console.log(`\n已更新 tools/assets/registry.json（新增登记 ${changed} 张参考图）。`)
  } else {
    console.log('\n扫描完成，没有新增未登记的参考图。')
  }
  if (unmatched.length > 0) {
    console.log('\n以下图片未识别到资产 ID，请重命名为 `<资产ID>.png` 或使用 --asset 手动指定：')
    for (const p of unmatched) console.log(`  - ${p}`)
  }
}

function cmdList() {
  const reg = loadRegistry()
  const counts = {}
  console.log(`\n=== 《跑完这单就回家》3D 资产与参考图总览（共 ${reg.assets.length} 项） ===\n`)
  for (const a of reg.assets) {
    counts[a.status] = (counts[a.status] || 0) + 1
    const refs = a.references?.length || 0
    const localRefCount = (a.references || []).filter(r => existsSync(join(REPO_ROOT, r.path))).length
    console.log(
      `${a.priority.padEnd(3)} | ${a.ref_folder.padEnd(11)} | ${a.id.padEnd(20)} | ${a.status.padEnd(28)} | 参考图:${refs}(本机:${localRefCount}) | ${a.title}`
    )
  }
  console.log('\n状态汇总:', counts)
}

function parseArgs(argv) {
  const opts = {}
  for (let i = 0; i < argv.length; i++) {
    const arg = argv[i]
    if (arg === '--list') opts.list = true
    else if (arg === '--scan') opts.scan = true
    else if (arg === '--asset') opts.asset = argv[++i]
    else if (arg === '--file') opts.file = argv[++i]
    else if (arg === '--angle') opts.angle = argv[++i]
  }
  return opts
}

const opts = parseArgs(process.argv.slice(2))
if (opts.list) {
  cmdList()
} else if (opts.scan) {
  cmdScan()
} else if (opts.asset && opts.file) {
  ensureReferenceFolders()
  const reg = loadRegistry()
  const asset = reg.assets.find(a => a.id === opts.asset)
  if (!asset) {
    console.error(`未在 registry.json 中找到资产 ID: ${opts.asset}`)
    process.exit(1)
  }
  const changed = registerOneFile(reg, asset, opts.file, {
    angle: opts.angle || guessAngleFromFilename(basename(opts.file)),
    moveFromInbox: false,
  })
  if (changed) saveRegistry(reg)
} else {
  console.log('用法:')
  console.log('  node tools/assets/register_ref.mjs --list')
  console.log('  node tools/assets/register_ref.mjs --scan')
  console.log('  node tools/assets/register_ref.mjs --asset <资产ID> --file <图片路径> [--angle <视角>]')
}
