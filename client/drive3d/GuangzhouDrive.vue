<script setup lang='ts'>
import { computed, onMounted, onUnmounted, reactive, ref, shallowRef, watch } from 'vue'
import {
  ArrowUp, BatteryCharging, CircleParking, ClipboardList, Compass, Eye,
  Map as MapIcon, Menu, MessageSquare, Pause, RefreshCw, RotateCcw,
  ShieldAlert, Star, User, X, Zap, ZoomIn, ZoomOut,
} from 'lucide-vue-next'
import { slots, week, type Action, type DriveStage } from '../../shared/game'
import { LANE_ZONE_LABEL, ROAD_GRADE_LABEL } from '../../shared/gzMap'
import type { LaneZone, RoadGrade } from '../../shared/gzMap'
import {
  buildTaxiEvent,
  evaluateTaxiReview,
  generateTaxiOffers,
  REGEN_CONFIG,
  REGEN_ORDER,
  taxiPoiTarget,
} from '../../shared/taxi'
import type {
  RegenLevel,
  TaxiEventKind,
  TaxiEventOption,
  TaxiEventPrompt,
  TaxiOrderStage,
  TaxiReview,
  TaxiRideOrder,
} from '../../shared/taxi'
import CornerDock from '../shared-ui/CornerDock.vue'
import type { DockItem } from '../shared-ui/CornerDock.vue'
import { SEVERITY_LABEL, ZONE_LABEL } from './collision3d'
import type { AccidentRecord, ForwardWarning } from './collision3d'
import { DriveEngine3D } from './physics3d'
import type { DriveControls } from './physics3d'
import { GuangzhouScene3D } from './scene3d'
import type { CameraMode } from './scene3d'
import TaxiEventModal from './TaxiEventModal.vue'
import TaxiPhone from './TaxiPhone.vue'
import { generateGuangzhouScenarios } from './traffic3d'
import {
  buildStaticColliders,
  CITY_BLOCKS,
  GUANGZHOU_BRIDGE_X,
  HAIZHU_BRIDGE_X,
  INTERSECTIONS,
  LIEDE_BRIDGE_X,
  POIS,
  resolveGzOrder,
  RIVER_MAX_Z,
  RIVER_MIN_Z,
  ROADS,
  signalStateAt,
} from './world'
import './drive3d.css'

const props = defineProps<{ stage: DriveStage; day: number; slot: number; cash: number; locked: boolean }>()
const emit = defineEmits<{ action: [action: Action]; ledger: []; pause: [] }>()

const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches
const initialOrder = resolveGzOrder(props.stage)
const staticColliders = buildStaticColliders()

function makeInitialEntities(avoidExtra?: { x: number; z: number; radius: number }) {
  const avoid = [
    { x: initialOrder.startX, z: initialOrder.startZ, radius: 32 },
    { x: initialOrder.targetX, z: initialOrder.targetZ, radius: 28 },
  ]
  if (avoidExtra) avoid.push(avoidExtra)
  return generateGuangzhouScenarios(props.slot, avoid)
}

const engine = new DriveEngine3D(initialOrder, props.stage === 'hospital', reduced, staticColliders, makeInitialEntities())

const canvasRef = ref<HTMLCanvasElement>()
const stageBoxRef = ref<HTMLDivElement>()
const scene3d = shallowRef<GuangzhouScene3D | null>(null)

const cameraMode = ref<CameraMode>('third')
const showHitbox = ref(false)
const showMap = ref(false)
const phoneOpen = ref(false)
const phoneTab = ref<'hall' | 'trip' | 'mine'>('hall')
const inactive = ref(false)

// === 网约车三阶段业务状态：空车听单/抢单 -> 前往乘客上车点 -> 行驶到终点 ===
let offerSeq = 100
const listening = ref(true)
const orderStage = ref<TaxiOrderStage>(props.stage === 'hospital' ? 'to_dropoff' : 'idle')
const currentOrder = ref<TaxiRideOrder | null>(null)
const hallOffers = ref<TaxiRideOrder[]>([])
const completedOrders = ref<TaxiRideOrder[]>([])
const incomingDispatch = ref<TaxiRideOrder | null>(null)
const dispatchCountdown = ref(0)
const activeEvent = ref<TaxiEventPrompt | null>(null)
const latestReview = ref<{ order: TaxiRideOrder; review: TaxiReview } | null>(null)
const shiftIncome = ref(0)
const shiftPenalties = ref(0)
const violationCount = ref(0)
const accidentCount = ref(0)
let pendingDropoffComplete = false
let nextDispatchTimer = 4.5
let nextRandomEventTimer = 18
let randomEventsTriggeredThisTrip = 0
let reviewDismissTimer = 0

// 兼容旧档 hospital 阶段：直接构造一笔进行中的订单；pickup 阶段则空车听单 + 4.5s 后自动派首单，也可随时点大厅抢单
if (props.stage === 'hospital') {
  const legacy = generateTaxiOffers(engine.state.x, engine.state.z, 1, 'dispatch', offerSeq++)[0]
  if (legacy) {
    legacy.dropoffPoiId = 'drop.canton_awning'
    legacy.dropoffName = '阅江西路 · 广州塔蓝棚'
    currentOrder.value = legacy
    engine.setMissionTarget({
      active: true,
      carrying: true,
      destinationName: legacy.dropoffName,
      task: `送${legacy.passengerName}`,
      finishLabel: '到达终点下客',
      passenger: legacy.passengerName,
      passengerNote: legacy.note,
      targetX: taxiPoiTarget(legacy.dropoffPoiId).parkX,
      targetZ: taxiPoiTarget(legacy.dropoffPoiId).parkZ,
      targetRadius: 13,
    })
  }
} else {
  engine.setMissionTarget({ active: false, carrying: false })
  hallOffers.value = generateTaxiOffers(engine.state.x, engine.state.z, 4, 'hall', offerSeq)
  offerSeq += 4
}

// 打开大地图、虚拟手机或处理突发事件卡片时自动暂停驾驶输入与时间
const paused = computed(() =>
  props.locked || showMap.value || phoneOpen.value || !!activeEvent.value || inactive.value,
)

// N 键大地图交互状态
type MapFilter = 'all' | 'shop' | 'dropoff' | 'service' | 'bike'
const mapFilter = ref<MapFilter>('all')
const mapZoom = ref(1)
const mapPan = reactive({ x: 0, z: 0 })
let draggingMap = false
let dragStart = { mx: 0, my: 0, px: 0, pz: 0 }

const mapViewBox = computed(() => {
  const w = 3180 / mapZoom.value
  const h = 2320 / mapZoom.value
  const cx = Math.max(-1200, Math.min(1200, mapPan.x))
  const cz = Math.max(-900, Math.min(900, mapPan.z))
  return `${cx - w / 2} ${cz - h / 2} ${w} ${h}`
})

