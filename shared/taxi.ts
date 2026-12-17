/**
 * 广州 3D 网约车业务核心：前后端共享契约、车型收益配置、乘客与停靠泊位几何计算、
 * 自主抢单/系统派单、尾号后四位核验、6 大突发路况 + 4 类乘客互动与评价引擎（零 DOM / Three.js 依赖）。
 */
import { findRoadRoute, GZ_INTERSECTIONS, GZ_POIS, GZ_ROADS, poiById } from './gzMap'

export type CameraViolationKind = 'red_light' | 'speeding' | 'solid_line'

export const DRIVER_LICENSE_MAX_POINTS = 12
/** 驾驶证 12 分扣光后禁止网约车接单天数（7 个游戏日 = 一周） */
export const DRIVER_LICENSE_SUSPEND_DAYS = 7

/** 广州电子监控抓拍扣分与试配罚款标准（由服务端权威结算） */
export const CAMERA_PENALTIES: Record<CameraViolationKind, { label: string; points: number; fine: number }> = {
  red_light: { label: '闯红灯', points: 6, fine: 50 },
  speeding: { label: '超速行驶', points: 3, fine: 30 },
  solid_line: { label: '压实线 / 越禁止标线', points: 1, fine: 20 },
}

export interface DriverLicenseViolation {
  id: string
  day: number
  slot: number
  kind: CameraViolationKind
  roadName: string
  detail: string
  points: number
  fine: number
  /** 罚款缴纳状态（默认在首页信息中心确认缴纳；旧档无此字段视为已扣款 paid） */
  fineStatus?: 'unpaid' | 'paid' | 'waived'
}

export interface DriverLicenseState {
  points: number
  /** 当 game.day < suspendedUntilDay 时，驾驶证处于满分停运期，禁止出车与接单 */
  suspendedUntilDay: number | null
  records: DriverLicenseViolation[]
}

export interface TrafficCameraPoint {
  id: string
  kind: 'intersection' | 'speed_line'
  name: string
  roadName: string
  axis: 'x' | 'z' | 'both'
  x: number
  z: number
  /** 测速限速（km/h）；路口电子眼主要抓拍闯红灯与导向实线 */
  speedLimitKmh: number
  intersectionId?: string
}

/**
 * 覆盖广州 3.2km 主干道与三座跨江桥的电子监控点位（基于共享路网坐标派生，零侵入 shared/map）：
 * 1) 路口电子眼：抓拍闯红灯（-6 分）+ 路口实线变道/压双黄线（-1 分）
 * 2) 路段测速与标线电子眼：抓拍超速（-3 分）+ 压双黄实线（-1 分）
 */
export const GZ_TRAFFIC_CAMERAS: readonly TrafficCameraPoint[] = [
  // 核心路口闯红灯 + 压实线电子眼
  ...GZ_INTERSECTIONS.map(inter => ({
    id: `cam-inter-${inter.id}`,
    kind: 'intersection' as const,
    name: `${inter.name}电子眼`,
    roadName: inter.name,
    axis: 'both' as const,
    x: inter.x,
    z: inter.z,
    speedLimitKmh: 60,
    intersectionId: inter.id,
  })),
  // 路段测速 + 实线监控龙门架（均匀覆盖主干道与跨江桥，看得见、有播报）
  { id: 'cam-spd-huacheng-w', kind: 'speed_line', name: '花城大道西测速监控', roadName: '花城大道', axis: 'x', x: -320, z: -240, speedLimitKmh: 60 },
  { id: 'cam-spd-huacheng-m', kind: 'speed_line', name: '花城大道珠城测速监控', roadName: '花城大道', axis: 'x', x: 260, z: -240, speedLimitKmh: 60 },
  { id: 'cam-spd-huacheng-e', kind: 'speed_line', name: '花城大道石牌测速监控', roadName: '花城大道', axis: 'x', x: 840, z: -240, speedLimitKmh: 60 },
  { id: 'cam-spd-tianhe-m', kind: 'speed_line', name: '天河路体育西测速监控', roadName: '天河路', axis: 'x', x: 180, z: -620, speedLimitKmh: 60 },
  { id: 'cam-spd-tianhe-w', kind: 'speed_line', name: '天河路越秀测速监控', roadName: '天河路', axis: 'x', x: -640, z: -620, speedLimitKmh: 60 },
  { id: 'cam-spd-huangpu-m', kind: 'speed_line', name: '黄埔大道快速测速监控', roadName: '黄埔大道', axis: 'x', x: 220, z: -1020, speedLimitKmh: 70 },
  { id: 'cam-spd-linjiang-m', kind: 'speed_line', name: '临江大道江畔测速监控', roadName: '临江大道', axis: 'x', x: 260, z: 120, speedLimitKmh: 65 },
  { id: 'cam-spd-linjiang-e', kind: 'speed_line', name: '临江大道猎德测速监控', roadName: '临江大道', axis: 'x', x: 860, z: 120, speedLimitKmh: 65 },
  { id: 'cam-spd-yuejiang-m', kind: 'speed_line', name: '阅江西路广州塔测速监控', roadName: '阅江西路', axis: 'x', x: 260, z: 440, speedLimitKmh: 60 },
  { id: 'cam-spd-xingang-m', kind: 'speed_line', name: '新港中路客村测速监控', roadName: '新港中路', axis: 'x', x: -260, z: 1020, speedLimitKmh: 60 },
  { id: 'cam-spd-liede-br', kind: 'speed_line', name: '猎德大桥桥面测速与实线监控', roadName: '猎德大桥', axis: 'z', x: 620, z: 280, speedLimitKmh: 60 },
  { id: 'cam-spd-gz-br', kind: 'speed_line', name: '广州大桥桥面测速与实线监控', roadName: '广州大桥', axis: 'z', x: -120, z: 280, speedLimitKmh: 60 },
  { id: 'cam-spd-haizhu-br', kind: 'speed_line', name: '海珠桥桥面测速监控', roadName: '海珠桥', axis: 'z', x: -860, z: 280, speedLimitKmh: 50 },
]

