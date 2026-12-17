import { jobs, living, rent, slots, TEMP_DISABLE_PLAY_RESTRICTIONS, week } from '../shared/game'
import type { Action, Game, Job } from '../shared/game'
import { createDeliveryShift, ensureRiderDaily } from './delivery'
import { ensureInbox } from './inbox'
import { ensurePlayerAssets } from './shop'
import { createTaxiShift, driverLicenseSuspendDaysLeft, ensureDriverLicense } from './taxi'

export function fresh(version = 0): Game {
  const g: Game = {
    version, schemaVersion: 2, day: 0, slot: 0, shifts: 0, phase: 'home',
    stool: 'south_gate.tree', cash: 180, debt: 0, ledger: [],
  }
  ensureRiderDaily(g)
  ensurePlayerAssets(g)
  ensureDriverLicense(g)
  ensureInbox(g)
  return g
}

function pay(g: Game, job: Job, bonus: boolean, note: string) {
  const rule = jobs[job]
  const amount = rule.gross - rule.cost + (bonus ? rule.bonus : 0)
  g.cash += amount
  g.shifts++
  g.lastReceipt = undefined
  g.ledger.push({ day: g.day, slot: g.slot, job, kind: 'shift', label: rule.name, amount, note })
  // 先保留本班收据，确认后再推进时段，避免晚班结算被日结覆盖。
  g.phase = 'receipt'
  return g
}

function closeDay(g: Game) {
  function debit(label: string, amount: number, kind: 'living' | 'rent') {
    g.ledger.push({ day: g.day, slot: g.slot, kind, label, amount: -amount })
    g.cash -= amount
  }
  debit('一日开销', living, 'living')
  if (g.day === week.length - 1) {
    debit('槐安里 · 房租', rent, 'rent')
    g.phase = 'end'
  } else {
    g.day++
    g.shifts = 0
    g.slot = 0
    g.phase = 'home'
    g.delivery = undefined
    g.taxi = undefined
    g.lastReceipt = undefined
    ensureRiderDaily(g)
    ensureDriverLicense(g)
  }
  // 首周缺口记为欠款，现金不足时仍可继续接班。
  if (g.cash < 0) {
    g.debt -= g.cash
    g.cash = 0
  }
  return g
}

// 状态来自数据库，前端只传动作。未出现在当前阶段的操作不写入存档。
export function advance(g: Game, action: Action): Game | null {
  if (action === 'reset') return fresh(g.version)
  ensureRiderDaily(g)
  if (action === 'return_home') {
    if (g.phase === 'home') return g
    if (g.phase === 'end') return null
    if (g.phase === 'receipt') {
      g.lastReceipt = undefined
      if (g.riderDaily?.suspendedToday || g.slot === slots.length - 1) return closeDay(g)
      g.slot++
      g.phase = 'home'
      return g
    }
    // 从任意进行中的职业返回主页：保留已入账现金、账本、体力与每日限额，不额外发薪或绕开限制
    g.delivery = undefined
    g.taxi = undefined
    g.lastReceipt = undefined
    g.phase = 'home'
    return g
  }
  switch (g.phase) {
    case 'home':
      if (action === 'sleep') return closeDay(g)
      if (action === 'skip' && g.slot < slots.length - 1) {
        g.slot++
        return g
      }
      if (!TEMP_DISABLE_PLAY_RESTRICTIONS && g.shifts >= 2) return null
      if (action === 'taxi') {
        if (!TEMP_DISABLE_PLAY_RESTRICTIONS && driverLicenseSuspendDaysLeft(g) > 0) return null
        g.taxi = createTaxiShift(g)
        g.phase = 'taxi'
      }
      else if (action === 'rider') {
        if (!TEMP_DISABLE_PLAY_RESTRICTIONS && (g.riderDaily?.impoundedToday || g.riderDaily?.suspendedToday)) return null
        g.delivery = createDeliveryShift(g)
        g.phase = 'delivery'
      }
      else if (action === 'guard') g.phase = 'patrol'
      else return null
      return g
    case 'taxi':
      // 网约车班次内动作统一由 POST /api/taxi 处理
      return null
    case 'delivery':
      // 外卖班次内动作统一由 POST /api/delivery 处理，不经旧单动作通道
      return null
    case 'pickup':
      if (action !== 'arrive') return null
      g.phase = 'hospital'
      return g
    case 'hospital':
      if (action === 'smooth') return pay(g, 'taxi', true, '方姨说，今天这杯豆浆一滴也没洒。')
      if (action === 'hard') return pay(g, 'taxi', false, '一路有些颠簸，方姨扶着豆浆下了车。这次没拿到平稳奖。')
      return null
    case 'kitchen':
      if (action !== 'collect') return null
      g.phase = 'ride'
      return g
    case 'ride':
      if (action !== 'arrive') return null
      g.phase = 'door'
      return g
    case 'door':
      if (action === 'message') g.phase = 'shelf'
      else if (action === 'stay') g.phase = 'wait'
      else return null
      return g
    case 'shelf':
    case 'wait':
      if (action !== 'deliver') return null
      return g.phase === 'shelf'
        ? pay(g, 'rider', true, '提前一分钟放上取餐架，连单奖保住了。')
        : pay(g, 'rider', false, '方姨等到了车。面晚了一分钟，少拿了连单奖。')
    case 'patrol':
      if (action !== 'south_gate.tree' && action !== 'south_gate.awning') return null
      g.stool = action
      return pay(g, 'guard', false, action === 'south_gate.tree'
        ? '交班本：红凳在榕树下，等车有阴凉。' : '交班本：红凳在蓝棚下，下雨也能坐。')
    case 'receipt':
      if (action !== 'next') return null
      g.lastReceipt = undefined
      // 重伤整日停工或晚班结束时进入日结
      if (g.riderDaily?.suspendedToday || g.slot === slots.length - 1) return closeDay(g)
      g.slot++
      g.phase = 'home'
      return g
    case 'end': return null
  }
}
