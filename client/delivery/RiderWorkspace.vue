<script setup lang='ts'>
import { computed, onMounted, onUnmounted, ref, shallowRef, watch } from 'vue'
import {
  Bike, BookOpen, CheckCircle2, ClipboardList, CloudRain, Compass, Eye, HardHat,
  Map as MapIcon, Menu, Navigation, Pause, Phone, Play, RotateCcw, ShieldAlert, Sun, Wallet, X,
} from 'lucide-vue-next'
import {
  DELIVERY_CONFIG,
  dropoffEffort,
  formatClockMin,
} from '../../shared/delivery'
import type { DeliveryAction, DeliveryOrder } from '../../shared/delivery'
import { slots, week } from '../../shared/game'
import type { Game } from '../../shared/game'
import {
  districtNameAt,
  findRoadRoute,
  GZ_BLOCKS,
  GZ_INTERSECTIONS,
  GZ_POIS,
  GZ_ROADS,
  LANE_ZONE_LABEL,
  laneZoneAt,
  poiById,
  RIVER_MAX_Z,
  RIVER_MIN_Z,
  WORLD_HALF_X,
  WORLD_HALF_Z,
} from '../../shared/gzMap'
import type { LaneZone, RoutePoint } from '../../shared/gzMap'
import { DriveEngine3D } from '../drive3d/physics3d'
import type { DriveControls, WeatherMode } from '../drive3d/physics3d'
import { GuangzhouScene3D } from '../drive3d/scene3d'
import type { CameraMode } from '../drive3d/scene3d'
import { generateGuangzhouScenarios } from '../drive3d/traffic3d'
import { buildStaticColliders, roadNameAt } from '../drive3d/world'
import type { GzOrder } from '../drive3d/world'
import { useKeybindings } from '../keybindings'
import RiderPhone from './RiderPhone.vue'
import { useDelivery } from './useDelivery'
import './delivery.css'

const props = defineProps<{
  game: Game
  locked: boolean
  applyGame: (next: Game) => void
}>()

const emit = defineEmits<{
  ledger: []
  pause: []
}>()

const gameRef = shallowRef<Game | undefined>(props.game)
watch(() => props.game, next => { gameRef.value = next })

const { pending, toast, toastTone, sendDelivery } = useDelivery(gameRef, props.applyGame)
const { bindings, formatKeyCode } = useKeybindings()

const shift = computed(() => props.game.delivery!)
const daily = computed(() => props.game.riderDaily!)

const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches

// 电脑端骑手实时位置、速度与当前车道区（由共享 DriveEngine3D + GuangzhouScene3D 实时驱动）
const riderX = ref(shift.value.riderX)
const riderZ = ref(shift.value.riderZ)
const riderYaw = ref(shift.value.riderYaw)
const speed = ref(0)
const speedKmh = ref(0)
const currentZone = ref<LaneZone>('sidewalk')
const currentRoad = ref(roadNameAt(shift.value.riderX, shift.value.riderZ))
const currentDistrict = ref(districtNameAt(shift.value.riderX, shift.value.riderZ))
const cameraMode = ref<CameraMode>('third')
const weatherMode = ref<WeatherMode>('clear')
const showHitbox = ref(false)
const overviewMap = ref(false)
const autoCruise = ref(false)

const phoneOpen = ref(false)
const phoneTab = ref<'hall' | 'active' | 'records'>('hall')
const windowInactive = ref(false)

const keys = new Set<string>()
const stageBoxRef = ref<HTMLDivElement>()
const canvas3dRef = ref<HTMLCanvasElement>()
const radarCanvasRef = ref<HTMLCanvasElement>()
const overviewCanvasRef = ref<HTMLCanvasElement>()

const initialHome = poiById('home.shipai_201')
const initialOrder: GzOrder = {
  stage: 'pickup',
  title: '广州外卖骑行',
  task: '待接单',
  destinationName: initialHome.name,
  finishLabel: '停稳交接',
  passenger: '',
  passengerNote: '',
  startX: shift.value.riderX,
  startZ: shift.value.riderZ,
  startYaw: shift.value.riderYaw,
  targetX: initialHome.parkX,
  targetZ: initialHome.parkZ,
  targetRadius: initialHome.parkRadius + 4,
}