function zoomMap(delta: number) {
  mapZoom.value = Math.max(1, Math.min(3.5, Number((mapZoom.value + delta).toFixed(2))))
}
function resetMapView() {
  mapZoom.value = 1
  mapPan.x = 0
  mapPan.z = 0
}
function onMapWheel(e: WheelEvent) {
  zoomMap(e.deltaY < 0 ? 0.35 : -0.35)
}
function onMapPointerDown(e: PointerEvent) {
  if (e.button !== 0) return
  draggingMap = true
  dragStart = { mx: e.clientX, my: e.clientY, px: mapPan.x, pz: mapPan.z }
  ;(e.currentTarget as HTMLElement).setPointerCapture(e.pointerId)
}
function onMapPointerMove(e: PointerEvent) {
  if (!draggingMap) return
  const scale = 3.2 / mapZoom.value
  mapPan.x = Math.max(-1200, Math.min(1200, dragStart.px - (e.clientX - dragStart.mx) * scale))
  mapPan.z = Math.max(-900, Math.min(900, dragStart.pz - (e.clientY - dragStart.my) * scale))
}
function onMapPointerUp() {
  draggingMap = false
}

const visiblePois = computed(() => {
  if (mapFilter.value === 'all' || mapFilter.value === 'bike') return POIS
  if (mapFilter.value === 'shop') return POIS.filter(p => p.kind === 'home' || p.kind === 'shop')
  if (mapFilter.value === 'dropoff') return POIS.filter(p => p.kind === 'dropoff')
  return POIS.filter(p => p.kind === 'charger' || p.kind === 'repair' || p.kind === 'guard')
})

const hud = reactive({
  speedKmh: 0,
  gear: 'P' as 'D' | 'R' | 'P',
  comfort: 100,
  batteryPct: engine.state.batteryPct,
  regenLevel: engine.state.regenLevel as RegenLevel,
  regenActive: false,
  stars: 5,
  districtName: engine.districtName,
  roadName: engine.roadName,
  roadGrade: engine.roadGrade as RoadGrade | null,
  hasBikeLane: engine.roadHasBikeLane,
  laneZone: engine.laneZone as LaneZone,
  chunkX: engine.chunkCoord.cx,
  chunkZ: engine.chunkCoord.cz,
  nearbyStatics: 0,
  hasTarget: engine.hasActiveTarget,
  targetX: engine.order.targetX,
  targetZ: engine.order.targetZ,
  distance: engine.roadRoute.distanceMeters,
  routePolyline: '',
  inside: false,
  parked: false,
  impactFlash: false,
  feedback: '',
  warning: null as ForwardWarning | null,
  accidents: [] as AccidentRecord[],
  movingCount: 0,
  parkedCount: 0,
  pedCount: 0,
  playerX: engine.state.x,
  playerZ: engine.state.z,
  playerYaw: engine.state.yaw,
  relativeBearingDeg: 0,
  miniDots: [] as { id: string; x: number; z: number; color: string; r: number }[],
  signalDots: [] as { id: string; x: number; z: number; color: string }[],
})

const controls = reactive<DriveControls>({
  gas: false,
  brake: false,
  left: false,
  right: false,
  handbrake: false,
})

type ControlKey = keyof DriveControls
const activeInputs: Record<ControlKey, Set<string>> = {
  gas: new Set(),
  brake: new Set(),
  left: new Set(),
  right: new Set(),
  handbrake: new Set(),
}

function setControl(key: ControlKey, source: string, down: boolean) {
  if (down && !paused.value) activeInputs[key].add(source)
  else activeInputs[key].delete(source)
  controls[key] = activeInputs[key].size > 0
}

function releaseAll() {
  for (const k of Object.keys(activeInputs) as ControlKey[]) {
    activeInputs[k].clear()
    controls[k] = false
  }
}

const clockText = computed(() => {
  const baseH = [8, 12, 18][props.slot] ?? 8
  const mins = Math.floor(engine.state.elapsed / 10)
  const hh = String(baseH + Math.floor(mins / 60)).padStart(2, '0')
  const mm = String(mins % 60).padStart(2, '0')
  return `${hh}:${mm}`
})

const cameraLabel = computed(() =>
  cameraMode.value === 'third' ? '追尾' : cameraMode.value === 'first' ? '车内' : '俯视',
)

function cycleCamera() {
  cameraMode.value = cameraMode.value === 'third' ? 'first' : cameraMode.value === 'first' ? 'top' : 'third'
}

function cycleRegen() {
  const idx = REGEN_ORDER.indexOf(engine.state.regenLevel)
  const next = REGEN_ORDER[(idx + 1) % REGEN_ORDER.length]
  engine.setRegenLevel(next)
  syncHud()
}

function setRegen(level: RegenLevel) {
  engine.setRegenLevel(level)
  syncHud()
}

function openPhone(tab: 'hall' | 'trip' | 'mine') {
  phoneTab.value = tab
  phoneOpen.value = true
}

function refreshHall() {
  hallOffers.value = generateTaxiOffers(engine.state.x, engine.state.z, 4, 'hall', offerSeq)
  offerSeq += 4
}

/** 接单（自主抢单或确认系统派单）-> 进入「前往乘客上车点」阶段 */
function acceptOrder(order: TaxiRideOrder) {
  currentOrder.value = order
  orderStage.value = 'to_pickup'
  incomingDispatch.value = null
  randomEventsTriggeredThisTrip = 0
  nextRandomEventTimer = 14 + Math.random() * 10
  const pickupPoi = taxiPoiTarget(order.pickupPoiId)
  engine.setMissionTarget({
    active: true,
    carrying: false,
    destinationName: order.pickupName,
    task: `接${order.passengerName}`,
    finishLabel: `接 ${order.passengerName} 上车`,
    passenger: order.passengerName,
    passengerNote: order.note,
    targetX: pickupPoi.parkX,
    targetZ: pickupPoi.parkZ,
    targetRadius: Math.max(12, pickupPoi.parkRadius + 2),
  })
  hallOffers.value = hallOffers.value.filter(o => o.id !== order.id)
  if (hallOffers.value.length < 3) refreshHall()
  phoneOpen.value = false
  engine.tell(`已接单！前往 ${order.pickupName} 接 ${order.passengerName}`)
  syncHud()
}

function grabOrder(orderId: string) {
  if (orderStage.value !== 'idle') return
  const found = hallOffers.value.find(o => o.id === orderId)
  if (found) acceptOrder(found)
}

function acceptDispatch() {
  if (!incomingDispatch.value) return
  acceptOrder(incomingDispatch.value)
}

function skipDispatch() {
  incomingDispatch.value = null
  nextDispatchTimer = 15 + Math.random() * 8
  engine.tell('已跳过本笔系统派单，继续听单中')
}

