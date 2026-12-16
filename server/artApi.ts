import { existsSync, readdirSync, readFileSync, statSync } from 'node:fs'
import type { IncomingMessage, ServerResponse } from 'node:http'
import { extname, join, resolve, sep } from 'node:path'

export type ArtSource = 'draft' | 'public'

export interface ArtFileEntry {
  name: string
  url: string
  bytes: number
}

export interface ArtVersionEntry {
  version: string
  glbs: ArtFileEntry[]
  renders: ArtFileEntry[]
  meta: Record<string, unknown> | null
}

export interface ArtAssetEntry {
  id: string
  source: ArtSource
  versions: ArtVersionEntry[]
}

export interface ArtCatalogResponse {
  assets: ArtAssetEntry[]
}

const SAFE_SEGMENT = /^[A-Za-z0-9._-]+$/

const CONTENT_TYPES: Record<string, string> = {
  '.glb': 'model/gltf-binary',
  '.gltf': 'model/gltf+json; charset=utf-8',
  '.bin': 'application/octet-stream',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.jpeg': 'image/jpeg',
  '.webp': 'image/webp',
  '.json': 'application/json; charset=utf-8',
}

function sendJson(res: ServerResponse, status: number, value: unknown) {
  res.setHeader('Cache-Control', 'no-store')
  res.setHeader('Content-Type', 'application/json; charset=utf-8')
  res.statusCode = status
  res.end(JSON.stringify(value))
}

function isSafeSegment(segment: string): boolean {
  return Boolean(segment) && segment !== '.' && segment !== '..' && SAFE_SEGMENT.test(segment)
}

function compareVersionsDesc(a: string, b: string): number {
  return b.localeCompare(a, 'en', { numeric: true, sensitivity: 'base' })
}

function scanSourceRoot(rootDir: string, source: ArtSource): ArtAssetEntry[] {
  if (!existsSync(rootDir)) return []
  const assets: ArtAssetEntry[] = []

  for (const assetDirent of readdirSync(rootDir, { withFileTypes: true })) {
    if (!assetDirent.isDirectory() || !isSafeSegment(assetDirent.name)) continue
    if (assetDirent.name === 'references' || assetDirent.name.startsWith('_')) continue
    const assetId = assetDirent.name
    const assetPath = join(rootDir, assetId)
    const versions: ArtVersionEntry[] = []

    for (const verDirent of readdirSync(assetPath, { withFileTypes: true })) {
      if (!verDirent.isDirectory() || !isSafeSegment(verDirent.name)) continue
      if (verDirent.name.startsWith('_')) continue
      const version = verDirent.name
      const verPath = join(assetPath, version)
      const glbs: ArtFileEntry[] = []
      const renders: ArtFileEntry[] = []
      let meta: Record<string, unknown> | null = null

      for (const fileDirent of readdirSync(verPath, { withFileTypes: true })) {
        if (!fileDirent.isFile() || !isSafeSegment(fileDirent.name)) continue
        const ext = extname(fileDirent.name).toLowerCase()
        const filePath = join(verPath, fileDirent.name)
        const fileUrl = `/api/art/file/${source}/${encodeURIComponent(assetId)}/${encodeURIComponent(version)}/${encodeURIComponent(fileDirent.name)}`

        if (ext === '.glb' || ext === '.gltf') {
          glbs.push({ name: fileDirent.name, url: fileUrl, bytes: statSync(filePath).size })
        } else if (ext === '.png' || ext === '.jpg' || ext === '.jpeg' || ext === '.webp') {
          renders.push({ name: fileDirent.name, url: fileUrl, bytes: statSync(filePath).size })
        } else if (fileDirent.name === 'asset.json') {
          try {
            const parsed = JSON.parse(readFileSync(filePath, 'utf8'))
            if (parsed && typeof parsed === 'object' && !Array.isArray(parsed)) {
              meta = parsed as Record<string, unknown>
            }
          } catch {
            meta = null
          }
        }
      }

      if (glbs.length === 0 && renders.length === 0) continue
      glbs.sort((a, b) => a.name.localeCompare(b.name))
      renders.sort((a, b) => a.name.localeCompare(b.name))
      versions.push({ version, glbs, renders, meta })
    }

    if (versions.length === 0) continue
    versions.sort((a, b) => compareVersionsDesc(a.version, b.version))
    assets.push({ id: assetId, source, versions })
  }

  assets.sort((a, b) => a.id.localeCompare(b.id))
  return assets
}

/**
 * 本地美术资源只读开发接口：
 * - GET /api/art：返回 .data/art 与 client/public/models 下的可预览资产清单
 * - GET /api/art/file/<draft|public>/<asset>/<version>/<file>：严格限定在允许目录和扩展名白名单内读取静态资源
 */
export function artApi(draftDir: string, publicModelsDir: string) {
  const roots: Record<ArtSource, string> = {
    draft: resolve(draftDir),
    public: resolve(publicModelsDir),
  }

  function handle(req: IncomingMessage, res: ServerResponse) {
    try {
      if (req.method !== 'GET') return sendJson(res, 405, { error: '仅支持 GET' })
      const url = new URL(req.url || '/', 'http://127.0.0.1')
      const pathname = url.pathname

      if (pathname === '/' || pathname === '') {
        const catalog: ArtCatalogResponse = {
          assets: [
            ...scanSourceRoot(roots.draft, 'draft'),
            ...scanSourceRoot(roots.public, 'public'),
          ],
        }
        return sendJson(res, 200, catalog)
      }

      if (!pathname.startsWith('/file/')) {
        return sendJson(res, 404, { error: '接口不存在' })
      }

      const rawSegments = pathname.slice('/file/'.length).split('/')
      if (rawSegments.length !== 4) {
        return sendJson(res, 400, { error: '路径参数无效' })
      }

      let segments: string[]
      try {
        segments = rawSegments.map(decodeURIComponent)
      } catch {
        return sendJson(res, 400, { error: '路径编码无效' })
      }

      const [sourceRaw, assetId, version, fileName] = segments
      if (sourceRaw !== 'draft' && sourceRaw !== 'public') {
        return sendJson(res, 400, { error: '未知资源来源' })
      }
      if (!isSafeSegment(assetId) || !isSafeSegment(version) || !isSafeSegment(fileName)) {
        return sendJson(res, 400, { error: '非法路径段' })
      }

      const ext = extname(fileName).toLowerCase()
      const contentType = CONTENT_TYPES[ext]
      if (!contentType) {
        return sendJson(res, 403, { error: '不支持的文件类型' })
      }

      const baseRoot = roots[sourceRaw]
      const targetPath = resolve(baseRoot, assetId, version, fileName)
      // 二次边界校验，杜绝任何目录穿越访问 .data/week.sqlite 或仓库源码。
      if (!targetPath.startsWith(baseRoot + sep)) {
        return sendJson(res, 403, { error: '拒绝越界访问' })
      }
      if (!existsSync(targetPath) || !statSync(targetPath).isFile()) {
        return sendJson(res, 404, { error: '资源文件不存在' })
      }

      const buffer = readFileSync(targetPath)
      res.setHeader('Cache-Control', 'no-store')
      res.setHeader('Content-Type', contentType)
      res.setHeader('Content-Length', String(buffer.byteLength))
      res.statusCode = 200
      res.end(buffer)
    } catch (error) {
      console.error('美术资源预览接口异常', error)
      sendJson(res, 500, { error: '服务端异常' })
    }
  }

  return { handle }
}
