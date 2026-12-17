<script setup lang='ts'>
import { computed, onMounted, onUnmounted, reactive, ref, shallowRef, watch } from 'vue'
import {
  AlertTriangle, ArrowLeft, ArrowRight, ArrowUp, BatteryCharging, Camera, CheckCircle2,
  CircleParking, ClipboardList, CloudRain, Compass, Eye, Flame, Gauge, Map as MapIcon, MapPin, Menu,
  MessageSquare, Pause, RefreshCw, RotateCcw, ShieldAlert, Star, Sun, User, UserCheck, X, Zap,
  ZoomIn, ZoomOut,
} from 'lucide-vue-next'
import { slots, TEMP_DISABLE_PLAY_RESTRICTIONS, week } from '../../shared/game'
import type { Game } from '../../shared/game'
import { LANE_ZONE_LABEL, ROAD_GRADE_LABEL } from '../../shared/gzMap'
import type { LaneZone, RoadGrade } from '../../shared/gzMap'
import {
  buildTaxiEvent,
  CAMERA_PENALTIES,
  DRIVER_LICENSE_MAX_POINTS,
  GZ_TRAFFIC_CAMERAS,
  REGEN_CONFIG,
  REGEN_ORDER,
  resolveTaxiStopGeometry,
  taxiVehicleSpec,
} from '../../shared/taxi'
import type {
  DriverLicenseState,
  RegenLevel,
  TaxiEventKind,
  TaxiEventOption,
  TaxiEventPrompt,
  TaxiOrderStage,
  TaxiReview,
  TaxiRideOrder,
  TaxiStopGeometry,
} from '../../shared/taxi'
import { STEER_PRESETS, useDriveSettings } from '../driveSettings'
import { useKeybindings } from '../keybindings'
import CornerDock from '../shared-ui/CornerDock.vue'
import type { DockItem } from '../shared-ui/CornerDock.vue'
import DriveNoticeWindow from '../shared-ui/DriveNoticeWindow.vue'
import { SEVERITY_LABEL, ZONE_LABEL } from './collision3d'
import type { AccidentRecord, ForwardWarning } from './collision3d'
import { DriveEngine3D } from './physics3d'
import type { DriveControls, NearbyCameraHint, UpcomingSignalHint, WeatherMode } from './physics3d'
import { ScenarioDirector } from './scenarioDirector'
import type { RealScenarioKind } from './scenarioDirector'
import { GuangzhouScene3D } from './scene3d'
import type { CameraMode } from './scene3d'
import TaxiEventModal from './TaxiEventModal.vue'
import TaxiPhone from './TaxiPhone.vue'
import type { ScreenMarkerProjection } from './taxiVisuals'
import { generateGuangzhouScenarios } from './traffic3d'
import { useTaxi } from './useTaxi'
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

const props = defineProps<{
  game: Game
  locked: boolean
  applyGame: (next: Game) => void
}>()

const emit = defineEmits<{ ledger: []; pause: [] }>()

const gameRef = shallowRef<Game | undefined>(props.game)
watch(() => props.game, next => { gameRef.value = next })

const { pending: taxiPending, lastError: taxiError, sendTaxi } = useTaxi(gameRef, props.applyGame)
const { bindings, formatKeyCode } = useKeybindings()
const { settings: driveSettings, setSteerSensitivity, setSteerReturnSpeed, applyPreset } = useDriveSettings()

const shift = computed(() => props.game.taxi!)
const license = computed<DriverLicenseState>(() => props.game.driverLicense ?? {
  points: DRIVER_LICENSE_MAX_POINTS,
  suspendedUntilDay: null,
  records: [],
})
const licenseSuspendDaysLeft = computed(() => {
  if (TEMP_DISABLE_PLAY_RESTRICTIONS) return 0
  if (license.value.suspendedUntilDay === null) return 0
  return Math.max(0, license.value.suspendedUntilDay - props.game.day)
})
const vehicleSpec = computed(() => taxiVehicleSpec(shift.value?.equippedCarId))

const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches
const initialOrder = resolveGzOrder('pickup')
const staticColliders = buildStaticColliders()

function makeInitialEntities(avoidExtra?: { x: number; z: number; radius: number }) {
  const sx = shift.value?.carX ?? initialOrder.startX
  const sz = shift.value?.carZ ?? initialOrder.startZ
  const avoid = [
    { x: sx, z: sz, radius: 32 },
    { x: initialOrder.targetX, z: initialOrder.targetZ, radius: 24 },
  ]
  if (avoidExtra) avoid.push(avoidExtra)
  return generateGuangzhouScenarios(props.game.slot, avoid)
}

const engine = new DriveEngine3D(initialOrder, false, reduced, staticColliders, makeInitialEntities())
if (shift.value) {
  engine.restoreVehicle({
    x: shift.value.carX,
    z: shift.value.carZ,
    yaw: shift.value.carYaw,
    batteryPct: shift.value.batteryPct,
    regenLevel: shift.value.regenLevel,
  })
}

const canvasRef = ref<HTMLCanvasElement>()
const radarCanvasRef = ref<HTMLCanvasElement>()
const stageBoxRef = ref<HTMLDivElement>()
const scene3d = shallowRef<GuangzhouScene3D | null>(null)
const eventModalRef = ref<InstanceType<typeof TaxiEventModal> | null>(null)
// 小地图旋转模式：默认车头朝上（Heading-Up），贴合真实车载导航体验，可一键切换正北朝上
const radarHeadingUp = ref(true)
let lastRadarDrawMs = 0

const cameraMode = ref<CameraMode>('third')
const weatherMode = ref<WeatherMode>('clear')
const showHitbox = ref(false)
const showSteerPanel = ref(false)
const showMap = ref(false)
const phoneOpen = ref(false)
const phoneTab = ref<'hall' | 'trip' | 'mine'>('hall')
const inactive = ref(false)

// === 真实 3D 物理场景导演（彻底用真实 NPC 车辆/行人替代凭空选择题） ===
const director = new ScenarioDirector(entities => {
  scene3d.value?.syncDynamicEntities(entities)
})

// === 电子监控抓拍闪光与违章罚单横幅 + 非阻塞乘客语音快捷条 ===
const cameraFlash = ref(false)
const cameraTicketBanner = ref<{ title: string; detail: string; points: number; fine: number; remaining: number; suspended: boolean } | null>(null)
const quickPassengerCue = ref<{ kind: 'ac_yes' | 'rush_safe'; speaker: string; text: string; actionLabel: string } | null>(null)
let cameraBannerTimer = 0
let quickCueTimer = 0
let nextQuickCueTimer = 26

// === 本地短演出状态（乘客步行上车 / 下车动画）+ 弹窗状态 ===
const localAnim = ref<'none' | 'boarding' | 'alighting'>('none')
const animProgress = ref(0)
const activeEvent = ref<TaxiEventPrompt | null>(null)
const latestReview = ref<{ order: TaxiRideOrder; review: TaxiReview } | null>(null)
const verifyError = ref('')
const DISPATCH_SECONDS = 15
let dispatchRemaining = shift.value?.pendingDispatch ? DISPATCH_SECONDS : 0
const dispatchCountdown = ref(dispatchRemaining)
let dispatchRetryAt = 0

let pendingDropoffOrder: TaxiRideOrder | null = null
let pendingAlightAfterLostItem = false
let alightingFinalized = false
let nextDispatchTimer = 4.0
let dispatchRequestInFlight = false
let nextRandomEventTimer = 18
let randomEventsTriggeredThisTrip = 0
let reviewDismissTimer = 0
let vehicleSyncTimer = 0

/** 综合服务端权威阶段与本地上下车动画，得出当前统一视觉/逻辑阶段 */
const effectiveStage = computed<TaxiOrderStage>(() => {
  if (localAnim.value === 'boarding') return 'boarding'
  if (localAnim.value === 'alighting') return 'alighting'
  return shift.value?.stage ?? 'idle'
})

const currentOrder = computed<TaxiRideOrder | null>(() => shift.value?.currentOrder ?? null)
const incomingDispatch = computed<TaxiRideOrder | null>(() => shift.value?.pendingDispatch ?? null)
const listening = computed(() => shift.value?.listening ?? true)
const hallOffers = computed(() => shift.value?.hallOffers ?? [])
const completedOrders = computed(() => shift.value?.completedOrders ?? [])

/** 当前阶段对应的停靠泊位与乘客站立几何信息（上车点或下客点） */
const activeStop = computed<TaxiStopGeometry | null>(() => {
  const ord = currentOrder.value ?? pendingDropoffOrder
  if (!ord) return null
  const st = effectiveStage.value
  if (st === 'to_pickup' || st === 'boarding' || st === 'verify_tail') {
    return resolveTaxiStopGeometry(ord.pickupPoiId)
  }
  if (st === 'to_dropoff' || st === 'alighting') {
    return resolveTaxiStopGeometry(ord.dropoffPoiId)
  }
  return null
})

/** 仅当已通过上车动画且服务端处于 verify_tail 时弹出手机尾号核验窗 */
const verifyOrder = computed<TaxiRideOrder | null>(() => {
  if (localAnim.value !== 'none') return null
  if (shift.value?.stage === 'verify_tail' && shift.value.currentOrder) {
    return shift.value.currentOrder
  }
  return null
})

// 同步服务端阶段到物理引擎目标点与驻车锁定
function syncEngineTargetFromShift() {
  const s = shift.value
  if (!s) return
  const lockCar = localAnim.value !== 'none' || s.stage === 'verify_tail'
  engine.setHoldBrake(lockCar)

  if (s.stage === 'to_pickup' && s.currentOrder) {
    const stop = resolveTaxiStopGeometry(s.currentOrder.pickupPoiId)
    engine.setMissionTarget({
      active: true,
      carrying: false,
      destinationName: stop.poiName,
      task: `接${s.currentOrder.passengerName}`,
      finishLabel: `停稳接 ${s.currentOrder.passengerName} 上车`,
      passenger: s.currentOrder.passengerName,
      passengerNote: s.currentOrder.note,
      targetX: stop.parkX,
      targetZ: stop.parkZ,
      targetRadius: stop.parkRadius,
    })
  } else if (s.stage === 'to_dropoff' && s.currentOrder) {
    const stop = resolveTaxiStopGeometry(s.currentOrder.dropoffPoiId)
    engine.setMissionTarget({
      active: true,
      carrying: true,
      destinationName: stop.poiName,
      task: `送${s.currentOrder.passengerName}`,
      finishLabel: '到达下客停靠区结算',
      passenger: s.currentOrder.passengerName,
      passengerNote: s.currentOrder.note,
      targetX: stop.parkX,
      targetZ: stop.parkZ,
      targetRadius: stop.parkRadius,
    })
  } else if (s.stage === 'idle' && localAnim.value === 'none') {
    engine.setMissionTarget({ active: false, carrying: false })
  }
}

// 初始化阶段先同步一次物理引擎目标点，避免 watch immediate 在 hud 声明前调用 syncHud()
syncEngineTargetFromShift()

watch(
  () => [shift.value?.stage, shift.value?.currentOrder?.id, localAnim.value] as const,
  () => {
    syncEngineTargetFromShift()
    syncHud()
  },
)

watch(incomingDispatch, (next, prev) => {
  if (next?.id === prev?.id) return
  dispatchRetryAt = 0
  dispatchRemaining = next ? DISPATCH_SECONDS : 0
  dispatchCountdown.value = dispatchRemaining
})