/** 到达上车点停稳 -> 弹出核验上车与「提醒系好安全带」交互 */
function startPickupBoarding() {
  if (!currentOrder.value) return
  activeEvent.value = buildTaxiEvent('seatbelt_reminder', currentOrder.value, engine.roadName)
}

/** 乘客落座后正式进入「行驶至终点」阶段 */
function beginTripToDropoff() {
  const ord = currentOrder.value
  if (!ord) return
  orderStage.value = 'to_dropoff'
  randomEventsTriggeredThisTrip = 0
  nextRandomEventTimer = 12 + Math.random() * 10
  const dropPoi = taxiPoiTarget(ord.dropoffPoiId)
  engine.setMissionTarget({
    active: true,
    carrying: true,
    destinationName: ord.dropoffName,
    task: `送${ord.passengerName}`,
    finishLabel: '到达终点下客',
    passenger: ord.passengerName,
    passengerNote: ord.note,
    targetX: dropPoi.parkX,
    targetZ: dropPoi.parkZ,
    targetRadius: Math.max(12, dropPoi.parkRadius + 2),
  })
  syncHud()
}

/** 到达终点停稳 -> 偶发遗落物品提醒 -> 结算本单好评/差评并回到空车听单 */
function triggerDropoffFinish() {
  if (!currentOrder.value) return
  if (Math.random() < 0.35 && !pendingDropoffComplete) {
    pendingDropoffComplete = true
    activeEvent.value = buildTaxiEvent('lost_item', currentOrder.value, engine.roadName)
    return
  }
  completeCurrentOrder()
}

function completeCurrentOrder() {
  const ord = currentOrder.value
  if (!ord) return
  pendingDropoffComplete = false
  const review = evaluateTaxiReview(ord, Math.floor(engine.state.comfort))
  ord.review = review
  const net = ord.baseFare + ord.tip + ord.compensation
  shiftIncome.value += net
  completedOrders.value = [ord, ...completedOrders.value]
  latestReview.value = { order: ord, review }
  reviewDismissTimer = 6.5

  currentOrder.value = null
  orderStage.value = 'idle'
  nextDispatchTimer = 9 + Math.random() * 7
  engine.setMissionTarget({ active: false, carrying: false })
  engine.state.comfort = 100
  refreshHall()
  engine.tell(`行程完成 +¥${net} · ${review.good ? '收到乘客好评！' : '收到乘客差评'}`)
  syncHud()
}

function arriveAction() {
  if (!hud.parked || paused.value) return
  if (orderStage.value === 'to_pickup') startPickupBoarding()
  else if (orderStage.value === 'to_dropoff') triggerDropoffFinish()
}

/** 主动提醒系安全带（若上车跳过提醒，可随时通过右下角「乘客」或手机补提醒） */
function remindSeatbeltNow() {
  const ord = currentOrder.value
  if (!ord || ord.seatbeltReminded) return
  ord.seatbeltReminded = true
  ord.moodScore = Math.min(100, ord.moodScore + 6)
  engine.tell(`已提醒 ${ord.passengerName} 系好后排安全带（好感 +6）`)
  syncHud()
}

/** 触发一次行驶途中随机交互事件（支持 6 大突发路况 + 车内乘客互动） */
function triggerRandomTripEvent(forcedKind?: TaxiEventKind) {
  if (activeEvent.value) return
  const pool: TaxiEventKind[] = orderStage.value === 'to_dropoff'
    ? ['rear_ended', 'cut_off', 'traffic_jam', 'scam_pedestrian', 'ac_request', 'rush_request']
    : ['rear_ended', 'cut_off', 'traffic_jam', 'scam_pedestrian']
  const kind = forcedKind ?? pool[Math.floor(Math.random() * pool.length)]
  phoneOpen.value = false
  activeEvent.value = buildTaxiEvent(kind, currentOrder.value, engine.roadName)
}

function handleEventChoice(opt: TaxiEventOption) {
  const ev = activeEvent.value
  if (!ev) return
  activeEvent.value = null

  if (opt.cashDelta !== 0) {
    shiftPenalties.value += opt.cashDelta
    if (currentOrder.value) {
      if (opt.cashDelta > 0) currentOrder.value.tip += opt.cashDelta
      else currentOrder.value.compensation += opt.cashDelta
    } else {
      shiftIncome.value += opt.cashDelta
    }
  }
  if (currentOrder.value) {
    currentOrder.value.moodScore = Math.max(0, Math.min(100, currentOrder.value.moodScore + opt.moodDelta))
    if (opt.markSeatbelt) currentOrder.value.seatbeltReminded = true
    if (opt.markAc) currentOrder.value.acAdjusted = true
  }
  if (opt.comfortDelta !== 0) engine.adjustComfort(opt.comfortDelta)
  if (opt.batteryDelta) engine.adjustBattery(opt.batteryDelta)
  engine.applySpeedAction(opt.speedAction)
  engine.tell(opt.outcomeText, 3.6)

  if (ev.kind === 'seatbelt_reminder') {
    beginTripToDropoff()
  } else if (ev.kind === 'lost_item' && pendingDropoffComplete) {
    completeCurrentOrder()
  }
  syncHud()
}

/** 收工结算本班（将本班成绩交由现有服务端 rules.ts 落盘） */
function finishShift() {
  phoneOpen.value = false
  if (props.stage === 'pickup') {
    // 兼容现有两步状态机：pickup 需先 arrive 进入 hospital，这里先触发 arrive
    emit('action', 'arrive')
    return
  }
  const goodShift = completedOrders.value.length > 0
    ? completedOrders.value.filter(o => o.review?.good).length >= Math.ceil(completedOrders.value.length / 2)
    : hud.comfort >= 60
  emit('action', goodShift ? 'smooth' : 'hard')
}

function rerollScenarios() {
  const next = makeInitialEntities({ x: engine.state.x, z: engine.state.z, radius: 26 })
  engine.replaceEntities(next)
  scene3d.value?.syncDynamicEntities(next)
  syncHud()
}

function clearAccidents() {
  engine.clearAccidents()
  syncHud()
}

function resetCar() {
  engine.resetToRoad()
  syncHud()
}

