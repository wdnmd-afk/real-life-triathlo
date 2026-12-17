/**
 * 广州 3D 网约车服务端权威规则引擎。
 * 覆盖：系统派单 / 大厅抢单 / 靠边接驾距离校验 / 手机尾号后四位权威核验 /
 * 安全带提醒发车 / 途中事件与车型收益结算 / 到达下客即时入账与好差评 / 收工小票汇总。
 */
import { TEMP_DISABLE_PLAY_RESTRICTIONS } from '../shared/game'
import type { Entry, Game } from '../shared/game'
import {
  buildTaxiEvent,
  CAMERA_PENALTIES,
  DRIVER_LICENSE_MAX_POINTS,
  DRIVER_LICENSE_SUSPEND_DAYS,
  evaluateTaxiReview,
  generateTaxiOffers,
  resolveTaxiStopGeometry,
  taxiVehicleSpec,
} from '../shared/taxi'
import type {
  DriverLicenseState,
  TaxiAction,
  TaxiRideOrder,
  TaxiShiftState,
} from '../shared/taxi'

export interface TaxiAdvanceResult {
  ok: boolean
  game: Game
  duplicate?: boolean
  error?: string
  notice?: string
  verifyOk?: boolean
  completedOrder?: TaxiRideOrder
  licenseSuspendedNow?: boolean
}

/** 确保驾驶证 12 分状态存在；若已满 7 天停运期自动解禁并恢复满 12 分 */
export function ensureDriverLicense(g: Game): DriverLicenseState {
  if (!g.driverLicense) {
    g.driverLicense = {
      points: DRIVER_LICENSE_MAX_POINTS,
      suspendedUntilDay: null,
      records: [],
    }
  }
  if (TEMP_DISABLE_PLAY_RESTRICTIONS) {
    g.driverLicense.suspendedUntilDay = null
    if (g.driverLicense.points <= 0) {
      g.driverLicense.points = DRIVER_LICENSE_MAX_POINTS
    }
    return g.driverLicense
  }
  if (g.driverLicense.suspendedUntilDay !== null && g.day >= g.driverLicense.suspendedUntilDay) {
    g.driverLicense.suspendedUntilDay = null
    g.driverLicense.points = DRIVER_LICENSE_MAX_POINTS
  }
  return g.driverLicense
}

export function driverLicenseSuspendDaysLeft(g: Game): number {
  if (TEMP_DISABLE_PLAY_RESTRICTIONS) return 0
  const lic = ensureDriverLicense(g)
  if (lic.suspendedUntilDay === null) return 0
  return Math.max(0, lic.suspendedUntilDay - g.day)
}

function bookEntry(g: Game, entry: Omit<Entry, 'day' | 'slot'>) {
  g.ledger.push({ day: g.day, slot: g.slot, ...entry })
  g.cash += entry.amount
  if (g.cash < 0) {
    g.debt -= g.cash
    g.cash = 0
  }
}

function recordOp(shift: TaxiShiftState, opId: string) {
  shift.processedOpIds.push(opId)
  if (shift.processedOpIds.length > 64) {
    shift.processedOpIds = shift.processedOpIds.slice(-64)
  }
}

/** 创建一班新的网约车权威状态，自动读取玩家已装备车辆与 4K 行车记录仪 */
export function createTaxiShift(g: Game): TaxiShiftState {
  const carId = g.assets?.equippedCarId ?? 'car.aion_y'
  const hasDashcam = Boolean(g.assets?.ownedIds.includes('gear.dashcam'))
  const startX = -320
  const startZ = -233.5
  const startYaw = Math.PI / 2
  const seedBase = (g.day + 1) * 1009 + (g.slot + 1) * 317 + g.shifts * 73 + 11
  const offers = generateTaxiOffers(startX, startZ, 4, 'hall', 100, { carId, seedBase })
  const spec = taxiVehicleSpec(carId)

  return {
    shiftId: `txs-${g.day}-${g.slot}-${g.shifts}-${Date.now().toString(36)}`,
    day: g.day,
    slot: g.slot,
    equippedCarId: carId,
    hasDashcam,
    listening: true,
    stage: 'idle',
    carX: startX,
    carZ: startZ,
    carYaw: startYaw,
    batteryPct: 86,
    regenLevel: 'medium',
    currentOrder: null,
    pendingDispatch: null,
    hallOffers: offers,
    completedOrders: [],
    shiftGrossFares: 0,
    shiftPlatformFee: 0,
    shiftTips: 0,
    shiftPenalties: 0,
    shiftNetIncome: 0,
    violationCount: 0,
    accidentCount: 0,
    lastNotice: `${spec.name} 已出车上线 · ${spec.tierLabel}`,
    seq: 100 + offers.length,
    processedOpIds: [],
  }
}