export type RegenLevel = 'off' | 'low' | 'medium' | 'high'

export const REGEN_CONFIG: Record<RegenLevel, {
  label: string
  short: string
  /** 松油门时的减速度（m/s²） */
  decel: number
  /** 松油门回收电量系数（%/秒，在高速滑行时按速度比例回充） */
  chargeRate: number
  /** 刹车灯是否随松油门自动点亮 */
  lightsBrake: boolean
  desc: string
}> = {
  off: { label: '动能回收 · 关', short: '关', decel: 2.6, chargeRate: 0, lightsBrake: false, desc: '自然滑行，仅靠脚刹减速' },
  low: { label: '动能回收 · 低', short: '低', decel: 5.4, chargeRate: 0.25, lightsBrake: false, desc: '松油门轻度拖拽，平顺舒适' },
  medium: { label: '动能回收 · 中', short: '中', decel: 9.2, chargeRate: 0.55, lightsBrake: true, desc: '松油门明显制动，城市省电均衡' },
  high: { label: '动能回收 · 高', short: '高', decel: 14.5, chargeRate: 0.95, lightsBrake: true, desc: '单踏板强回收，松油门即重刹并高效回充' },
}

export const REGEN_ORDER: readonly RegenLevel[] = ['off', 'low', 'medium', 'high']

/** 商店小汽车档位在网约车模式下的试配收益与抽成参数（由服务端权威结算） */
export interface TaxiVehicleSpec {
  id: string
  /** 对应 client/public/models/manifest.json 中的玩家 3D 车模资产 ID */
  assetId: string
  name: string
  tierLabel: string
  fareMultiplier: number
  platformFeeRate: number
  fiveStarBonus: number
}

export const TAXI_VEHICLE_SPECS: Record<string, TaxiVehicleSpec> = {
  'car.aion_y': {
    id: 'car.aion_y',
    assetId: 'gz-car-aion-y',
    name: '广汽埃安 Aion Y（平台车）',
    tierLabel: '快车 · 平台抽成 15%',
    fareMultiplier: 1.0,
    platformFeeRate: 0.15,
    fiveStarBonus: 4,
  },
  'car.econ': {
    id: 'car.econ',
    assetId: 'gz-car-econ',
    name: '自有经济型纯电轿车',
    tierLabel: '自有快车 · 免平台车租抽成',
    fareMultiplier: 1.04,
    platformFeeRate: 0,
    fiveStarBonus: 6,
  },
  'car.comfort': {
    id: 'car.comfort',
    assetId: 'gz-car-comfort',
    name: '自有舒适型商务纯电专车',
    tierLabel: '舒适专车 · 运价 +22% + 专车好评奖',
    fareMultiplier: 1.22,
    platformFeeRate: 0,
    fiveStarBonus: 10,
  },
  'car.gt': {
    id: 'car.gt',
    assetId: 'gz-car-gt',
    name: '珠城高配新能源轿跑 GT',
    tierLabel: '豪华专车 · 运价 +32% + 尊享好评奖',
    fareMultiplier: 1.32,
    platformFeeRate: 0,
    fiveStarBonus: 14,
  },
}

export function taxiVehicleSpec(carId?: string): TaxiVehicleSpec {
  return (carId && TAXI_VEHICLE_SPECS[carId]) || TAXI_VEHICLE_SPECS['car.aion_y']
}

export type TaxiOrderChannel = 'hall' | 'dispatch'

/**
 * 网约车单次完整行程状态：
 * idle(听单/抢单) -> to_pickup(前往上车点) -> boarding(乘客走向车门上车)
 * -> verify_tail(输入手机尾号后四位核验 + 提醒安全带) -> to_dropoff(载客送往终点)
 * -> alighting(到达停靠下客与结算) -> idle
 */
export type TaxiOrderStage =
  | 'idle'
  | 'to_pickup'
  | 'boarding'
  | 'verify_tail'
  | 'to_dropoff'
  | 'alighting'

export interface TaxiStopGeometry {
  poiId: string
  poiName: string
  /** 路边网约车合法停靠泊位中心（机动车道最右侧，绝不穿墙） */
  parkX: number
  parkZ: number
  /** 泊位平行于道路顺行方向的朝向角（弧度） */
  stopYaw: number
  /** 停靠判定允许半径（米） */
  parkRadius: number
  /** 乘客站在路边人行道外缘的候车 / 下车落脚坐标 */
  passengerX: number
  passengerZ: number
  /** 乘客面向马路停靠区的朝向（弧度） */
  passengerYaw: number
  /** 清晰的靠边停靠位置文案提示 */
  curbHint: string
}