// === 右下角共用「上 Logo 下文字」菜单（6 项核心高频功能） ===
const dockItems = computed<DockItem[]>(() => [
  {
    id: 'hall',
    label: '接单大厅',
    icon: ClipboardList,
    badge: orderStage.value === 'idle' ? hallOffers.value.length : undefined,
    badgeTone: 'warn',
    active: phoneOpen.value && phoneTab.value === 'hall',
    title: '自主抢单与系统派单大厅 (P)',
  },
  {
    id: 'regen',
    label: `回收·${REGEN_CONFIG[hud.regenLevel].short}`,
    icon: Zap,
    badge: hud.regenActive ? '+电' : undefined,
    badgeTone: 'ok',
    active: hud.regenLevel !== 'off',
    title: `切换动能回收档位 (K)：当前${REGEN_CONFIG[hud.regenLevel].label}`,
  },
  {
    id: 'passenger',
    label: '乘客互动',
    icon: MessageSquare,
    badge: currentOrder.value && orderStage.value === 'to_dropoff' && !currentOrder.value.seatbeltReminded ? '!' : undefined,
    badgeTone: 'alert',
    active: phoneOpen.value && phoneTab.value === 'trip',
    title: '提醒安全带、查看乘客状态与触发路况互动',
  },
  {
    id: 'mine',
    label: '我的',
    icon: User,
    badge: completedOrders.value.length || undefined,
    badgeTone: 'ok',
    active: phoneOpen.value && phoneTab.value === 'mine',
    title: '本班收入、好评/差评、违章记录与收工结算',
  },
  {
    id: 'map',
    label: '全城地图',
    icon: MapIcon,
    active: showMap.value,
    title: '广州 3.2km 全城可缩放地图 (N)',
  },
  {
    id: 'menu',
    label: '主菜单',
    icon: Menu,
    title: '暂停、账本与系统设置 (Esc)',
  },
])

function handleDockSelect(id: string) {
  if (id === 'hall') openPhone('hall')
  else if (id === 'regen') cycleRegen()
  else if (id === 'passenger') {
    if (currentOrder.value && orderStage.value === 'to_dropoff' && !currentOrder.value.seatbeltReminded) {
      remindSeatbeltNow()
    } else {
      openPhone('trip')
    }
  } else if (id === 'mine') openPhone('mine')
  else if (id === 'map') {
    showMap.value = !showMap.value
    if (showMap.value) resetMapView()
  } else if (id === 'menu') {
    emit('pause')
  }
}

const latestAccident = computed(() => hud.accidents[0] ?? null)
const statusText = computed(() => hud.impactFlash ? '碰撞' : hud.warning ? '预警' : '安全')
const statusClass = computed(() => hud.impactFlash ? 'hit' : hud.warning ? 'warn' : 'ok')

const distanceText = computed(() =>
  !hud.hasTarget ? '--' : hud.distance >= 1000 ? `${(hud.distance / 1000).toFixed(2)}km` : `${hud.distance}m`,
)

const promptText = computed(() => {
  if (hud.parked && orderStage.value === 'to_pickup') return `已到上车点 ${currentOrder.value?.pickupName}，按 Enter 接乘客`
  if (hud.parked && orderStage.value === 'to_dropoff') return `已到终点 ${currentOrder.value?.dropoffName}，按 Enter 下客结算`
  if (hud.feedback) return hud.feedback
  if (hud.inside) return '已进入停靠黄圈，请刹停交接'
  if (hud.warning) {
    if (hud.warning.category === 'red_light') return `前方 ${hud.warning.distance}m ${hud.warning.label}，请减速停等`
    if (hud.warning.category === 'pedestrian') return `前方 ${hud.warning.distance}m 有行人，请礼让减速`
    if (hud.warning.category === 'puddle') return `前方 ${hud.warning.distance}m 积水深坑，请减速通过`
    if (hud.warning.category === 'roadwork') return `前方 ${hud.warning.distance}m 占道施工，请变道绕行`
    return `前方 ${hud.warning.distance}m ${hud.warning.label}，注意避让`
  }
  if (orderStage.value === 'to_pickup' && currentOrder.value) {
    return `前往上车点：${currentOrder.value.pickupName} 接 ${currentOrder.value.passengerName}`
  }
  if (orderStage.value === 'to_dropoff' && currentOrder.value) {
    return `送 ${currentOrder.value.passengerName} 前往 ${currentOrder.value.dropoffName}${currentOrder.value.seatbeltReminded ? '' : '（未提醒安全带！）'}`
  }
  return listening.value ? '空车听单中 · 可按 P 打开接单大厅自主抢单' : '空车巡游中 · 打开右下角「接单大厅」抢单'
})

const radarViewBox = computed(() => {
  const span = 440
  return `${hud.playerX - span / 2} ${hud.playerZ - span * 0.36} ${span} ${span * 0.68}`
})

function syncHud() {
  const s = engine.state
  hud.speedKmh = engine.speedKmh
  hud.gear = engine.gear
  hud.comfort = Math.floor(s.comfort)
  hud.batteryPct = s.batteryPct
  hud.regenLevel = s.regenLevel
  hud.regenActive = s.regenActive
  hud.stars = engine.starRating
  hud.districtName = engine.districtName
  hud.roadName = engine.roadName
  hud.roadGrade = engine.roadGrade
  hud.hasBikeLane = engine.roadHasBikeLane
  hud.laneZone = engine.laneZone
  hud.chunkX = engine.chunkCoord.cx
  hud.chunkZ = engine.chunkCoord.cz
  hud.nearbyStatics = engine.nearbyStaticCount
  hud.hasTarget = engine.hasActiveTarget
  hud.targetX = engine.order.targetX
  hud.targetZ = engine.order.targetZ
  if (engine.hasActiveTarget) {
    const route = engine.roadRoute
    hud.distance = route.distanceMeters
    hud.routePolyline = route.points.map(p => `${p.x},${p.z}`).join(' ')
    const nextPt = route.points[1] ?? { x: engine.order.targetX, z: engine.order.targetZ }
    const targetYaw = Math.atan2(nextPt.x - s.x, nextPt.z - s.z)
    let diff = targetYaw - s.yaw
    while (diff > Math.PI) diff -= Math.PI * 2
    while (diff < -Math.PI) diff += Math.PI * 2
    hud.relativeBearingDeg = (-diff * 180) / Math.PI
  } else {
    hud.distance = 0
    hud.routePolyline = ''
    hud.relativeBearingDeg = 0
  }

  hud.inside = engine.insideTarget
  hud.parked = engine.parked
  hud.impactFlash = engine.impactFlash
  hud.feedback = s.feedback
  hud.warning = engine.warning
  hud.accidents = engine.accidents
  hud.playerX = s.x
  hud.playerZ = s.z
  hud.playerYaw = s.yaw

  let moving = 0
  let parked = 0
  let peds = 0
  const dots: { id: string; x: number; z: number; color: string; r: number }[] = []
  for (const e of engine.entities) {
    if (e.category === 'traffic') moving++
    else if (e.category === 'parked_car') parked++
    else if (e.category === 'pedestrian') peds++
    dots.push({
      id: e.id,
      x: e.x,
      z: e.z,
      r: e.category === 'pedestrian' ? 3.2 : e.category === 'parked_car' ? 4.2 : 5.4,
      color: e.category === 'pedestrian'
        ? '#fff2c2'
        : e.category === 'parked_car'
          ? '#c7b8d6'
          : e.category === 'puddle'
            ? '#4cc9ff'
            : e.category === 'roadwork'
              ? '#ffd457'
              : '#ff6680',
    })
  }
  hud.movingCount = moving
  hud.parkedCount = parked
  hud.pedCount = peds
  hud.miniDots = dots

  const axis: 'x' | 'z' = Math.abs(Math.sin(s.yaw)) >= Math.abs(Math.cos(s.yaw)) ? 'x' : 'z'
  hud.signalDots = INTERSECTIONS.map(inter => {
    const c = signalStateAt(inter, s.elapsed, axis)
    return { id: inter.id, x: inter.x, z: inter.z, color: c === 'green' ? '#38f084' : c === 'yellow' ? '#ffd026' : '#ff4036' }
  })
}