const staticColliders = buildStaticColliders('scooter')
const initialEntities = generateGuangzhouScenarios(props.game.slot, [
  { x: shift.value.riderX, z: shift.value.riderZ, radius: 24 },
  { x: initialHome.parkX, z: initialHome.parkZ, radius: 18 },
])
const engine = new DriveEngine3D(initialOrder, false, reduced, staticColliders, initialEntities, 'scooter')
const scene3d = shallowRef<GuangzhouScene3D | null>(null)

const focusedOrder = computed<DeliveryOrder | null>(() => {
  if (!shift.value.activeOrders.length) return null
  return shift.value.activeOrders.find(o => o.id === shift.value.focusOrderId) ?? shift.value.activeOrders[0]
})

const focusedPoi = computed(() => {
  const order = focusedOrder.value
  if (!order) return poiById('home.shipai_201')
  return poiById(order.status === 'assigned' ? order.pickupPoiId : order.dropoffPoiId)
})

const navRoute = computed(() =>
  findRoadRoute(riderX.value, riderZ.value, focusedPoi.value.parkX, focusedPoi.value.parkZ, 'scooter'),
)

const distanceToFocus = computed(() =>
  Math.round(Math.hypot(riderX.value - focusedPoi.value.parkX, riderZ.value - focusedPoi.value.parkZ)),
)

const arrivedAtFocus = computed(() =>
  !!focusedOrder.value && distanceToFocus.value <= focusedPoi.value.parkRadius + 24 && Math.abs(speed.value) < 1.2,
)

const pendingBadCount = computed(() =>
  shift.value.completedOrders.filter(o => o.reviewStatus === 'bad_pending').length,
)

const isStopped = computed(() => Math.abs(speed.value) < 0.8)

const laneCompliant = computed(() =>
  currentZone.value === 'bike_lane' || currentZone.value === 'motor_right' || currentZone.value === 'junction_transition',
)

const bannerText = computed(() => toast.value || shift.value.lastNotice || engine.state.feedback)
const bannerTone = computed(() => (toast.value ? toastTone.value : 'info'))

const cameraLabel = computed(() =>
  cameraMode.value === 'third' ? '第三人称' : cameraMode.value === 'first' ? '第一人称' : '高空俯视',
)

// 将当前焦点订单同步至 3D 目标光柱
watch(
  [focusedOrder, focusedPoi],
  ([order, poi]) => {
    engine.setMissionTarget({
      active: !!order,
      carrying: order?.status === 'picked_up',
      destinationName: poi.name,
      task: order ? (order.status === 'assigned' ? '取餐' : '送达') : '待接单',
      targetX: poi.parkX,
      targetZ: poi.parkZ,
      targetRadius: poi.parkRadius + 4,
    })
  },
  { immediate: true },
)

// 实时同步 3D 外卖骑手头盔显隐
watch(
  () => daily.value.helmetOn,
  on => {
    scene3d.value?.setRiderHelmet(on)
  },
)

// 服务端重置或切班时同步本地与 3D 坐标
watch(() => shift.value.shiftId, () => {
  riderX.value = shift.value.riderX
  riderZ.value = shift.value.riderZ
  riderYaw.value = shift.value.riderYaw
  speed.value = 0
  speedKmh.value = 0
  autoCruise.value = false
  engine.restoreVehicle({
    x: shift.value.riderX,
    z: shift.value.riderZ,
    yaw: shift.value.riderYaw,
    batteryPct: 100,
    regenLevel: 'off',
  })
})

function cycleCamera() {
  cameraMode.value = cameraMode.value === 'third' ? 'first' : cameraMode.value === 'first' ? 'top' : 'third'
}

function toggleWeather() {
  const next: WeatherMode = weatherMode.value === 'clear' ? 'rain' : 'clear'
  weatherMode.value = next
  engine.setWeather(next)
  scene3d.value?.setWeather(next)
}

function resetScooter() {
  autoCruise.value = false
  engine.resetToRoad()
  riderX.value = engine.state.x
  riderZ.value = engine.state.z
  riderYaw.value = engine.state.yaw
  speed.value = 0
  speedKmh.value = 0
}

function openPhone(targetTab: 'hall' | 'active' | 'records') {
  autoCruise.value = false
  speed.value = 0
  engine.state.speed = 0
  keys.clear()
  phoneTab.value = targetTab
  phoneOpen.value = true
}

function handlePhoneAction(action: DeliveryAction) {
  void sendDelivery(action)
}