/** 确保旧档若停在 pickup/hospital 时无缝升级为完整网约车状态 */
export function ensureTaxiCompat(g: Game) {
  if (g.phase === 'pickup' || g.phase === 'hospital') {
    const shift = g.taxi ?? createTaxiShift(g)
    if (g.phase === 'hospital' && !shift.currentOrder) {
      const legacy = generateTaxiOffers(shift.carX, shift.carZ, 1, 'dispatch', shift.seq, {
        carId: shift.equippedCarId,
        seedBase: (g.day + 1) * 419 + shift.seq,
      })[0]
      if (legacy) {
        shift.seq += 1
        legacy.dropoffPoiId = 'drop.canton_awning'
        legacy.dropoffName = '阅江西路 · 广州塔蓝棚'
        legacy.tailVerified = true
        shift.currentOrder = legacy
        shift.stage = 'to_dropoff'
      }
    }
    g.taxi = shift
    g.phase = 'taxi'
  }
}

export function advanceTaxi(g: Game, action: TaxiAction, opId: string): TaxiAdvanceResult {
  ensureTaxiCompat(g)
  const license = ensureDriverLicense(g)
  if (g.phase !== 'taxi' || !g.taxi) {
    return { ok: false, game: g, error: '当前不在网约车出车班次中。' }
  }
  const shift = g.taxi
  if (shift.processedOpIds.includes(opId)) {
    return { ok: true, game: g, duplicate: true }
  }

  const suspendLeft = driverLicenseSuspendDaysLeft(g)
  const spec = taxiVehicleSpec(shift.equippedCarId)
  const seedBase = (g.day + 1) * 1009 + (g.slot + 1) * 317 + shift.seq * 43 + g.version * 7

  switch (action.type) {
    case 'toggle_listening': {
      if (action.listening && suspendLeft > 0) {
        return { ok: false, game: g, error: `驾驶证 12 分已扣光，未来 ${suspendLeft} 天内禁止网约车接单！` }
      }
      shift.listening = Boolean(action.listening)
      if (!shift.listening) shift.pendingDispatch = null
      if (typeof action.x === 'number' && typeof action.z === 'number') {
        shift.carX = action.x
        shift.carZ = action.z
      }
      if (typeof action.yaw === 'number') shift.carYaw = action.yaw
      shift.lastNotice = shift.listening ? '已开启系统听单，顺路订单将自动推送' : '已暂停系统自动派单，仍可在大厅自主抢单'
      recordOp(shift, opId)
      return { ok: true, game: g, notice: shift.lastNotice }
    }

    case 'refresh_hall': {
      shift.carX = action.x
      shift.carZ = action.z
      const offers = generateTaxiOffers(action.x, action.z, 4, 'hall', shift.seq, {
        carId: shift.equippedCarId,
        seedBase,
      })
      shift.seq += offers.length + 1
      shift.hallOffers = offers
      shift.lastNotice = `已刷新 ${offers.length} 笔广州实时可抢订单`
      recordOp(shift, opId)
      return { ok: true, game: g, notice: shift.lastNotice }
    }

    case 'request_dispatch': {
      if (shift.stage !== 'idle' || !shift.listening || suspendLeft > 0) {
        recordOp(shift, opId)
        return { ok: true, game: g }
      }
      if (shift.pendingDispatch) {
        recordOp(shift, opId)
        return { ok: true, game: g }
      }
      shift.carX = action.x
      shift.carZ = action.z
      const offer = generateTaxiOffers(action.x, action.z, 1, 'dispatch', shift.seq, {
        carId: shift.equippedCarId,
        seedBase: seedBase + 17,
      })[0]
      if (offer) {
        shift.seq += 1
        shift.pendingDispatch = offer
      }
      recordOp(shift, opId)
      return { ok: true, game: g }
    }

    case 'skip_dispatch': {
      shift.pendingDispatch = null
      shift.lastNotice = '已跳过本笔系统派单，继续听单中'
      recordOp(shift, opId)
      return { ok: true, game: g, notice: shift.lastNotice }
    }

    case 'accept_dispatch': {
      if (suspendLeft > 0) {
        return { ok: false, game: g, error: `驾驶证 12 分已扣光，还需停运 ${suspendLeft} 天才能接单！` }
      }
      if (shift.stage !== 'idle' || !shift.pendingDispatch) {
        return { ok: false, game: g, error: '该笔派单已失效或当前已有进行中订单。' }
      }
      const order = shift.pendingDispatch
      shift.pendingDispatch = null
      shift.currentOrder = order
      shift.stage = 'to_pickup'
      shift.carX = action.x
      shift.carZ = action.z
      shift.carYaw = action.yaw
      const stop = resolveTaxiStopGeometry(order.pickupPoiId)
      shift.lastNotice = `已接单！请前往 ${stop.curbHint} 接 ${order.passengerName}`
      recordOp(shift, opId)
      return { ok: true, game: g, notice: shift.lastNotice }
    }

    case 'grab_order': {
      if (suspendLeft > 0) {
        return { ok: false, game: g, error: `驾驶证 12 分已扣光，未来 ${suspendLeft} 天内禁止接单！` }
      }
      if (shift.stage !== 'idle') {
        return { ok: false, game: g, error: '当前已有进行中的行程，请先送达本单乘客。' }
      }
      const idx = shift.hallOffers.findIndex(o => o.id === action.orderId)
      if (idx < 0) {
        return { ok: false, game: g, error: '该订单已被其他司机抢走，请刷新大厅。' }
      }
      const [order] = shift.hallOffers.splice(idx, 1)
      shift.pendingDispatch = null
      shift.currentOrder = order
      shift.stage = 'to_pickup'
      shift.carX = action.x
      shift.carZ = action.z
      shift.carYaw = action.yaw
      if (shift.hallOffers.length < 3) {
        const extra = generateTaxiOffers(action.x, action.z, 4 - shift.hallOffers.length, 'hall', shift.seq, {
          carId: shift.equippedCarId,
          seedBase: seedBase + 29,
        })
        shift.seq += extra.length + 1
        shift.hallOffers.push(...extra)
      }
      const stop = resolveTaxiStopGeometry(order.pickupPoiId)
      shift.lastNotice = `抢单成功！请前往 ${stop.curbHint} 接 ${order.passengerName}`
      recordOp(shift, opId)
      return { ok: true, game: g, notice: shift.lastNotice }
    }

    case 'cancel_pickup': {
      if (shift.stage !== 'to_pickup' || !shift.currentOrder) {
        return { ok: false, game: g, error: '当前阶段无法取消订单。' }
      }
      const cancelled = shift.currentOrder
      shift.currentOrder = null
      shift.stage = 'idle'
      shift.lastNotice = `已取消前往接「${cancelled.passengerName}」的订单，恢复听单。`
      recordOp(shift, opId)
      return { ok: true, game: g, notice: shift.lastNotice }
    }

    case 'arrive_pickup': {
      if (shift.stage !== 'to_pickup' || !shift.currentOrder || shift.currentOrder.id !== action.orderId) {
        return { ok: false, game: g, error: '当前不在前往该乘客上车点的状态。' }
      }
      const stop = resolveTaxiStopGeometry(shift.currentOrder.pickupPoiId)
      const dist = Math.hypot(action.x - stop.parkX, action.z - stop.parkZ)
      if (dist > stop.parkRadius + 10) {
        return { ok: false, game: g, error: `距离上车停靠泊位还有 ${Math.round(dist)}m，请先驶入发光泊位停稳。` }
      }
      shift.carX = action.x
      shift.carZ = action.z
      shift.carYaw = action.yaw
      shift.stage = 'verify_tail'
      shift.lastNotice = `${shift.currentOrder.passengerName}已走近上车，请输入手机尾号后四位核验`
      recordOp(shift, opId)
      return { ok: true, game: g, notice: shift.lastNotice }
    }

    case 'verify_tail': {
      if (shift.stage !== 'verify_tail' || !shift.currentOrder || shift.currentOrder.id !== action.orderId) {
        return { ok: false, game: g, error: '当前不在上车尾号核验阶段。' }
      }
      const ord = shift.currentOrder
      const cleaned = action.code.replace(/\D/g, '')
      if (cleaned.length !== 4) {
        return { ok: false, game: g, error: '请输入完整的 4 位手机尾号数字。' }
      }
      if (cleaned !== ord.tailCode) {
        ord.tailWrongAttempts += 1
        ord.moodScore = Math.max(40, ord.moodScore - 4)
        shift.lastNotice = `尾号「${cleaned}」与订单尾号不匹配，请向 ${ord.passengerName} 重新核对！`
        recordOp(shift, opId)
        return { ok: true, game: g, verifyOk: false, notice: shift.lastNotice }
      }
      ord.tailVerified = true
      ord.moodScore = Math.min(100, ord.moodScore + 4)
      shift.lastNotice = `尾号 ${ord.tailCode} 核验通过！请确认是否提醒系安全带后发车。`
      recordOp(shift, opId)
      return { ok: true, game: g, verifyOk: true, notice: shift.lastNotice }
    }

    case 'depart_trip': {
      if (shift.stage !== 'verify_tail' || !shift.currentOrder || shift.currentOrder.id !== action.orderId) {
        return { ok: false, game: g, error: '当前不在待发车状态。' }
      }
      const ord = shift.currentOrder
      if (!ord.tailVerified) {
        return { ok: false, game: g, error: '请先输入乘客手机尾号后四位完成核验，再开始计费出发！' }
      }
      if (action.remindSeatbelt) {
        ord.seatbeltReminded = true
        ord.moodScore = Math.min(100, ord.moodScore + 10)
      } else {
        ord.moodScore = Math.max(0, ord.moodScore - 10)
      }
      shift.stage = 'to_dropoff'
      const dropStop = resolveTaxiStopGeometry(ord.dropoffPoiId)
      shift.lastNotice = action.remindSeatbelt
        ? `${ord.passengerName}已系好安全带，开始计费！前往 ${dropStop.curbHint}`
        : `已开始计费出发！前往 ${dropStop.curbHint}（未提醒安全带）`
      recordOp(shift, opId)
      return { ok: true, game: g, notice: shift.lastNotice }
    }

    case 'remind_seatbelt': {
      const ord = shift.currentOrder
      if (!ord || ord.id !== action.orderId || ord.seatbeltReminded) {
        recordOp(shift, opId)
        return { ok: true, game: g }
      }
      ord.seatbeltReminded = true
      ord.moodScore = Math.min(100, ord.moodScore + 6)
      shift.lastNotice = `已途中提醒 ${ord.passengerName} 系好后排安全带（好感 +6）`
      recordOp(shift, opId)
      return { ok: true, game: g, notice: shift.lastNotice }
    }

    case 'record_incident': {
      if (action.kind === 'violation') {
        shift.violationCount += 1
        if (shift.currentOrder) shift.currentOrder.violationsInTrip += 1
      } else {
        shift.accidentCount += 1
        if (shift.currentOrder) shift.currentOrder.accidentsInTrip += 1
      }
      recordOp(shift, opId)
      return { ok: true, game: g }
    }

    case 'camera_ticket': {
      const rule = CAMERA_PENALTIES[action.kind]
      if (!rule) return { ok: false, game: g, error: '未知的电子监控违章类型。' }

      shift.violationCount += 1
      if (shift.currentOrder) {
        shift.currentOrder.violationsInTrip += 1
        shift.currentOrder.moodScore = Math.max(0, shift.currentOrder.moodScore - rule.points * 3)
      }

      const prevPoints = license.points
      license.points = Math.max(0, license.points - rule.points)
      license.records = [
        {
          id: `cam-${Date.now().toString(36)}-${shift.seq++}`,
          day: g.day,
          slot: g.slot,
          kind: action.kind,
          roadName: action.roadName || '广州道路',
          detail: action.detail || rule.label,
          points: rule.points,
          fine: rule.fine,
        },
        ...license.records,
      ].slice(0, 20)

      shift.shiftPenalties -= rule.fine
      shift.shiftNetIncome -= rule.fine
      bookEntry(g, {
        job: 'taxi',
        kind: 'taxi_penalty',
        label: `电子眼抓拍 · ${rule.label}`,
        amount: -rule.fine,
        note: `${action.roadName} · ${action.detail}（驾照 −${rule.points} 分，余 ${license.points} 分）`,
      })

      let licenseSuspendedNow = false
      if (!TEMP_DISABLE_PLAY_RESTRICTIONS && license.points <= 0 && prevPoints > 0) {
        license.points = 0
        license.suspendedUntilDay = g.day + DRIVER_LICENSE_SUSPEND_DAYS
        shift.listening = false
        shift.pendingDispatch = null
        shift.currentOrder = null
        shift.stage = 'idle'
        licenseSuspendedNow = true
        shift.lastNotice = `电子眼抓拍「${rule.label}」扣 ${rule.points} 分罚 ¥${rule.fine}！驾驶证 12 分已扣光，未来 ${DRIVER_LICENSE_SUSPEND_DAYS} 天（一周）无法接网约车单！`
      } else {
        shift.lastNotice = `电子眼抓拍 · ${rule.label}：罚款 ¥${rule.fine}、驾照扣 ${rule.points} 分（剩余 ${license.points}/12 分）`
      }

      recordOp(shift, opId)
      return { ok: true, game: g, notice: shift.lastNotice, licenseSuspendedNow }
    }

    case 'quick_interact': {
      const ord = shift.currentOrder
      if (action.kind === 'cut_off_dodged') {
        const reward = shift.hasDashcam ? 14 : 8
        if (ord) {
          ord.moodScore = Math.min(100, ord.moodScore + 10)
          ord.tip += reward
        } else {
          shift.shiftTips += reward
          shift.shiftNetIncome += reward
          bookEntry(g, {
            job: 'taxi',
            kind: 'taxi_tip',
            label: '网约车 · 安全避让奖励',
            amount: reward,
            note: `${action.roadName} 成功减速避让恶意别车并上报录像`,
          })
        }
        shift.lastNotice = shift.hasDashcam
          ? `稳稳避让恶意别车！4K 记录仪自动上报获激励 +¥${reward}，乘客直夸你车技稳！`
          : `稳稳避让恶意别车！获平台安全驾驶激励 +¥${reward}，乘客好感 +10`
      } else if (action.kind === 'ac_yes' && ord && !ord.acAdjusted) {
        ord.acAdjusted = true
        ord.moodScore = Math.min(100, ord.moodScore + 10)
        shift.lastNotice = `已为 ${ord.passengerName} 调至 23°C 舒适空调（乘客好感 +10）`
      } else if (action.kind === 'rush_safe' && ord && !ord.resolvedEvents.includes('rush_request')) {
        ord.resolvedEvents.push('rush_request')
        ord.moodScore = Math.min(100, ord.moodScore + 8)
        ord.tip += 6
        shift.lastNotice = `${ord.passengerName} 认可你守交规高效驾驶，补发感谢费 +¥6`
      } else if (action.kind === 'turn_signal_bonus') {
        const reward = 3
        if (ord) {
          ord.moodScore = Math.min(100, ord.moodScore + 4)
          ord.tip += reward
        } else {
          shift.shiftTips += reward
          shift.shiftNetIncome += reward
          bookEntry(g, {
            job: 'taxi',
            kind: 'taxi_tip',
            label: '网约车 · 规范打灯安全奖',
            amount: reward,
            note: `${action.roadName} 转弯/变道规范使用转向灯`,
          })
        }
        shift.lastNotice = `规范打转向灯！安全驾驶加分 +¥${reward}${ord ? ' · 乘客好感 +4' : ''}`
      } else if (action.kind === 'hazard_park_bonus') {
        const reward = 2
        if (ord && !ord.resolvedEvents.includes('hazard_park')) {
          ord.resolvedEvents.push('hazard_park')
          ord.moodScore = Math.min(100, ord.moodScore + 3)
          ord.tip += reward
          shift.lastNotice = `临停/避险主动开启双闪警示！安全加分 +¥${reward} · 乘客好感 +3`
        } else if (!ord) {
          shift.lastNotice = '已开启双闪警示灯，提醒后方来车注意避让'
        }
      }
      recordOp(shift, opId)
      return { ok: true, game: g, notice: shift.lastNotice }
    }

    case 'resolve_event': {
      const prompt = buildTaxiEvent(action.eventKind, shift.currentOrder, action.roadName || '广州道路', shift.hasDashcam)
      const opt = prompt.options.find(o => o.id === action.optionId)
      if (!opt) {
        return { ok: false, game: g, error: '无效的事件处理选项。' }
      }
      const ord = shift.currentOrder
      // 同一订单内的乘客常规互动（空调/催促/遗落物）防止重复刷奖励
      const oncePerOrderKinds = new Set(['ac_request', 'rush_request', 'lost_item'])
      if (ord && oncePerOrderKinds.has(action.eventKind) && ord.resolvedEvents.includes(action.eventKind)) {
        recordOp(shift, opId)
        return { ok: true, game: g, notice: '该乘客互动已处理过。' }
      }
      if (ord) {
        ord.resolvedEvents.push(action.eventKind)
        ord.moodScore = Math.max(0, Math.min(100, ord.moodScore + opt.moodDelta))
        if (opt.markSeatbelt) ord.seatbeltReminded = true
        if (opt.markAc) ord.acAdjusted = true
      }
      if (opt.cashDelta !== 0) {
        if (ord) {
          if (opt.cashDelta > 0) ord.tip += opt.cashDelta
          else {
            ord.compensation += opt.cashDelta
            shift.shiftPenalties += opt.cashDelta
          }
        } else {
          if (opt.cashDelta > 0) shift.shiftTips += opt.cashDelta
          else shift.shiftPenalties += opt.cashDelta
          shift.shiftNetIncome += opt.cashDelta
          bookEntry(g, {
            job: 'taxi',
            kind: opt.cashDelta > 0 ? 'taxi_tip' : 'taxi_penalty',
            label: `网约车 · ${prompt.badge}`,
            amount: opt.cashDelta,
            note: opt.outcomeText,
          })
        }
      }
      shift.lastNotice = opt.outcomeText
      recordOp(shift, opId)
      return { ok: true, game: g, notice: opt.outcomeText }
    }

    case 'complete_dropoff': {
      if (shift.stage !== 'to_dropoff' || !shift.currentOrder || shift.currentOrder.id !== action.orderId) {
        return { ok: false, game: g, error: '当前不在送达下客阶段。' }
      }
      const ord = shift.currentOrder
      const dropStop = resolveTaxiStopGeometry(ord.dropoffPoiId)
      const dist = Math.hypot(action.x - dropStop.parkX, action.z - dropStop.parkZ)
      if (dist > dropStop.parkRadius + 12) {
        return { ok: false, game: g, error: `距离终点停靠区还有 ${Math.round(dist)}m，请先靠边停稳再下客。` }
      }

      const safeComfort = Math.max(0, Math.min(100, Math.round(action.comfort)))
      const review = evaluateTaxiReview(ord, safeComfort)
      ord.review = review

      // 五星好评发放该车型对应的服务奖（由服务端权威发放）
      if (review.rating === 5 && spec.fiveStarBonus > 0) {
        ord.tip += spec.fiveStarBonus
        review.tags.push(`五星服务奖 +¥${spec.fiveStarBonus}`)
      }

      const fareAfterFee = Math.max(0, ord.baseFare - ord.platformFee)
      const orderNet = fareAfterFee + ord.tip + ord.compensation

      shift.shiftGrossFares += ord.baseFare
      shift.shiftPlatformFee += ord.platformFee
      shift.shiftTips += ord.tip
      shift.shiftNetIncome += orderNet

      bookEntry(g, {
        job: 'taxi',
        kind: 'taxi_order',
        orderId: ord.id,
        label: `网约车 · ${ord.passengerName}（${ord.dropoffName}）`,
        amount: orderNet,
        note: `车费 ¥${ord.baseFare}${ord.platformFee ? ` − 抽成 ¥${ord.platformFee}` : ''}${ord.tip ? ` + 奖赏 ¥${ord.tip}` : ''}${ord.compensation ? ` ${ord.compensation > 0 ? '+' : '−'} 路况 ¥${Math.abs(ord.compensation)}` : ''} · ${review.rating}★`,
      })

      shift.completedOrders = [ord, ...shift.completedOrders]
      shift.currentOrder = null
      shift.stage = 'idle'
      shift.carX = action.x
      shift.carZ = action.z
      shift.carYaw = action.yaw
      shift.batteryPct = Math.max(5, Math.min(100, Math.round(action.batteryPct)))
      shift.regenLevel = action.regenLevel

      // 完单后按当前新位置刷新大厅候选单
      const offers = generateTaxiOffers(action.x, action.z, 4, 'hall', shift.seq, {
        carId: shift.equippedCarId,
        seedBase: seedBase + 53,
      })
      shift.seq += offers.length + 1
      shift.hallOffers = offers

      shift.lastNotice = `送达结算 ${orderNet >= 0 ? `+¥${orderNet}` : `−¥${Math.abs(orderNet)}`} · ${review.good ? `收到${review.rating}星好评！` : `收到${review.rating}星差评`}`
      recordOp(shift, opId)
      return { ok: true, game: g, completedOrder: ord, notice: shift.lastNotice }
    }

    case 'sync_vehicle': {
      shift.carX = action.x
      shift.carZ = action.z
      shift.carYaw = action.yaw
      shift.batteryPct = Math.max(5, Math.min(100, Math.round(action.batteryPct)))
      shift.regenLevel = action.regenLevel
      recordOp(shift, opId)
      return { ok: true, game: g }
    }

    case 'finish_shift': {
      if (shift.currentOrder) {
        return { ok: false, game: g, error: '当前车上/在途还有未结束的订单，请先完成本单后再收工。' }
      }
      const total = shift.completedOrders.length
      const goodCount = shift.completedOrders.filter(o => o.review?.good).length
      const goodRatePct = total > 0 ? Math.round((goodCount / total) * 100) : 100

      const note = total === 0
        ? '本班空车巡游未接单，已直接收工返回休息。'
        : goodRatePct >= 80
          ? `本班共完成 ${total} 单，好评率 ${goodRatePct}%，羊城乘客都很认可你的稳当车技！`
          : `本班共完成 ${total} 单，好评率 ${goodRatePct}%，下班记得注意礼让与安全带提醒。`

      g.lastReceipt = {
        job: 'taxi',
        deliveredCount: total,
        orderFees: shift.shiftGrossFares,
        tips: shift.shiftTips,
        deductions: shift.shiftPlatformFee,
        finesAndAccidents: shift.shiftPenalties,
        netIncome: shift.shiftNetIncome,
        note,
        platformFee: shift.shiftPlatformFee,
        goodRatePct,
        carLabel: spec.name,
      }
      // 仅完成过至少 1 单时占用一个班次；0 单直接返回首页不白占班次
      if (total > 0) {
        g.shifts += 1
        g.taxi = undefined
        g.phase = 'receipt'
      } else {
        g.lastReceipt = undefined
        g.taxi = undefined
        g.phase = 'home'
      }
      recordOp(shift, opId)
      return { ok: true, game: g, notice: note }
    }
  }
}