export interface TaxiPassengerLook {
  /** 对应 client/public/models/manifest.json 中的角色精模资产 ID（入库后自动热替换简模） */
  assetId?: string
  coatColor: number
  pantsColor: number
  bagColor: number
  feature: string
}

export interface TaxiReview {
  rating: 1 | 2 | 3 | 4 | 5
  good: boolean
  text: string
  tags: string[]
}

export interface TaxiRideOrder {
  id: string
  channel: TaxiOrderChannel
  passengerName: string
  passengerTag: string
  /** 脱敏展示手机号，例如 138****8421 */
  phoneMasked: string
  /** 乘客手机尾号后四位（上车后由乘客报出，司机输入核验） */
  tailCode: string
  /** 是否已完成手机尾号后四位核验 */
  tailVerified: boolean
  /** 输错尾号次数（防乱按，提示核对） */
  tailWrongAttempts: number
  /** 候车乘客外貌配色与显著特征，便于路边认人 */
  passengerLook: TaxiPassengerLook
  pickupPoiId: string
  pickupName: string
  dropoffPoiId: string
  dropoffName: string
  pickupDistanceM: number
  tripDistanceM: number
  baseFare: number
  /** 平台车租抽成（自有车为 0） */
  platformFee: number
  /** 五星服务奖与途中额外打赏 */
  tip: number
  /** 事故赔付或违规扣款（负数）或对方全责赔偿（正数） */
  compensation: number
  seatbeltReminded: boolean
  acAdjusted: boolean
  moodScore: number
  violationsInTrip: number
  accidentsInTrip: number
  note: string
  /** 乘客下车点说明 */
  dropoffHint: string
  /** 乘客已处理过的途中事件记录（防止重复结算） */
  resolvedEvents: string[]
  review?: TaxiReview
}

/** 持久化在服务端 SQLite 的网约车本班权威状态 */
export interface TaxiShiftState {
  shiftId: string
  day: number
  slot: number
  equippedCarId: string
  hasDashcam: boolean
  listening: boolean
  stage: Exclude<TaxiOrderStage, 'boarding' | 'alighting'>
  carX: number
  carZ: number
  carYaw: number
  batteryPct: number
  regenLevel: RegenLevel
  currentOrder: TaxiRideOrder | null
  pendingDispatch: TaxiRideOrder | null
  hallOffers: TaxiRideOrder[]
  completedOrders: TaxiRideOrder[]
  shiftGrossFares: number
  shiftPlatformFee: number
  shiftTips: number
  shiftPenalties: number
  shiftNetIncome: number
  violationCount: number
  accidentCount: number
  lastNotice: string
  seq: number
  processedOpIds: string[]
}

export type TaxiEventKind =
  | 'seatbelt_reminder'
  | 'rear_ended'
  | 'cut_off'
  | 'player_cut_crash'
  | 'traffic_jam'
  | 'hit_pedestrian'
  | 'scam_pedestrian'
  | 'ac_request'
  | 'rush_request'
  | 'lost_item'

export interface TaxiEventOption {
  id: string
  label: string
  hint: string
  tone?: 'primary' | 'danger' | 'neutral'
  cashDelta: number
  moodDelta: number
  comfortDelta: number
  batteryDelta?: number
  markSeatbelt?: boolean
  markAc?: boolean
  speedAction?: 'stop' | 'slow' | 'none'
  outcomeText: string
}

export interface TaxiEventPrompt {
  id: string
  kind: TaxiEventKind
  badge: string
  title: string
  description: string
  speaker?: string
  options: readonly TaxiEventOption[]
}

/** 前端向 POST /api/taxi 提交的结构化动作 */
export type TaxiAction =
  | { type: 'toggle_listening'; listening: boolean; x?: number; z?: number; yaw?: number }
  | { type: 'refresh_hall'; x: number; z: number }
  | { type: 'request_dispatch'; x: number; z: number }
  | { type: 'accept_dispatch'; x: number; z: number; yaw: number }
  | { type: 'skip_dispatch' }
  | { type: 'grab_order'; orderId: string; x: number; z: number; yaw: number }
  | { type: 'cancel_pickup' }
  | { type: 'arrive_pickup'; orderId: string; x: number; z: number; yaw: number }
  | { type: 'verify_tail'; orderId: string; code: string }
  | { type: 'depart_trip'; orderId: string; remindSeatbelt: boolean }
  | { type: 'remind_seatbelt'; orderId: string }
  | { type: 'record_incident'; kind: 'violation' | 'accident'; label: string }
  | { type: 'camera_ticket'; kind: CameraViolationKind; cameraId: string; roadName: string; detail: string }
  | { type: 'quick_interact'; kind: 'cut_off_dodged' | 'ac_yes' | 'rush_safe' | 'turn_signal_bonus' | 'hazard_park_bonus'; roadName: string }
  | { type: 'resolve_event'; eventKind: TaxiEventKind; optionId: string; roadName: string }
  | { type: 'complete_dropoff'; orderId: string; comfort: number; x: number; z: number; yaw: number; batteryPct: number; regenLevel: RegenLevel }
  | { type: 'sync_vehicle'; x: number; z: number; yaw: number; batteryPct: number; regenLevel: RegenLevel }
  | { type: 'finish_shift'; comfort: number }

export interface TaxiRequestBody {
  version: number
  opId: string
  action: TaxiAction
}

