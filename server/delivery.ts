/**
 * 外卖员玩法（M2）服务端权威规则引擎。
 * 所有派单、路线时限、每日取消额度、执勤路口处罚、评价扣款/退款与收工汇总均由此模块确认。
 */
import {
  DELIVERY_CONFIG,
  dropoffEffort,
  estimateOrderPlan,
  formatClockMin,
} from '../shared/delivery'
import { pushRiderPoliceSms } from './inbox'
import type {
  AccidentEventRecord,
  AccidentType,
  DeliveryAction,
  DeliveryOrder,
  DeliveryShiftState,
  InjuryLevel,
  PoliceTicketRecord,
  RiderDailyState,
} from '../shared/delivery'
import { TEMP_DISABLE_PLAY_RESTRICTIONS } from '../shared/game'
import type { Entry, Game } from '../shared/game'
import { findRoadRoute, GZ_INTERSECTIONS, GZ_POIS, poiById } from '../shared/gzMap'

const SHOPS = GZ_POIS.filter(p => p.kind === 'shop')
const DROPOFFS = GZ_POIS.filter(p => p.kind === 'dropoff')

const SHOP_ITEMS: Record<string, string[]> = {
  'shop.xiaoman': ['牛腩汤面（加蛋）', '云吞竹升面', '猪手捞面'],
  'shop.tangshui': ['双皮奶 + 红豆沙', '杨枝甘露两杯', '芝麻糊汤圆'],
  'shop.tianhe_tea': ['手打柠檬茶两杯', '芝士葡萄轻乳茶', '生椰拿铁双杯'],
  'shop.tiyuxi_roast': ['叉烧烧鸭双拼饭', '白切鸡例牌饭', '脆皮烧肉饭'],
  'shop.zaocha': ['虾饺干蒸拼盘', '艇仔粥 + 叉烧包', '肠粉拼炸两'],
  'shop.niuzabao': ['萝卜牛杂煲（中份）', '五香牛腩粉', '秘制牛杂拼鱼蛋'],
  'shop.kecun_beef': ['嫩肉牛丸粿条', '吊龙湿炒牛河', '牛杂清汤粉'],
  'shop.liede_salad': ['慢煮鸡胸能量碗', '烟熏三文鱼轻食', '藜麦牛油果沙拉'],
}

const CUSTOMER_NAMES = ['林姐', '陈生', '阿明', '周小姐', '梁姨', '何生', '吴同学', '郑小姐', '郭师傅', '许小姐']
const CUSTOMER_NOTES = [
  '放门口或取餐柜即可，不要按门铃',
  '麻烦送到手，汤水多请平放',
  '到楼下打个电话，谢谢师傅',
  '赶着开会，拜托尽量准时',
  '不需要一次性餐具，环保优先',
]

export interface DeliveryAdvanceResult {
  ok: boolean
  game: Game
  duplicate?: boolean
  error?: string
}

/** 简单确定性伪随机，保证同一班次与流水号可复现 */
function seededInt(seed: number, mod: number): number {
  const x = Math.sin(seed * 12.9898 + 78.233) * 43758.5453
  const frac = x - Math.floor(x)
  return Math.floor(frac * mod)
}

/** 确保骑手当日轻量状态存在；跨日自动重置每日计数、头盔与体力 */
export function ensureRiderDaily(g: Game): RiderDailyState {
  g.schemaVersion = 2
  if (!g.riderDaily || g.riderDaily.day !== g.day) {
    g.riderDaily = {
      day: g.day,
      forcedCancelsRemaining: DELIVERY_CONFIG.dailyForcedCancelLimit,
      policeViolationsToday: 0,
      impoundedToday: false,
      suspendedToday: false,
      stamina: DELIVERY_CONFIG.staminaMax,
      injury: 'none',
      helmetOn: false,
    }
  }
  return g.riderDaily
}

/** 写入账本并同步现金/欠款（避免负现金，欠款单独累计） */
function bookEntry(g: Game, entry: Omit<Entry, 'day' | 'slot'>) {
  g.ledger.push({ day: g.day, slot: g.slot, ...entry })
  g.cash += entry.amount
  if (g.cash < 0) {
    g.debt -= g.cash
    g.cash = 0
  }
}