function toggleHelmet() {
  if (!isStopped.value) return
  void sendDelivery({ type: 'toggle_helmet', helmetOn: !daily.value.helmetOn, stopped: true })
}

function toggleOnline() {
  void sendDelivery({ type: 'go_online' })
}

function finishOrExit() {
  const canAbort =
    !shift.value.online &&
    shift.value.completedOrders.length === 0 &&
    shift.value.policeTickets.length === 0 &&
    shift.value.accidents.length === 0
  void sendDelivery({ type: 'finish_shift', abortUnstarted: canAbort })
}

// 键盘控制（实时读取首页「按键设置」绑定；打开手机、大地图、暂停或窗口失焦时清空驾驶按键）
function onKeyDown(e: KeyboardEvent) {
  if (props.locked || windowInactive.value) return
  const code = e.code
  if (code === 'Escape') {
    if (overviewMap.value) overviewMap.value = false
    else if (phoneOpen.value) phoneOpen.value = false
    else emit('pause')
    return
  }
  if (code === bindings.rider_phone) {
    e.preventDefault()
    overviewMap.value = false
    if (phoneOpen.value) phoneOpen.value = false
    else openPhone(shift.value.activeOrders.length ? 'active' : 'hall')
    return
  }
  if (phoneOpen.value) return
  if (code === bindings.rider_map || code === bindings.drive_citymap) {
    e.preventDefault()
    overviewMap.value = !overviewMap.value
    if (overviewMap.value) {
      keys.clear()
      autoCruise.value = false
    }
    return
  }
  if (overviewMap.value) return
  if (code === bindings.drive_camera) {
    cycleCamera()
    return
  }
  if (code === bindings.drive_hitbox) {
    showHitbox.value = !showHitbox.value
    return
  }
  if (code === bindings.drive_reset) {
    resetScooter()
    return
  }
  if (code === bindings.rider_helmet && isStopped.value) {
    toggleHelmet()
    return
  }
  if (code === bindings.interact_confirm && arrivedAtFocus.value) {
    openPhone('active')
    return
  }
  const driveCodes = [
    bindings.drive_gas, bindings.drive_brake, bindings.drive_left, bindings.drive_right, bindings.drive_handbrake,
    'ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight',
  ]
  if (driveCodes.includes(code)) {
    e.preventDefault()
    autoCruise.value = false
    keys.add(code)
  }
}

function onKeyUp(e: KeyboardEvent) {
  keys.delete(e.code)
}

function onVisibilityOrBlur() {
  windowInactive.value = document.hidden || !document.hasFocus()
  if (windowInactive.value) {
    keys.clear()
    autoCruise.value = false
    speed.value = 0
    engine.state.speed = 0
  }
}

function resize3d() {
  const box = stageBoxRef.value
  if (!box || !scene3d.value) return
  scene3d.value.resize(box.clientWidth, box.clientHeight)
}

// 执勤路口防抖缓存（避免单帧重复发送）
const recentIntersectionHit = new Map<string, number>()

function checkEnforcementIntersections() {
  if (!shift.value.online || shift.value.forcedEndReason) return
  const now = performance.now()
  for (const inter of GZ_INTERSECTIONS) {
    if (!inter.enforcement) continue
    const d = Math.hypot(riderX.value - inter.x, riderZ.value - inter.z)
    // 在路口 18m 转弯过渡区外侧（19~30m）采样横向车道，避免误判过渡区豁免
    if (d <= 30 && d >= 19) {
      const last = recentIntersectionHit.get(inter.id) ?? 0
      if (now - last > 12000) {
        recentIntersectionHit.set(inter.id, now)
        const zone = laneZoneAt(riderX.value, riderZ.value, riderYaw.value)
        void sendDelivery(
          { type: 'police_check', intersectionId: inter.id, laneZone: zone, x: riderX.value, z: riderZ.value },
          { silentBusy: true },
        )
      }
    }
  }
}