export const PASSENGER_PROFILES = [
  {
    name: '方姨',
    tag: '拎热豆浆 · 怕颠簸',
    phonePrefix: '138',
    note: '师傅慢点开，手里的豆浆可别洒啦。',
    look: { assetId: 'gz-pax-aunt-fang', coatColor: 0xe67e51, pantsColor: 0x2d3848, bagColor: 0xf4d35e, feature: '穿暖橘色外套、拎着黄色早餐袋' },
  },
  {
    name: '陈先生',
    tag: '赶高铁 · 时间紧',
    phonePrefix: '139',
    note: '麻烦师傅按交规尽量快点，我要赶车。',
    look: { assetId: 'gz-pax-office-chen', coatColor: 0x3b6ea5, pantsColor: 0x1f2530, bagColor: 0x2a2f3a, feature: '穿深蓝衬衫、背着黑色双肩包' },
  },
  {
    name: '林小姐',
    tag: '商务通勤 · 爱安静',
    phonePrefix: '150',
    note: '车里空调挺舒服，麻烦开稳一点。',
    look: { assetId: 'gz-pax-lady-lin', coatColor: 0xd94f8a, pantsColor: 0x2b2d3c, bagColor: 0xf1e6d8, feature: '穿玫红风衣、挎着米白托特包' },
  },
  {
    name: '王伯',
    tag: '医院复诊 · 行动慢',
    phonePrefix: '135',
    note: '年纪大了上下车慢，劳烦师傅等一下。',
    look: { assetId: 'gz-pax-uncle-wang', coatColor: 0x5d8b75, pantsColor: 0x343a40, bagColor: 0x7c5c3e, feature: '穿青灰夹克、拎着帆布手提袋' },
  },
  {
    name: '阿强',
    tag: '老广街坊 · 健谈',
    phonePrefix: '186',
    note: '靓仔，行猎德桥定广州桥快啲呀？',
    look: { assetId: 'gz-pax-youth-qiang', coatColor: 0xf0b429, pantsColor: 0x233042, bagColor: 0x1e6091, feature: '穿明黄色卫衣、站在路边挥手' },
  },
  {
    name: '苏女士',
    tag: '带娃出行 · 重安全',
    phonePrefix: '137',
    note: '带小朋友坐后排，一定开稳守交规哦。',
    look: { assetId: 'gz-pax-mom-su', coatColor: 0x7c5cbf, pantsColor: 0x283244, bagColor: 0xffb7c5, feature: '穿浅紫开衫、提着粉色妈咪包' },
  },
] as const

/** 根据乘客姓名或外观对象推断其 3D 精模资产 ID（兼容旧档未保存 assetId 的订单） */
export function resolvePassengerAssetId(passengerName?: string, look?: TaxiPassengerLook | null): string | null {
  if (look?.assetId) return look.assetId
  if (!passengerName) return null
  const found = PASSENGER_PROFILES.find(p => p.name === passengerName)
  return found?.look.assetId ?? null
}

export const CAR_ACCESSIBLE_POIS = GZ_POIS.filter(
  p => p.roadId !== 'shipai_alley' && p.roadId !== 'xiguan_alley' && p.roadId !== 'kecun_alley',
)

/**
 * 依据 POI 建筑前沿锚点、路边停靠点与道路轴线，精确计算：
 * 1) 路边网约车停靠泊位中心与顺行朝向
 * 2) 乘客站在人行道外缘的候车位置与面向马路的朝向
 * 保证「乘客在人行道招手，泊位在机动车道最右侧靠边」，清晰分离不重叠不穿墙。
 */
export function resolveTaxiStopGeometry(poiId: string): TaxiStopGeometry {
  const poi = poiById(poiId)
  const road = GZ_ROADS.find(r => r.id === poi.roadId)

  const dx = poi.parkX - poi.anchorX
  const dz = poi.parkZ - poi.anchorZ
  const dist = Math.hypot(dx, dz) || 1
  const nx = dx / dist
  const nz = dz / dist

  // 乘客站在建筑门前向路沿前移约 2.0m 的人行道外缘，面向马路停靠泊位
  const curbStep = Math.min(2.2, dist * 0.32)
  const passengerX = Number((poi.anchorX + nx * curbStep).toFixed(2))
  const passengerZ = Number((poi.anchorZ + nz * curbStep).toFixed(2))
  const passengerYaw = Math.atan2(nx, nz)

  let stopYaw = 0
  let sideLabel = '路边'
  if (road) {
    if (road.axis === 'x') {
      if (poi.parkZ >= road.coord) {
        stopYaw = Math.PI / 2 // 道路南侧靠右顺行向东 (+X)
        sideLabel = `${road.name}南侧`
      } else {
        stopYaw = -Math.PI / 2 // 道路北侧靠右顺行向西 (-X)
        sideLabel = `${road.name}北侧`
      }
    } else {
      if (poi.parkX <= road.coord) {
        stopYaw = 0 // 道路西侧靠右顺行向南 (+Z)
        sideLabel = `${road.name}西侧`
      } else {
        stopYaw = Math.PI // 道路东侧靠右顺行向北 (-Z)
        sideLabel = `${road.name}东侧`
      }
    }
  }

  return {
    poiId: poi.id,
    poiName: poi.name,
    parkX: poi.parkX,
    parkZ: poi.parkZ,
    stopYaw,
    parkRadius: Math.max(10.5, poi.parkRadius + 1.5),
    passengerX,
    passengerZ,
    passengerYaw,
    curbHint: `${sideLabel} · ${poi.name}门口靠边泊位`,
  }
}

