/**
 * 外卖员玩法（M2）前后端共享配置、类型契约与同源路线试算（零 Three.js / DOM 依赖）。
 * 规则默认值已按 docs/execution/12-rider-delivery-gameplay.md 锁版。
 */
import { findRoadRoute, poiById } from './gzMap'
import type { LaneZone } from './gzMap'

/** 外卖玩法核心默认配置（策划试配值，集中管理，不在业务组件硬编码） */
export const DELIVERY_CONFIG = {
  /** 最多同时持有的在手未完成订单数（允许跨店与取餐后加单） */
  maxActiveOrders: 3,
  /** 大厅多单组合若逐单模拟预计必晚，服务端与前端统一拦截 */
  blockImpossibleHallCombos: true,
  /** 每日主动取消额度，仅限未取餐的后台强制派单 */
  dailyForcedCancelLimit: 3,
  /** 大厅主动确认接单后不允许无理由取消，只能走异常报备 */
  hallCancelAllowed: false,
  /** 单班游戏总时长（游戏分钟） */
  shiftDurationGameMin: 60,
  /** 1 游戏分钟对应的现实操作秒数（约 10 分钟实玩一班） */
  realSecondsPerGameMin: 10,
  /** 打开游戏内虚拟手机时是否暂停游戏钟（默认 false：继续计时，正式暂停/账本/失焦冻结） */
  phonePausesClock: false,
  /** 差评扣款是否单次封顶本单配送费（默认 true：不倒扣其他订单收入） */
  badReviewCapByOrderFee: true,
  /** 各原因差评试配扣款（元） */
  badReviewDeduction: {
    late: 4,
    spill: 4,
    wrong: 6,
    utensils: 2,
    malicious: 4,
  },
  /** 方案 B 路口执勤处罚参数（与每日强派取消额度分账） */
  policeFine: 10,
  policeHandleMin: 1,
  policeImpoundThreshold: 3,
  /** 6 楼及以上（含 6 楼）无电梯楼梯房触发楼下等候/加价/直爬决策 */
  stairThresholdFloor: 6,
  /** 轻量人物属性方案 B：仅量化体力（上限 100） */
  staminaMax: 100,
  stairUpCostPerFloor: 3,
  stairUpMinPer3Floors: 1,
  stairDownMin: 1,
  elevatorMin: 2,
  elevatorStaminaCost: 4,
  groundDropMin: 1,
  groundStaminaCost: 2,
  restPerMinStamina: 5,
  /** 九号电动车在广州城市路网含红绿灯平均配送有效速度（米/游戏分钟） */
  scooterCruiseMetersPerMin: 280,
  /** 配送费与楼层打赏试配参数 */
  baseOrderFee: 8,
  distanceFeePer500m: 2,
  stairTipAmount: 5,
  /** 后台强派基础节奏（游戏分钟） */
  forcedDispatchIntervalMin: 7,
} as const

export type OrderChannel = 'forced' | 'hall'
export type OrderStatus = 'assigned' | 'picked_up' | 'delivered' | 'cancelled' | 'handed_over'
export type InjuryLevel = 'none' | 'minor' | 'moderate' | 'severe'
export type MealIssue = 'none' | 'merchant_delay' | 'spill' | 'wrong_item' | 'missing_utensils'
export type ReviewStatus =
  | 'none'
  | 'good'
  | 'bad_pending'
  | 'apologized_removed'
  | 'bad_kept'
  | 'appeal_approved'
  | 'appeal_rejected'

export type DropoffMode = 'direct_climb' | 'wait_downstairs' | 'accept_tip_climb' | 'report_no_show' | 'standard'
export type AccidentType = 'pedestrian' | 'self_fall' | 'ebike' | 'car' | 'truck'

export interface DeliveryOrder {
  id: string
  channel: OrderChannel
  status: OrderStatus
  pickupPoiId: string
  pickupName: string
  dropoffPoiId: string
  dropoffName: string
  /** 餐袋编号（例如 27 号），用于取餐核验，避免拿错隔壁袋 */
  bagCode: string
  /** 干扰袋号，到店核验时防错拿 */
  wrongBagCode: string
  itemName: string
  customerName: string
  customerNote: string
  /** 沿广州共享路网计算的真实配送里程（米） */
  routeMeters: number
  /** 基础配送费（元） */
  baseFee: number
  /** 顾客打赏（元，如楼梯房加价上楼） */
  tipFee: number
  /** 已生效差评扣款（元，受本单配送费封顶） */
  deduction: number
  createdAtMin: number
  readyAtMin: number
  /** 服务端锁定的承诺送达时间（游戏分钟），不随后续导航刷新悄悄改 SLA */
  promisedAtMin: number
  pickedAtMin?: number
  deliveredAtMin?: number
  /** 楼栋交付属性（源自 shared/gzMap.ts 的 buildingMeta） */
  floors: number
  hasElevator: boolean
  hasLocker: boolean
  /** 商家或餐品事件 */
  mealIssue: MealIssue
  merchantDelayMin: number
  merchantResolved: boolean
  /** 6 楼+ 楼梯房在一楼等候状态 */
  waitStartedAtMin?: number
  customerTipOffered?: boolean
  customerRefusedDownstairs?: boolean
  /** 评价与复核状态 */
  reviewStatus: ReviewStatus
  reviewReason?: string
  maliciousReview?: boolean
  /** 防止重复入账或重复退款的幂等守卫 */
  settled: boolean
  refunded: boolean
}