/** 沿真实广州路网折线推进（含自动利用 D 级城中村微巷抄近路） */
function stepAutoCruise(dt: number) {
  const pts: RoutePoint[] = navRoute.value.points
  if (pts.length < 2) {
    autoCruise.value = false
    engine.syncExternalPose(dt, riderX.value, riderZ.value, riderYaw.value, 0, 0)
    speed.value = 0
    speedKmh.value = 0
    return
  }
  const next = pts[1]
  const dx = next.x - riderX.value
  const dz = next.z - riderZ.value
  const dist = Math.hypot(dx, dz)
  const cruiseSpeed = 14.2 // 约 51 km/h 真实 3D 城中村/非机动车道巡航速度
  if (dist < 2.8) {
    riderX.value = next.x
    riderZ.value = next.z
    if (pts.length <= 2) {
      autoCruise.value = false
      engine.syncExternalPose(dt, riderX.value, riderZ.value, riderYaw.value, 0, 0)
      speed.value = 0
      speedKmh.value = 0
      return
    }
    engine.syncExternalPose(dt, riderX.value, riderZ.value, riderYaw.value, cruiseSpeed, 0)
    speed.value = cruiseSpeed
    speedKmh.value = Math.round(cruiseSpeed * 3.6)
  } else {
    const targetYaw = Math.atan2(dx, dz)
    let yawDiff = targetYaw - riderYaw.value
    while (yawDiff > Math.PI) yawDiff -= Math.PI * 2
    while (yawDiff < -Math.PI) yawDiff += Math.PI * 2
    const steerHint = Math.max(-0.42, Math.min(0.42, yawDiff * 1.4))
    riderYaw.value = targetYaw
    const step = Math.min(dist, cruiseSpeed * dt)
    riderX.value += (dx / dist) * step
    riderZ.value += (dz / dist) * step
    engine.syncExternalPose(dt, riderX.value, riderZ.value, riderYaw.value, cruiseSpeed, steerHint)
    speed.value = cruiseSpeed
    speedKmh.value = Math.round(cruiseSpeed * 3.6)
  }
}

function readDriveControls(): DriveControls {
  return {
    gas: keys.has(bindings.drive_gas) || keys.has('ArrowUp'),
    brake: keys.has(bindings.drive_brake) || keys.has('ArrowDown'),
    left: keys.has(bindings.drive_left) || keys.has('ArrowLeft'),
    right: keys.has(bindings.drive_right) || keys.has('ArrowRight'),
    handbrake: keys.has(bindings.drive_handbrake),
  }
}