/** 确定性伪随机，保证前后端生成一致且可复现 */
function seededFraction(seed: number): number {
  const x = Math.sin(seed * 12.9898 + 78.233) * 43758.5453
  return x - Math.floor(x)
}

/** 基于广州 3.2km 真实路网生成一批网约车候选单（前后端共用） */
export function generateTaxiOffers(
  carX: number,
  carZ: number,
  count: number,
  channel: TaxiOrderChannel,
  seqStart: number,
  options?: { carId?: string; seedBase?: number },
): TaxiRideOrder[] {
  const result: TaxiRideOrder[] = []
  const spec = taxiVehicleSpec(options?.carId)
  const seedBase = options?.seedBase ?? Math.floor(Date.now() / 1000)
  let seq = seqStart

  // 优先按距离轻度排序，让系统派单与大厅前几单包含附近顺路单（350m ~ 1,100m）也有跨江高价长单
  const byDist = [...CAR_ACCESSIBLE_POIS].sort(
    (a, b) => Math.hypot(a.parkX - carX, a.parkZ - carZ) - Math.hypot(b.parkX - carX, b.parkZ - carZ),
  )

  const usedPairs = new Set<string>()

  for (let i = 0; i < count; i++) {
    const s0 = seedBase + seq * 97 + i * 31
    // 第一单或系统派单倾向选离当前车辆较近的乘客，避免每次空驶 2km 才接到人
    const pickupPool = (channel === 'dispatch' || i === 0)
      ? byDist.slice(1, Math.min(10, byDist.length))
      : CAR_ACCESSIBLE_POIS

    let pickup = pickupPool[Math.floor(seededFraction(s0 + 1) * pickupPool.length)] ?? CAR_ACCESSIBLE_POIS[0]
    let dropoff = CAR_ACCESSIBLE_POIS[Math.floor(seededFraction(s0 + 2) * CAR_ACCESSIBLE_POIS.length)] ?? CAR_ACCESSIBLE_POIS[1]

    for (let retry = 0; retry < 16; retry++) {
      const pairKey = `${pickup.id}->${dropoff.id}`
      if (pickup.id !== dropoff.id && !usedPairs.has(pairKey)) {
        const direct = Math.hypot(dropoff.parkX - pickup.parkX, dropoff.parkZ - pickup.parkZ)
        if (direct >= 480 && direct <= 2500) break
      }
      pickup = pickupPool[Math.floor(seededFraction(s0 + 11 + retry * 7) * pickupPool.length)] ?? CAR_ACCESSIBLE_POIS[0]
      dropoff = CAR_ACCESSIBLE_POIS[Math.floor(seededFraction(s0 + 29 + retry * 13) * CAR_ACCESSIBLE_POIS.length)] ?? CAR_ACCESSIBLE_POIS[1]
    }
    if (pickup.id === dropoff.id) continue
    usedPairs.add(`${pickup.id}->${dropoff.id}`)

    const toPickup = findRoadRoute(carX, carZ, pickup.parkX, pickup.parkZ, 'car')
    const trip = findRoadRoute(pickup.parkX, pickup.parkZ, dropoff.parkX, dropoff.parkZ, 'car')
    const profile = PASSENGER_PROFILES[Math.floor(seededFraction(s0 + 5) * PASSENGER_PROFILES.length)]
    const tailNum = 1000 + Math.floor(seededFraction(s0 + 9) * 9000)
    const tailCode = String(tailNum)
    const phoneMasked = `${profile.phonePrefix}****${tailCode}`

    // 广州网约车试配运价：起步 12 元 + 每 100m 约 1.35 元，乘以车型档位倍率
    const rawFare = Math.max(16, Math.round((12 + (trip.distanceMeters / 100) * 1.35) * spec.fareMultiplier))
    const platformFee = Math.round(rawFare * spec.platformFeeRate)
    const dropStop = resolveTaxiStopGeometry(dropoff.id)

    result.push({
      id: `tx-${seq++}`,
      channel,
      passengerName: profile.name,
      passengerTag: profile.tag,
      phoneMasked,
      tailCode,
      tailVerified: false,
      tailWrongAttempts: 0,
      passengerLook: { ...profile.look },
      pickupPoiId: pickup.id,
      pickupName: pickup.name,
      dropoffPoiId: dropoff.id,
      dropoffName: dropoff.name,
      pickupDistanceM: toPickup.distanceMeters,
      tripDistanceM: trip.distanceMeters,
      baseFare: rawFare,
      platformFee,
      tip: 0,
      compensation: 0,
      seatbeltReminded: false,
      acAdjusted: false,
      moodScore: 82,
      violationsInTrip: 0,
      accidentsInTrip: 0,
      note: profile.note,
      dropoffHint: dropStop.curbHint,
      resolvedEvents: [],
    })
  }
  return result
}