export interface PoliceTicketRecord {
  id: string
  atMin: number
  intersectionId: string
  intersectionName: string
  reasons: string[]
  fine: number
  impounded: boolean
}

export interface AccidentEventRecord {
  id: string
  atMin: number
  type: AccidentType
  label: string
  injury: InjuryLevel
  /** 正数代表获赔/误工费，负数代表我方赔付/修车费 */
  amount: number
  responsibility: 'rider' | 'other' | 'shared'
  note: string
}

/** 按游戏日持久化的骑手轻量状态（跨班不清空，换日重置） */
export interface RiderDailyState {
  day: number
  /** 今日剩余强派取消次数（默认 3） */
  forcedCancelsRemaining: number
  /** 今日路口执勤违规次数（与退单次数分账，第 3 次暂扣用车） */
  policeViolationsToday: number
  /** 今日是否因 3 次违章被扣车导致外卖停跑 */
  impoundedToday: boolean
  /** 今日是否因重伤停工 */
  suspendedToday: boolean
  /** 当前体力（0~100，跨班保留，换日回满） */
  stamina: number
  /** 当日伤情等级（方案 B：不设血条，不死亡） */
  injury: InjuryLevel
  /** 当日头盔佩戴状态（首次上车未戴，戴好后同日续用） */
  helmetOn: boolean
}

/** 一次外卖班次内的权威运行态（由服务端维护并随存档保存） */
export interface DeliveryShiftState {
  shiftId: string
  /** 上车进入工作区（不等于已开班，允许先戴头盔与浏览大厅） */
  active: boolean
  /** 确认上线接单后为 true，占用本班次并推进后台派单 */
  online: boolean
  /** 班内游戏时钟（0 ~ shiftDurationGameMin，超出后停止加派但可清完在手单） */
  clockMin: number
  shiftEndMin: number
  /** 下一次后台强派触发点（游戏分钟） */
  nextForcedAtMin: number
  /** 骑手最近一次同步的广州路网坐标与朝向 */
  riderX: number
  riderZ: number
  riderYaw: number
  /** 当前导航聚焦的订单 ID */
  focusOrderId: string | null
  /** 已接未完成订单（上限 3） */
  activeOrders: DeliveryOrder[]
  /** 派单大厅当前可选候选单 */
  hallOffers: DeliveryOrder[]
  /** 本班已完成 / 已取消 / 已转交订单（用于回执、评价申诉与对账） */
  completedOrders: DeliveryOrder[]
  /** 本班路口罚单记录 */
  policeTickets: PoliceTicketRecord[]
  /** 本班事故记录 */
  accidents: AccidentEventRecord[]
  /** 本班已核验过的执勤路口标记（防同一次通行重复开单） */
  checkedIntersections: Record<string, number>
  /** 本班最新系统提示（展示给 HUD 顶部条） */
  lastNotice: string
  /** 本班累计净入账（配送费 + 打赏 + 撤评退款 + 赔偿 - 差评扣款 - 罚单 - 赔付） */
  shiftNetIncome: number
  shiftOrderFees: number
  shiftTips: number
  shiftDeductions: number
  shiftFinesAndAccidents: number
  /** 本班强制收工原因（如扣车或重伤） */
  forcedEndReason?: string
  /** 幂等去重表（保留最近 64 条 opId） */
  processedOpIds: string[]
  /** 确定性派单流水号 */
  seq: number
}

export interface OrderEstimateItem {
  orderId: string
  pickupName: string
  dropoffName: string
  etaMin: number
  promisedAtMin: number
  marginMin: number
  willBeLate: boolean
}

export interface HallQuotePreview {
  orderIds: string[]
  feasible: boolean
  reason: string
  totalFee: number
  extraMin: number
  worstMarginMin: number
  endPoiName: string
  perOrderEstimates: OrderEstimateItem[]
}

export interface ShiftReceiptSummary {
  job: 'rider' | 'taxi'
  deliveredCount: number
  orderFees: number
  tips: number
  deductions: number
  finesAndAccidents: number
  netIncome: number
  note: string
  /** 网约车专属扩展展示信息（可选，兼容旧档） */
  platformFee?: number
  goodRatePct?: number
  carLabel?: string
}