function draw2dMapCanvas(canvas: HTMLCanvasElement | undefined, fullOverview: boolean) {
  if (!canvas) return
  const w = canvas.clientWidth
  const h = canvas.clientHeight
  if (!w || !h) return
  const dpr = Math.min(window.devicePixelRatio || 1, 2)
  if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) {
    canvas.width = Math.round(w * dpr)
    canvas.height = Math.round(h * dpr)
  }
  const ctx = canvas.getContext('2d')
  if (!ctx) return
  ctx.save()
  ctx.scale(dpr, dpr)

  ctx.fillStyle = '#0f1722'
  ctx.fillRect(0, 0, w, h)

  const scale = fullOverview
    ? Math.min((w - 56) / (WORLD_HALF_X * 2), (h - 56) / (WORLD_HALF_Z * 2))
    : 0.34
  const camX = fullOverview ? 0 : riderX.value
  const camZ = fullOverview ? 0 : riderZ.value

  const toSx = (wx: number) => w / 2 + (wx - camX) * scale
  const toSy = (wz: number) => h / 2 + (wz - camZ) * scale

  // 珠江水域
  ctx.fillStyle = '#123952'
  ctx.fillRect(toSx(-WORLD_HALF_X), toSy(RIVER_MIN_Z), WORLD_HALF_X * 2 * scale, (RIVER_MAX_Z - RIVER_MIN_Z) * scale)

  // 城市街区
  for (const b of GZ_BLOCKS) {
    ctx.fillStyle = b.district === 'park' ? '#17322a' : b.district === 'cbd' ? '#1c2838' : '#1b222e'
    ctx.strokeStyle = 'rgba(255,255,255,0.06)'
    ctx.lineWidth = 1
    const x = toSx(b.minX)
    const y = toSy(b.minZ)
    const bw = (b.maxX - b.minX) * scale
    const bh = (b.maxZ - b.minZ) * scale
    ctx.fillRect(x, y, bw, bh)
    ctx.strokeRect(x, y, bw, bh)
  }

  // 四级道路、青绿非机动车道与黄虚线 D 级微巷
  for (const r of GZ_ROADS) {
    const rw = Math.max(2.5, r.width * scale)
    ctx.lineCap = 'butt'
    ctx.beginPath()
    if (r.axis === 'x') {
      ctx.moveTo(toSx(r.start), toSy(r.coord))
      ctx.lineTo(toSx(r.end), toSy(r.coord))
    } else {
      ctx.moveTo(toSx(r.coord), toSy(r.start))
      ctx.lineTo(toSx(r.coord), toSy(r.end))
    }
    ctx.strokeStyle = r.grade === 'D' ? '#5c4b2c' : '#2c3747'
    ctx.lineWidth = rw
    ctx.stroke()

    if (r.hasBikeLane) {
      const offset = (r.width / 2 - r.bikeLaneWidth / 2) * scale
      ctx.strokeStyle = '#1fa88a'
      ctx.lineWidth = Math.max(1.2, r.bikeLaneWidth * scale)
      for (const sign of [-1, 1]) {
        ctx.beginPath()
        if (r.axis === 'x') {
          ctx.moveTo(toSx(r.start), toSy(r.coord) + sign * offset)
          ctx.lineTo(toSx(r.end), toSy(r.coord) + sign * offset)
        } else {
          ctx.moveTo(toSx(r.coord) + sign * offset, toSy(r.start))
          ctx.lineTo(toSx(r.coord) + sign * offset, toSy(r.end))
        }
        ctx.stroke()
      }
    } else if (r.grade === 'D') {
      ctx.save()
      ctx.setLineDash([4, 3])
      ctx.strokeStyle = '#f2b632'
      ctx.lineWidth = 1.4
      ctx.stroke()
      ctx.restore()
    }
  }

  // 方案 B 执勤路口红圈
  for (const ix of GZ_INTERSECTIONS) {
    if (!ix.enforcement) continue
    ctx.beginPath()
    ctx.arc(toSx(ix.x), toSy(ix.z), fullOverview ? 6 : 4, 0, Math.PI * 2)
    ctx.fillStyle = 'rgba(239, 68, 68, 0.30)'
    ctx.fill()
    ctx.strokeStyle = '#ef4444'
    ctx.lineWidth = 1.2
    ctx.stroke()
  }

  // 紫粉沿路折线导航
  if (navRoute.value.points.length >= 2) {
    ctx.beginPath()
    navRoute.value.points.forEach((p, idx) => {
      if (idx === 0) ctx.moveTo(toSx(p.x), toSy(p.z))
      else ctx.lineTo(toSx(p.x), toSy(p.z))
    })
    ctx.strokeStyle = '#e879f9'
    ctx.lineWidth = fullOverview ? 3.5 : 2.8
    ctx.lineJoin = 'round'
    ctx.stroke()
  }

  // 28 个核心语义 POI 点位
  const focusId = focusedPoi.value.id
  for (const poi of GZ_POIS) {
    const sx = toSx(poi.parkX)
    const sy = toSy(poi.parkZ)
    const isFocus = poi.id === focusId
    ctx.beginPath()
    ctx.arc(sx, sy, isFocus ? (fullOverview ? 7.5 : 5.5) : (fullOverview ? 4 : 3), 0, Math.PI * 2)
    ctx.fillStyle = isFocus
      ? '#f2b632'
      : poi.kind === 'shop'
        ? '#fb923c'
        : poi.kind === 'dropoff'
          ? '#60a5fa'
          : poi.kind === 'charger'
            ? '#34d399'
            : '#94a3b8'
    ctx.fill()
    if (isFocus || fullOverview) {
      ctx.font = isFocus ? 'bold 11px system-ui' : '10px system-ui'
      ctx.fillStyle = isFocus ? '#fff3c4' : 'rgba(226, 232, 240, 0.8)'
      ctx.fillText(poi.name, sx + 8, sy + 3)
    }
  }

  // 九号电动车玩家朝向箭头
  const px = toSx(riderX.value)
  const py = toSy(riderZ.value)
  ctx.save()
  ctx.translate(px, py)
  ctx.rotate(-riderYaw.value + Math.PI)
  ctx.beginPath()
  ctx.moveTo(0, -10)
  ctx.lineTo(6.5, 7.5)
  ctx.lineTo(0, 3.8)
  ctx.lineTo(-6.5, 7.5)
  ctx.closePath()
  ctx.fillStyle = daily.value.helmetOn ? '#22d3ee' : '#f97316'
  ctx.fill()
  ctx.strokeStyle = '#fff'
  ctx.lineWidth = 1.6
  ctx.stroke()
  ctx.restore()

  ctx.restore()
}