/** 基于当前骑手位置与真实广州路网生成一笔结构化外卖订单 */
function generateOrder(
  g: Game,
  shift: DeliveryShiftState,
  channel: 'forced' | 'hall',
  preferNearby: boolean,
): DeliveryOrder {
  shift.seq += 1
  const seed = g.day * 1009 + g.slot * 317 + shift.seq * 53 + (channel === 'forced' ? 7 : 19)

  // 强派单优先挑选离骑手较近的商家，避免派发不可达的极端远单
  const sortedShops = [...SHOPS].sort((a, b) => {
    const da = Math.hypot(a.parkX - shift.riderX, a.parkZ - shift.riderZ)
    const db = Math.hypot(b.parkX - shift.riderX, b.parkZ - shift.riderZ)
    return da - db
  })
  const shopPool = preferNearby ? sortedShops.slice(0, 3) : SHOPS
  const shop = shopPool[seededInt(seed + 1, shopPool.length)]

  // 挑选交付点：兼顾近距老街、6~8 楼无电梯楼梯房和跨江写字楼
  const sortedDrops = [...DROPOFFS].sort((a, b) => {
    const da = Math.hypot(a.parkX - shop.parkX, a.parkZ - shop.parkZ)
    const db = Math.hypot(b.parkX - shop.parkX, b.parkZ - shop.parkZ)
    return da - db
  })
  const dropPool = preferNearby ? sortedDrops.slice(0, 5) : DROPOFFS
  const drop = dropPool[seededInt(seed + 3, dropPool.length)]

  const toShop = findRoadRoute(shift.riderX, shift.riderZ, shop.parkX, shop.parkZ, 'scooter')
  const shopToDrop = findRoadRoute(shop.parkX, shop.parkZ, drop.parkX, drop.parkZ, 'scooter')
  const routeMeters = Math.max(180, shopToDrop.distanceMeters)

  const floors = drop.buildingMeta?.floors ?? 1
  const hasElevator = drop.buildingMeta?.hasElevator ?? false
  const hasLocker = drop.buildingMeta?.hasLocker ?? false
  const effort = dropoffEffort(floors, hasElevator, hasLocker)

  const travelToShopMin = toShop.distanceMeters / DELIVERY_CONFIG.scooterCruiseMetersPerMin
  const travelDropMin = routeMeters / DELIVERY_CONFIG.scooterCruiseMetersPerMin
  const prepMin = 2 + seededInt(seed + 5, 3)
  // 承诺时间由服务端按真实骑行里程 + 出餐 + 楼层交接 + 合理缓冲锁定
  const bufferMin = channel === 'forced' ? 6 : 5 + seededInt(seed + 7, 4)
  const promisedAtMin = Math.ceil(shift.clockMin + Math.max(prepMin, travelToShopMin) + travelDropMin + effort.upMin + bufferMin)

  const items = SHOP_ITEMS[shop.id] ?? ['广式招牌套餐']
  const itemName = items[seededInt(seed + 11, items.length)]
  const bagNum = 10 + seededInt(seed + 13, 85)
  const wrongNum = bagNum === 27 ? 21 : bagNum + (bagNum > 50 ? -3 : 4)
  const baseFee = DELIVERY_CONFIG.baseOrderFee + Math.floor(routeMeters / 500) * DELIVERY_CONFIG.distanceFeePer500m

  // 约 25% 订单存在商家轻微出餐延误，供到店事件触发
  const hasDelay = seededInt(seed + 17, 100) < 25
  const merchantDelayMin = hasDelay ? 2 + seededInt(seed + 19, 2) : 0

  return {
    id: `ord-${g.day}-${g.slot}-${shift.seq}`,
    channel,
    status: 'assigned',
    pickupPoiId: shop.id,
    pickupName: shop.name,
    dropoffPoiId: drop.id,
    dropoffName: drop.name,
    bagCode: String(bagNum),
    wrongBagCode: String(wrongNum),
    itemName,
    customerName: CUSTOMER_NAMES[seededInt(seed + 23, CUSTOMER_NAMES.length)],
    customerNote: CUSTOMER_NOTES[seededInt(seed + 29, CUSTOMER_NOTES.length)],
    routeMeters,
    baseFee,
    tipFee: 0,
    deduction: 0,
    createdAtMin: Math.round(shift.clockMin),
    readyAtMin: Math.round(shift.clockMin + prepMin),
    promisedAtMin,
    floors,
    hasElevator,
    hasLocker,
    mealIssue: hasDelay ? 'merchant_delay' : 'none',
    merchantDelayMin,
    merchantResolved: !hasDelay,
    reviewStatus: 'none',
    settled: false,
    refunded: false,
  }
}

/** 补足派单大厅候选单池（保持 4 单，避免与在手单 ID 重复） */
function refillHallOffers(g: Game, shift: DeliveryShiftState) {
  // 清理已经过期的候选单
  shift.hallOffers = shift.hallOffers.filter(o => o.promisedAtMin - shift.clockMin >= 6)
  while (shift.hallOffers.length < 4 && shift.clockMin < shift.shiftEndMin - 6) {
    shift.hallOffers.push(generateOrder(g, shift, 'hall', shift.hallOffers.length < 2))
  }
}

/** 创建全新的外卖工作台状态（上车不占班，先允许佩戴头盔和浏览大厅） */
export function createDeliveryShift(g: Game): DeliveryShiftState {
  ensureRiderDaily(g)
  const homePoi = poiById('home.shipai_201')
  const shift: DeliveryShiftState = {
    shiftId: `del-${g.day}-${g.slot}-${g.version + 1}`,
    active: true,
    online: false,
    clockMin: 0,
    shiftEndMin: DELIVERY_CONFIG.shiftDurationGameMin,
    nextForcedAtMin: DELIVERY_CONFIG.forcedDispatchIntervalMin,
    riderX: homePoi.parkX,
    riderZ: homePoi.parkZ,
    riderYaw: homePoi.facingYaw,
    focusOrderId: null,
    activeOrders: [],
    hallOffers: [],
    completedOrders: [],
    policeTickets: [],
    accidents: [],
    checkedIntersections: {},
    lastNotice: '已跨上九号电动车。建议先在右下角佩戴头盔，再点击「上线接单」开始跑单。',
    shiftNetIncome: 0,
    shiftOrderFees: 0,
    shiftTips: 0,
    shiftDeductions: 0,
    shiftFinesAndAccidents: 0,
    processedOpIds: [],
    seq: 0,
  }
  refillHallOffers(g, shift)
  return shift
}

