import type { DeliveryShiftState, RiderDailyState, ShiftReceiptSummary } from './delivery'
import type { InboxState } from './inbox'
import type { PlayerAssets } from './shop'
import type { DriverLicenseState, TaxiShiftState } from './taxi'

export const week = ['周一', '周二', '周三', '周四', '周五', '周六', '周日']
export const slots = ['早班', '午班', '晚班']
/**
 * 临时测试期总开关：解除职业禁入、驾照扣满 12 分停运、外卖扣车/重伤停工与每日两班上限等硬拦截，
 * 方便自由进入各职业测试玩法与 3D 场景；后续重新启用限制时置为 false 即可一键恢复全套规则。
 */
export const TEMP_DISABLE_PLAY_RESTRICTIONS = true
export const rent = 700
export const living = 35
export const jobs = {
  taxi: { name: '开网约车', gross: 148, cost: 58, bonus: 30 },
  rider: { name: '送外卖', gross: 90, cost: 10, bonus: 30 },
  guard: { name: '当保安', gross: 95, cost: 0, bonus: 0 },
}

export type Job = keyof typeof jobs
export type Place = 'south_gate.tree' | 'south_gate.awning'
export type DriveStage = 'pickup' | 'hospital' | 'ride'
export type Phase = 'home' | 'taxi' | DriveStage | 'delivery' | 'kitchen' | 'door' | 'shelf' | 'wait'
  | 'patrol' | 'receipt' | 'end'
export type Action = Job | Place | 'reset' | 'skip' | 'sleep' | 'arrive' | 'smooth'
  | 'hard' | 'collect' | 'message' | 'stay' | 'deliver' | 'next' | 'return_home'

export type LedgerEntryKind =
  | 'shift'
  | 'delivery_order'
  | 'delivery_tip'
  | 'delivery_deduct'
  | 'delivery_refund'
  | 'taxi_order'
  | 'taxi_tip'
  | 'taxi_penalty'
  | 'fine'
  | 'accident'
  | 'shop_buy'
  | 'living'
  | 'rent'

export interface Entry {
  day: number
  slot: number
  label: string
  amount: number
  job?: Job
  kind?: LedgerEntryKind
  orderId?: string
  note?: string
}

export interface Game {
  version: number
  /** 显式存档结构版本（独立于并发版本号 version，便于旧档平滑兼容与后续升级） */
  schemaVersion?: number
  day: number
  slot: number
  shifts: number
  phase: Phase
  stool: Place
  cash: number
  debt: number
  ledger: Entry[]
  /** 骑手按日持久化的轻量状态（体力/伤情/头盔/强派取消额度/执勤违章次数） */
  riderDaily?: RiderDailyState
  /** 当前外卖班次权威状态（phase === 'delivery' 时生效） */
  delivery?: DeliveryShiftState
  /** 当前网约车班次权威状态（phase === 'taxi' 时生效） */
  taxi?: TaxiShiftState
  /** 驾驶证 12 分与电子监控违章记录（扣光 12 分停运 7 天） */
  driverLicense?: DriverLicenseState
  /** 最近一班的结构化收据汇总（避免外卖/网约车按单模式被旧固定班薪反推） */
  lastReceipt?: ShiftReceiptSummary
  /** 玩家名下持久化的车辆、房产与装备资产 */
  assets?: PlayerAssets
  /** 首页信息中心：短信、系统/平台公告、交警 12123 扣分缴罚通知与 12315 维权记录 */
  inbox?: InboxState
}