// 打开大地图、虚拟手机、尾号核验或突发事件卡片时暂停驾驶物理；上下车演出期间保持 3D 渲染运行
const paused = computed(() =>
  props.locked || showMap.value || phoneOpen.value || !!activeEvent.value || !!verifyOrder.value || inactive.value,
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
  turnSignal: 'none' as 'none' | 'left' | 'right',
  hazardOn: false,
  blinkOn: false,
  boosting: false,
  stars: 5,
  districtName: engine.districtName,
  roadName: engine.roadName,
  roadGrade: engine.roadGrade as RoadGrade | null,
  hasBikeLane: engine.roadHasBikeLane,
  laneZone: engine.laneZone as LaneZone,
  chunkX: engine.chunkCoord.cx,
  chunkZ: engine.chunkCoord.cz,
  nearbyStatics: 0,
  hotSwapText: '',
  hasTarget: engine.hasActiveTarget,
  targetX: engine.order.targetX,
  targetZ: engine.order.targetZ,
  passengerX: 0,
  passengerZ: 0,
  hasPassengerMarker: false,
  distance: engine.roadRoute.distanceMeters,
  directDistance: 0,
  routePolyline: '',
  inside: false,
  parked: false,
  stopProgress: 0,
  impactFlash: false,
  feedback: '',
  directorBanner: '',
  nearbyCamera: null as NearbyCameraHint | null,
  upcomingSignal: null as UpcomingSignalHint | null,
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
  paxScreen: { visible: false, clamped: false, x: 0, y: 0, edgeAngleDeg: 0, distanceM: 0 } as ScreenMarkerProjection,
  stopScreen: { visible: false, clamped: false, x: 0, y: 0, edgeAngleDeg: 0, distanceM: 0 } as ScreenMarkerProjection,
})

const controls = reactive<DriveControls>({
  gas: false,
  brake: false,
  left: false,
  right: false,
  handbrake: false,
  boost: false,
})

type ControlKey = keyof DriveControls
const activeInputs: Record<ControlKey, Set<string>> = {
  gas: new Set(),
  brake: new Set(),
  left: new Set(),
  right: new Set(),
  handbrake: new Set(),
  boost: new Set(),
}