const keyMap: Record<string, ControlKey> = {
  KeyW: 'gas',
  ArrowUp: 'gas',
  KeyS: 'brake',
  ArrowDown: 'brake',
  KeyA: 'left',
  ArrowLeft: 'left',
  KeyD: 'right',
  ArrowRight: 'right',
  Space: 'handbrake',
}

function handleKey(e: KeyboardEvent) {
  const mapped = keyMap[e.code]
  if (e.type === 'keyup') {
    if (mapped) setControl(mapped, e.code, false)
    return
  }
  if (props.locked || e.ctrlKey || e.altKey || e.metaKey) return

  // 突发事件弹窗打开时，支持键盘 1 / 2 / 3 快速决策
  if (activeEvent.value) {
    const num = Number(e.key)
    if (num >= 1 && num <= activeEvent.value.options.length) {
      handleEventChoice(activeEvent.value.options[num - 1])
      e.preventDefault()
    }
    return
  }

  if (e.repeat) {
    if (mapped) e.preventDefault()
    return
  }
  if (e.code === 'KeyP') {
    phoneOpen.value = !phoneOpen.value
    e.preventDefault()
    return
  }
  if (e.code === 'KeyK') {
    cycleRegen()
    e.preventDefault()
    return
  }
  if (e.code === 'KeyN') {
    if (phoneOpen.value) phoneOpen.value = false
    showMap.value = !showMap.value
    if (showMap.value) resetMapView()
    e.preventDefault()
    return
  }
  if (e.code === 'Escape') {
    if (phoneOpen.value) phoneOpen.value = false
    else if (showMap.value) showMap.value = false
    else emit('pause')
    e.preventDefault()
    return
  }
  if (e.code === 'KeyV') {
    cycleCamera()
    e.preventDefault()
    return
  }
  if (e.code === 'KeyC') {
    showHitbox.value = !showHitbox.value
    e.preventDefault()
    return
  }
  if (e.code === 'KeyR' && !paused.value) {
    resetCar()
    e.preventDefault()
    return
  }
  if (e.code === 'Enter' && !(e.target instanceof HTMLButtonElement)) {
    if (incomingDispatch.value) {
      acceptDispatch()
      e.preventDefault()
      return
    }
    if (hud.parked) {
      arriveAction()
      e.preventDefault()
      return
    }
  }
  if (mapped && !paused.value) {
    setControl(mapped, e.code, true)
    e.preventDefault()
  }
}

function focusChanged() {
  inactive.value = document.hidden || !document.hasFocus()
  if (inactive.value) releaseAll()
}

let frame = 0
let lastTime = 0
let prevAccidentLen = 0
function tick(now: number) {
  let seconds = Math.min((now - lastTime) / 1000, 0.08)
  lastTime = now
  const frameDt = seconds

  while (seconds > 0) {
    const dt = Math.min(seconds, 1 / 60)
    engine.step(dt, controls)
    seconds -= dt
  }

  // 监测真实 3D 碰撞/违章钩子 -> 直接触发「撞人了」或「主动别车撞车了」突发互动
  if (engine.accidents.length > prevAccidentLen) {
    const newest = engine.accidents[0]
    prevAccidentLen = engine.accidents.length
    if (newest?.category === 'red_light') {
      violationCount.value++
      if (currentOrder.value) currentOrder.value.violationsInTrip++
    } else if (newest) {
      accidentCount.value++
      if (currentOrder.value) currentOrder.value.accidentsInTrip++
    }
  }
  const hook = engine.consumeCollisionHook()
  if (hook && !activeEvent.value) {
    if (hook.category === 'pedestrian') {
      triggerRandomTripEvent('hit_pedestrian')
    } else if (hook.category === 'traffic' && hook.impactSpeed >= 18) {
      triggerRandomTripEvent('player_cut_crash')
    }
  }

  // 完单评价条自动淡出
  if (latestReview.value && reviewDismissTimer > 0) {
    reviewDismissTimer -= frameDt
    if (reviewDismissTimer <= 0) latestReview.value = null
  }

  // 空车听单：自动推送系统随机派单
  if (orderStage.value === 'idle' && listening.value && !activeEvent.value) {
    if (incomingDispatch.value) {
      dispatchCountdown.value = Math.max(0, Number((dispatchCountdown.value - frameDt).toFixed(1)))
      if (dispatchCountdown.value <= 0) skipDispatch()
    } else {
      nextDispatchTimer -= frameDt
      if (nextDispatchTimer <= 0) {
        const offer = generateTaxiOffers(engine.state.x, engine.state.z, 1, 'dispatch', offerSeq++)[0]
        if (offer) {
          incomingDispatch.value = offer
          dispatchCountdown.value = 14
        }
        nextDispatchTimer = 16
      }
    }
  }

  // 载客或赶去接人途中（车在行驶时）随机触发途中互动/突发路况（每单最多 2 次）
  if (orderStage.value !== 'idle' && engine.speedKmh >= 18 && !activeEvent.value && randomEventsTriggeredThisTrip < 2) {
    nextRandomEventTimer -= frameDt
    if (nextRandomEventTimer <= 0) {
      randomEventsTriggeredThisTrip++
      nextRandomEventTimer = 24 + Math.random() * 14
      triggerRandomTripEvent()
    }
  }

  scene3d.value?.render(
    engine,
    cameraMode.value,
    controls.brake || controls.handbrake || engine.regenBrakingLights,
    showHitbox.value,
    frameDt,
  )
  syncHud()
  frame = requestAnimationFrame(tick)
}

function toggleLoop(frozen: boolean) {
  cancelAnimationFrame(frame)
  releaseAll()
  if (!frozen) {
    lastTime = performance.now()
    frame = requestAnimationFrame(tick)
  }
}

let resizeObserver: ResizeObserver | null = null

watch(paused, toggleLoop)

