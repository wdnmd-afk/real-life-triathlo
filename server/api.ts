import { mkdirSync } from 'node:fs'
import type { IncomingMessage, ServerResponse } from 'node:http'
import { join } from 'node:path'
import { DatabaseSync } from 'node:sqlite'
import type { Game } from '../shared/game'
import { advance, fresh } from './rules'

export function gameApi(directory: string) {
  mkdirSync(directory, { recursive: true })
  const db = new DatabaseSync(join(directory, 'week.sqlite'))
  db.exec('CREATE TABLE IF NOT EXISTS save (id INTEGER PRIMARY KEY, version INTEGER NOT NULL, state TEXT NOT NULL)')
  db.prepare('INSERT OR IGNORE INTO save VALUES (1, 0, ?)').run(JSON.stringify(fresh()))
  const select = db.prepare('SELECT state FROM save WHERE id = 1')
  const update = db.prepare('UPDATE save SET version = ?, state = ? WHERE id = 1 AND version = ?')
  const read = (): Game => JSON.parse(select.get()!.state as string)

  async function handle(req: IncomingMessage, res: ServerResponse) {
    res.setHeader('Cache-Control', 'no-store')
    res.setHeader('Content-Type', 'application/json; charset=utf-8')
    function send(status: number, value: unknown) {
      res.statusCode = status
      res.end(JSON.stringify(value))
    }
    try {
      if (req.method === 'GET') return send(200, read())
      if (req.method !== 'POST') return send(405, null)
      if (req.headers['content-type'] !== 'application/json') return send(415, null)
      let raw = ''
      for await (const chunk of req.setEncoding('utf8')) {
        raw += chunk
        if (raw.length > 1024) return send(413, null)
      }
      let input
      try { input = JSON.parse(raw) } catch { return send(400, null) }
      if (typeof input?.action !== 'string' || !Number.isSafeInteger(input.version)) return send(400, null)
      const current = read()
      if (current.version !== input.version) return send(409, current)
      const next = advance(current, input.action)
      if (!next) return send(422, null)

      // 收据和余额同属一份小存档，条件更新只允许一个请求消耗当前版本。
      next.version++
      const result = update.run(next.version, JSON.stringify(next), input.version)
      if (!result.changes) return send(409, read())
      send(200, next)
    } catch (error) {
      console.error('存档读写失败', error)
      send(500, null)
    }
  }
  return { handle, close: () => db.close() }
}