/** 构造网约车各类互动与突发路况事件卡片（前后端共享选项与数值基准） */
export function buildTaxiEvent(
  kind: TaxiEventKind,
  order: TaxiRideOrder | null,
  roadName: string,
  hasDashcam = false,
): TaxiEventPrompt {
  const uid = `ev-${kind}-${order?.id ?? 'free'}`
  const pname = order?.passengerName ?? '乘客'

  switch (kind) {
    case 'seatbelt_reminder':
      return {
        id: uid,
        kind,
        badge: '发车前确认',
        speaker: `${pname}（尾号 ${order?.tailCode ?? '8848'}）`,
        title: `尾号核验通过 · 准备前往 ${order?.dropoffName ?? '终点'}`,
        description: `${pname}已核验身份落座后排，但尚未系好安全带。是否先礼貌提醒系好安全带再开始计费？`,
        options: [
          {
            id: 'remind',
            label: '礼貌提醒系好后排安全带再出发',
            hint: '安全合规 · 乘客好感 +10',
            tone: 'primary',
            cashDelta: 0,
            moodDelta: 10,
            comfortDelta: 4,
            markSeatbelt: true,
            outcomeText: `${pname}扣好了安全带：「谢谢师傅提醒，安全第一！」`,
          },
          {
            id: 'skip',
            label: '不提醒，直接挂挡开始计费',
            hint: '省事但存在急刹扣分与差评风险',
            tone: 'neutral',
            cashDelta: 0,
            moodDelta: -10,
            comfortDelta: 0,
            outcomeText: '未提醒乘客系安全带，途中急刹或检查将加重扣分。',
          },
        ],
      }

    case 'rear_ended':
      return {
        id: uid,
        kind,
        badge: '突发追尾',
        title: `在${roadName}被后车追尾了！`,
        description: '你刚稳稳减速，后方一辆低头看手机的轿车“咚”地追了你车尾！后保险杠刮花，对方下车连声道歉。',
        options: [
          {
            id: 'police',
            label: hasDashcam ? '调取 4K 记录仪报警走保险 · 对方全责赔误工费' : '拍照报警走保险 · 对方全责赔误工费',
            hint: hasDashcam ? '4K 铁证速定责 · 获赔 ¥55 · 乘客认可专业' : '获赔 ¥45 · 乘客认可处理专业',
            tone: 'primary',
            cashDelta: hasDashcam ? 55 : 45,
            moodDelta: 6,
            comfortDelta: -8,
            speedAction: 'stop',
            outcomeText: hasDashcam
              ? '4K 双录铁证秒定后车全责，保险直赔修车并补发误工费 +¥55。'
              : '交警认定后车全责，保险直赔修车并补发误工费 +¥45。',
          },
          {
            id: 'private',
            label: '赶时间收对方 ¥30 微信私了继续开',
            hint: '快但自担后续小划痕 · 实收 +¥30',
            tone: 'neutral',
            cashDelta: 30,
            moodDelta: 2,
            comfortDelta: -10,
            speedAction: 'stop',
            outcomeText: '收下对方 ¥30 快速私了，安抚乘客后继续前往终点。',
          },
          {
            id: 'argue',
            label: '下车大声理论争执',
            hint: '耽误行程 · 乘客满意度大降',
            tone: 'danger',
            cashDelta: 15,
            moodDelta: -22,
            comfortDelta: -12,
            speedAction: 'stop',
            outcomeText: '争执耽误了不少时间，乘客在后排直叹气。',
          },
        ],
      }

    case 'cut_off':
      return {
        id: uid,
        kind,
        badge: '危险路况',
        title: `在${roadName}被旁车恶意强行别车！`,
        description: '左侧一辆加塞车不打转向灯猛地斜插进你的车头，距离不到两米，情况十分惊险！',
        options: [
          {
            id: 'yield',
            label: '果断减速让行 + 轻声安抚乘客',
            hint: '零事故 · 乘客安全感 +12',
            tone: 'primary',
            cashDelta: 0,
            moodDelta: 12,
            comfortDelta: -4,
            speedAction: 'slow',
            outcomeText: `你稳稳让过加塞车，${pname}夸赞：「师傅反应真稳，不跟这种人斗气！」`,
          },
          {
            id: 'dashcam',
            label: hasDashcam ? '减速避让并一键导出 4K 记录仪举报' : '减速避让并一键保存行车记录仪举报',
            hint: hasDashcam ? '4K 清晰车牌秒采纳 · 平台安全激励 +¥16' : '安全通过 · 平台安全奖励 +¥10',
            tone: 'primary',
            cashDelta: hasDashcam ? 16 : 10,
            moodDelta: 8,
            comfortDelta: -5,
            speedAction: 'slow',
            outcomeText: hasDashcam
              ? '4K 记录仪清晰拍下恶意别车车牌，交管快速采纳并获平台激励 +¥16。'
              : '已保存恶意别车录像提交交管，获平台安全驾驶激励 +¥10。',
          },
          {
            id: 'fight',
            label: '一脚电门顶上去死守车道',
            hint: '高风险剐蹭 · 赔付 ¥30 且乘客惊吓',
            tone: 'danger',
            cashDelta: -30,
            moodDelta: -24,
            comfortDelta: -26,
            speedAction: 'stop',
            outcomeText: '双方互不相让蹭掉一块漆，花 ¥30 处理，乘客吓得不轻！',
          },
        ],
      }

    case 'player_cut_crash':
      return {
        id: uid,
        kind,
        badge: '变道撞车',
        title: `在${roadName}主动变道别车发生碰撞！`,
        description: '变道/超车时未留足安全车距，车侧与旁车道社会车辆发生剐蹭碰撞，对方鸣笛拦停要求定责。',
        options: [
          {
            id: 'admit',
            label: '主动认责赔付 ¥35 并诚恳向乘客致歉',
            hint: '快速了结 · 降低差评概率',
            tone: 'primary',
            cashDelta: -35,
            moodDelta: -10,
            comfortDelta: -14,
            speedAction: 'stop',
            outcomeText: '你承担变道全责赔付 ¥35 并向乘客道歉，继续小心驾驶。',
          },
          {
            id: 'deny',
            label: '嘴硬推诿说对方开太快',
            hint: '交警仍判变道全责 · 赔 ¥55 且易收差评',
            tone: 'danger',
            cashDelta: -55,
            moodDelta: -28,
            comfortDelta: -18,
            speedAction: 'stop',
            outcomeText: '录像回放清晰显示你变道未让直行，多赔 ¥20 且乘客非常不满。',
          },
        ],
      }

    case 'traffic_jam':
      return {
        id: uid,
        kind,
        badge: '路况拥堵',
        title: `${roadName}前方突遇严重塞车！`,
        description: '前方跨江引桥/主干道车流排起长龙，红尾灯连成一片，车速只能维持在龟速蠕行。',
        options: [
          {
            id: 'regen_wait',
            label: '开启高动能回收单踏板缓行 + 告知乘客',
            hint: '省电稳情绪 · 电量 +4% · 好感 +6',
            tone: 'primary',
            cashDelta: 0,
            moodDelta: 6,
            comfortDelta: 4,
            batteryDelta: 4,
            speedAction: 'slow',
            outcomeText: '单踏板跟车顺滑省电，乘客理解广州高峰塞车，表示不急。',
          },
          {
            id: 'detour',
            label: '征询乘客同意后改道旁路/另一座桥绕行',
            hint: '避开死堵 · 乘客赞赏加打赏 +¥8',
            tone: 'primary',
            cashDelta: 8,
            moodDelta: 10,
            comfortDelta: 0,
            speedAction: 'none',
            outcomeText: `${pname}爽快答应绕路：「还是老广司机熟路，给你加点辛苦费！」`,
          },
          {
            id: 'horn',
            label: '烦躁猛按喇叭频繁穿插',
            hint: '乘客不适 · 平稳度与好感双降',
            tone: 'danger',
            cashDelta: 0,
            moodDelta: -18,
            comfortDelta: -14,
            speedAction: 'slow',
            outcomeText: '不断鸣笛急起急停，乘客皱着眉戴上了耳机。',
          },
        ],
      }

    case 'hit_pedestrian':
      return {
        id: uid,
        kind,
        badge: '重大事故',
        title: `在${roadName}碰撞到路边/过街行人！`,
        description: '紧急刹停！所幸车速受控未危及生命（非致死安全规则），行人擦伤坐倒在地，必须立刻下车处置。',
        options: [
          {
            id: 'rescue',
            label: '立即拨打 120 救助 + 报警报保险',
            hint: '规范处置 · 医药误工赔付 ¥80 · 诚实担责',
            tone: 'primary',
            cashDelta: -80,
            moodDelta: -18,
            comfortDelta: -30,
            speedAction: 'stop',
            outcomeText: '伤者已送医检查无大碍，已承担 ¥80 医疗赔付并记录事故档案。',
          },
          {
            id: 'settle_fast',
            label: '陪同检查并当场赔付 ¥110 诚恳致歉',
            hint: '避免平台封停 · 赔付 ¥110',
            tone: 'danger',
            cashDelta: -110,
            moodDelta: -22,
            comfortDelta: -30,
            speedAction: 'stop',
            outcomeText: '确认行人仅皮外擦伤后赔付 ¥110 达成和解，切记礼让斑马线！',
          },
        ],
      }

    case 'scam_pedestrian':
      return {
        id: uid,
        kind,
        badge: '警惕碰瓷',
        title: `${roadName}路边有人突然扑倒喊你撞人！`,
        description: '你明明提前两米就刹停了，对方却顺势躺在你车头前大喊：「哎哟腿断了！不给五百块别想走！」',
        options: [
          {
            id: 'dashcam_110',
            label: hasDashcam ? '锁门亮出 4K 双录铁证并直接拨打 110' : '锁好车门指着行车记录仪，直接拨打 110',
            hint: hasDashcam ? '4K 铁证协助抓获惯犯 · 见义勇为奖励 +¥15 · 好感 +16' : '拆穿碰瓷零赔付 · 乘客拍手叫好 +14 好感',
            tone: 'primary',
            cashDelta: hasDashcam ? 15 : 0,
            moodDelta: hasDashcam ? 16 : 14,
            comfortDelta: 0,
            speedAction: 'stop',
            outcomeText: hasDashcam
              ? '4K 高清双录直接拍清对方假摔全过程，警方表扬并奖励 +¥15，乘客狂赞你专业！'
              : '对方一听有高清行车记录仪和 110，立马爬起来灰溜溜跑了！乘客狂赞你冷静！',
          },
          {
            id: 'pay_scam',
            label: '怕耽误接单，破财消灾掏 ¥80 打发',
            hint: '白亏 ¥80 · 乘客觉得窝囊',
            tone: 'danger',
            cashDelta: -80,
            moodDelta: -8,
            comfortDelta: -5,
            speedAction: 'stop',
            outcomeText: '白白被碰瓷讹走 ¥80，气得直拍方向盘。',
          },
        ],
      }

    case 'ac_request':
      return {
        id: uid,
        kind,
        badge: '乘客互动',
        speaker: pname,
        title: `${pname}请求调节车内空调`,
        description: '「师傅，广州今天挺闷热的，麻烦把空调风量开大一点、温度调到 23 度行吗？」',
        options: [
          {
            id: 'ac_yes',
            label: '马上调至 23°C 舒适风',
            hint: '微耗电 -2% · 乘客好感 +10 · 提升好评率',
            tone: 'primary',
            cashDelta: 0,
            moodDelta: 10,
            comfortDelta: 4,
            batteryDelta: -2,
            markAc: true,
            outcomeText: `${pname}满意点头：「凉快多了，谢谢师傅！」`,
          },
          {
            id: 'ac_no',
            label: '省电婉拒，说开窗通风就行',
            hint: '省电但乘客体验下降',
            tone: 'neutral',
            cashDelta: 0,
            moodDelta: -12,
            comfortDelta: 0,
            outcomeText: '车外热浪灌进来，乘客擦着汗没再说话。',
          },
        ],
      }

    case 'rush_request':
      return {
        id: uid,
        kind,
        badge: '乘客催促',
        speaker: pname,
        title: `${pname}焦急催促开快点`,
        description: '「师傅我真赶时间！前面黄灯要不冲一下？快点到我给你多发 ¥10 红包！」',
        options: [
          {
            id: 'safe_fast',
            label: '坚持守交规绝不闯灯，但在限速内高效变道',
            hint: '零违章 · 既保安全又争取好评 +¥6',
            tone: 'primary',
            cashDelta: 6,
            moodDelta: 8,
            comfortDelta: 0,
            outcomeText: '你解释闯灯危险并丝滑走完最优路线，乘客理解并补发了 ¥6 感谢费。',
          },
          {
            id: 'refuse_cold',
            label: '冷淡回复“急的话早点出门”',
            hint: '守交规但容易引发口角差评',
            tone: 'danger',
            cashDelta: 0,
            moodDelta: -16,
            comfortDelta: 0,
            outcomeText: '车厢瞬间陷入尴尬沉默，乘客一路黑着脸。',
          },
        ],
      }

    case 'lost_item':
      return {
        id: uid,
        kind,
        badge: '下车提醒',
        speaker: pname,
        title: '发现后座遗落了一部手机与雨伞！',
        description: `${pname}刚推门下车，你回头扫了一眼后排座椅，发现对方把手机和折伞忘在座上了。`,
        options: [
          {
            id: 'return_item',
            label: '立刻摇窗喊住乘客归还物品',
            hint: '必获五星好评 + 感谢小费 ¥10',
            tone: 'primary',
            cashDelta: 10,
            moodDelta: 20,
            comfortDelta: 5,
            outcomeText: `${pname}感激不尽：「太感谢师傅了！差点丢了工作手机，这点心意一定收下！」`,
          },
          {
            id: 'ignore_item',
            label: '没注意直接开走',
            hint: '事后遭平台报失投诉扣款 ¥20',
            tone: 'danger',
            cashDelta: -20,
            moodDelta: -30,
            comfortDelta: 0,
            outcomeText: '刚开出两条街就接到平台失物追责与投诉扣款 -¥20。',
          },
        ],
      }
  }
}