onMounted(() => {
  const canvas = canvasRef.value!
  const container = stageBoxRef.value!
  const renderer = new GuangzhouScene3D(canvas, engine, props.slot)
  scene3d.value = renderer
  const rect = container.getBoundingClientRect()
  renderer.resize(rect.width, rect.height)
  renderer.render(engine, cameraMode.value, false, showHitbox.value, 0.016)
  syncHud()

  resizeObserver = new ResizeObserver(([entry]) => {
    const { width, height } = entry.contentRect
    renderer.resize(width, height)
  })
  resizeObserver.observe(container)

  window.addEventListener('keydown', handleKey)
  window.addEventListener('keyup', handleKey)
  window.addEventListener('focus', focusChanged)
  window.addEventListener('blur', focusChanged)
  document.addEventListener('visibilitychange', focusChanged)
  toggleLoop(paused.value)
})

onUnmounted(() => {
  toggleLoop(true)
  resizeObserver?.disconnect()
  scene3d.value?.dispose()
  scene3d.value = null
  window.removeEventListener('keydown', handleKey)
  window.removeEventListener('keyup', handleKey)
  window.removeEventListener('focus', focusChanged)
  window.removeEventListener('blur', focusChanged)
  document.removeEventListener('visibilitychange', focusChanged)
})
</script>