let rafId = 0
let lastTs = 0
let clockAccumSec = 0

function loop(ts: number) {
  rafId = requestAnimationFrame(loop)
  const dt = lastTs ? Math.min(0.05, (ts - lastTs) / 1000) : 0.016
  lastTs = ts

  const pausedClock = props.locked || windowInactive.value
  const pausedDrive = pausedClock || phoneOpen.value || overviewMap.value
  const controls = pausedDrive
    ? { gas: false, brake: false, left: false, right: false, handbrake: false }
    : readDriveControls()

  if (!pausedDrive) {
    if (autoCruise.value) {
      stepAutoCruise(dt)
    } else {
      engine.step(dt, controls)
      riderX.value = engine.state.x
      riderZ.value = engine.state.z
      riderYaw.value = engine.state.yaw
      speed.value = engine.state.speed
      speedKmh.value = Math.round(Math.abs(engine.state.speed) * 3.6)
    }
    currentZone.value = laneZoneAt(riderX.value, riderZ.value, riderYaw.value)
    currentRoad.value = roadNameAt(riderX.value, riderZ.value)
    currentDistrict.value = districtNameAt(riderX.value, riderZ.value)
    checkEnforcementIntersections()
  }

  // 按已确认默认配置：打开虚拟手机时继续计时，正式暂停/账本/失焦时冻结
  if (!pausedClock && shift.value.online && !shift.value.forcedEndReason) {
    clockAccumSec += dt
    const syncStepSec = DELIVERY_CONFIG.realSecondsPerGameMin * 0.5
    if (clockAccumSec >= syncStepSec) {
      const deltaMin = Number((clockAccumSec / DELIVERY_CONFIG.realSecondsPerGameMin).toFixed(2))
      clockAccumSec = 0
      void sendDelivery(
        { type: 'tick', deltaMin, x: riderX.value, z: riderZ.value, yaw: riderYaw.value },
        { silentBusy: true },
      )
    }
  }

  const braking = controls.brake || controls.handbrake
  scene3d.value?.render(engine, cameraMode.value, braking, showHitbox.value, dt)
  draw2dMapCanvas(radarCanvasRef.value, false)
  if (overviewMap.value) {
    draw2dMapCanvas(overviewCanvasRef.value, true)
  }
}

onMounted(() => {
  if (canvas3dRef.value) {
    const s = new GuangzhouScene3D(canvas3dRef.value, engine, props.game.slot, 'scooter')
    s.setRiderHelmet(daily.value.helmetOn)
    scene3d.value = s
    resize3d()
  }
  window.addEventListener('resize', resize3d)
  window.addEventListener('keydown', onKeyDown)
  window.addEventListener('keyup', onKeyUp)
  window.addEventListener('blur', onVisibilityOrBlur)
  window.addEventListener('focus', onVisibilityOrBlur)
  document.addEventListener('visibilitychange', onVisibilityOrBlur)
  currentZone.value = laneZoneAt(riderX.value, riderZ.value, riderYaw.value)
  rafId = requestAnimationFrame(loop)
})

onUnmounted(() => {
  cancelAnimationFrame(rafId)
  window.removeEventListener('resize', resize3d)
  window.removeEventListener('keydown', onKeyDown)
  window.removeEventListener('keyup', onKeyUp)
  window.removeEventListener('blur', onVisibilityOrBlur)
  window.removeEventListener('focus', onVisibilityOrBlur)
  document.removeEventListener('visibilitychange', onVisibilityOrBlur)
  scene3d.value?.dispose()
  scene3d.value = null
})
</script>