/** 根据本趟行程真实表现生成乘客好评 / 差评 */
export function evaluateTaxiReview(order: TaxiRideOrder, comfort: number): TaxiReview {
  let score = order.moodScore
  const tags: string[] = []

  if (order.tailVerified) {
    tags.push('规范核验尾号')
  }
  if (order.tailWrongAttempts >= 2) {
    score -= 6
    tags.push('核验略慢')
  }

  if (order.seatbeltReminded) {
    score += 8
    tags.push('贴心提醒安全带')
  } else {
    score -= 10
    tags.push('未提醒系安全带')
  }
  if (order.acAdjusted) tags.push('空调舒适')

  if (comfort >= 85) {
    score += 10
    tags.push('驾驶超稳')
  } else if (comfort < 60) {
    score -= 18
    tags.push('急刹颠簸')
  }

  if (order.violationsInTrip > 0) {
    score -= order.violationsInTrip * 14
    tags.push(`交通违章×${order.violationsInTrip}`)
  } else {
    tags.push('严守交规')
  }

  if (order.accidentsInTrip > 0) {
    score -= order.accidentsInTrip * 18
    tags.push('途中碰撞')
  }

  const clamped = Math.max(0, Math.min(100, score))
  if (clamped >= 86) {
    return {
      rating: 5,
      good: true,
      tags,
      text: `${order.passengerName}给出五星好评：「准点停在路边，上车规范核对尾号又提醒安全带，开得稳当！」`,
    }
  }
  if (clamped >= 68) {
    return {
      rating: 4,
      good: true,
      tags,
      text: `${order.passengerName}给出四星好评：「整体挺顺利的，按时送达，辛苦师傅啦。」`,
    }
  }
  if (clamped >= 48) {
    return {
      rating: 3,
      good: false,
      tags,
      text: `${order.passengerName}给出中差评：「路上有些颠簸或小状况，希望下次开更稳点。」`,
    }
  }
  return {
    rating: clamped >= 25 ? 2 : 1,
    good: false,
    tags,
    text: `${order.passengerName}给出差评：「这趟坐得提心吊胆，有违章或碰撞，体验不好。」`,
  }
}

export function taxiPoiTarget(poiId: string) {
  return poiById(poiId)
}