/** 平台接手所有未完成订单（扣车或重伤停工时调用，不抹除已完成单收入） */
function handoverActiveOrders(shift: DeliveryShiftState, reason: string) {
  for (const order of shift.activeOrders) {
    order.status = 'handed_over'
    order.reviewReason = reason
    shift.completedOrders.unshift(order)
  }
  shift.activeOrders = []
  shift.focusOrderId = null
  shift.forcedEndReason = reason
}

/** 完成单笔订单交付：立即入账、按真实事实生成好评/差评（单次封顶本单配送费） */
function settleDeliveredOrder(
  g: Game,
  shift: DeliveryShiftState,
  order: DeliveryOrder,
  exemptBadReview = false,
) {
  if (order.settled) return
  order.status = 'delivered'
  order.deliveredAtMin = Math.round(shift.clockMin)
  order.settled = true

  // 1. 配送费与打赏立即入账
  bookEntry(g, {
    job: 'rider',
    kind: 'delivery_order',
    orderId: order.id,
    label: `外卖 · ${order.dropoffName}`,
    amount: order.baseFee,
    note: `${order.pickupName} → ${order.dropoffName}（${order.itemName}）`,
  })
  shift.shiftOrderFees += order.baseFee
  shift.shiftNetIncome += order.baseFee

  if (order.tipFee > 0) {
    bookEntry(g, {
      job: 'rider',
      kind: 'delivery_tip',
      orderId: order.id,
      label: `顾客打赏 · ${order.dropoffName}`,
      amount: order.tipFee,
      note: '楼梯房加价送上楼打赏',
    })
    shift.shiftTips += order.tipFee
    shift.shiftNetIncome += order.tipFee
  }

  // 2. 评价与扣款（差评单次封顶本单配送费，不倒扣其他单）
  const lateMin = Math.max(0, (order.deliveredAtMin ?? shift.clockMin) - order.promisedAtMin)
  const seed = g.day * 97 + shift.seq * 31 + order.routeMeters
  const isMalicious = !exemptBadReview && lateMin === 0 && order.mealIssue === 'none' && seededInt(seed, 100) < 12

  let rawDeduct = 0
  let reviewReason = ''
  if (!exemptBadReview) {
    if (lateMin > 0) {
      rawDeduct = DELIVERY_CONFIG.badReviewDeduction.late
      reviewReason = `超时 ${lateMin} 分钟送达，顾客给了差评`
    } else if (order.mealIssue === 'spill') {
      rawDeduct = DELIVERY_CONFIG.badReviewDeduction.spill
      reviewReason = '途中颠簸导致汤汁洒漏，顾客给了差评'
    } else if (order.mealIssue === 'missing_utensils') {
      rawDeduct = DELIVERY_CONFIG.badReviewDeduction.utensils
      reviewReason = '缺少餐具，顾客给了差评'
    } else if (isMalicious) {
      rawDeduct = DELIVERY_CONFIG.badReviewDeduction.malicious
      reviewReason = '准时且餐品完好，但顾客留下无理由恶意差评（可在手机申诉）'
      order.maliciousReview = true
    }
  }

  if (rawDeduct > 0) {
    const capped = DELIVERY_CONFIG.badReviewCapByOrderFee
      ? Math.min(rawDeduct, order.baseFee)
      : rawDeduct
    order.deduction = capped
    order.reviewStatus = 'bad_pending'
    order.reviewReason = reviewReason
    bookEntry(g, {
      job: 'rider',
      kind: 'delivery_deduct',
      orderId: order.id,
      label: `差评扣款 · ${order.dropoffName}`,
      amount: -capped,
      note: reviewReason,
    })
    shift.shiftDeductions += capped
    shift.shiftNetIncome -= capped
    shift.lastNotice = `已送达 +¥${order.baseFee + order.tipFee}，收到差评扣 ¥${capped}（可在手机处理撤评/申诉）。`
  } else {
    order.reviewStatus = 'good'
    order.reviewReason = exemptBadReview
      ? '已向平台报备完成交付，无差评扣款'
      : '准时完好送达，收到顾客好评！'
    shift.lastNotice = `已送达「${order.dropoffName}」，入账 +¥${order.baseFee + order.tipFee}（好评）。`
  }

  // 从在手移入已完成列表，并自动切换下一单焦点
  shift.activeOrders = shift.activeOrders.filter(o => o.id !== order.id)
  shift.completedOrders.unshift(order)
  shift.focusOrderId = shift.activeOrders[0]?.id ?? null
}