/** 电脑端提交给 POST /api/delivery 的结构化动作载荷 */
export type DeliveryAction =
  | { type: 'go_online' }
  | { type: 'toggle_helmet'; helmetOn: boolean; stopped: boolean }
  | { type: 'sync_pose'; x: number; z: number; yaw: number }
  | { type: 'tick'; deltaMin: number; x?: number; z?: number; yaw?: number }
  | { type: 'set_focus'; orderId: string | null }
  | { type: 'cancel_forced'; orderId: string }
  | { type: 'accept_hall'; orderIds: string[] }
  | { type: 'refresh_hall' }
  | { type: 'confirm_pickup'; orderId: string; bagCode: string; x: number; z: number }
  | { type: 'report_merchant_delay'; orderId: string; wait: boolean }
  | { type: 'dropoff_action'; orderId: string; mode: DropoffMode; x: number; z: number }
  | { type: 'review_action'; orderId: string; decision: 'accept' | 'apologize' | 'appeal' }
  | { type: 'rest_stamina'; minutes: number }
  | { type: 'police_check'; intersectionId: string; laneZone: LaneZone; x: number; z: number }
  | { type: 'report_accident'; accidentType: AccidentType; x: number; z: number; riderAtFault?: boolean }
  | { type: 'finish_shift'; abortUnstarted?: boolean }

export interface DeliveryRequestBody {
  version: number
  opId: string
  action: DeliveryAction
}

export const SLOT_START_HOUR = [8, 12, 18] as const

/** 将班内游戏分钟格式化为 HH:MM（早班 08:00 / 午班 12:00 / 晚班 18:00 起算） */
export function formatClockMin(slot: number, clockMin: number): string {
  const baseHour = SLOT_START_HOUR[slot] ?? 12
  const total = Math.max(0, Math.round(clockMin))
  const hh = String(baseHour + Math.floor(total / 60)).padStart(2, '0')
  const mm = String(total % 60).padStart(2, '0')
  return `${hh}:${mm}`
}

/** 计算单个交付点的楼层耗时与体力消耗（含下楼回车时间） */
export function dropoffEffort(floors: number, hasElevator: boolean, hasLocker: boolean): {
  upMin: number
  downMin: number
  staminaCost: number
  needsStairDecision: boolean
} {
  if (hasLocker || floors <= 1) {
    return {
      upMin: DELIVERY_CONFIG.groundDropMin,
      downMin: 0,
      staminaCost: DELIVERY_CONFIG.groundStaminaCost,
      needsStairDecision: false,
    }
  }
  if (hasElevator) {
    return {
      upMin: DELIVERY_CONFIG.elevatorMin,
      downMin: 1,
      staminaCost: DELIVERY_CONFIG.elevatorStaminaCost,
      needsStairDecision: false,
    }
  }
  const upMin = Math.max(1, Math.ceil(floors / 3) * DELIVERY_CONFIG.stairUpMinPer3Floors)
  const staminaCost = floors * DELIVERY_CONFIG.stairUpCostPerFloor
  return {
    upMin,
    downMin: DELIVERY_CONFIG.stairDownMin,
    staminaCost,
    needsStairDecision: floors >= DELIVERY_CONFIG.stairThresholdFloor,
  }
}

/**
 * 模拟一组在手单 + 候选单的逐单取送路线、ETA 与时限余量。
 * 前后端共用此函数，保证大厅勾选预览与服务端必晚拦截口径完全一致。
 */
export function estimateOrderPlan(
  riderX: number,
  riderZ: number,
  nowMin: number,
  activeOrders: readonly DeliveryOrder[],
  candidateOrders: readonly DeliveryOrder[],
): HallQuotePreview {
  const orderIds = candidateOrders.map(o => o.id)
  const totalFee = candidateOrders.reduce((sum, o) => sum + o.baseFee, 0)
  const combined = [...activeOrders, ...candidateOrders]

  if (combined.length === 0) {
    return {
      orderIds,
      feasible: true,
      reason: '未选择订单',
      totalFee: 0,
      extraMin: 0,
      worstMarginMin: 99,
      endPoiName: '当前位置',
      perOrderEstimates: [],
    }
  }

  if (combined.length > DELIVERY_CONFIG.maxActiveOrders) {
    return {
      orderIds,
      feasible: false,
      reason: `最多同时携带 ${DELIVERY_CONFIG.maxActiveOrders} 单（当前将达到 ${combined.length} 单）`,
      totalFee,
      extraMin: 0,
      worstMarginMin: -99,
      endPoiName: '-',
      perOrderEstimates: [],
    }
  }

  const baseDuration = simulateSequence(riderX, riderZ, nowMin, activeOrders).totalTimeMin
  const full = simulateSequence(riderX, riderZ, nowMin, combined)
  const lateItem = full.estimates.find(item => item.willBeLate)
  const feasible = DELIVERY_CONFIG.blockImpossibleHallCombos ? !lateItem : true
  const reason = lateItem
    ? `组合预计必晚：「${lateItem.dropoffName}」将超时 ${Math.abs(lateItem.marginMin)} 分钟，已拦截`
    : full.worstMarginMin <= 3
      ? `可行但时间紧张（最紧余量 ${full.worstMarginMin} 分钟）`
      : `路线顺路，最紧余量 ${full.worstMarginMin} 分钟`

  return {
    orderIds,
    feasible,
    reason,
    totalFee,
    extraMin: Math.max(0, Math.round(full.totalTimeMin - baseDuration)),
    worstMarginMin: full.worstMarginMin,
    endPoiName: full.endPoiName,
    perOrderEstimates: full.estimates,
  }
}