<template>
  <section ref='stageBoxRef' class='rider-shell'>
    <canvas ref='canvas3dRef' class='rider-canvas'/>

    <!-- 顶部状态与系统按钮 -->
    <div class='rider-topbar'>
      <div class='rider-bar-group'>
        <span class='rider-pill'>
          <Bike :size='15'/> {{ week[game.day] }} · {{ slots[game.slot] }} · {{ formatClockMin(game.slot, shift.clockMin) }} / {{ formatClockMin(game.slot, shift.shiftEndMin) }}
        </span>
        <span class='rider-pill cash'>
          <Wallet :size='15'/> ¥{{ game.cash }}
        </span>
        <span class='rider-pill'>
          {{ speedKmh }} km/h · {{ currentDistrict }} · {{ currentRoad }}
        </span>
        <span class='rider-pill' :class='daily.stamina < 25 ? "danger" : daily.stamina < 50 ? "warn" : "ok"'>
          体力 {{ daily.stamina }}/{{ DELIVERY_CONFIG.staminaMax }}
        </span>
        <span class='rider-pill' :class='daily.policeViolationsToday >= 2 ? "danger" : ""'>
          <ShieldAlert :size='14'/> 执勤违章 {{ daily.policeViolationsToday }}/{{ DELIVERY_CONFIG.policeImpoundThreshold }}
        </span>
        <span class='rider-pill' :class='laneCompliant ? "ok" : "warn"'>
          {{ LANE_ZONE_LABEL[currentZone] }}
        </span>
      </div>

      <div class='rider-bar-group'>
        <button class='rider-btn' title='切换晴朗 / 岭南阵雨（湿滑路面与雨丝效果）' @click='toggleWeather'>
          <CloudRain v-if='weatherMode === "rain"' :size='15'/>
          <Sun v-else :size='15'/>
          {{ weatherMode === 'rain' ? '岭南阵雨' : '晴朗' }}
        </button>
        <button class='rider-btn' title='切换骑行视角 (V)' @click='cycleCamera'>
          <Eye :size='15'/> {{ cameraLabel }}
        </button>
        <button class='rider-btn' title='复位至最近非机动车道 (R)' @click='resetScooter'>
          <RotateCcw :size='15'/> 回正
        </button>
        <button class='rider-btn' @click='overviewMap = !overviewMap'>
          <MapIcon :size='15'/> 广州全图 ({{ formatKeyCode(bindings.rider_map) }})
        </button>
        <button class='rider-btn' @click='emit("ledger")'>
          <BookOpen :size='15'/> 账本
        </button>
        <button class='rider-btn' @click='emit("pause")'>
          <Pause :size='15'/> 暂停
        </button>
        <button class='rider-btn primary' :disabled='pending' @click='finishOrExit'>
          {{ !shift.online && !shift.completedOrders.length ? '下车返回（不占班）' : '收工结算' }}
        </button>
      </div>
    </div>

    <!-- 顶部消息提示条（不弹窗打断骑行） -->
    <div v-if='bannerText' class='rider-notice-banner' :class='bannerTone'>
      {{ bannerText }}
    </div>

    <!-- 左下角 GPS 沿路雷达 + 下一站摘要与操控指引 -->
    <div class='rider-hud-left'>
      <div class='rider-radar-box' title='点击展开 3.2km 广州全城地图' @click='overviewMap = true'>
        <canvas ref='radarCanvasRef' class='rider-radar-canvas'/>
        <span class='rider-radar-tag'>青绿=非机动车道 · 黄虚=微巷</span>
      </div>

      <div class='rider-next-card'>
        <template v-if='focusedOrder'>
          <h4>
            <Navigation :size='14' style='vertical-align:middle'/>
            {{ focusedOrder.status === 'assigned' ? `前往取餐：${focusedOrder.pickupName}` : `前往交付：${focusedOrder.dropoffName}` }}
          </h4>
          <p>
            餐袋 <b>{{ focusedOrder.bagCode }} 号</b> · 沿路 {{ navRoute.distanceMeters }}m ·
            最晚 {{ formatClockMin(game.slot, focusedOrder.promisedAtMin) }}
            （{{ Math.round(focusedOrder.promisedAtMin - shift.clockMin) >= 0 ? `余 ${Math.round(focusedOrder.promisedAtMin - shift.clockMin)} 分` : `超时 ${Math.abs(Math.round(focusedOrder.promisedAtMin - shift.clockMin))} 分` }}）
          </p>
        </template>
        <template v-else>
          <h4><Compass :size='14' style='vertical-align:middle'/> {{ shift.online ? '暂无在手订单' : '石牌东 201 · 待上线' }}</h4>
          <p>
            {{ shift.online ? '点右下角「接单大厅」挑顺路多单或等后台强派；电动车可走青绿非机动车道与城中村 D 级微巷。' : '上车不占班次。建议先佩戴头盔，再点「上线接单」开始跑外卖。' }}
          </p>
        </template>
      </div>

      <div class='rider-controls-hint'>
        <span>{{ formatKeyCode(bindings.drive_gas) }}/{{ formatKeyCode(bindings.drive_left) }}/{{ formatKeyCode(bindings.drive_brake) }}/{{ formatKeyCode(bindings.drive_right) }} 骑行 · {{ formatKeyCode(bindings.drive_camera) }} 视角 · {{ formatKeyCode(bindings.rider_helmet) }} 头盔 · {{ formatKeyCode(bindings.rider_phone) }} 手机 · {{ formatKeyCode(bindings.rider_map) }} 全图</span>
        <button
          v-if='focusedOrder'
          class='phone-mini-btn amber'
          @click='autoCruise = !autoCruise'
        >
          {{ autoCruise ? '停止巡航' : '沿路巡航' }}
        </button>
      </div>
    </div>

    <!-- 到站停稳快捷交接条 -->
    <div v-if='arrivedAtFocus && focusedOrder' class='rider-arrival-bar'>
      <span>
        已停稳在 <b>{{ focusedPoi.name }}</b>
        <template v-if='focusedOrder.status === "picked_up" && dropoffEffort(focusedOrder.floors, focusedOrder.hasElevator, focusedOrder.hasLocker).needsStairDecision'>
          （{{ focusedOrder.floors }} 楼无电梯）
        </template>
      </span>
      <button class='rider-btn primary' @click='openPhone("active")'>
        <CheckCircle2 :size='15'/>
        {{ focusedOrder.status === 'assigned' ? '核对袋号取餐 (Enter)' : '开始楼栋交付 (Enter)' }}
      </button>
    </div>

    <!-- 右下角固定外卖工具栏：[佩戴头盔] [接单大厅] [在送] [联系] [主菜单] -->
    <div class='rider-toolbar'>
      <div v-if='!shift.online' class='rider-toolbar-row'>
        <button class='rider-btn success' :disabled='pending' @click='toggleOnline'>
          <Play :size='15'/> 上线接单（开始本班）
        </button>
      </div>
      <div class='rider-toolbar-row'>
        <button
          class='rider-tool-btn'
          :class='daily.helmetOn ? "helmet-on" : "helmet-off"'
          :disabled='pending || !isStopped'
          :title='isStopped ? "停稳状态可切换佩戴头盔" : "骑行中不可操作头盔，请先停稳"'
          @click='toggleHelmet'
        >
          <HardHat :size='16'/> {{ daily.helmetOn ? '已佩戴' : '佩戴头盔' }}
        </button>
        <button class='rider-tool-btn' @click='openPhone("hall")'>
          <ClipboardList :size='16'/> 接单大厅
          <span class='rider-badge'>{{ shift.hallOffers.length }}</span>
        </button>
        <button class='rider-tool-btn' @click='openPhone("active")'>
          <Bike :size='16'/> 在送
          <span class='rider-badge'>{{ shift.activeOrders.length }}</span>
        </button>
        <button class='rider-tool-btn' @click='openPhone("records")'>
          <Phone :size='16'/> 联系
          <span v-if='pendingBadCount' class='rider-badge alert'>{{ pendingBadCount }}</span>
        </button>
        <button class='rider-tool-btn' title='暂停、账本与返回主页 (Esc)' @click='emit("pause")'>
          <Menu :size='16'/> 主菜单
        </button>
      </div>
    </div>

    <!-- M 键 3.2km 广州全城 2D 总览地图弹窗 -->
    <div v-if='overviewMap' class='rider-map-modal' @click.self='overviewMap = false'>
      <div class='rider-map-panel'>
        <div class='rider-map-head'>
          <span>广州 3.2km 共享骑行全图（青绿=非机动车道 · 黄虚=D级穿村微巷 · 红圈=方案B执勤路口）</span>
          <button class='rider-btn' @click='overviewMap = false'><X :size='15'/> 关闭</button>
        </div>
        <canvas ref='overviewCanvasRef' class='rider-map-canvas'/>
      </div>
    </div>

    <!-- 屏幕中央虚拟 iPhone -->
    <RiderPhone
      v-if='phoneOpen'
      :slot='game.slot'
      :shift='shift'
      :daily='daily'
      :rider-x='riderX'
      :rider-z='riderZ'
      :initial-tab='phoneTab'
      :busy='pending'
      @action='handlePhoneAction'
      @close='phoneOpen = false'
    />
  </section>
</template>