<template>
  <div ref='stageBoxRef' class='gta-stage'>
    <canvas ref='canvasRef' class='gta-canvas'/>

    <!-- 左上角：极简动态提示条 -->
    <div class='gta-toast' :class='{ alert: hud.impactFlash || hud.warning }' role='status' aria-live='polite'>
      <span>{{ promptText }}</span>
      <span class='gta-keys'><kbd>P</kbd>接单 <kbd>K</kbd>回收 <kbd>V</kbd>视角 <kbd>N</kbd>地图 <kbd>C</kbd>碰撞</span>
    </div>

    <!-- 左上展开：3D 碰撞、空间哈希与车道断面监视器（按 C 开启） -->
    <section v-if='showHitbox' class='gta-debug' aria-label='3D 碰撞测试'>
      <div class='gta-debug-head'>
        <strong>3D 碰撞测试 · Chunk({{ hud.chunkX }},{{ hud.chunkZ }})</strong>
        <span class='gta-badge' :class='statusClass'>{{ statusText }}</span>
      </div>
      <div class='gta-debug-body'>
        <div>当前车道：<b>{{ LANE_ZONE_LABEL[hud.laneZone] }}</b></div>
        <div>道路等级：{{ hud.roadGrade ? ROAD_GRADE_LABEL[hud.roadGrade] : '非道路区域' }}</div>
        <div>动能回收：<b>{{ REGEN_CONFIG[hud.regenLevel].label }}</b> ｜ 电量 {{ Math.round(hud.batteryPct) }}%</div>
        <div>空间哈希检索 {{ hud.nearbyStatics }} 静态体 ｜ 车流 {{ hud.movingCount }} / 停靠 {{ hud.parkedCount }} / 行人 {{ hud.pedCount }}</div>
        <div v-if='latestAccident'>
          最近：<b>{{ ZONE_LABEL[latestAccident.zone] }}</b> · {{ latestAccident.label }} · {{ latestAccident.impactSpeed }} km/h（{{ SEVERITY_LABEL[latestAccident.severity] }}）
        </div>
      </div>
      <div class='gta-debug-actions'>
        <button type='button' :disabled='locked' @click='rerollScenarios'><RefreshCw :size='13'/>重抽车流</button>
        <button type='button' :disabled='locked' @click='resetCar'><Compass :size='13'/>回正车道</button>
        <button type='button' @click='triggerRandomTripEvent()'>测随机路况</button>
        <button v-if='hud.accidents.length' type='button' @click='clearAccidents'>清空</button>
      </div>
    </section>

    <!-- 右上角：五星服务评分 + 荧光绿描边金额 + 轻视角/碰撞工具 -->
    <div class='gta-top-right'>
      <div class='gta-stars' :aria-label='`服务评分 ${hud.stars} 星`'>
        <Star v-for='i in 5' :key='i' :size='19' :class='{ lit: i <= hud.stars }' fill='currentColor'/>
      </div>
      <button type='button' class='gta-money' title='点击查看收支账本' @click='emit("ledger")'>
        ¥{{ String(cash + shiftIncome).padStart(5, '0') }}
      </button>
      <div class='gta-slot'>{{ week[day] }} · {{ slots[slot] }} ｜ 本班 {{ completedOrders.length }} 单</div>
      <div class='gta-mini-controls'>
        <button type='button' :title='`切换视角 (V)：${cameraLabel}`' @click='cycleCamera'>
          <Eye :size='15'/>{{ cameraLabel }}
        </button>
        <button type='button' :class='{ active: showHitbox }' title='3D 碰撞与车道调试 (C)' @click='showHitbox = !showHitbox'>
          <ShieldAlert :size='15'/>碰撞
        </button>
        <button type='button' title='复位车道 (R)' aria-label='复位车道' @click='resetCar'>
          <RotateCcw :size='15'/>
        </button>
        <button type='button' title='暂停 (Esc)' aria-label='暂停' @click='emit("pause")'>
          <Pause :size='15'/>
        </button>
      </div>
    </div>

    <!-- 到站停稳确认按钮（接乘客上车 / 到达终点下客） -->
    <div v-if='hud.parked && !activeEvent' class='gta-arrive-bar'>
      <button type='button' class='gta-arrive-btn' :disabled='paused' @click='arriveAction'>
        <CircleParking :size='22'/>{{ orderStage === 'to_pickup' ? `接 ${currentOrder?.passengerName} 上车 (Enter)` : '到达终点下客结算 (Enter)' }}
      </button>
    </div>

    <!-- 左下角：宽幅深色 GPS 跟随雷达 + 沿路折线 + 三色细状态条 -->
    <div class='gta-radar-wrap'>
      <div class='gta-radar'>
        <svg :viewBox='radarViewBox'>
          <rect x='-1800' y='-1400' width='3600' height='2800' fill='#1c1f27'/>
          <rect x='-1800' :y='RIVER_MIN_Z' width='3600' :height='RIVER_MAX_Z - RIVER_MIN_Z' fill='#214257'/>
          <g stroke-linecap='round'>
            <line v-for='r in ROADS' :key='`rb-${r.id}`'
              :x1='r.axis === "x" ? r.start : r.coord' :y1='r.axis === "x" ? r.coord : r.start'
              :x2='r.axis === "x" ? r.end : r.coord' :y2='r.axis === "x" ? r.coord : r.end'
              :stroke-width='r.width * 0.72' :stroke='r.grade === "D" ? "#9e8a54" : r.hasBikeLane ? "#2b7a6b" : "#3f4654"'/>
            <line v-for='r in ROADS' :key='r.id'
              :x1='r.axis === "x" ? r.start : r.coord' :y1='r.axis === "x" ? r.coord : r.start'
              :x2='r.axis === "x" ? r.end : r.coord' :y2='r.axis === "x" ? r.coord : r.end'
              :stroke-width='r.hasBikeLane ? r.width * 0.48 : r.width * 0.56' :stroke='r.grade === "D" ? "#b8a369" : r.bridge ? "#667487" : "#495160"'/>
          </g>
          <polyline v-if='hud.routePolyline' :points='hud.routePolyline' fill='none' stroke='#c76bff' stroke-width='6.5' stroke-linejoin='round' stroke-linecap='round' opacity='.94'/>
          <circle v-for='sig in hud.signalDots' :key='sig.id' :cx='sig.x' :cy='sig.z' r='7.2' :fill='sig.color' stroke='#101218' stroke-width='1.8'/>
          <circle v-for='d in hud.miniDots' :key='d.id' :cx='d.x' :cy='d.z' :r='d.r' :fill='d.color'/>
          <circle v-if='hud.hasTarget' :cx='hud.targetX' :cy='hud.targetZ' r='14' fill='#f2b632' fill-opacity='.35' stroke='#f2b632' stroke-width='3.5'/>
          <g :transform='`translate(${hud.playerX} ${hud.playerZ}) rotate(${(-hud.playerYaw * 180) / Math.PI + 180})`'>
            <polygon points='0,-17 11,12 0,5 -11,12' fill='#ffffff' stroke='#101218' stroke-width='3'/>
          </g>
        </svg>
        <div class='gta-dist'>
          <ArrowUp :size='13' :style='{ transform: `rotate(${hud.relativeBearingDeg}deg)` }'/>
          <span>{{ distanceText }}</span>
        </div>
      </div>
      <div class='gta-bars'>
        <div class='gta-bar'><i class='green' :style='{ width: `${hud.comfort}%` }'/></div>
        <div class='gta-bar'><i class='blue' :style='{ width: `${Math.min(100, (hud.speedKmh / 80) * 100)}%` }'/></div>
        <div class='gta-bar'><i class='gold' :style='{ width: `${hud.batteryPct}%` }'/></div>
      </div>
    </div>

    <!-- 右下角上方：速度表 + 动能回收与电量状态 + 斜体地名水印 -->
    <div class='gta-bottom-right above-dock'>
      <div class='gta-speed-readout'>
        <span class='gta-regen-pill' :class='{ charging: hud.regenActive }'>
          <BatteryCharging :size='13'/>
          {{ Math.round(hud.batteryPct) }}% · 回收{{ REGEN_CONFIG[hud.regenLevel].short }}{{ hud.regenActive ? ' +电' : '' }}
        </span>
        <span class='gta-gear' :class='hud.gear.toLowerCase()'>{{ hud.gear }}</span>
        <strong>{{ hud.speedKmh }}</strong>
        <small>KM/H</small>
      </div>
      <div class='gta-district'>{{ hud.districtName }}</div>
      <div class='gta-street'>{{ hud.roadName }}</div>
    </div>

    <!-- 右下角共用「上 Logo 下文字」快捷菜单栏 -->
    <CornerDock :items='dockItems' @select='handleDockSelect'/>

    <!-- 系统派单播报 / 6 大行驶突发事件 / 车内乘客互动 / 好评差评回执 -->
    <TaxiEventModal
      :incoming-dispatch='incomingDispatch'
      :dispatch-countdown='Math.ceil(dispatchCountdown)'
      :active-event='activeEvent'
      :latest-review='latestReview'
      @accept-dispatch='acceptDispatch'
      @skip-dispatch='skipDispatch'
      @choose-option='handleEventChoice'
      @dismiss-review='latestReview = null'
    />

    <!-- 共用虚拟 iPhone 手机端（接单大厅 / 当前行程 / 我的） -->
    <TaxiPhone
      v-if='phoneOpen'
      :clock-text='clockText'
      :battery-pct='hud.batteryPct'
      :regen-level='hud.regenLevel'
      :active-tab='phoneTab'
      :listening='listening'
      :order-stage='orderStage'
      :current-order='currentOrder'
      :hall-offers='hallOffers'
      :completed-orders='completedOrders'
      :shift-income='shiftIncome'
      :shift-penalties='shiftPenalties'
      :violation-count='violationCount'
      :accident-count='accidentCount'
      :comfort='hud.comfort'
      :distance-text='distanceText'
      :busy='locked'
      @update:active-tab='t => phoneTab = t'
      @close='phoneOpen = false'
      @toggle-listening='listening = !listening'
      @refresh-hall='refreshHall'
      @grab-order='grabOrder'
      @remind-seatbelt='remindSeatbeltNow'
      @set-regen='setRegen'
      @trigger-random-event='triggerRandomTripEvent()'
      @finish-shift='finishShift'
      @open-ledger='phoneOpen = false; emit("ledger")'
    />

    <!-- N 键：电脑端可滚轮缩放、拖拽、按 POI 筛选的广州 3.2km × 2.4km 全城开放地图 -->
    <div v-if='showMap' class='gta-map-overlay' role='dialog' aria-label='广州开放城市全城地图' @click.self='showMap = false'>
      <div class='gta-map-card'>
        <div class='gta-map-head'>
          <div>
            <strong>广州 · 珠江两岸半写实开放城市（3.2km × 2.4km · 八大片区 · 三座跨江桥）</strong>
            <span>当前位置：{{ hud.districtName }} · {{ hud.roadName }} ｜ 沿路距目的地 {{ distanceText }} ｜ 滚轮缩放 · 鼠标拖拽</span>
          </div>
          <div class='gta-map-head-btns'>
            <button type='button' class='gta-map-tool' title='缩小' @click='zoomMap(-0.4)'><ZoomOut :size='15'/></button>
            <button type='button' class='gta-map-tool' title='重置视野' @click='resetMapView'>{{ Math.round(mapZoom * 100) }}%</button>
            <button type='button' class='gta-map-tool' title='放大' @click='zoomMap(0.4)'><ZoomIn :size='15'/></button>
            <button type='button' class='gta-map-close' title='关闭地图 (N / Esc)' @click='showMap = false'>
              <X :size='17'/>返回驾驶
            </button>
          </div>
        </div>

        <div class='gta-map-filters'>
          <button type='button' :class='{ active: mapFilter === "all" }' @click='mapFilter = "all"'>全部点位 ({{ POIS.length }})</button>
          <button type='button' :class='{ active: mapFilter === "shop" }' @click='mapFilter = "shop"'>住处与商铺</button>
          <button type='button' :class='{ active: mapFilter === "dropoff" }' @click='mapFilter = "dropoff"'>交付楼栋/柜</button>
          <button type='button' :class='{ active: mapFilter === "service" }' @click='mapFilter = "service"'>换电/维修/门岗</button>
          <button type='button' :class='{ active: mapFilter === "bike" }' @click='mapFilter = "bike"'>高亮非机动车道与微巷</button>
        </div>

        <svg class='gta-map-svg' :viewBox='mapViewBox'
          @wheel.prevent='onMapWheel'
          @pointerdown='onMapPointerDown'
          @pointermove='onMapPointerMove'
          @pointerup='onMapPointerUp'
          @pointercancel='onMapPointerUp'>
          <rect x='-1750' y='-1350' width='3500' height='2700' fill='#141821'/>
          <rect x='-1750' :y='RIVER_MIN_Z' width='3500' :height='RIVER_MAX_Z - RIVER_MIN_Z' fill='#1d4057'/>
          <text x='250' y='300' fill='#5c93b0' font-size='64' font-style='italic' font-weight='700' text-anchor='middle' letter-spacing='48'>珠  江</text>

          <g v-for='b in CITY_BLOCKS' :key='b.id'>
            <rect :x='b.minX' :y='b.minZ' :width='b.maxX - b.minX' :height='b.maxZ - b.minZ' rx='8'
              :fill='b.district === "cbd" ? "#242c3e" : b.district === "park" ? "#1e3a32" : b.district === "village" ? "#302d2a" : b.district === "haizhu" ? "#2b2836" : "#332c28"'
              stroke='rgba(255,255,255,0.1)' stroke-width='2.5'/>
            <text :x='(b.minX + b.maxX) / 2' :y='(b.minZ + b.maxZ) / 2 + 8'
              fill='rgba(232,238,248,0.62)' font-size='26' font-weight='700' text-anchor='middle'>
              {{ b.name }}
            </text>
          </g>

          <g stroke-linecap='round'>
            <line v-for='r in ROADS' :key='`mb-${r.id}`'
              :x1='r.axis === "x" ? r.start : r.coord' :y1='r.axis === "x" ? r.coord : r.start'
              :x2='r.axis === "x" ? r.end : r.coord' :y2='r.axis === "x" ? r.coord : r.end'
              :stroke-width='r.grade === "D" ? 16 : r.width * 1.15'
              :stroke='r.grade === "D" ? "#e0b84c" : r.hasBikeLane ? (mapFilter === "bike" ? "#35d4b2" : "#2b8071") : "#3c4352"'
              :stroke-dasharray='r.grade === "D" ? "18 12" : undefined'/>
            <line v-for='r in ROADS' :key='`m-${r.id}`'
              :x1='r.axis === "x" ? r.start : r.coord' :y1='r.axis === "x" ? r.coord : r.start'
              :x2='r.axis === "x" ? r.end : r.coord' :y2='r.axis === "x" ? r.coord : r.end'
              :stroke-width='r.grade === "D" ? 8 : r.hasBikeLane ? r.width * 0.64 : r.width * 0.84'
              :stroke='r.grade === "D" ? "#f2cf6d" : r.bridge ? "#69798e" : "#404859"'/>
          </g>

          <g fill='#cad5e8' font-size='26' font-weight='700' text-anchor='middle'>
            <text x='80' y='-1012'>黄埔大道</text>
            <text x='80' y='-612'>天河路</text>
            <text x='80' y='-232'>花城大道</text>
            <text x='80' y='128'>临江大道</text>
            <text x='80' y='448'>阅江西路</text>
            <text x='80' y='1028'>新港中路</text>
            <text :x='HAIZHU_BRIDGE_X' y='292' fill='#ffe9a8'>海珠桥</text>
            <text :x='GUANGZHOU_BRIDGE_X' y='292' fill='#ffe9a8'>广州大桥</text>
            <text :x='LIEDE_BRIDGE_X' y='292' fill='#ffe9a8'>猎德大桥</text>
            <text x='1040' y='-430' fill='#ffe08a' font-size='22'>石牌东微巷(电)</text>
            <text x='-1150' y='-430' fill='#ffe08a' font-size='22'>西关里弄(电)</text>
            <text x='-500' y='730' fill='#ffe08a' font-size='22'>客村微巷(电)</text>
          </g>

          <polyline v-if='hud.routePolyline' :points='hud.routePolyline' fill='none' stroke='#d27aff' stroke-width='13' stroke-linejoin='round' stroke-linecap='round' opacity='.92'/>
          <circle v-for='sig in hud.signalDots' :key='`ms-${sig.id}`' :cx='sig.x' :cy='sig.z' r='16' :fill='sig.color' stroke='#101218' stroke-width='4'/>

          <g v-for='poi in visiblePois' :key='`mp-${poi.id}`' :transform='`translate(${poi.parkX} ${poi.parkZ})`'>
            <rect x='-15' y='-15' width='30' height='30' rx='6'
              :fill='poi.kind === "home" ? "#34e89e" : poi.kind === "charger" ? "#26c97f" : poi.kind === "shop" ? "#ff9f43" : poi.kind === "repair" ? "#4ca8ff" : poi.kind === "guard" ? "#ff5c72" : "#ffd457"'
              stroke='#101218' stroke-width='4'/>
            <text y='-22' fill='#f2f6ff' font-size='22' font-weight='700' text-anchor='middle'>{{ poi.name }}</text>
          </g>

          <circle v-for='d in hud.miniDots' :key='`md-${d.id}`' :cx='d.x' :cy='d.z' :r='d.r * 2.1' :fill='d.color' opacity='.85'/>
          <circle v-if='hud.hasTarget' :cx='hud.targetX' :cy='hud.targetZ' r='36' fill='#ffd457' fill-opacity='.24' stroke='#ffd457' stroke-width='7'/>

          <g :transform='`translate(${hud.playerX} ${hud.playerZ}) rotate(${(-hud.playerYaw * 180) / Math.PI + 180})`'>
            <polygon points='0,-44 28,30 0,14 -28,30' fill='#54ffa8' stroke='#0e1118' stroke-width='6'/>
          </g>
        </svg>

        <div class='gta-map-legend'>
          <span><i style='background:#54ffa8'/>我的 Aion Y</span>
          <span><i style='background:#2b8071'/>A/B级含非机动车道</span>
          <span><i style='background:#e0b84c'/>D级仅限电动车微巷</span>
          <span><i style='background:#ff9f43'/>商铺 / 201住处</span>
          <span><i style='background:#26c97f'/>换电站</span>
          <span><i style='background:#ffd457'/>交付楼栋/柜</span>
          <span><i style='background:#ff6680'/>流式车流 ({{ hud.movingCount }})</span>
          <span><i style='background:#c7b8d6'/>路边停靠 ({{ hud.parkedCount }})</span>
          <span class='gta-map-tip'>按 N 或 Esc 返回驾驶</span>
        </div>
      </div>
    </div>
  </div>
</template>