function simulateSequence(
  startX: number,
  startZ: number,
  nowMin: number,
  orders: readonly DeliveryOrder[],
): { totalTimeMin: number; worstMarginMin: number; endPoiName: string; estimates: OrderEstimateItem[] } {
  if (orders.length === 0) {
    return { totalTimeMin: 0, worstMarginMin: 99, endPoiName: '当前位置', estimates: [] }
  }

  interface SimStep {
    order: DeliveryOrder
    picked: boolean
    done: boolean
  }
  const items: SimStep[] = orders.map(order => ({
    order,
    picked: order.status === 'picked_up',
    done: false,
  }))

  let curX = startX
  let curZ = startZ
  let curMin = nowMin
  let endPoiName = '当前位置'
  const estimates: OrderEstimateItem[] = []

  // 逐站贪心推进：在所有当前可执行动作（未取去取、已取去送）中选择「最紧且顺路」的下一站
  let guard = 0
  while (items.some(i => !i.done) && guard < 24) {
    guard++
    let bestIdx = -1
    let bestScore = Infinity
    let bestRouteMeters = 0
    let bestTargetX = curX
    let bestTargetZ = curZ
    let bestAction: 'pickup' | 'dropoff' = 'pickup'

    for (let i = 0; i < items.length; i++) {
      const it = items[i]
      if (it.done) continue
      const action: 'pickup' | 'dropoff' = it.picked ? 'dropoff' : 'pickup'
      const poi = poiById(action === 'pickup' ? it.order.pickupPoiId : it.order.dropoffPoiId)
      const route = findRoadRoute(curX, curZ, poi.parkX, poi.parkZ, 'scooter')
      const travelMin = route.distanceMeters / DELIVERY_CONFIG.scooterCruiseMetersPerMin
      // 距离成本 + 承诺时限紧迫度加权，优先避免最紧单超时
      const urgency = it.order.promisedAtMin - (curMin + travelMin)
      const score = travelMin * 1.4 + urgency * 0.45 + (action === 'dropoff' ? -1.2 : 0)
      if (score < bestScore) {
        bestScore = score
        bestIdx = i
        bestRouteMeters = route.distanceMeters
        bestTargetX = poi.parkX
        bestTargetZ = poi.parkZ
        bestAction = action
      }
    }

    if (bestIdx < 0) break
    const chosen = items[bestIdx]
    const travelMin = bestRouteMeters / DELIVERY_CONFIG.scooterCruiseMetersPerMin
    curMin += travelMin
    curX = bestTargetX
    curZ = bestTargetZ

    if (bestAction === 'pickup') {
      // 若早于出餐时间，计入商家等餐时间；另加 0.5 分钟取餐交接
      const readyMin = chosen.order.readyAtMin + (chosen.order.merchantResolved ? 0 : chosen.order.merchantDelayMin)
      if (curMin < readyMin) curMin = readyMin
      curMin += 0.5
      chosen.picked = true
      endPoiName = chosen.order.pickupName
    } else {
      const effort = dropoffEffort(chosen.order.floors, chosen.order.hasElevator, chosen.order.hasLocker)
      const deliverMin = Math.ceil(curMin + effort.upMin)
      const marginMin = chosen.order.promisedAtMin - deliverMin
      estimates.push({
        orderId: chosen.order.id,
        pickupName: chosen.order.pickupName,
        dropoffName: chosen.order.dropoffName,
        etaMin: deliverMin,
        promisedAtMin: chosen.order.promisedAtMin,
        marginMin,
        willBeLate: marginMin < 0,
      })
      // 下一单必须把下楼回车时间也算进去
      curMin = deliverMin + effort.downMin
      chosen.done = true
      endPoiName = chosen.order.dropoffName
    }
  }

  const worstMarginMin = estimates.length ? Math.min(...estimates.map(e => e.marginMin)) : 99
  return {
    totalTimeMin: Math.max(0, curMin - nowMin),
    worstMarginMin,
    endPoiName,
    estimates,
  }
}
