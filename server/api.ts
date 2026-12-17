import { mkdirSync } from 'node:fs'
import type { IncomingMessage, ServerResponse } from 'node:http'
import { join } from 'node:path'
import { DatabaseSync } from 'node:sqlite'
import type { DeliveryRequestBody } from '../shared/delivery'
import type { Game } from '../shared/game'
import type { InboxRequestBody } from '../shared/inbox'
import type { ShopRequestBody } from '../shared/shop'
import type { TaxiRequestBody } from '../shared/taxi'
import { advanceDelivery, ensureRiderDaily } from './delivery'
import { advanceInbox, ensureInbox } from './inbox'
import { advance, fresh } from './rules'
import { advanceShop, ensurePlayerAssets } from './shop'
import { advanceTaxi, ensureDriverLicense, ensureTaxiCompat } from './taxi'

export function gameApi(directory: string) {
  mkdirSync(directory, { recursive: true })
  const db = new DatabaseSync(join(directory, 'week.sqlite'))
  db.exec('CREATE TABLE IF NOT EXISTS save (id INTEGER PRIMARY KEY, version INTEGER NOT NULL, state TEXT NOT NULL)')
  db.prepare('INSERT OR IGNORE INTO save VALUES (1, 0, ?)').run(JSON.stringify(fresh()))
  const select = db.prepare('SELECT state FROM save WHERE id = 1')
  const update = db.prepare('UPDATE save SET version = ?, state = ? WHERE id = 1 AND version = ?')
  const read = (): Game => {
    const parsed = JSON.parse(select.get()!.state as string) as Game
    ensureRiderDaily(parsed)
    ensurePlayerAssets(parsed)
    ensureDriverLicense(parsed)
    ensureTaxiCompat(parsed)
    ensureInbox(parsed)
    return parsed
  }

  function sendJson(res: ServerResponse, status: number, value: unknown) {
    res.setHeader('Cache-Control', 'no-store')
    res.setHeader('Content-Type', 'application/json; charset=utf-8')
    res.statusCode = status
    res.end(JSON.stringify(value))
  }

  async function readBody(req: IncomingMessage, maxBytes: number): Promise<string | null> {
    let raw = ''
    for await (const chunk of req.setEncoding('utf8')) {
      raw += chunk
      if (raw.length > maxBytes) return null
    }
    return raw
  }

  async function handle(req: IncomingMessage, res: ServerResponse) {
    try {
      if (req.method === 'GET') return sendJson(res, 200, read())
      if (req.method !== 'POST') return sendJson(res, 405, null)
      if (req.headers['content-type'] !== 'application/json') return sendJson(res, 415, null)
      const raw = await readBody(req, 1024)
      if (raw === null) return sendJson(res, 413, null)
      let input
      try { input = JSON.parse(raw) } catch { return sendJson(res, 400, null) }
      if (typeof input?.action !== 'string' || !Number.isSafeInteger(input.version)) return sendJson(res, 400, null)
      const current = read()
      if (current.version !== input.version) return sendJson(res, 409, current)
      const next = advance(current, input.action)
      if (!next) return sendJson(res, 422, null)

      // 收据和余额同属一份小存档，条件更新只允许一个请求消耗当前版本。
      next.version++
      const result = update.run(next.version, JSON.stringify(next), input.version)
      if (!result.changes) return sendJson(res, 409, read())
      sendJson(res, 200, next)
    } catch (error) {
      console.error('存档读写失败', error)
      sendJson(res, 500, null)
    }
  }

  /** 外卖班次结构化动作接口（复用同一份 SQLite 与 version 乐观锁） */
  async function handleDelivery(req: IncomingMessage, res: ServerResponse) {
    try {
      if (req.method !== 'POST') return sendJson(res, 405, { error: '仅支持 POST' })
      if (req.headers['content-type'] !== 'application/json') return sendJson(res, 415, { error: '需 JSON 请求体' })
      const raw = await readBody(req, 16384)
      if (raw === null) return sendJson(res, 413, { error: '请求体过大' })
      let input: DeliveryRequestBody
      try { input = JSON.parse(raw) } catch { return sendJson(res, 400, { error: 'JSON 格式无效' }) }
      if (!Number.isSafeInteger(input?.version) || typeof input?.opId !== 'string' || typeof input?.action?.type !== 'string') {
        return sendJson(res, 400, { error: '缺少必要参数' })
      }
      const current = read()
      if (current.version !== input.version) return sendJson(res, 409, { game: current, error: '进度有变化，已取回最新存档。' })

      const outcome = advanceDelivery(current, input.action, input.opId)
      if (!outcome.ok) return sendJson(res, 422, { game: current, error: outcome.error || '当前无法执行此操作。' })
      if (outcome.duplicate) return sendJson(res, 200, { game: outcome.game })

      outcome.game.version++
      const result = update.run(outcome.game.version, JSON.stringify(outcome.game), input.version)
      if (!result.changes) return sendJson(res, 409, { game: read(), error: '并发更新冲突，已取回最新存档。' })
      sendJson(res, 200, { game: outcome.game })
    } catch (error) {
      console.error('外卖存档写入失败', error)
      sendJson(res, 500, { error: '服务端异常' })
    }
  }

  /** 首页商店购车/买房/装备与切换接口（复用同一份 SQLite 与 version 乐观锁） */
  async function handleShop(req: IncomingMessage, res: ServerResponse) {
    try {
      if (req.method !== 'POST') return sendJson(res, 405, { error: '仅支持 POST' })
      if (req.headers['content-type'] !== 'application/json') return sendJson(res, 415, { error: '需 JSON 请求体' })
      const raw = await readBody(req, 4096)
      if (raw === null) return sendJson(res, 413, { error: '请求体过大' })
      let input: ShopRequestBody
      try { input = JSON.parse(raw) } catch { return sendJson(res, 400, { error: 'JSON 格式无效' }) }
      if (!Number.isSafeInteger(input?.version) || typeof input?.opId !== 'string' || typeof input?.action?.type !== 'string') {
        return sendJson(res, 400, { error: '缺少必要参数' })
      }
      const current = read()
      if (current.version !== input.version) return sendJson(res, 409, { game: current, error: '存档有变化，已同步最新余额，请确认后再购买。' })

      const outcome = advanceShop(current, input.action, input.opId)
      if (!outcome.ok) return sendJson(res, 422, { game: current, error: outcome.error || '当前无法完成购买。' })
      if (outcome.duplicate) return sendJson(res, 200, { game: outcome.game })

      outcome.game.version++
      const result = update.run(outcome.game.version, JSON.stringify(outcome.game), input.version)
      if (!result.changes) return sendJson(res, 409, { game: read(), error: '并发冲突，已取回最新状态。' })
      sendJson(res, 200, { game: outcome.game, notice: outcome.notice })
    } catch (error) {
      console.error('商店写入失败', error)
      sendJson(res, 500, { error: '服务端异常' })
    }
  }

  /** 网约车完整业务链路权威接口（派单/抢单/上车/尾号核验/途中事件/下客即时入账/收工） */
  async function handleTaxi(req: IncomingMessage, res: ServerResponse) {
    try {
      if (req.method !== 'POST') return sendJson(res, 405, { error: '仅支持 POST' })
      if (req.headers['content-type'] !== 'application/json') return sendJson(res, 415, { error: '需 JSON 请求体' })
      const raw = await readBody(req, 16384)
      if (raw === null) return sendJson(res, 413, { error: '请求体过大' })
      let input: TaxiRequestBody
      try { input = JSON.parse(raw) } catch { return sendJson(res, 400, { error: 'JSON 格式无效' }) }
      if (!Number.isSafeInteger(input?.version) || typeof input?.opId !== 'string' || typeof input?.action?.type !== 'string') {
        return sendJson(res, 400, { error: '缺少必要参数' })
      }
      const current = read()
      if (current.version !== input.version) return sendJson(res, 409, { game: current, error: '网约车进度有更新，已自动同步最新状态。' })

      const outcome = advanceTaxi(current, input.action, input.opId)
      if (!outcome.ok) return sendJson(res, 422, { game: current, error: outcome.error || '当前无法执行该网约车操作。' })
      if (outcome.duplicate) return sendJson(res, 200, { game: outcome.game })

      outcome.game.version++
      const result = update.run(outcome.game.version, JSON.stringify(outcome.game), input.version)
      if (!result.changes) return sendJson(res, 409, { game: read(), error: '并发更新冲突，已取回最新存档。' })
      sendJson(res, 200, {
        game: outcome.game,
        notice: outcome.notice,
        verifyOk: outcome.verifyOk,
        completedOrder: outcome.completedOrder,
        licenseSuspendedNow: outcome.licenseSuspendedNow,
      })
    } catch (error) {
      console.error('网约车存档写入失败', error)
      sendJson(res, 500, { error: '服务端异常' })
    }
  }

  /** 首页信息中心接口（已读、确认缴纳 12123 交通罚款、发送 12315 维权投诉与回执） */
  async function handleInbox(req: IncomingMessage, res: ServerResponse) {
    try {
      if (req.method !== 'POST') return sendJson(res, 405, { error: '仅支持 POST' })
      if (req.headers['content-type'] !== 'application/json') return sendJson(res, 415, { error: '需 JSON 请求体' })
      const raw = await readBody(req, 8192)
      if (raw === null) return sendJson(res, 413, { error: '请求体过大' })
      let input: InboxRequestBody
      try { input = JSON.parse(raw) } catch { return sendJson(res, 400, { error: 'JSON 格式无效' }) }
      if (!Number.isSafeInteger(input?.version) || typeof input?.opId !== 'string' || typeof input?.action?.type !== 'string') {
        return sendJson(res, 400, { error: '缺少必要参数' })
      }
      const current = read()
      if (current.version !== input.version) return sendJson(res, 409, { game: current, error: '信息状态有更新，已自动同步最新存档。' })

      const outcome = advanceInbox(current, input.action, input.opId)
      if (!outcome.ok) return sendJson(res, 422, { game: current, error: outcome.error || '当前无法处理该消息操作。' })
      if (outcome.duplicate) return sendJson(res, 200, { game: outcome.game })

      outcome.game.version++
      const result = update.run(outcome.game.version, JSON.stringify(outcome.game), input.version)
      if (!result.changes) return sendJson(res, 409, { game: read(), error: '并发冲突，已取回最新状态。' })
      sendJson(res, 200, { game: outcome.game, notice: outcome.notice })
    } catch (error) {
      console.error('信息中心写入失败', error)
      sendJson(res, 500, { error: '服务端异常' })
    }
  }

  return { handle, handleDelivery, handleShop, handleTaxi, handleInbox, close: () => db.close() }
}