/** 服务端统一处理所有外卖动作，保证规则权威、幂等和版本一致 */
export function advanceDelivery(g: Game, action: DeliveryAction, opId: string): DeliveryAdvanceResult {
  if (g.phase !== 'delivery' || !g.delivery) {
    return { ok: false, game: g, error: '当前不在外卖工作阶段。' }
  }
  const daily = ensureRiderDaily(g)
  const shift = g.delivery

  // 幂等去重：相同 opId 已处理则原样返回最新状态，绝不重复扣钱或发钱
  if (opId && shift.processedOpIds.includes(opId)) {
    return { ok: true, game: g, duplicate: true }
  }
  const markOp = () => {
    if (!opId) return
    shift.processedOpIds.push(opId)
    if (shift.processedOpIds.length > 64) shift.processedOpIds.shift()
  }

  switch (action.type) {
    case 'toggle_helmet': {
      if (!action.stopped) {
        return { ok: false, game: g, error: '骑行中不能操作头盔，请先停稳电动车。' }
      }
      daily.helmetOn = action.helmetOn
      shift.lastNotice = daily.helmetOn
        ? '已佩戴安全头盔（今日同日上下车将保持佩戴状态）。'
        : '已摘下头盔，经过执勤路口将面临检查处罚。'
      markOp()
      return { ok: true, game: g }
    }

    case 'go_online': {
      if (shift.online) {
        markOp()
        return { ok: true, game: g }
      }
      if (!TEMP_DISABLE_PLAY_RESTRICTIONS && daily.impoundedToday) {
        return { ok: false, game: g, error: '今日电动车已被交警暂扣，当天不可再跑外卖。' }
      }
      if (!TEMP_DISABLE_PLAY_RESTRICTIONS && daily.suspendedToday) {
        return { ok: false, game: g, error: '重伤停工中，今日不可继续跑外卖。' }
      }
      if (!TEMP_DISABLE_PLAY_RESTRICTIONS && g.shifts >= 2) {
        return { ok: false, game: g, error: '今天两班已满，收工回家休息吧。' }
      }
      shift.online = true
      if (shift.activeOrders.length === 0) {
        const first = generateOrder(g, shift, 'forced', true)
        shift.activeOrders.push(first)
        shift.focusOrderId = first.id
        shift.lastNotice = `已上线！收到系统强派单：${first.pickupName} → ${first.dropoffName}（¥${first.baseFee}，最晚 ${formatClockMin(g.slot, first.promisedAtMin)}）。`
      } else {
        shift.lastNotice = '已正式上线接单，注意查看导航与承诺时间。'
      }
      refillHallOffers(g, shift)
      markOp()
      return { ok: true, game: g }
    }

    case 'sync_pose': {
      if (Number.isFinite(action.x) && Number.isFinite(action.z)) {
        shift.riderX = action.x
        shift.riderZ = action.z
        shift.riderYaw = Number.isFinite(action.yaw) ? action.yaw : shift.riderYaw
      }
      markOp()
      return { ok: true, game: g }
    }

    case 'tick': {
      if (Number.isFinite(action.x) && Number.isFinite(action.z)) {
        shift.riderX = action.x!
        shift.riderZ = action.z!
        if (Number.isFinite(action.yaw)) shift.riderYaw = action.yaw!
      }
      if (!shift.online || shift.forcedEndReason) {
        markOp()
        return { ok: true, game: g }
      }
      const delta = Math.max(0, Math.min(5, action.deltaMin))
      shift.clockMin = Math.round((shift.clockMin + delta) * 10) / 10

      // 在班次截止前按节奏触发顺路后台强制派单（直接生效，不抢手机弹窗）
      if (
        shift.clockMin < shift.shiftEndMin - 5 &&
        shift.clockMin >= shift.nextForcedAtMin &&
        shift.activeOrders.length < DELIVERY_CONFIG.maxActiveOrders
      ) {
        const candidate = generateOrder(g, shift, 'forced', true)
        const quote = estimateOrderPlan(shift.riderX, shift.riderZ, shift.clockMin, shift.activeOrders, [candidate])
        if (quote.feasible) {
          shift.activeOrders.push(candidate)
          if (!shift.focusOrderId) shift.focusOrderId = candidate.id
          shift.lastNotice = `新强派单已生效：${candidate.pickupName} → ${candidate.dropoffName}（¥${candidate.baseFee}，最晚 ${formatClockMin(g.slot, candidate.promisedAtMin)}）。`
        }
        shift.nextForcedAtMin = shift.clockMin + DELIVERY_CONFIG.forcedDispatchIntervalMin
      }

      refillHallOffers(g, shift)
      if (shift.clockMin >= shift.shiftEndMin && shift.activeOrders.length === 0) {
        shift.lastNotice = '本班时段已到且在手单已清空，可以点击「收工结算」领取本班小票。'
      }
      markOp()
      return { ok: true, game: g }
    }

    case 'set_focus': {
      if (action.orderId === null || shift.activeOrders.some(o => o.id === action.orderId)) {
        shift.focusOrderId = action.orderId
      }
      markOp()
      return { ok: true, game: g }
    }

    case 'refresh_hall': {
      if (shift.clockMin >= shift.shiftEndMin) {
        return { ok: false, game: g, error: '已到收工时段，不再刷新新大厅单，请清完在手单收工。' }
      }
      shift.hallOffers = []
      refillHallOffers(g, shift)
      shift.lastNotice = '已刷新派单大厅候选订单。'
      markOp()
      return { ok: true, game: g }
    }

    case 'cancel_forced': {
      const idx = shift.activeOrders.findIndex(o => o.id === action.orderId)
      if (idx < 0) return { ok: false, game: g, error: '未找到该在手订单。' }
      const order = shift.activeOrders[idx]
      if (order.channel !== 'forced') {
        return { ok: false, game: g, error: '派单大厅主动确认的订单不可无理由取消，遇商家严重延误可走异常报备。' }
      }
      if (order.status !== 'assigned') {
        return { ok: false, game: g, error: '已取餐订单不可直接取消。' }
      }
      if (daily.forcedCancelsRemaining <= 0) {
        return { ok: false, game: g, error: `今日 ${DELIVERY_CONFIG.dailyForcedCancelLimit} 次强派主动取消额度已用完，无法再取消。` }
      }
      daily.forcedCancelsRemaining -= 1
      order.status = 'cancelled'
      order.reviewReason = '未取餐主动取消强派单'
      shift.activeOrders.splice(idx, 1)
      shift.completedOrders.unshift(order)
      shift.focusOrderId = shift.activeOrders[0]?.id ?? null
      shift.lastNotice = `已取消强派单「${order.pickupName}」，今日剩余取消次数：${daily.forcedCancelsRemaining}/${DELIVERY_CONFIG.dailyForcedCancelLimit}。`
      markOp()
      return { ok: true, game: g }
    }

    case 'accept_hall': {
      if (!TEMP_DISABLE_PLAY_RESTRICTIONS && (daily.impoundedToday || daily.suspendedToday)) {
        return { ok: false, game: g, error: '当前处于扣车或停工状态，无法接新单。' }
      }
      if (!TEMP_DISABLE_PLAY_RESTRICTIONS && shift.clockMin >= shift.shiftEndMin) {
        return { ok: false, game: g, error: '已过本班接单时间，请完成在手订单后收工。' }
      }
      const uniqueIds = [...new Set(action.orderIds)]
      if (uniqueIds.length === 0) return { ok: false, game: g, error: '请先勾选至少一笔大厅订单。' }

      // 防止预览过期造成部分成交：必须全部订单仍在 hallOffers 中
      const chosen: DeliveryOrder[] = []
      for (const id of uniqueIds) {
        const found = shift.hallOffers.find(o => o.id === id)
        if (!found) {
          return { ok: false, game: g, error: '部分候选订单已过期或被抢走，请刷新大厅后重新选择。' }
        }
        chosen.push(found)
      }

      // 服务端权威路线试算：按已确认默认配置拦截预计必晚组合
      const quote = estimateOrderPlan(shift.riderX, shift.riderZ, shift.clockMin, shift.activeOrders, chosen)
      if (!quote.feasible) {
        return { ok: false, game: g, error: quote.reason }
      }

      if (!shift.online) {
        if (!TEMP_DISABLE_PLAY_RESTRICTIONS && g.shifts >= 2) return { ok: false, game: g, error: '今天两班已满，不能再接新单。' }
        shift.online = true
      }

      shift.hallOffers = shift.hallOffers.filter(o => !uniqueIds.includes(o.id))
      shift.activeOrders.push(...chosen)
      if (!shift.focusOrderId) shift.focusOrderId = chosen[0].id
      refillHallOffers(g, shift)
      shift.lastNotice = `已从大厅接下 ${chosen.length} 单（预计 +¥${quote.totalFee}，最紧余量 ${quote.worstMarginMin} 分）。`
      markOp()
      return { ok: true, game: g }
    }

    case 'report_merchant_delay': {
      const order = shift.activeOrders.find(o => o.id === action.orderId && o.status === 'assigned')
      if (!order) return { ok: false, game: g, error: '未找到待取餐订单。' }
      if (order.mealIssue !== 'merchant_delay' || order.merchantResolved) {
        return { ok: false, game: g, error: '该单当前无待处理的商家出餐延误。' }
      }
      if (action.wait) {
        shift.clockMin = Math.max(shift.clockMin, order.readyAtMin + order.merchantDelayMin)
        order.merchantResolved = true
        shift.lastNotice = `在「${order.pickupName}」等餐 ${order.merchantDelayMin} 分钟，餐已出齐，可以核对袋号取餐。`
      } else {
        // 商家异常报备改派不消耗每日强派取消额度
        order.status = 'handed_over'
        order.reviewReason = '商家严重出餐延迟，已报备平台无责改派'
        shift.activeOrders = shift.activeOrders.filter(o => o.id !== order.id)
        shift.completedOrders.unshift(order)
        shift.focusOrderId = shift.activeOrders[0]?.id ?? null
        shift.lastNotice = `已报备「${order.pickupName}」出餐延迟并无责改派（未扣取消额度）。`
      }
      markOp()
      return { ok: true, game: g }
    }

    case 'confirm_pickup': {
      const order = shift.activeOrders.find(o => o.id === action.orderId && o.status === 'assigned')
      if (!order) return { ok: false, game: g, error: '未找到该待取餐订单。' }
      const poi = poiById(order.pickupPoiId)
      const dist = Math.hypot(action.x - poi.parkX, action.z - poi.parkZ)
      if (dist > poi.parkRadius + 24) {
        return { ok: false, game: g, error: `距离「${poi.name}」还有 ${Math.round(dist)} 米，请先骑车停靠到店门附近。` }
      }
      if (order.mealIssue === 'merchant_delay' && !order.merchantResolved) {
        return { ok: false, game: g, error: `商家还在打包（预计延误 ${order.merchantDelayMin} 分钟），请先选择等餐或报备改派。` }
      }
      if (action.bagCode !== order.bagCode) {
        return { ok: false, game: g, error: `拿错餐袋了！${action.bagCode} 号是隔壁单，你的餐袋是 ${order.bagCode} 号。` }
      }
      shift.riderX = action.x
      shift.riderZ = action.z
      if (shift.clockMin < order.readyAtMin) {
        shift.clockMin = order.readyAtMin
      }
      shift.clockMin = Math.round((shift.clockMin + 0.5) * 10) / 10
      order.status = 'picked_up'
      order.pickedAtMin = Math.round(shift.clockMin)
      shift.focusOrderId = order.id
      shift.lastNotice = `已取到 ${order.bagCode} 号餐「${order.itemName}」，请前往「${order.dropoffName}」（最晚 ${formatClockMin(g.slot, order.promisedAtMin)}）。`
      markOp()
      return { ok: true, game: g }
    }

    case 'dropoff_action': {
      const order = shift.activeOrders.find(o => o.id === action.orderId && o.status === 'picked_up')
      if (!order) return { ok: false, game: g, error: '未找到已取餐的配送订单。' }
      const poi = poiById(order.dropoffPoiId)
      const dist = Math.hypot(action.x - poi.parkX, action.z - poi.parkZ)
      if (dist > poi.parkRadius + 24) {
        return { ok: false, game: g, error: `距离「${poi.name}」还有 ${Math.round(dist)} 米，请先骑到楼下停稳。` }
      }
      shift.riderX = action.x
      shift.riderZ = action.z
      const effort = dropoffEffort(order.floors, order.hasElevator, order.hasLocker)

      if (action.mode === 'wait_downstairs') {
        if (!effort.needsStairDecision) {
          return { ok: false, game: g, error: '该地址非 6 楼及以上无电梯楼梯房，可直接交付。' }
        }
        if (order.waitStartedAtMin !== undefined) {
          return { ok: false, game: g, error: '已在一楼联系过顾客，请按顾客回复选择上楼或报备平台。' }
        }
        order.waitStartedAtMin = Math.round(shift.clockMin)
        shift.clockMin = Math.round((shift.clockMin + 2) * 10) / 10
        // 按确定性分支：40% 顾客愿意下楼，40% 顾客愿打赏 ¥5 请送上去，20% 顾客拒不下楼
        const roll = seededInt(g.day * 59 + shift.seq * 17 + order.floors, 100)
        if (roll < 40) {
          settleDeliveredOrder(g, shift, order, false)
          shift.lastNotice = `等了 2 分钟，${order.customerName}下楼自取完成交接，省下 ${effort.staminaCost} 点体力！`
        } else if (roll < 80) {
          order.customerTipOffered = true
          shift.lastNotice = `${order.customerName}来电：走不开，愿加价打赏 ¥${DELIVERY_CONFIG.stairTipAmount} 请送上 ${order.floors} 楼（需 ${effort.staminaCost} 点体力）。`
        } else {
          order.customerRefusedDownstairs = true
          shift.lastNotice = `${order.customerName}拒绝下楼也不愿加价，你可选择「上报平台免责放门岗」或自行爬楼。`
        }
        markOp()
        return { ok: true, game: g }
      }

      if (action.mode === 'report_no_show') {
        if (!order.customerRefusedDownstairs) {
          return { ok: false, game: g, error: '需先在一楼联系顾客确认其拒绝下楼后，才可上报平台免责交付。' }
        }
        shift.clockMin = Math.round((shift.clockMin + 1) * 10) / 10
        settleDeliveredOrder(g, shift, order, true)
        markOp()
        return { ok: true, game: g }
      }

      if (action.mode === 'accept_tip_climb') {
        if (!order.customerTipOffered) {
          return { ok: false, game: g, error: '顾客尚未发起加价打赏，无法选择加价上楼。' }
        }
        if (daily.stamina < effort.staminaCost) {
          return {
            ok: false,
            game: g,
            error: `上 ${order.floors} 楼需 ${effort.staminaCost} 点体力，当前仅剩 ${daily.stamina} 点，请先停稳休息恢复体力。`,
          }
        }
        daily.stamina = Math.max(0, daily.stamina - effort.staminaCost)
        order.tipFee = DELIVERY_CONFIG.stairTipAmount
        shift.clockMin = Math.round((shift.clockMin + effort.upMin) * 10) / 10
        settleDeliveredOrder(g, shift, order, false)
        // 计入下楼回车时间，影响下一单时限
        shift.clockMin = Math.round((shift.clockMin + effort.downMin) * 10) / 10
        markOp()
        return { ok: true, game: g }
      }

      // standard 或 direct_climb：核验体力并计入上下楼总耗时
      if (daily.stamina < effort.staminaCost) {
        return {
          ok: false,
          game: g,
          error: `上 ${order.floors} 楼需 ${effort.staminaCost} 点体力，当前仅剩 ${daily.stamina} 点，请先停稳休息恢复体力（1 分钟恢复 ${DELIVERY_CONFIG.restPerMinStamina} 点）。`,
        }
      }
      daily.stamina = Math.max(0, daily.stamina - effort.staminaCost)
      shift.clockMin = Math.round((shift.clockMin + effort.upMin) * 10) / 10
      settleDeliveredOrder(g, shift, order, false)
      shift.clockMin = Math.round((shift.clockMin + effort.downMin) * 10) / 10
      markOp()
      return { ok: true, game: g }
    }

    case 'review_action': {
      const order = shift.completedOrders.find(o => o.id === action.orderId)
      if (!order) return { ok: false, game: g, error: '未找到该已完成订单。' }
      if (order.reviewStatus !== 'bad_pending') {
        return { ok: false, game: g, error: '该订单的评价已处理完毕，不可重复操作。' }
      }
      if (action.decision === 'accept') {
        order.reviewStatus = 'bad_kept'
        shift.lastNotice = `已认栽接受「${order.dropoffName}」的 ¥${order.deduction} 差评扣款。`
      } else if (action.decision === 'apologize') {
        shift.clockMin = Math.round((shift.clockMin + 1) * 10) / 10
        const lateMin = Math.max(0, (order.deliveredAtMin ?? 0) - order.promisedAtMin)
        if (!order.maliciousReview && lateMin <= 4 && !order.refunded) {
          order.reviewStatus = 'apologized_removed'
          order.refunded = true
          bookEntry(g, {
            job: 'rider',
            kind: 'delivery_refund',
            orderId: order.id,
            label: `致歉撤评退款 · ${order.dropoffName}`,
            amount: order.deduction,
            note: '电话致歉获顾客原谅并撤回差评',
          })
          shift.shiftDeductions = Math.max(0, shift.shiftDeductions - order.deduction)
          shift.shiftNetIncome += order.deduction
          shift.lastNotice = `${order.customerName}接受了致歉并撤回差评，已退回扣款 +¥${order.deduction}。`
        } else {
          order.reviewStatus = 'bad_kept'
          shift.lastNotice = order.maliciousReview
            ? '对方不听解释，这类恶意差评建议直接走「上报平台申诉」。'
            : '超时较久，顾客没有撤回差评。'
        }
      } else if (action.decision === 'appeal') {
        if (order.maliciousReview && !order.refunded) {
          order.reviewStatus = 'appeal_approved'
          order.refunded = true
          bookEntry(g, {
            job: 'rider',
            kind: 'delivery_refund',
            orderId: order.id,
            label: `申诉撤评退款 · ${order.dropoffName}`,
            amount: order.deduction,
            note: '平台核实准时完好送达，撤销恶意差评并退款',
          })
          shift.shiftDeductions = Math.max(0, shift.shiftDeductions - order.deduction)
          shift.shiftNetIncome += order.deduction
          shift.lastNotice = `平台核实「${order.dropoffName}」确系恶意差评，已撤销并退回 +¥${order.deduction}！`
        } else {
          order.reviewStatus = 'appeal_rejected'
          shift.lastNotice = '平台核查记录显示确有迟到或餐损，申诉未通过。'
        }
      }
      markOp()
      return { ok: true, game: g }
    }

    case 'rest_stamina': {
      const mins = Math.max(1, Math.min(3, Math.round(action.minutes)))
      const gained = Math.min(DELIVERY_CONFIG.staminaMax - daily.stamina, mins * DELIVERY_CONFIG.restPerMinStamina)
      daily.stamina = Math.min(DELIVERY_CONFIG.staminaMax, daily.stamina + gained)
      shift.clockMin = Math.round((shift.clockMin + mins) * 10) / 10
      shift.lastNotice = `路边停稳歇息 ${mins} 分钟，恢复 ${gained} 点体力（当前 ${daily.stamina}/${DELIVERY_CONFIG.staminaMax}）。`
      markOp()
      return { ok: true, game: g }
    }

    case 'police_check': {
      const inter = GZ_INTERSECTIONS.find(i => i.id === action.intersectionId)
      if (!inter || !inter.enforcement) {
        markOp()
        return { ok: true, game: g }
      }
      // 同一次通行 3 分钟冷却内不重复开罚单
      const lastChecked = shift.checkedIntersections[inter.id]
      if (lastChecked !== undefined && shift.clockMin - lastChecked < 3) {
        markOp()
        return { ok: true, game: g }
      }
      shift.checkedIntersections[inter.id] = shift.clockMin

      // 路口转弯过渡区位置不明，不处罚
      if (action.laneZone === 'junction_transition') {
        markOp()
        return { ok: true, game: g }
      }

      const laneOk = action.laneZone === 'bike_lane' || action.laneZone === 'motor_right'
      const reasons: string[] = []
      if (!daily.helmetOn) reasons.push('未佩戴头盔')
      if (!laneOk) reasons.push('未在非机动车道或机动车道右侧骑行')

      if (reasons.length === 0) {
        // 合规通行静默放行，不打断骑行
        markOp()
        return { ok: true, game: g }
      }

      daily.policeViolationsToday += 1
      shift.clockMin = Math.round((shift.clockMin + DELIVERY_CONFIG.policeHandleMin) * 10) / 10
      const impounded = daily.policeViolationsToday >= DELIVERY_CONFIG.policeImpoundThreshold
      const fine = DELIVERY_CONFIG.policeFine
      const ticket: PoliceTicketRecord = {
        id: `pol-${shift.policeTickets.length + 1}`,
        atMin: Math.round(shift.clockMin),
        intersectionId: inter.id,
        intersectionName: inter.name,
        reasons,
        fine,
        impounded,
      }
      shift.policeTickets.unshift(ticket)
      bookEntry(g, {
        job: 'rider',
        kind: 'fine',
        label: `路口执勤罚单 · ${inter.name}`,
        amount: -fine,
        note: `${reasons.join('、')}（今日第 ${daily.policeViolationsToday} 次）`,
      })
      shift.shiftFinesAndAccidents -= fine
      shift.shiftNetIncome -= fine
      pushRiderPoliceSms(g, inter.name, reasons.join('、'), fine, daily.policeViolationsToday)

      if (!TEMP_DISABLE_PLAY_RESTRICTIONS && impounded) {
        daily.impoundedToday = true
        handoverActiveOrders(shift, '今日第 3 次执勤违规被暂扣用车，平台已接手未完成订单')
        shift.lastNotice = `在「${inter.name}」因「${reasons.join('、')}」第 3 次被查！罚款 ¥${fine} 并暂扣用车，本班提前收工。`
      } else {
        shift.lastNotice = `在「${inter.name}」因「${reasons.join('、')}」被罚 ¥${fine}（今日 ${daily.policeViolationsToday} 次）。`
      }
      markOp()
      return { ok: true, game: g }
    }

    case 'report_accident': {
      const fault = action.riderAtFault ?? (action.accidentType === 'self_fall')
      const map: Record<AccidentType, { label: string; injuryNoHelmet: InjuryLevel; injuryHelmet: InjuryLevel; cost: number; comp: number }> = {
        pedestrian: { label: '擦碰路边行人', injuryNoHelmet: 'minor', injuryHelmet: 'minor', cost: 25, comp: 10 },
        self_fall: { label: '积水路滑自摔', injuryNoHelmet: 'moderate', injuryHelmet: 'minor', cost: 12, comp: 0 },
        ebike: { label: '巷口电动车剐蹭', injuryNoHelmet: 'minor', injuryHelmet: 'minor', cost: 15, comp: 18 },
        car: { label: '临停小汽车开门/擦碰', injuryNoHelmet: 'moderate', injuryHelmet: 'minor', cost: 35, comp: 40 },
        truck: { label: '大型货车盲区碰撞', injuryNoHelmet: 'severe', injuryHelmet: 'moderate', cost: 45, comp: 65 },
      }
      const spec = map[action.accidentType]
      const injury = daily.helmetOn ? spec.injuryHelmet : spec.injuryNoHelmet
      const responsibility = action.accidentType === 'self_fall' ? 'rider' : fault ? 'rider' : 'other'
      const amount = responsibility === 'rider' ? -spec.cost : spec.comp
      const note = responsibility === 'rider'
        ? `${spec.label}，判定我方主责，赔付/修车 ¥${spec.cost}`
        : `${spec.label}，判定对方主责，获赔及误工费 +¥${spec.comp}`

      // 事故导致在手已取餐订单出现汤汁洒漏风险
      for (const ord of shift.activeOrders) {
        if (ord.status === 'picked_up' && ord.mealIssue === 'none') {
          ord.mealIssue = 'spill'
        }
      }
      if (injury === 'severe' || (injury === 'moderate' && daily.injury === 'none') || (injury === 'minor' && daily.injury === 'none')) {
        daily.injury = injury
      }
      daily.stamina = Math.max(0, daily.stamina - (injury === 'severe' ? 40 : injury === 'moderate' ? 20 : 10))
      shift.clockMin = Math.round((shift.clockMin + (injury === 'severe' ? 5 : 2)) * 10) / 10

      const record: AccidentEventRecord = {
        id: `acc-${shift.accidents.length + 1}`,
        atMin: Math.round(shift.clockMin),
        type: action.accidentType,
        label: spec.label,
        injury,
        amount,
        responsibility,
        note,
      }
      shift.accidents.unshift(record)
      if (amount !== 0) {
        bookEntry(g, {
          job: 'rider',
          kind: 'accident',
          label: `交通事故 · ${spec.label}`,
          amount,
          note,
        })
        shift.shiftFinesAndAccidents += amount
        shift.shiftNetIncome += amount
      }
      if (!TEMP_DISABLE_PLAY_RESTRICTIONS && injury === 'severe') {
        daily.suspendedToday = true
        handoverActiveOrders(shift, '发生较重非致死事故，平台已接手未完成订单，今日停工休养')
        shift.lastNotice = `${note}（较重伤停工，未完订单已转交，请确认收工休养）。`
      } else {
        shift.lastNotice = `${note}（伤情：${injury === 'severe' ? '较重' : injury === 'moderate' ? '中度' : '轻伤'}，注意在手餐品洒漏风险）。`
      }
      markOp()
      return { ok: true, game: g }
    }

    case 'finish_shift': {
      // 上车未上线且无任何订单/罚单/事故记录时允许无损退回，不占班次
      if (
        action.abortUnstarted &&
        !shift.online &&
        shift.completedOrders.length === 0 &&
        shift.policeTickets.length === 0 &&
        shift.accidents.length === 0
      ) {
        g.delivery = undefined
        g.phase = 'home'
        return { ok: true, game: g }
      }

      if (shift.activeOrders.length > 0 && !shift.forcedEndReason) {
        return { ok: false, game: g, error: `手上还有 ${shift.activeOrders.length} 笔未完成订单，请先送完再收工。` }
      }
      const pendingBad = shift.completedOrders.filter(o => o.reviewStatus === 'bad_pending')
      if (pendingBad.length > 0 && !shift.forcedEndReason) {
        return { ok: false, game: g, error: `还有 ${pendingBad.length} 条差评未选择处理（认栽/致歉/申诉），请先在虚拟手机处理后再收工。` }
      }

      const deliveredCount = shift.completedOrders.filter(o => o.status === 'delivered').length
      const note = shift.forcedEndReason
        ? shift.forcedEndReason
        : deliveredCount > 0
          ? `本班跑完 ${deliveredCount} 单，每单配送费与奖惩均已实时入账。`
          : '本班未完成有效送达，已收工结束本时段。'

      // 收工只汇总并加一次 shifts，不重复发钱
      g.shifts += 1
      g.lastReceipt = {
        job: 'rider',
        deliveredCount,
        orderFees: shift.shiftOrderFees,
        tips: shift.shiftTips,
        deductions: shift.shiftDeductions,
        finesAndAccidents: shift.shiftFinesAndAccidents,
        netIncome: shift.shiftNetIncome,
        note,
      }
      g.delivery = undefined
      g.phase = 'receipt'
      return { ok: true, game: g }
    }
  }
}