// 轻量原生 WebAudio 转向灯/双闪“哒-嗒”继电器音效（无外部资源，自动适配浏览器静音策略）
let audioCtx: AudioContext | null = null
let lastBlinkPhase = -1
function playRelayTick(high: boolean) {
  try {
    if (!audioCtx) {
      const Ctx = window.AudioContext || (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext
      if (!Ctx) return
      audioCtx = new Ctx()
    }
    if (audioCtx.state === 'suspended') void audioCtx.resume()
    const now = audioCtx.currentTime
    const osc = audioCtx.createOscillator()
    const gain = audioCtx.createGain()
    osc.type = 'triangle'
    osc.frequency.setValueAtTime(high ? 980 : 690, now)
    gain.gain.setValueAtTime(0.045, now)
    gain.gain.exponentialRampToValueAtTime(0.001, now + 0.032)
    osc.connect(gain)
    gain.connect(audioCtx.destination)
    osc.start(now)
    osc.stop(now + 0.035)
  } catch {
    // 忽略浏览器音频上下文限制
  }
}

function toggleLeftSignal() {
  if (paused.value || localAnim.value !== 'none') return
  engine.toggleTurnSignal('left')
  syncHud()
}

function toggleRightSignal() {
  if (paused.value || localAnim.value !== 'none') return
  engine.toggleTurnSignal('right')
  syncHud()
}

function toggleHazardLight() {
  if (paused.value || localAnim.value !== 'none') return
  engine.toggleHazard()
  syncHud()
}

function toggleWeather() {
  weatherMode.value = weatherMode.value === 'clear' ? 'rain' : 'clear'
  engine.setWeather(weatherMode.value)
  scene3d.value?.setWeather(weatherMode.value)
  engine.tell(
    weatherMode.value === 'rain'
      ? '🌧️ 广式雷阵雨突袭！路面湿滑制动距离变长，建议减速并视情况开启双闪 (F)'
      : '☀️ 雨过天晴，羊城路面恢复干燥抓地力',
    3.4,
  )
}

function setControl(key: ControlKey, source: string, down: boolean) {
  if (down && !paused.value && localAnim.value === 'none') activeInputs[key].add(source)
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
  const baseH = [8, 12, 18][props.game.slot] ?? 8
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
  if (verifyOrder.value || localAnim.value !== 'none') return
  phoneTab.value = tab
  phoneOpen.value = true
}

async function toggleListening() {
  const res = await sendTaxi({
    type: 'toggle_listening',
    listening: !listening.value,
    x: engine.state.x,
    z: engine.state.z,
    yaw: engine.state.yaw,
  })
  if (res.notice) engine.tell(res.notice, 2.6)
}

async function refreshHall() {
  const res = await sendTaxi({
    type: 'refresh_hall',
    x: engine.state.x,
    z: engine.state.z,
  })
  if (res.notice) engine.tell(res.notice, 2.2)
}

async function grabOrder(orderId: string) {
  if (effectiveStage.value !== 'idle' || taxiPending.value) return
  const res = await sendTaxi({
    type: 'grab_order',
    orderId,
    x: engine.state.x,
    z: engine.state.z,
    yaw: engine.state.yaw,
  })
  if (res.ok) {
    phoneOpen.value = false
    randomEventsTriggeredThisTrip = 0
    nextRandomEventTimer = 15 + Math.random() * 10
    if (res.notice) engine.tell(res.notice, 3.6)
  } else if (res.error) {
    engine.tell(res.error, 3.0)
  }
}

async function acceptDispatch() {
  if (!incomingDispatch.value || taxiPending.value) return
  const res = await sendTaxi({
    type: 'accept_dispatch',
    x: engine.state.x,
    z: engine.state.z,
    yaw: engine.state.yaw,
  })
  if (res.ok) {
    phoneOpen.value = false
    randomEventsTriggeredThisTrip = 0
    nextRandomEventTimer = 15 + Math.random() * 10
    if (res.notice) engine.tell(res.notice, 3.6)
  } else if (res.error) {
    engine.tell(res.error, 3.0)
  }
}

async function skipDispatch() {
  if (!incomingDispatch.value) return
  nextDispatchTimer = 14 + Math.random() * 8
  const res = await sendTaxi({ type: 'skip_dispatch' }, { silentBusy: true })
  if (res.notice) engine.tell(res.notice, 2.2)
}

async function cancelPickupOrder() {
  if (effectiveStage.value !== 'to_pickup' || taxiPending.value) return
  const res = await sendTaxi({ type: 'cancel_pickup' })
  if (res.ok) {
    phoneOpen.value = false
    nextDispatchTimer = 8
    if (res.notice) engine.tell(res.notice, 3.0)
  }
}

/** 停稳在上车泊位 -> 服务端确认到点 -> 播乘客走近车门上车动画 -> 自动弹出手机尾号后四位核验 */
async function startPickupBoarding() {
  const ord = currentOrder.value
  if (!ord || effectiveStage.value !== 'to_pickup' || taxiPending.value) return
  releaseAll()
  const res = await sendTaxi({
    type: 'arrive_pickup',
    orderId: ord.id,
    x: engine.state.x,
    z: engine.state.z,
    yaw: engine.state.yaw,
  })
  if (!res.ok) {
    if (res.error) engine.tell(res.error, 3.0)
    return
  }
  verifyError.value = ''
  localAnim.value = 'boarding'
  animProgress.value = 0
  engine.setHoldBrake(true)
  engine.tell(`${ord.passengerName} 看到你靠边停稳，正从路边走来上车…`, 2.6)
}

/** 提交玩家输入的 4 位手机尾号至服务端权威核验 */
async function handleSubmitTailCode(code: string) {
  const ord = verifyOrder.value
  if (!ord || taxiPending.value) return
  verifyError.value = ''
  const res = await sendTaxi({
    type: 'verify_tail',
    orderId: ord.id,
    code,
  })
  if (!res.ok) {
    verifyError.value = res.error || '尾号核验失败，请重新输入。'
    return
  }
  if (res.verifyOk === false) {
    verifyError.value = res.notice || '尾号不一致，请核对乘客后四位数字！'
    return
  }
  verifyError.value = ''
  if (res.notice) engine.tell(res.notice, 2.6)
}

/** 尾号核验通过后，确认是否提醒系安全带并正式发车计费 */
async function handleDepartTrip(remindSeatbelt: boolean) {
  const ord = verifyOrder.value
  if (!ord || !ord.tailVerified || taxiPending.value) return
  const res = await sendTaxi({
    type: 'depart_trip',
    orderId: ord.id,
    remindSeatbelt,
  })
  if (res.ok) {
    randomEventsTriggeredThisTrip = 0
    nextRandomEventTimer = 13 + Math.random() * 10
    engine.setHoldBrake(false)
    if (res.notice) engine.tell(res.notice, 3.6)
  } else if (res.error) {
    verifyError.value = res.error
  }
}

/** 停稳在下客泊位 -> 播乘客下车走向路边挥别动画 -> 偶发遗落物提醒 -> 服务端即时入账结算 */
function triggerDropoffFinish() {
  const ord = currentOrder.value
  if (!ord || effectiveStage.value !== 'to_dropoff' || taxiPending.value) return
  releaseAll()
  pendingDropoffOrder = ord
  alightingFinalized = false
  localAnim.value = 'alighting'
  animProgress.value = 0
  engine.setHoldBrake(true)
  engine.tell(`已靠边停稳，${ord.passengerName} 正在下车走往 ${ord.dropoffName}…`, 2.4)
}

async function finalizeDropoffAfterAlight() {
  const ord = currentOrder.value
  if (!ord) {
    localAnim.value = 'none'
    pendingDropoffOrder = null
    engine.setHoldBrake(false)
    return
  }

  // 35% 概率触发后座遗落物品提醒（仅一次）
  if (!pendingAlightAfterLostItem && !ord.resolvedEvents.includes('lost_item') && Math.random() < 0.35) {
    pendingAlightAfterLostItem = true
    localAnim.value = 'none'
    activeEvent.value = buildTaxiEvent('lost_item', ord, engine.roadName, shift.value.hasDashcam)
    return
  }

  pendingAlightAfterLostItem = false
  const res = await sendTaxi({
    type: 'complete_dropoff',
    orderId: ord.id,
    comfort: Math.floor(engine.state.comfort),
    x: engine.state.x,
    z: engine.state.z,
    yaw: engine.state.yaw,
    batteryPct: engine.state.batteryPct,
    regenLevel: engine.state.regenLevel,
  })
  localAnim.value = 'none'
  pendingDropoffOrder = null
  engine.setHoldBrake(false)

  if (res.ok && res.completedOrder?.review) {
    latestReview.value = { order: res.completedOrder, review: res.completedOrder.review }
    reviewDismissTimer = 7.5
    engine.state.comfort = 100
    nextDispatchTimer = 7 + Math.random() * 6
    if (res.notice) engine.tell(res.notice, 4.0)
  } else if (res.error) {
    engine.tell(res.error, 3.0)
  }
}

function arriveAction() {
  if (!hud.parked || paused.value || localAnim.value !== 'none') return
  if (effectiveStage.value === 'to_pickup') startPickupBoarding()
  else if (effectiveStage.value === 'to_dropoff') triggerDropoffFinish()
}

/** 途中主动补提醒乘客系安全带 */
async function remindSeatbeltNow() {
  const ord = currentOrder.value
  if (!ord || ord.seatbeltReminded || taxiPending.value) return
  const res = await sendTaxi({ type: 'remind_seatbelt', orderId: ord.id })
  if (res.notice) engine.tell(res.notice, 2.8)
}

/** 仅在真实发生碰撞/碰瓷现场时，打开对应的真实事故定责现场面板 */
function openRealAccidentModal(kind: TaxiEventKind) {
  if (activeEvent.value || verifyOrder.value || localAnim.value !== 'none') return
  phoneOpen.value = false
  quickPassengerCue.value = null
  activeEvent.value = buildTaxiEvent(kind, currentOrder.value, engine.roadName, shift.value.hasDashcam)
}

/** 调试面板主动在真实 3D 道路上导演一个物理场景（追尾车/别车/塞车/碰瓷） */
function spawnRealScenarioNow(kind: RealScenarioKind) {
  const out = director.spawnScenario(engine, kind)
  if (out) engine.tell(out.text, 4.0)
  else engine.tell('请先驶上 A/B 级主干道直道再触发真实路况演出', 2.4)
}

/** 边开边一键响应车内乘客语音需求（按 Y 键，不打断驾驶） */
async function respondQuickCue() {
  const cue = quickPassengerCue.value
  if (!cue || taxiPending.value) return
  quickPassengerCue.value = null
  quickCueTimer = 0
  if (cue.kind === 'ac_yes') engine.adjustBattery(-2)
  const res = await sendTaxi({
    type: 'quick_interact',
    kind: cue.kind,
    roadName: engine.roadName,
  })
  if (res.notice) engine.tell(res.notice, 3.2)
}

/** 触发电子监控抓拍白色爆闪 + 服务端权威扣分罚款（12 分扣光停运 7 天） */
async function handleCameraTriggered(ev: { kind: 'red_light' | 'speeding' | 'solid_line'; camera: { id: string; name: string }; roadName: string; detail: string }) {
  cameraFlash.value = true
  window.setTimeout(() => { cameraFlash.value = false }, 360)

  const rule = CAMERA_PENALTIES[ev.kind]
  const res = await sendTaxi({
    type: 'camera_ticket',
    kind: ev.kind,
    cameraId: ev.camera.id,
    roadName: ev.roadName,
    detail: ev.detail,
  })
  const remaining = res.game?.driverLicense?.points ?? Math.max(0, license.value.points - rule.points)
  const suspended = Boolean(res.licenseSuspendedNow || remaining <= 0)
  cameraTicketBanner.value = {
    title: `电子眼抓拍 · ${rule.label}`,
    detail: `${ev.camera.name}：${ev.detail}`,
    points: rule.points,
    fine: rule.fine,
    remaining,
    suspended,
  }
  cameraBannerTimer = suspended ? 12 : 6.5
  if (res.notice) engine.tell(res.notice, 4.5)
}

async function handleEventChoice(opt: TaxiEventOption) {
  const ev = activeEvent.value
  if (!ev || taxiPending.value) return
  activeEvent.value = null

  const res = await sendTaxi({
    type: 'resolve_event',
    eventKind: ev.kind,
    optionId: opt.id,
    roadName: engine.roadName,
  })
  if (opt.comfortDelta !== 0) engine.adjustComfort(opt.comfortDelta)
  if (opt.batteryDelta) engine.adjustBattery(opt.batteryDelta)
  engine.applySpeedAction(opt.speedAction)
  engine.tell(res.notice || opt.outcomeText, 3.6)

  if (ev.kind === 'lost_item' && pendingAlightAfterLostItem) {
    await finalizeDropoffAfterAlight()
  }
  syncHud()
}

async function finishShift() {
  if (taxiPending.value) return
  phoneOpen.value = false
  const res = await sendTaxi({
    type: 'finish_shift',
    comfort: Math.floor(engine.state.comfort),
  })
  if (!res.ok && res.error) {
    engine.tell(res.error, 3.2)
  }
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

// === 四步行程指引条状态 ===
const missionStepIndex = computed(() => {
  const st = effectiveStage.value
  if (st === 'idle') return 0
  if (st === 'to_pickup' || st === 'boarding') return 1
  if (st === 'verify_tail') return 2
  return 3
})

const missionSteps = [
  { key: 'accept', label: '派单接单' },
  { key: 'pickup', label: '靠边接驾' },
  { key: 'verify', label: '尾号核验' },
  { key: 'dropoff', label: '送达结算' },
] as const

// === 右下角共用「上 Logo 下文字」菜单（6 项核心高频功能） ===
const dockItems = computed<DockItem[]>(() => [
  {
    id: 'hall',
    label: '接单大厅',
    icon: ClipboardList,
    badge: effectiveStage.value === 'idle' ? hallOffers.value.length : undefined,
    badgeTone: 'warn',
    active: phoneOpen.value && phoneTab.value === 'hall',
    title: `自主抢单与系统派单大厅 (${formatKeyCode(bindings.rider_phone)})`,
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
    badge: currentOrder.value && effectiveStage.value === 'to_dropoff' && !currentOrder.value.seatbeltReminded ? '!' : undefined,
    badgeTone: 'alert',
    active: phoneOpen.value && phoneTab.value === 'trip',
    title: '提醒安全带、查看乘客特征与触发路况互动',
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
    title: `广州 3.2km 全城可缩放地图 (${formatKeyCode(bindings.drive_citymap)})`,
  },
  {
    id: 'menu',
    label: '主菜单',
    icon: Menu,
    title: '暂停、账本与返回大厅 (Esc)',
  },
])

function handleDockSelect(id: string) {
  if (id === 'hall') openPhone('hall')
  else if (id === 'regen') cycleRegen()
  else if (id === 'passenger') {
    if (currentOrder.value && effectiveStage.value === 'to_dropoff' && !currentOrder.value.seatbeltReminded) {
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

const confirmKeyLabel = computed(() => formatKeyCode(bindings.interact_confirm))

const promptText = computed(() => {
  if (taxiError.value) return taxiError.value
  if (localAnim.value === 'boarding' && currentOrder.value) {
    return `${currentOrder.value.passengerName} 正从路边走向车门上车，请保持驻车…`
  }
  if (localAnim.value === 'alighting' && currentOrder.value) {
    return `${currentOrder.value.passengerName} 已开门下车，正在结算本单车费…`
  }
  if (hud.parked && effectiveStage.value === 'to_pickup' && currentOrder.value) {
    return `已停稳在上车泊位！按 ${confirmKeyLabel.value} 让 ${currentOrder.value.passengerName} 上车`
  }
  if (hud.parked && effectiveStage.value === 'to_dropoff' && currentOrder.value) {
    return `已停稳在终点泊位！按 ${confirmKeyLabel.value} 让 ${currentOrder.value.passengerName} 下客结算`
  }
  if (hud.inside && !hud.parked) {
    return `已驶入${effectiveStage.value === 'to_pickup' ? '上车' : '下客'}停靠泊位，请踩刹车稳稳停住（当前 ${hud.speedKmh} km/h）`
  }
  if (hud.directorBanner) return hud.directorBanner
  if (hud.feedback) return hud.feedback
  if (hud.warning) {
    if (hud.warning.category === 'red_light') return `前方 ${hud.warning.distance}m ${hud.warning.label}，请减速停等`
    if (hud.warning.category === 'pedestrian') return `前方 ${hud.warning.distance}m 有行人，请礼让减速`
    if (hud.warning.category === 'puddle') return `前方 ${hud.warning.distance}m 积水深坑，请减速通过`
    if (hud.warning.category === 'roadwork') return `前方 ${hud.warning.distance}m 占道施工，请变道绕行`
    return `前方 ${hud.warning.distance}m ${hud.warning.label}，注意避让`
  }
  if (effectiveStage.value === 'to_pickup' && currentOrder.value && activeStop.value) {
    return `接驾：驶入【${activeStop.value.curbHint}】，路边挥手的是 ${currentOrder.value.passengerName}（${currentOrder.value.passengerLook.feature}）`
  }
  if (effectiveStage.value === 'to_dropoff' && currentOrder.value && activeStop.value) {
    return `送客：前往【${activeStop.value.curbHint}】${currentOrder.value.seatbeltReminded ? '' : '（未提醒安全带！）'}`
  }
  return listening.value
    ? `空车听单中（${vehicleSpec.value.name}）· 可按 ${formatKeyCode(bindings.rider_phone)} 打开接单大厅自主抢单`
    : `空车巡游中 · 按 ${formatKeyCode(bindings.rider_phone)} 打开「接单大厅」抢单`
})

function toggleRadarOrientation() {
  radarHeadingUp.value = !radarHeadingUp.value
  drawRadarCanvas(true)
}

/**
 * 高清车载导航 Canvas 2D 小地图渲染（约 25Hz 节流重绘，显著降低 SVG DOM diff 开销）：
 * - 完整还原广州八大片区地块纹理、绿化公园、珠江渐变水面与发光堤岸、A/B/C/D 道路分层与桥梁
 * - 支持车头朝上（Heading-Up）与正北朝上两种模式，平滑跟随车辆位置与航向
 * - 绘制发光导航路线、实时红绿灯、测速电子眼、带朝向的动态车流/公交车/路人、泊位脉冲圈与乘客坐标
 */
function drawRadarCanvas(force = false, route?: DriveEngine3D['roadRoute']) {
  const cv = radarCanvasRef.value
  if (!cv) return
  const now = performance.now()
  if (!force && now - lastRadarDrawMs < 38) return
  lastRadarDrawMs = now

  const dpr = Math.min(window.devicePixelRatio || 1, 2)
  const cssW = cv.clientWidth || 276
  const cssH = cv.clientHeight || 176
  const targetW = Math.round(cssW * dpr)
  const targetH = Math.round(cssH * dpr)
  if (cv.width !== targetW || cv.height !== targetH) {
    cv.width = targetW
    cv.height = targetH
  }
  const ctx = cv.getContext('2d')
  if (!ctx) return

  const s = engine.state
  const night = props.game.slot === 2
  const headingUp = radarHeadingUp.value
  // 随车速动态微缩视距（高速看得更远，低速看清泊位与路边乘客）
  const speedRatio = Math.min(1, Math.abs(s.speed) / 22)
  const worldSpan = 300 + speedRatio * 145
  const scale = cssW / worldSpan
  const cx = cssW * 0.5
  // 车头朝上时自车偏下 64%，给前方路况留足导航视野
  const cy = headingUp ? cssH * 0.64 : cssH * 0.52

  ctx.save()
  ctx.scale(dpr, dpr)

  // 1. 深邃车载导航底图背景
  const bgGrad = ctx.createLinearGradient(0, 0, 0, cssH)
  bgGrad.addColorStop(0, night ? '#0a1220' : '#111a28')
  bgGrad.addColorStop(1, night ? '#0d1727' : '#162131')
  ctx.fillStyle = bgGrad
  ctx.fillRect(0, 0, cssW, cssH)

  // 世界坐标 -> 雷达局部坐标变换（世界 +X 东、+Z 南；车头朝向向量 (sin(yaw), cos(yaw))）
  // 车头朝上时需将车头向量 (sin(yaw), cos(yaw)) 旋转至屏幕上方 (0, -1)，同时保持“右转地图左转”（顺时针旋转角 = yaw - PI）
  // 校验：Canvas 2D ctx.rotate(θ) 映射 (x, y) -> (x cosθ - y sinθ, x sinθ + y cosθ)
  // 当 θ = yaw - PI 时：x' = -sin(yaw)cos(yaw) + cos(yaw)sin(yaw) = 0，y' = -sin^2 - cos^2 = -1（正指屏幕上方）
  // 当 yaw = PI/2（向东，+X）时 θ = -PI/2（逆时针 90°）：+X（东/车头）转到上方，+Z（南/车右侧）转到右侧！
  ctx.save()
  ctx.translate(cx, cy)
  if (headingUp) {
    ctx.rotate(s.yaw - Math.PI)
  }
  ctx.scale(scale, scale)
  ctx.translate(-s.x, -s.z)

  // 2. 珠江水面渐变与南北亲水岸线
  const riverGrad = ctx.createLinearGradient(0, RIVER_MIN_Z, 0, RIVER_MAX_Z)
  riverGrad.addColorStop(0, '#133d57')
  riverGrad.addColorStop(0.5, '#195070')
  riverGrad.addColorStop(1, '#123850')
  ctx.fillStyle = riverGrad
  ctx.fillRect(-1800, RIVER_MIN_Z, 3600, RIVER_MAX_Z - RIVER_MIN_Z)
  ctx.strokeStyle = 'rgba(110, 212, 245, 0.36)'
  ctx.lineWidth = 2.4
  ctx.beginPath()
  ctx.moveTo(-1800, RIVER_MIN_Z)
  ctx.lineTo(1800, RIVER_MIN_Z)
  ctx.moveTo(-1800, RIVER_MAX_Z)
  ctx.lineTo(1800, RIVER_MAX_Z)
  ctx.stroke()

  // 3. 八大片区真实城市地块与绿化公园轮廓（带微弱立体描边）
  for (const b of CITY_BLOCKS) {
    if (Math.abs((b.minX + b.maxX) * 0.5 - s.x) > worldSpan * 1.15 && Math.abs((b.minZ + b.maxZ) * 0.5 - s.z) > worldSpan * 1.15) continue
    ctx.fillStyle = b.district === 'park'
      ? '#17382e'
      : b.district === 'cbd'
        ? '#1d293d'
        : b.district === 'village'
          ? '#27262a'
          : b.district === 'haizhu'
            ? '#232333'
            : '#2a2526'
    ctx.fillRect(b.minX, b.minZ, b.maxX - b.minX, b.maxZ - b.minZ)
    ctx.strokeStyle = b.district === 'park' ? 'rgba(66, 198, 146, 0.24)' : 'rgba(148, 174, 212, 0.14)'
    ctx.lineWidth = 1.6
    ctx.strokeRect(b.minX, b.minZ, b.maxX - b.minX, b.maxZ - b.minZ)
  }

  // 4. 分层路网绘制：外缘非机动车道/路肩 -> 沥青主路 -> 虚线/中心线
  ctx.lineCap = 'round'
  for (const r of ROADS) {
    const x1 = r.axis === 'x' ? r.start : r.coord
    const y1 = r.axis === 'x' ? r.coord : r.start
    const x2 = r.axis === 'x' ? r.end : r.coord
    const y2 = r.axis === 'x' ? r.coord : r.end
    ctx.strokeStyle = r.grade === 'D'
      ? 'rgba(218, 178, 86, 0.72)'
      : r.hasBikeLane
        ? '#1f6e62'
        : '#2b3648'
    ctx.lineWidth = r.grade === 'D' ? 6.5 : r.width * 0.94
    ctx.beginPath()
    ctx.moveTo(x1, y1)
    ctx.lineTo(x2, y2)
    ctx.stroke()
  }
  for (const r of ROADS) {
    const x1 = r.axis === 'x' ? r.start : r.coord
    const y1 = r.axis === 'x' ? r.coord : r.start
    const x2 = r.axis === 'x' ? r.end : r.coord
    const y2 = r.axis === 'x' ? r.coord : r.end
    ctx.strokeStyle = r.grade === 'D'
      ? '#4a4332'
      : r.bridge
        ? '#586e86'
        : r.grade === 'A'
          ? '#39465b'
          : '#313c4f'
    ctx.lineWidth = r.grade === 'D' ? 3.5 : r.hasBikeLane ? r.width * 0.68 : r.width * 0.78
    ctx.beginPath()
    ctx.moveTo(x1, y1)
    ctx.lineTo(x2, y2)
    ctx.stroke()

    // 主干道中央双黄虚线感
    if (r.grade === 'A' || r.bridge) {
      ctx.strokeStyle = r.bridge ? 'rgba(255, 226, 138, 0.5)' : 'rgba(242, 198, 92, 0.36)'
      ctx.lineWidth = 1.1
      ctx.beginPath()
      ctx.moveTo(x1, y1)
      ctx.lineTo(x2, y2)
      ctx.stroke()
    }
  }

  // 5. 发光沿路导航折线（双层外发光 + 亮青绿主线）
  const pts = engine.hasActiveTarget ? (route ?? engine.roadRoute).points : null
  if (pts && pts.length >= 2) {
    const routeColor = effectiveStage.value === 'to_pickup' ? '#20e8aa' : '#ffb838'
    const routeGlow = effectiveStage.value === 'to_pickup' ? 'rgba(32, 232, 170, 0.28)' : 'rgba(255, 184, 56, 0.28)'
    ctx.lineJoin = 'round'
    ctx.lineCap = 'round'
    ctx.strokeStyle = routeGlow
    ctx.lineWidth = 12
    ctx.beginPath()
    pts.forEach((p, idx) => (idx === 0 ? ctx.moveTo(p.x, p.z) : ctx.lineTo(p.x, p.z)))
    ctx.stroke()

    ctx.strokeStyle = routeColor
    ctx.lineWidth = 5.2
    ctx.beginPath()
    pts.forEach((p, idx) => (idx === 0 ? ctx.moveTo(p.x, p.z) : ctx.lineTo(p.x, p.z)))
    ctx.stroke()
  }

  // 6. 实时路口红绿灯 + 测速电子眼图标
  const axis: 'x' | 'z' = Math.abs(Math.sin(s.yaw)) >= Math.abs(Math.cos(s.yaw)) ? 'x' : 'z'
  for (const inter of INTERSECTIONS) {
    if (Math.hypot(inter.x - s.x, inter.z - s.z) > worldSpan * 0.9) continue
    const sig = signalStateAt(inter, s.elapsed, axis)
    const sigCol = sig === 'green' ? '#36f28a' : sig === 'yellow' ? '#ffd230' : '#ff4742'
    ctx.fillStyle = sig === 'green' ? 'rgba(54, 242, 138, 0.24)' : sig === 'yellow' ? 'rgba(255, 210, 48, 0.24)' : 'rgba(255, 71, 66, 0.26)'
    ctx.beginPath()
    ctx.arc(inter.x, inter.z, 8.2, 0, Math.PI * 2)
    ctx.fill()
    ctx.fillStyle = sigCol
    ctx.beginPath()
    ctx.arc(inter.x, inter.z, 4.4, 0, Math.PI * 2)
    ctx.fill()
  }
  for (const cam of GZ_TRAFFIC_CAMERAS) {
    if (cam.kind !== 'speed_line') continue
    if (Math.hypot(cam.x - s.x, cam.z - s.z) > worldSpan * 0.9) continue
    ctx.fillStyle = '#0ea5e9'
    ctx.strokeStyle = '#071320'
    ctx.lineWidth = 1.6
    ctx.beginPath()
    ctx.roundRect(cam.x - 5.2, cam.z - 5.2, 10.4, 10.4, 2.4)
    ctx.fill()
    ctx.stroke()
  }

  // 7. 周边 POI 地标微标（商铺/超充/地铁感辨识）
  for (const poi of POIS) {
    if (Math.hypot(poi.parkX - s.x, poi.parkZ - s.z) > worldSpan * 0.85) continue
    ctx.fillStyle = poi.kind === 'charger'
      ? 'rgba(46, 224, 136, 0.78)'
      : poi.kind === 'shop'
        ? 'rgba(255, 173, 74, 0.75)'
        : 'rgba(156, 184, 220, 0.55)'
    ctx.beginPath()
    ctx.arc(poi.parkX, poi.parkZ, 3.6, 0, Math.PI * 2)
    ctx.fill()
  }

  // 8. 周边动态车流/公交车/电瓶车/路人（带真实车身朝向的小胶囊，告别呆板大圆点）
  for (const e of engine.entities) {
    if (Math.hypot(e.x - s.x, e.z - s.z) > worldSpan * 0.85) continue
    if (e.category === 'pedestrian') {
      ctx.fillStyle = '#ffefad'
      ctx.beginPath()
      ctx.arc(e.x, e.z, 2.4, 0, Math.PI * 2)
      ctx.fill()
      continue
    }
    if (e.category === 'roadwork') {
      ctx.fillStyle = '#ffd046'
      ctx.fillRect(e.x - 3.6, e.z - 3.6, 7.2, 7.2)
      continue
    }
    if (e.category === 'puddle') {
      ctx.fillStyle = 'rgba(72, 198, 255, 0.65)'
      ctx.beginPath()
      ctx.arc(e.x, e.z, 4.4, 0, Math.PI * 2)
      ctx.fill()
      continue
    }
    ctx.save()
    ctx.translate(e.x, e.z)
    ctx.rotate(-e.yaw)
    const isBus = e.visual === 'bus'
    const isParked = e.category === 'parked_car'
    const isEbike = e.visual === 'ebike'
    const w = isBus ? 5.2 : isEbike ? 2.2 : 3.6
    const h = isBus ? 13.5 : isEbike ? 4.4 : 7.2
    ctx.fillStyle = isBus
      ? '#4be3b8'
      : isParked
        ? 'rgba(168, 176, 198, 0.72)'
        : isEbike
          ? '#ffd166'
          : '#ff7086'
    ctx.beginPath()
    ctx.roundRect(-w / 2, -h / 2, w, h, 1.4)
    ctx.fill()
    ctx.restore()
  }

  // 9. 停靠泊位脉冲光环 + 候车乘客青色波纹标
  const pulse = 0.5 + 0.5 * Math.sin(s.elapsed * 4.5)
  if (hud.hasTarget) {
    const tCol = effectiveStage.value === 'to_pickup' ? '#20e8aa' : '#ffb838'
    ctx.fillStyle = effectiveStage.value === 'to_pickup'
      ? `rgba(32, 232, 170, ${0.18 + pulse * 0.14})`
      : `rgba(255, 184, 56, ${0.18 + pulse * 0.14})`
    ctx.beginPath()
    ctx.arc(hud.targetX, hud.targetZ, 12 + pulse * 5, 0, Math.PI * 2)
    ctx.fill()
    ctx.strokeStyle = tCol
    ctx.lineWidth = 2.6
    ctx.beginPath()
    ctx.arc(hud.targetX, hud.targetZ, 9.5, 0, Math.PI * 2)
    ctx.stroke()
  }
  if (hud.hasPassengerMarker) {
    ctx.fillStyle = 'rgba(56, 242, 255, 0.28)'
    ctx.beginPath()
    ctx.arc(hud.passengerX, hud.passengerZ, 8.5 + pulse * 3, 0, Math.PI * 2)
    ctx.fill()
    ctx.fillStyle = '#38f2ff'
    ctx.strokeStyle = '#08121c'
    ctx.lineWidth = 1.8
    ctx.beginPath()
    ctx.arc(hud.passengerX, hud.passengerZ, 4.6, 0, Math.PI * 2)
    ctx.fill()
    ctx.stroke()
  }

  ctx.restore()

  // 10. 自车位置图标 + 前方探测扇形视野锥（固定绘制在屏幕中心/偏下，车头朝上时始终指向上方）
  ctx.save()
  ctx.translate(cx, cy)
  const carRot = headingUp ? 0 : (-s.yaw + Math.PI)
  ctx.rotate(carRot)

  // 前方视野光锥
  const coneGrad = ctx.createRadialGradient(0, 0, 2, 0, 0, 38)
  coneGrad.addColorStop(0, 'rgba(62, 235, 178, 0.34)')
  coneGrad.addColorStop(1, 'rgba(62, 235, 178, 0)')
  ctx.fillStyle = coneGrad
  ctx.beginPath()
  ctx.moveTo(0, 0)
  ctx.arc(0, 0, 38, -Math.PI * 0.72, -Math.PI * 0.28)
  ctx.closePath()
  ctx.fill()

  // 现代车载导航白色发光箭头
  ctx.fillStyle = '#ffffff'
  ctx.strokeStyle = '#091522'
  ctx.lineWidth = 2.2
  ctx.beginPath()
  ctx.moveTo(0, -11.5)
  ctx.lineTo(8.2, 8.5)
  ctx.lineTo(0, 3.8)
  ctx.lineTo(-8.2, 8.5)
  ctx.closePath()
  ctx.fill()
  ctx.stroke()
  ctx.restore()

  // 11. 四周微弱渐晕边框，让小地图自然融入 3D 画面
  const edgeGrad = ctx.createLinearGradient(0, 0, 0, cssH)
  edgeGrad.addColorStop(0, 'rgba(6, 12, 22, 0.42)')
  edgeGrad.addColorStop(0.18, 'rgba(6, 12, 22, 0)')
  edgeGrad.addColorStop(0.82, 'rgba(6, 12, 22, 0)')
  edgeGrad.addColorStop(1, 'rgba(6, 12, 22, 0.48)')
  ctx.fillStyle = edgeGrad
  ctx.fillRect(0, 0, cssW, cssH)

  ctx.restore()
}

function syncHud() {
  const s = engine.state
  hud.speedKmh = engine.speedKmh
  hud.gear = engine.gear
  hud.comfort = Math.floor(s.comfort)
  hud.batteryPct = s.batteryPct
  hud.regenLevel = s.regenLevel
  hud.regenActive = s.regenActive
  hud.turnSignal = s.turnSignal
  hud.hazardOn = s.hazardOn
  hud.blinkOn = Math.floor(s.elapsed * 2.5) % 2 === 0
  hud.boosting = s.boosting
  hud.stars = engine.starRating
  hud.districtName = engine.districtName
  hud.roadName = engine.roadName
  // 调试信息不会参与驾驶或判罚，面板关闭时无需逐帧查询和拼接。
  if (showHitbox.value) {
    hud.roadGrade = engine.roadGrade
    hud.hasBikeLane = engine.roadHasBikeLane
    hud.laneZone = engine.laneZone
    const { cx, cz } = engine.chunkCoord
    hud.chunkX = cx
    hud.chunkZ = cz
    hud.nearbyStatics = engine.nearbyStaticCount
    if (scene3d.value) hud.hotSwapText = scene3d.value.getTaxiHotSwapSummary().text
  }
  hud.hasTarget = engine.hasActiveTarget
  hud.targetX = engine.order.targetX
  hud.targetZ = engine.order.targetZ

  const stop = activeStop.value
  const st = effectiveStage.value
  hud.hasPassengerMarker = Boolean(stop) && (st === 'to_pickup' || st === 'boarding')
  if (stop) {
    hud.passengerX = stop.passengerX
    hud.passengerZ = stop.passengerZ
    hud.directDistance = Math.round(Math.hypot(stop.parkX - s.x, stop.parkZ - s.z))
  } else {
    hud.directDistance = 0
  }

  // roadRoute 是实时寻路 getter，距离、方向提示和雷达复用同一帧的结果。
  const route = engine.hasActiveTarget ? engine.roadRoute : undefined
  if (route) {
    hud.distance = route.distanceMeters
    if (showMap.value) hud.routePolyline = route.points.map(p => `${p.x},${p.z}`).join(' ')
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
  hud.stopProgress = engine.stopProgress
  hud.impactFlash = engine.impactFlash
  hud.feedback = s.feedback
  hud.directorBanner = director.liveBanner
  hud.nearbyCamera = engine.nearbyCamera
  hud.upcomingSignal = engine.upcomingSignal
  hud.warning = engine.warning
  hud.accidents = engine.accidents

  let moving = 0
  let parked = 0
  let peds = 0
  // 仅当打开 N 键大地图时才组装完整 SVG miniDots/signalDots 数组，日常驾驶中零 Vue 响应式大数组分配
  if (showMap.value) {
    hud.playerX = s.x
    hud.playerZ = s.z
    hud.playerYaw = s.yaw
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
    hud.miniDots = dots
    const axis: 'x' | 'z' = Math.abs(Math.sin(s.yaw)) >= Math.abs(Math.cos(s.yaw)) ? 'x' : 'z'
    hud.signalDots = INTERSECTIONS.map(inter => {
      const c = signalStateAt(inter, s.elapsed, axis)
      return { id: inter.id, x: inter.x, z: inter.z, color: c === 'green' ? '#38f084' : c === 'yellow' ? '#ffd026' : '#ff4036' }
    })
  } else if (showHitbox.value) {
    for (const e of engine.entities) {
      if (e.category === 'traffic') moving++
      else if (e.category === 'parked_car') parked++
      else if (e.category === 'pedestrian') peds++
    }
  }
  hud.movingCount = moving
  hud.parkedCount = parked
  hud.pedCount = peds

  drawRadarCanvas(false, route)
}

function resolveDriveControl(code: string): ControlKey | null {
  if (code === bindings.drive_gas || code === 'ArrowUp') return 'gas'
  if (code === bindings.drive_brake || code === 'ArrowDown') return 'brake'
  if (code === bindings.drive_left || code === 'ArrowLeft') return 'left'
  if (code === bindings.drive_right || code === 'ArrowRight') return 'right'
  if (code === bindings.drive_handbrake) return 'handbrake'
  if (code === bindings.drive_boost || code === 'ShiftLeft' || code === 'ShiftRight') return 'boost'
  return null
}

function handleKey(e: KeyboardEvent) {
  const mapped = resolveDriveControl(e.code)
  if (e.type === 'keyup') {
    if (mapped) setControl(mapped, e.code, false)
    return
  }
  if (props.locked || e.ctrlKey || e.altKey || e.metaKey) return

  // 1. 手机尾号后四位核验窗激活期间：独占数字键盘与发车 1/2 快捷键，防误操作车辆
  if (verifyOrder.value && !activeEvent.value) {
    if (!verifyOrder.value.tailVerified) {
      if (e.key >= '0' && e.key <= '9') {
        eventModalRef.value?.pushDigit(e.key)
        e.preventDefault()
        return
      }
      if (e.code === 'Backspace') {
        eventModalRef.value?.backspaceDigit()
        e.preventDefault()
        return
      }
      if (e.code === 'Escape') {
        eventModalRef.value?.clearDigits()
        e.preventDefault()
        return
      }
      if (e.code === 'Enter') {
        eventModalRef.value?.submitNow()
        e.preventDefault()
        return
      }
    } else {
      if (e.key === '1' || e.code === 'Enter') {
        handleDepartTrip(true)
        e.preventDefault()
        return
      }
      if (e.key === '2') {
        handleDepartTrip(false)
        e.preventDefault()
        return
      }
    }
    return
  }

  // 2. 突发事件弹窗打开时，支持键盘 1 / 2 / 3 快速决策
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
  if (e.code === bindings.rider_phone) {
    if (phoneOpen.value) phoneOpen.value = false
    else openPhone(effectiveStage.value === 'idle' ? 'hall' : 'trip')
    e.preventDefault()
    return
  }
  if (e.code === 'KeyK') {
    cycleRegen()
    e.preventDefault()
    return
  }
  if (e.code === bindings.drive_turn_left && !paused.value && localAnim.value === 'none') {
    toggleLeftSignal()
    e.preventDefault()
    return
  }
  if (e.code === bindings.drive_turn_right && !paused.value && localAnim.value === 'none') {
    toggleRightSignal()
    e.preventDefault()
    return
  }
  if (e.code === bindings.drive_hazard && !paused.value && localAnim.value === 'none') {
    toggleHazardLight()
    e.preventDefault()
    return
  }
  if (e.code === 'KeyT' && !paused.value && localAnim.value === 'none') {
    toggleWeather()
    e.preventDefault()
    return
  }
  if (e.code === 'KeyY' && quickPassengerCue.value && !paused.value) {
    void respondQuickCue()
    e.preventDefault()
    return
  }
  if (e.code === bindings.drive_citymap) {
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
  if (e.code === bindings.drive_camera) {
    cycleCamera()
    e.preventDefault()
    return
  }
  if (e.code === bindings.drive_hitbox) {
    showHitbox.value = !showHitbox.value
    e.preventDefault()
    return
  }
  if (e.code === bindings.drive_reset && !paused.value && localAnim.value === 'none') {
    resetCar()
    e.preventDefault()
    return
  }
  if ((e.code === bindings.interact_confirm || e.code === 'Enter') && !(e.target instanceof HTMLButtonElement)) {
    if (incomingDispatch.value) {
      acceptDispatch()
      e.preventDefault()
      return
    }
    if (hud.parked && localAnim.value === 'none') {
      arriveAction()
      e.preventDefault()
      return
    }
  }
  if (mapped && !paused.value && localAnim.value === 'none') {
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
  // 首帧和暂停恢复时，浏览器传入的帧时间戳可能早于 toggleLoop 设置的起点。
  let seconds = Math.max(0, Math.min((now - lastTime) / 1000, 0.08))
  lastTime = Math.max(lastTime, now)
  const frameDt = seconds

  // 乘客上车 / 下车 3D 步行动画推进
  if (localAnim.value === 'boarding') {
    animProgress.value = Math.min(1, animProgress.value + frameDt / 1.45)
    if (animProgress.value >= 1) {
      localAnim.value = 'none'
      engine.tell(`${currentOrder.value?.passengerName ?? '乘客'}已落座后排，请核验手机尾号后四位`, 2.6)
    }
  } else if (localAnim.value === 'alighting') {
    animProgress.value = Math.min(1, animProgress.value + frameDt / 1.25)
    if (animProgress.value >= 1 && !alightingFinalized) {
      alightingFinalized = true
      void finalizeDropoffAfterAlight()
    }
  }

  while (seconds > 0) {
    const dt = Math.min(seconds, 1 / 60)
    engine.step(dt, controls)
    seconds -= dt
  }

  // 1. 电子监控抓拍检测（闯红灯 / 超速 / 压实线 -> 白色爆闪 + 权威扣分罚款 + 12 分吊销停运 7 天）
  const camEv = engine.consumeCameraTrigger()
  if (camEv) {
    void handleCameraTriggered(camEv)
  }

  // 1.5 规范打转向灯（Q/E）转弯加分 & 临停主动双闪（F）加分 + 柔和继电器滴答声
  const sigEv = engine.consumeTurnSignalEvent()
  if (sigEv) {
    void sendTaxi(
      {
        type: 'quick_interact',
        kind: sigEv.kind === 'turn_bonus' ? 'turn_signal_bonus' : 'hazard_park_bonus',
        roadName: engine.roadName,
      },
      { silentBusy: true },
    ).then(res => {
      engine.tell(res.notice || `${sigEv.label}！`, 3.2)
    })
  }
  const signalActive = engine.state.hazardOn || engine.state.turnSignal !== 'none'
  if (signalActive) {
    const phase = Math.floor(engine.state.elapsed * 2.5)
    if (phase !== lastBlinkPhase) {
      lastBlinkPhase = phase
      playRelayTick(phase % 2 === 0)
    }
  } else {
    lastBlinkPhase = -1
  }
  if (cameraTicketBanner.value && cameraBannerTimer > 0) {
    cameraBannerTimer -= frameDt
    if (cameraBannerTimer <= 0 && !cameraTicketBanner.value.suspended) {
      cameraTicketBanner.value = null
    }
  }

  // 2. 真实 3D 物理场景导演推进（后方追尾车 / 旁道恶意别车 / 前方拥堵车龙 / 路边碰瓷行人）
  const canAutoDirector =
    (effectiveStage.value === 'to_pickup' || effectiveStage.value === 'to_dropoff')
    && !activeEvent.value
    && !verifyOrder.value
    && localAnim.value === 'none'
    && licenseSuspendDaysLeft.value === 0
  const dirOutcome = director.step(engine, frameDt, canAutoDirector)
  if (dirOutcome) {
    if (dirOutcome.type === 'cut_off_dodged') {
      void sendTaxi({ type: 'quick_interact', kind: 'cut_off_dodged', roadName: dirOutcome.roadName }, { silentBusy: true })
        .then(res => { if (res.notice) engine.tell(res.notice, 4.0) })
    } else if (dirOutcome.type === 'scam_stopped') {
      openRealAccidentModal('scam_pedestrian')
    } else {
      engine.tell(dirOutcome.text, 4.2)
    }
  }

  // 3. 监测真实 3D 碰撞钩子 -> 按真实撞击部位与实体精确区分「被追尾」「自己撞车」「撞行人」
  if (engine.accidents.length > prevAccidentLen) {
    const newest = engine.accidents[0]
    prevAccidentLen = engine.accidents.length
    if (newest && newest.category !== 'red_light') {
      void sendTaxi(
        {
          type: 'record_incident',
          kind: 'accident',
          label: newest.label,
        },
        { silentBusy: true },
      )
    }
  }
  const hook = engine.consumeCollisionHook()
  if (hook && !activeEvent.value && !verifyOrder.value && localAnim.value === 'none') {
    const dirClass = director.classifyCollisionEntity(hook.entityId)
    if (dirClass) director.haltActiveScenario(engine, engine.state.elapsed)

    if (hook.category === 'pedestrian') {
      // 撞上真实过街行人或没刹住撞上冲出来的碰瓷行人 -> 真实撞人救助现场
      openRealAccidentModal('hit_pedestrian')
    } else if (dirClass === 'rear_ender' || (hook.category === 'traffic' && hook.zone === 'rear' && hook.impactSpeed >= 10)) {
      // 后方 NPC 车真实撞上玩家车尾 -> 真实被追尾定责现场（对方全责）
      openRealAccidentModal('rear_ended')
    } else if (dirClass === 'cut_offer') {
      // 未能躲开恶意加塞车导致真实剐蹭 -> 恶意别车剐蹭现场
      openRealAccidentModal('cut_off')
    } else if ((hook.category === 'traffic' || hook.category === 'parked_car') && hook.impactSpeed >= 14) {
      // 玩家车头/侧身主动撞上社会车或临停车 -> 玩家主动撞车全责现场
      openRealAccidentModal('player_cut_crash')
    }
  }

  // 4. 载客途中非阻塞语音轻互动（空调调温 / 赶时间），按 Y 边开边响应，不打断驾驶
  if (quickPassengerCue.value) {
    quickCueTimer -= frameDt
    if (quickCueTimer <= 0) quickPassengerCue.value = null
  } else if (
    effectiveStage.value === 'to_dropoff'
    && currentOrder.value
    && engine.speedKmh >= 20
    && !activeEvent.value
    && !verifyOrder.value
    && randomEventsTriggeredThisTrip < 1
  ) {
    nextQuickCueTimer -= frameDt
    if (nextQuickCueTimer <= 0) {
      randomEventsTriggeredThisTrip++
      nextQuickCueTimer = 32
      if (!currentOrder.value.acAdjusted) {
        quickPassengerCue.value = {
          kind: 'ac_yes',
          speaker: currentOrder.value.passengerName,
          text: '师傅，车里有点闷热，麻烦空调调凉一点（23°C）行吗？',
          actionLabel: '调至 23°C (Y)',
        }
      } else {
        quickPassengerCue.value = {
          kind: 'rush_safe',
          speaker: currentOrder.value.passengerName,
          text: '师傅我有点赶时间，稳当守交规的前提下能稍微快点吗？',
          actionLabel: '安心承诺高效驾驶 (Y)',
        }
      }
      quickCueTimer = 10
    }
  }

  // 完单评价条自动淡出
  if (latestReview.value && reviewDismissTimer > 0) {
    reviewDismissTimer -= frameDt
    if (reviewDismissTimer <= 0) latestReview.value = null
  }

  // 空车听单：向服务端请求顺路系统派单（驾照停运期间禁止听单）
  if (effectiveStage.value === 'idle' && listening.value && licenseSuspendDaysLeft.value === 0 && !activeEvent.value && !verifyOrder.value) {
    if (incomingDispatch.value) {
      // 仅显示时取整。每帧舍入会丢掉不足 50ms 的时间，导致高帧率下派单一直不超时。
      dispatchRemaining = Math.max(0, dispatchRemaining - frameDt)
      dispatchCountdown.value = Math.ceil(dispatchRemaining)
      // 到期时可能正同步车辆，等请求结束再跳过。网络异常时避免每帧重发。
      if (dispatchRemaining === 0 && !taxiPending.value && now >= dispatchRetryAt) {
        dispatchRetryAt = now + 2000
        void skipDispatch()
      }
    } else if (!dispatchRequestInFlight) {
      nextDispatchTimer -= frameDt
      if (nextDispatchTimer <= 0) {
        dispatchRequestInFlight = true
        nextDispatchTimer = 16
        void sendTaxi(
          { type: 'request_dispatch', x: engine.state.x, z: engine.state.z },
          { silentBusy: true },
        ).finally(() => {
          dispatchRequestInFlight = false
        })
      }
    }
  }

  // 低频同步车辆坐标与电量至服务端（每 12 秒一次，刷新续档位置精准）
  vehicleSyncTimer += frameDt
  if (vehicleSyncTimer >= 12 && localAnim.value === 'none' && !taxiPending.value) {
    vehicleSyncTimer = 0
    void sendTaxi(
      {
        type: 'sync_vehicle',
        x: engine.state.x,
        z: engine.state.z,
        yaw: engine.state.yaw,
        batteryPct: engine.state.batteryPct,
        regenLevel: engine.state.regenLevel,
      },
      { silentBusy: true },
    )
  }

  // 更新 3D 乘客招手/上下车实体、电子眼龙门架、港湾候车亭与碰瓷精模
  const renderer = scene3d.value
  if (renderer) {
    const activeOrd = currentOrder.value ?? pendingDropoffOrder
    const scamEntity = engine.entities.find(e => e.scripted === 'scam_ped')
    renderer.updateTaxiVisuals({
      stage: effectiveStage.value,
      stop: activeStop.value,
      passengerName: activeOrd?.passengerName,
      passengerLook: activeOrd?.passengerLook ?? null,
      animProgress: animProgress.value,
      insideStop: engine.insideTarget,
      parkedInStop: engine.parked,
      carX: engine.state.x,
      carZ: engine.state.z,
      carYaw: engine.state.yaw,
      carPitch: engine.state.pitch,
      turnSignal: engine.state.turnSignal,
      hazardOn: engine.state.hazardOn,
      boosting: engine.state.boosting,
      elapsed: engine.state.elapsed,
      scammerPose: scamEntity
        ? { x: scamEntity.x, z: scamEntity.z, yaw: scamEntity.yaw, walking: scamEntity.speed > 0.2 }
        : null,
    })

    renderer.render(
      engine,
      cameraMode.value,
      controls.brake || controls.handbrake || engine.regenBrakingLights || engine.holdBrake,
      showHitbox.value,
      frameDt,
    )

    const container = stageBoxRef.value
    if (container) {
      const projected = renderer.projectTaxiMarkers(container.clientWidth, container.clientHeight)
      hud.paxScreen = projected.passenger
      hud.stopScreen = projected.stopZone
    }
  }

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
watch(showMap, open => {
  if (open) syncHud()
})

onMounted(() => {
  const canvas = canvasRef.value!
  const container = stageBoxRef.value!
  const renderer = new GuangzhouScene3D(canvas, engine, props.game.slot, 'car', vehicleSpec.value.assetId)
  scene3d.value = renderer
  const rect = container.getBoundingClientRect()
  renderer.resize(rect.width, rect.height)
  renderer.updateTaxiVisuals({
    stage: effectiveStage.value,
    stop: activeStop.value,
    passengerName: currentOrder.value?.passengerName,
    passengerLook: currentOrder.value?.passengerLook ?? null,
    animProgress: animProgress.value,
    insideStop: engine.insideTarget,
    parkedInStop: engine.parked,
    carX: engine.state.x,
    carZ: engine.state.z,
    carYaw: engine.state.yaw,
    elapsed: engine.state.elapsed,
    scammerPose: null,
  })
  renderer.render(engine, cameraMode.value, false, showHitbox.value, 0.016)
  const projected = renderer.projectTaxiMarkers(rect.width, rect.height)
  hud.paxScreen = projected.passenger
  hud.stopScreen = projected.stopZone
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
  <div ref='stageBoxRef' class='gta-stage' :class='{ "is-driving": !paused }'>
    <canvas ref='canvasRef' class='gta-canvas'/>

    <!-- 电子监控抓拍瞬时闪光灯特效 -->
    <div v-if='cameraFlash' class='camera-flash-overlay' aria-hidden='true'/>

    <!-- 游戏内统一实时提示窗口（红绿灯倒计时 / 电子眼 / 前方预警 / 行车提示流） -->
    <DriveNoticeWindow
      mode='taxi'
      :speed-kmh='hud.speedKmh'
      :upcoming-signal='hud.upcomingSignal'
      :nearby-camera='hud.nearbyCamera'
      :warning='hud.warning'
      :live-message='hud.directorBanner || hud.feedback'
      :live-tone='hud.impactFlash ? "danger" : hud.directorBanner ? "warn" : hud.parked ? "ok" : "info"'
      :battery-pct='hud.batteryPct'
      :hidden='showMap || phoneOpen || Boolean(verifyOrder) || Boolean(activeEvent)'
    />

    <!-- 前方 125m 电子监控语音播报胶囊（限速 / 闯红灯 / 压实线预警） -->
    <div
      v-if='hud.nearbyCamera && !showMap && !phoneOpen && !verifyOrder && !activeEvent'
      class='taxi-cam-alert'
      :class='{ overspeed: hud.nearbyCamera.camera.kind === "speed_line" && hud.speedKmh > hud.nearbyCamera.camera.speedLimitKmh }'
    >
      <Camera :size='15'/>
      <span>
        前方 <b>{{ hud.nearbyCamera.distance }}m</b> {{ hud.nearbyCamera.camera.name }}
        <template v-if='hud.nearbyCamera.camera.kind === "speed_line"'>
          · 限速 <b>{{ hud.nearbyCamera.camera.speedLimitKmh }}</b> km/h · 禁压实线
        </template>
        <template v-else>
          · 抓拍闯红灯 / 实线变道
        </template>
      </span>
    </div>

    <!-- 电子眼抓拍扣分罚款横幅 -->
    <div
      v-if='cameraTicketBanner && !activeEvent && !verifyOrder'
      class='taxi-ticket-banner'
      :class='{ suspended: cameraTicketBanner.suspended }'
      role='alert'
    >
      <div class='ttb-head'>
        <strong><Camera :size='16'/>{{ cameraTicketBanner.title }}</strong>
        <span>扣 {{ cameraTicketBanner.points }} 分 · 罚 ¥{{ cameraTicketBanner.fine }}</span>
      </div>
      <p>{{ cameraTicketBanner.detail }} ｜ 当前驾照剩余 <b>{{ cameraTicketBanner.remaining }}/{{ DRIVER_LICENSE_MAX_POINTS }} 分</b></p>
      <div v-if='cameraTicketBanner.suspended' class='ttb-ban-row'>
        <span>驾驶证 12 分已扣光！已触发 7 天（一周）禁接网约车单处罚，请收工返家。</span>
        <button type='button' class='ttb-ban-btn' @click='finishShift'>立即收工返家</button>
      </div>
    </div>

    <!-- 车内乘客非阻塞轻互动语音条（按 Y 边开边回应，不强行中断驾驶） -->
    <div
      v-if='quickPassengerCue && !activeEvent && !verifyOrder && !phoneOpen'
      class='taxi-quick-cue'
    >
      <div class='tqc-body'>
        <b>{{ quickPassengerCue.speaker }}</b>：「{{ quickPassengerCue.text }}」
      </div>
      <button type='button' class='tqc-btn' @click='respondQuickCue'>
        {{ quickPassengerCue.actionLabel }}
      </button>
    </div>

    <!-- 3D 屏幕投影追踪标牌：清晰分离指示「乘客站立位置」与「上车/下客停靠泊位」 -->
    <div v-if='!showMap && !phoneOpen && !verifyOrder && !activeEvent' class='taxi-world-markers'>
      <!-- 1. 乘客位置标牌（仅接驾/上车阶段显示） -->
      <div
        v-if='hud.paxScreen.visible && currentOrder && (effectiveStage === "to_pickup" || effectiveStage === "boarding")'
        class='taxi-pin pax'
        :class='{ clamped: hud.paxScreen.clamped }'
        :style='{ left: `${hud.paxScreen.x}px`, top: `${hud.paxScreen.y}px` }'
      >
        <span v-if='hud.paxScreen.clamped' class='pin-dir' :style='{ transform: `rotate(${hud.paxScreen.edgeAngleDeg}deg)` }'>▲</span>
        <UserCheck :size='14'/>
        <div class='pin-text'>
          <strong>乘客 · {{ currentOrder.passengerName }}</strong>
          <small v-if='effectiveStage === "boarding"'>正走近车门上车…</small>
          <small v-else>{{ hud.paxScreen.distanceM }}m · 路边挥手等车</small>
        </div>
      </div>

      <!-- 2. 停靠泊位标牌（接驾与送客阶段均清晰提示） -->
      <div
        v-if='hud.stopScreen.visible && activeStop && (effectiveStage === "to_pickup" || effectiveStage === "to_dropoff")'
        class='taxi-pin stop'
        :class='{
          dropoff: effectiveStage === "to_dropoff",
          inside: hud.inside,
          parked: hud.parked,
          clamped: hud.stopScreen.clamped,
        }'
        :style='{ left: `${hud.stopScreen.x}px`, top: `${hud.stopScreen.y}px` }'
      >
        <span v-if='hud.stopScreen.clamped' class='pin-dir' :style='{ transform: `rotate(${hud.stopScreen.edgeAngleDeg}deg)` }'>▲</span>
        <CircleParking v-if='!hud.parked' :size='15'/>
        <CheckCircle2 v-else :size='15'/>
        <div class='pin-text'>
          <strong>{{ effectiveStage === 'to_pickup' ? '上车停靠区' : '下客停靠区' }} · {{ hud.stopScreen.distanceM }}m</strong>
          <small v-if='hud.parked'>已停稳 · 按 {{ confirmKeyLabel }} {{ effectiveStage === 'to_pickup' ? '接乘客上车' : '下客结算' }}</small>
          <small v-else-if='hud.inside'>已入泊位 · 请踩刹车刹停</small>
          <small v-else>{{ activeStop.poiName }} 路边泊位</small>
        </div>
      </div>
    </div>

    <!-- 顶部中央：四步行程进度条（接单 -> 靠边接驾 -> 尾号核验 -> 送达结算） -->
    <div v-if='currentOrder' class='taxi-stepper' aria-label='网约车行程进度'>
      <div
        v-for='(step, idx) in missionSteps'
        :key='step.key'
        class='ts-item'
        :class='{ done: idx < missionStepIndex, current: idx === missionStepIndex }'
      >
        <span class='ts-dot'>{{ idx < missionStepIndex ? '✓' : idx + 1 }}</span>
        <span>{{ step.label }}</span>
      </div>
    </div>

    <!-- 左上角：极简动态提示条 + 停靠泊位指引胶囊 -->
    <div class='gta-toast' :class='{ alert: hud.impactFlash || hud.warning, ready: hud.parked }' role='status' aria-live='polite'>
      <span>{{ promptText }}</span>
      <div v-if='hud.inside && !hud.parked && (effectiveStage === "to_pickup" || effectiveStage === "to_dropoff")' class='taxi-stop-meter'>
        <span>泊位刹停进度</span>
        <div class='tsm-track'><i :style='{ width: `${Math.round(hud.stopProgress * 100)}%` }'/></div>
        <b>{{ hud.speedKmh }} km/h</b>
      </div>
      <span class='gta-keys'>
        <kbd>{{ formatKeyCode(bindings.drive_turn_left) }}/{{ formatKeyCode(bindings.drive_turn_right) }}</kbd>转向灯
        <kbd>{{ formatKeyCode(bindings.drive_hazard) }}</kbd>双闪
        <kbd>{{ formatKeyCode(bindings.drive_boost) }}</kbd>深踩加速
        <kbd>{{ formatKeyCode(bindings.rider_phone) }}</kbd>接单
        <kbd>K</kbd>回收
        <kbd>{{ formatKeyCode(bindings.drive_camera) }}</kbd>视角
        <kbd>{{ formatKeyCode(bindings.drive_citymap) }}</kbd>地图
      </span>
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
        <div v-if='hud.hotSwapText'>{{ hud.hotSwapText }}</div>
        <div v-if='latestAccident'>
          最近：<b>{{ ZONE_LABEL[latestAccident.zone] }}</b> · {{ latestAccident.label }} · {{ latestAccident.impactSpeed }} km/h（{{ SEVERITY_LABEL[latestAccident.severity] }}）
        </div>
      </div>
      <div class='gta-debug-actions'>
        <button type='button' :disabled='locked' @click='rerollScenarios'><RefreshCw :size='13'/>重抽车流</button>
        <button type='button' :disabled='locked' @click='resetCar'><Compass :size='13'/>回正车道</button>
        <button type='button' @click='spawnRealScenarioNow("rear_ender")'>真追尾车</button>
        <button type='button' @click='spawnRealScenarioNow("cut_offer")'>真别车</button>
        <button type='button' @click='spawnRealScenarioNow("traffic_jam")'>真塞车</button>
        <button type='button' @click='spawnRealScenarioNow("scam_ped")'>真碰瓷</button>
        <button v-if='hud.accidents.length' type='button' @click='clearAccidents'>清空</button>
      </div>
    </section>

    <!-- 右上角：五星服务评分 + 实时现金金额 + 驾驶证 12 分徽章 + 快捷工具 -->
    <div class='gta-top-right'>
      <div class='gta-stars' :aria-label='`服务评分 ${hud.stars} 星`'>
        <Star v-for='i in 5' :key='i' :size='19' :class='{ lit: i <= hud.stars }' fill='currentColor'/>
      </div>
      <button type='button' class='gta-money' title='点击查看收支账本' @click='emit("ledger")'>
        ¥{{ String(game.cash).padStart(5, '0') }}
      </button>
      <div class='gta-slot'>
        {{ week[game.day] }} · {{ slots[game.slot] }} ｜ 本班 {{ completedOrders.length }} 单 · 净入 ¥{{ shift.shiftNetIncome }}
      </div>
      <div class='gta-license-pill' :class='{ danger: license.points <= 3, warn: license.points > 3 && license.points <= 6 }'>
        <Camera :size='12'/>
        <span v-if='licenseSuspendDaysLeft > 0'>驾照 0/12 分 · 禁接单剩 {{ licenseSuspendDaysLeft }} 天</span>
        <span v-else>驾驶证 {{ license.points }}/{{ DRIVER_LICENSE_MAX_POINTS }} 分</span>
      </div>
      <div class='gta-mini-controls'>
        <button type='button' :class='{ active: weatherMode === "rain" }' title='切换广州晴天 / 雷阵雨湿滑路面 (T)' @click='toggleWeather'>
          <CloudRain v-if='weatherMode === "rain"' :size='15'/><Sun v-else :size='15'/>{{ weatherMode === 'rain' ? '雨天' : '晴天' }}
        </button>
        <button type='button' :class='{ active: showSteerPanel }' title='方向盘转向灵敏度设置' @click='showSteerPanel = !showSteerPanel'>
          <Gauge :size='15'/>转向
        </button>
        <button type='button' :title='`切换视角 (${formatKeyCode(bindings.drive_camera)})：${cameraLabel}`' @click='cycleCamera'>
          <Eye :size='15'/>{{ cameraLabel }}
        </button>
        <button type='button' :class='{ active: showHitbox }' :title='`3D 碰撞与真实场景测试 (${formatKeyCode(bindings.drive_hitbox)})`' @click='showHitbox = !showHitbox'>
          <ShieldAlert :size='15'/>碰撞
        </button>
        <button type='button' :title='`复位车道 (${formatKeyCode(bindings.drive_reset)})`' aria-label='复位车道' @click='resetCar'>
          <RotateCcw :size='15'/>
        </button>
        <button type='button' title='暂停 (Esc)' aria-label='暂停' @click='emit("pause")'>
          <Pause :size='15'/>
        </button>
      </div>

      <!-- 车内即时方向盘灵敏度微调浮窗（不暂停驾驶、拖动立竿见影） -->
      <div v-if='showSteerPanel' class='gta-steer-pop'>
        <div class='gsp-head'>
          <strong><Gauge :size='14'/>方向盘灵敏度</strong>
          <span>{{ Math.round(driveSettings.steerSensitivity * 100) }}%</span>
        </div>
        <div class='gsp-presets'>
          <button
            v-for='p in STEER_PRESETS'
            :key='p.label'
            type='button'
            :class='{ active: Math.abs(driveSettings.steerSensitivity - p.sens) < 0.06 }'
            @click='applyPreset(p.sens, p.ret)'
          >
            {{ p.label }}
          </button>
        </div>
        <label class='gsp-slider'>
          <span>灵敏度</span>
          <input
            type='range'
            min='0.5'
            max='2.0'
            step='0.05'
            :value='driveSettings.steerSensitivity'
            @input='setSteerSensitivity(Number(($event.target as HTMLInputElement).value))'
          >
          <b>{{ driveSettings.steerSensitivity.toFixed(2) }}x</b>
        </label>
        <label class='gsp-slider'>
          <span>回正快慢</span>
          <input
            type='range'
            min='0.6'
            max='1.8'
            step='0.05'
            :value='driveSettings.steerReturnSpeed'
            @input='setSteerReturnSpeed(Number(($event.target as HTMLInputElement).value))'
          >
          <b>{{ driveSettings.steerReturnSpeed.toFixed(2) }}x</b>
        </label>
      </div>
    </div>

    <!-- 到站停稳确认按钮（接乘客上车 / 到达终点下客） -->
    <div v-if='hud.parked && !activeEvent && !verifyOrder && localAnim === "none"' class='gta-arrive-bar'>
      <button type='button' class='gta-arrive-btn' :disabled='paused || taxiPending' @click='arriveAction'>
        <CircleParking :size='22'/>
        {{ effectiveStage === 'to_pickup'
          ? `已靠边停稳 · 接 ${currentOrder?.passengerName} 上车 (${confirmKeyLabel})`
          : `已达终点泊位 · 下客结算 (${confirmKeyLabel})` }}
      </button>
    </div>

    <!-- 上下车演出提示条 -->
    <div v-if='localAnim !== "none"' class='gta-arrive-bar'>
      <div class='taxi-anim-pill'>
        <UserCheck :size='18'/>
        {{ localAnim === 'boarding'
          ? `${currentOrder?.passengerName ?? '乘客'} 正在从路边走来上车，即将核验手机尾号…`
          : `${currentOrder?.passengerName ?? '乘客'} 正在下车走往目的地，即将入账结算…` }}
      </div>
    </div>

    <!-- 左下角：广州车载高精 GPS 导航小地图（Canvas 2D 车头朝上/北上切换 + 实时路况 + 三态底条） -->
    <div class='gta-radar-wrap'>
      <div class='gta-radar'>
        <canvas ref='radarCanvasRef' class='gta-radar-canvas'/>
        <!-- 顶栏：当前道路与片区 + 指北/车头朝上切换 -->
        <div class='gta-radar-top'>
          <span class='gta-radar-road'>{{ hud.roadName || hud.districtName }}</span>
          <button
            type='button'
            class='gta-radar-mode'
            :title='radarHeadingUp ? "当前：车头朝上跟随（点击切正北朝上）" : "当前：正北朝上（点击切车头朝上）"'
            @click='toggleRadarOrientation'
          >
            <Compass :size='12'/>{{ radarHeadingUp ? '车头朝上' : '正北' }}
          </button>
        </div>
        <div class='gta-dist' :class='{ active: hud.hasTarget }'>
          <ArrowUp :size='13' :style='{ transform: `rotate(${hud.relativeBearingDeg}deg)` }'/>
          <span>{{ hud.hasTarget ? distanceText : hud.districtName }}</span>
        </div>
        <div v-if='activeStop' class='gta-radar-curb'>
          <MapPin :size='11'/>{{ effectiveStage === 'to_pickup' ? '泊位' : '下客' }}：{{ activeStop.poiName }}
        </div>
      </div>
      <div class='gta-bars' title='平稳度 / 时速 / 电量'>
        <div class='gta-bar'><i class='green' :style='{ width: `${hud.comfort}%` }'/></div>
        <div class='gta-bar'><i class='blue' :style='{ width: `${Math.min(100, (hud.speedKmh / 80) * 100)}%` }'/></div>
        <div class='gta-bar'><i class='gold' :style='{ width: `${hud.batteryPct}%` }'/></div>
      </div>
    </div>

    <!-- 右下角上方：车机转向灯/双闪交互条 + 速度表（含 Shift 深踩运动加速）+ 斜体地名水印 -->
    <div class='gta-bottom-right above-dock'>
      <div class='gta-light-bar' aria-label='车辆灯语控制'>
        <button
          type='button'
          class='glb-btn'
          :class='{ lit: (hud.turnSignal === "left" || hud.hazardOn) && hud.blinkOn, armed: hud.turnSignal === "left" }'
          :title='`左转向灯 (${formatKeyCode(bindings.drive_turn_left)})：转弯打灯可获加分`'
          @click='toggleLeftSignal'
        >
          <ArrowLeft :size='14'/>左灯 <kbd>{{ formatKeyCode(bindings.drive_turn_left) }}</kbd>
        </button>
        <button
          type='button'
          class='glb-btn hazard'
          :class='{ lit: hud.hazardOn && hud.blinkOn, armed: hud.hazardOn }'
          :title='`主动开启/关闭双闪警示灯 (${formatKeyCode(bindings.drive_hazard)})`'
          @click='toggleHazardLight'
        >
          <AlertTriangle :size='14'/>双闪 <kbd>{{ formatKeyCode(bindings.drive_hazard) }}</kbd>
        </button>
        <button
          type='button'
          class='glb-btn'
          :class='{ lit: (hud.turnSignal === "right" || hud.hazardOn) && hud.blinkOn, armed: hud.turnSignal === "right" }'
          :title='`右转向灯 (${formatKeyCode(bindings.drive_turn_right)})：转弯打灯可获加分`'
          @click='toggleRightSignal'
        >
          右灯 <kbd>{{ formatKeyCode(bindings.drive_turn_right) }}</kbd><ArrowRight :size='14'/>
        </button>
      </div>
      <div class='gta-speed-readout' :class='{ boosting: hud.boosting }'>
        <span v-if='hud.boosting' class='gta-boost-pill'>
          <Flame :size='13'/>SPORT 深踩
        </span>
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

    <!-- 系统派单播报 / 手机尾号后四位核验 / 6 大行驶突发事件 / 车内乘客互动 / 好评差评回执 -->
    <TaxiEventModal
      ref='eventModalRef'
      :incoming-dispatch='incomingDispatch'
      :dispatch-countdown='dispatchCountdown'
      :verify-order='verifyOrder'
      :verify-error='verifyError'
      :verify-busy='taxiPending'
      :active-event='activeEvent'
      :latest-review='latestReview'
      @accept-dispatch='acceptDispatch'
      @skip-dispatch='skipDispatch'
      @submit-tail-code='handleSubmitTailCode'
      @depart-trip='handleDepartTrip'
      @choose-option='handleEventChoice'
      @dismiss-review='latestReview = null'
    />

    <!-- 共用虚拟 iPhone 手机端（接单大厅 / 当前行程 / 我的） -->
    <TaxiPhone
      v-if='phoneOpen'
      :clock-text='clockText'
      :battery-pct='hud.batteryPct'
      :regen-level='hud.regenLevel'
      :equipped-car-id='shift.equippedCarId'
      :has-dashcam='shift.hasDashcam'
      :license='license'
      :license-suspend-days-left='licenseSuspendDaysLeft'
      :active-tab='phoneTab'
      :listening='listening'
      :order-stage='effectiveStage'
      :current-order='currentOrder'
      :hall-offers='hallOffers'
      :completed-orders='completedOrders'
      :shift-income='shift.shiftNetIncome'
      :shift-platform-fee='shift.shiftPlatformFee'
      :shift-penalties='shift.shiftPenalties'
      :violation-count='shift.violationCount'
      :accident-count='shift.accidentCount'
      :comfort='hud.comfort'
      :distance-text='distanceText'
      :busy='locked || taxiPending'
      @update:active-tab='t => phoneTab = t'
      @close='phoneOpen = false'
      @toggle-listening='toggleListening'
      @refresh-hall='refreshHall'
      @grab-order='grabOrder'
      @cancel-pickup='cancelPickupOrder'
      @remind-seatbelt='remindSeatbeltNow'
      @set-regen='setRegen'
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

          <!-- 电子监控测速龙门架标注 -->
          <g v-for='cam in GZ_TRAFFIC_CAMERAS.filter(c => c.kind === "speed_line")' :key='`mc-${cam.id}`' :transform='`translate(${cam.x} ${cam.z})`'>
            <rect x='-18' y='-14' width='36' height='28' rx='6' fill='#0ea5e9' stroke='#09131e' stroke-width='4'/>
            <text y='6' fill='#ffffff' font-size='17' font-weight='800' text-anchor='middle'>{{ cam.speedLimitKmh }}</text>
          </g>

          <g v-for='poi in visiblePois' :key='`mp-${poi.id}`' :transform='`translate(${poi.parkX} ${poi.parkZ})`'>
            <rect x='-15' y='-15' width='30' height='30' rx='6'
              :fill='poi.kind === "home" ? "#34e89e" : poi.kind === "charger" ? "#26c97f" : poi.kind === "shop" ? "#ff9f43" : poi.kind === "repair" ? "#4ca8ff" : poi.kind === "guard" ? "#ff5c72" : "#ffd457"'
              stroke='#101218' stroke-width='4'/>
            <text y='-22' fill='#f2f6ff' font-size='22' font-weight='700' text-anchor='middle'>{{ poi.name }}</text>
          </g>

          <circle v-for='d in hud.miniDots' :key='`md-${d.id}`' :cx='d.x' :cy='d.z' :r='d.r * 2.1' :fill='d.color' opacity='.85'/>

          <!-- 停靠泊位高亮 -->
          <g v-if='hud.hasTarget' :transform='`translate(${hud.targetX} ${hud.targetZ})`'>
            <circle r='40' :fill='effectiveStage === "to_pickup" ? "#22e3a8" : "#ffd457"' fill-opacity='.24' :stroke='effectiveStage === "to_pickup" ? "#22e3a8" : "#ffd457"' stroke-width='7'/>
            <text y='64' :fill='effectiveStage === "to_pickup" ? "#6bffd4" : "#ffe68a"' font-size='24' font-weight='800' text-anchor='middle'>
              {{ effectiveStage === 'to_pickup' ? '上车停靠区' : '下客停靠区' }}
            </text>
          </g>

          <!-- 乘客站立位置独立高亮 -->
          <g v-if='hud.hasPassengerMarker' :transform='`translate(${hud.passengerX} ${hud.passengerZ})`'>
            <circle r='22' fill='#38f2ff' stroke='#09131e' stroke-width='5'/>
            <text y='-34' fill='#7bf7ff' font-size='24' font-weight='800' text-anchor='middle'>
              乘客：{{ currentOrder?.passengerName }}
            </text>
          </g>

          <g :transform='`translate(${hud.playerX} ${hud.playerZ}) rotate(${(-hud.playerYaw * 180) / Math.PI + 180})`'>
            <polygon points='0,-44 28,30 0,14 -28,30' fill='#54ffa8' stroke='#0e1118' stroke-width='6'/>
          </g>
        </svg>

        <div class='gta-map-legend'>
          <span><i style='background:#54ffa8'/>我的网约车</span>
          <span><i style='background:#38f2ff'/>候车乘客位置</span>
          <span><i style='background:#22e3a8'/>上车停靠泊位</span>
          <span><i style='background:#ffd457'/>下客停靠泊位</span>
          <span><i style='background:#2b8071'/>A/B级含非机动车道</span>
          <span><i style='background:#e0b84c'/>D级仅限电动车微巷</span>
          <span><i style='background:#ff6680'/>流式车流 ({{ hud.movingCount }})</span>
          <span class='gta-map-tip'>按 {{ formatKeyCode(bindings.drive_citymap) }} 或 Esc 返回驾驶</span>
        </div>
      </div>
    </div>
  </div>
</template>
