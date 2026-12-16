<script setup lang='ts'>
import { computed, onMounted, onUnmounted, ref, shallowRef, watch } from 'vue'
import {
  Bike, BookOpen, CheckCircle2, ClipboardList, Compass, HardHat,
  Map as MapIcon, Menu, Navigation, Pause, Phone, Play, ShieldAlert, Wallet,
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

// 电脑端骑手实时位置、速度与当前车道区（与后续 3D 视口保持同一状态契约）
const riderX = ref(shift.value.riderX)
const riderZ = ref(shift.value.riderZ)
const riderYaw = ref(shift.value.riderYaw)
const speed = ref(0)
const currentZone = ref<LaneZone>('sidewalk')
const overviewMap = ref(false)
const autoCruise = ref(false)

const phoneOpen = ref(false)
const phoneTab = ref<'hall' | 'active' | 'records'>('hall')
const windowInactive = ref(false)

const keys = new Set<string>()
const canvasRef = ref<HTMLCanvasElement>()

// 服务端重置或切班时同步本地坐标
watch(() => shift.value.shiftId, () => {
  riderX.value = shift.value.riderX
  riderZ.value = shift.value.riderZ
  riderYaw.value = shift.value.riderYaw
  speed.value = 0
  autoCruise.value = false
})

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

const bannerText = computed(() => toast.value || shift.value.lastNotice)
const bannerTone = computed(() => (toast.value ? toastTone.value : 'info'))

function openPhone(targetTab: 'hall' | 'active' | 'records') {
  autoCruise.value = false
  speed.value = 0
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

// 键盘控制（实时读取首页「按键设置」绑定；打开手机、正式暂停、账本或窗口失焦时清空驾驶按键）
function onKeyDown(e: KeyboardEvent) {
  if (props.locked || windowInactive.value) return
  const code = e.code
  if (code === 'Escape') {
    if (phoneOpen.value) phoneOpen.value = false
    else emit('pause')
    return
  }
  if (code === bindings.rider_phone) {
    e.preventDefault()
    if (phoneOpen.value) phoneOpen.value = false
    else openPhone(shift.value.activeOrders.length ? 'active' : 'hall')
    return
  }
  if (phoneOpen.value) return
  if (code === bindings.rider_map) {
    overviewMap.value = !overviewMap.value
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
  }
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
    speed.value = 0
    return
  }
  const next = pts[1]
  const dx = next.x - riderX.value
  const dz = next.z - riderZ.value
  const dist = Math.hypot(dx, dz)
  const cruiseSpeed = 24 // 视觉调试舒适骑行速度（m/s）
  if (dist < 4) {
    riderX.value = next.x
    riderZ.value = next.z
    if (pts.length <= 2) {
      autoCruise.value = false
      speed.value = 0
    }
    return
  }
  const yaw = Math.atan2(dx, dz)
  riderYaw.value = yaw
  speed.value = cruiseSpeed
  const step = Math.min(dist, cruiseSpeed * dt)
  riderX.value += (dx / dist) * step
  riderZ.value += (dz / dist) * step
}

function stepManualDrive(dt: number) {
  const gas = keys.has(bindings.drive_gas) || keys.has('ArrowUp')
  const brake = keys.has(bindings.drive_brake) || keys.has('ArrowDown')
  const left = keys.has(bindings.drive_left) || keys.has('ArrowLeft')
  const right = keys.has(bindings.drive_right) || keys.has('ArrowRight')
  const handbrake = keys.has(bindings.drive_handbrake)

  if (handbrake) {
    speed.value *= Math.max(0, 1 - dt * 8)
    if (Math.abs(speed.value) < 0.3) speed.value = 0
  } else if (gas) {
    speed.value = Math.min(26, speed.value + 22 * dt)
  } else if (brake) {
    speed.value = Math.max(-8, speed.value - 28 * dt)
  } else {
    speed.value *= Math.max(0, 1 - dt * 3.5)
    if (Math.abs(speed.value) < 0.25) speed.value = 0
  }

  const steerDir = (left ? 1 : 0) - (right ? 1 : 0)
  if (steerDir !== 0 && Math.abs(speed.value) > 0.3) {
    riderYaw.value += steerDir * 2.4 * dt * (speed.value >= 0 ? 1 : -1)
  }

  const nx = Math.max(-WORLD_HALF_X + 30, Math.min(WORLD_HALF_X - 30, riderX.value + Math.sin(riderYaw.value) * speed.value * dt))
  const nz = Math.max(-WORLD_HALF_Z + 30, Math.min(WORLD_HALF_Z - 30, riderZ.value + Math.cos(riderYaw.value) * speed.value * dt))
  // 防止电动车驶入珠江水域（仅允许沿三座跨江大桥通过）
  const inRiver = nz > RIVER_MIN_Z && nz < RIVER_MAX_Z
  const onBridge = GZ_ROADS.some(r => r.bridge && Math.abs(nx - r.coord) <= r.width / 2)
  if (!inRiver || onBridge) {
    riderX.value = nx
    riderZ.value = nz
  } else {
    speed.value = 0
  }
}

function drawCityCanvas() {
  const canvas = canvasRef.value
  if (!canvas) return
  const dpr = Math.min(window.devicePixelRatio || 1, 2)
  const w = canvas.clientWidth
  const h = canvas.clientHeight
  if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) {
    canvas.width = Math.round(w * dpr)
    canvas.height = Math.round(h * dpr)
  }
  const ctx = canvas.getContext('2d')
  if (!ctx) return
  ctx.save()
  ctx.scale(dpr, dpr)

  // 背景底色
  ctx.fillStyle = '#0f1722'
  ctx.fillRect(0, 0, w, h)

  const scale = overviewMap.value
    ? Math.min((w - 80) / (WORLD_HALF_X * 2), (h - 140) / (WORLD_HALF_Z * 2))
    : 0.72
  const camX = overviewMap.value ? 0 : riderX.value
  const camZ = overviewMap.value ? 0 : riderZ.value

  const toSx = (wx: number) => w / 2 + (wx - camX) * scale
  const toSy = (wz: number) => h / 2 + (wz - camZ) * scale

  // 珠江水域
  ctx.fillStyle = '#123952'
  ctx.fillRect(toSx(-WORLD_HALF_X), toSy(RIVER_MIN_Z), WORLD_HALF_X * 2 * scale, (RIVER_MAX_Z - RIVER_MIN_Z) * scale)

  // 城市街区地块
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

  // 四级道路与青绿独立非机动车道 / D 级城中村微巷
  for (const r of GZ_ROADS) {
    const rw = Math.max(3, r.width * scale)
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
      ctx.lineWidth = Math.max(1.5, r.bikeLaneWidth * scale)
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
      ctx.setLineDash([6, 4])
      ctx.strokeStyle = '#f2b632'
      ctx.lineWidth = 1.5
      ctx.stroke()
      ctx.restore()
    }
  }

  // 执勤路口标记（方案 B 交警点）
  for (const ix of GZ_INTERSECTIONS) {
    if (!ix.enforcement) continue
    ctx.beginPath()
    ctx.arc(toSx(ix.x), toSy(ix.z), Math.max(5, 8 * scale), 0, Math.PI * 2)
    ctx.fillStyle = 'rgba(239, 68, 68, 0.28)'
    ctx.fill()
    ctx.strokeStyle = '#ef4444'
    ctx.lineWidth = 1.5
    ctx.stroke()
  }

  // 当前真实沿路导航紫粉折线
  if (navRoute.value.points.length >= 2) {
    ctx.beginPath()
    navRoute.value.points.forEach((p, idx) => {
      if (idx === 0) ctx.moveTo(toSx(p.x), toSy(p.z))
      else ctx.lineTo(toSx(p.x), toSy(p.z))
    })
    ctx.strokeStyle = '#e879f9'
    ctx.lineWidth = 4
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
    ctx.arc(sx, sy, isFocus ? 9 : 4.5, 0, Math.PI * 2)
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
    if (isFocus || !overviewMap.value) {
      ctx.font = isFocus ? 'bold 12px system-ui' : '11px system-ui'
      ctx.fillStyle = isFocus ? '#fff3c4' : 'rgba(226, 232, 240, 0.78)'
      ctx.fillText(poi.name, sx + 10, sy + 4)
    }
  }

  // 九号电动车玩家图标（含朝向箭头与头盔环）
  const px = toSx(riderX.value)
  const py = toSy(riderZ.value)
  ctx.save()
  ctx.translate(px, py)
  ctx.rotate(-riderYaw.value + Math.PI)
  ctx.beginPath()
  ctx.moveTo(0, -13)
  ctx.lineTo(8, 10)
  ctx.lineTo(0, 5)
  ctx.lineTo(-8, 10)
  ctx.closePath()
  ctx.fillStyle = daily.value.helmetOn ? '#22d3ee' : '#f97316'
  ctx.fill()
  ctx.strokeStyle = '#fff'
  ctx.lineWidth = 2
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
  const pausedDrive = pausedClock || phoneOpen.value

  if (!pausedDrive) {
    if (autoCruise.value) stepAutoCruise(dt)
    else stepManualDrive(dt)
    currentZone.value = laneZoneAt(riderX.value, riderZ.value, riderYaw.value)
    checkEnforcementIntersections()
  }

  // 按已确认默认配置：打开虚拟手机时继续计时，正式暂停/账本/失焦时冻结
  if (!pausedClock && shift.value.online && !shift.value.forcedEndReason) {
    clockAccumSec += dt
    // 每满 0.5 游戏分钟（默认 5 秒现实时间）与服务端同步一次游戏钟与坐标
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

  drawCityCanvas()
}

onMounted(() => {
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
  window.removeEventListener('keydown', onKeyDown)
  window.removeEventListener('keyup', onKeyUp)
  window.removeEventListener('blur', onVisibilityOrBlur)
  window.removeEventListener('focus', onVisibilityOrBlur)
  document.removeEventListener('visibilitychange', onVisibilityOrBlur)
})
</script>

<template>
  <section class='rider-shell'>
    <canvas ref='canvasRef' class='rider-canvas'/>

    <!-- 顶部状态与系统按钮 -->
    <div class='rider-topbar'>
      <div class='rider-bar-group'>
        <span class='rider-pill'>
          <Bike :size='15'/> {{ week[game.day] }} · {{ slots[game.slot] }} · {{ formatClockMin(game.slot, shift.clockMin) }} / {{ formatClockMin(game.slot, shift.shiftEndMin) }}
        </span>
        <span class='rider-pill cash'>
          <Wallet :size='15'/> ¥{{ game.cash }}
        </span>
        <span class='rider-pill' :class='daily.stamina < 25 ? "danger" : daily.stamina < 50 ? "warn" : "ok"'>
          体力 {{ daily.stamina }}/{{ DELIVERY_CONFIG.staminaMax }}
        </span>
        <span class='rider-pill' :class='daily.policeViolationsToday >= 2 ? "danger" : ""'>
          <ShieldAlert :size='14'/> 执勤违章 {{ daily.policeViolationsToday }}/{{ DELIVERY_CONFIG.policeImpoundThreshold }}
        </span>
        <span class='rider-pill'>
          强派退单 {{ daily.forcedCancelsRemaining }}/{{ DELIVERY_CONFIG.dailyForcedCancelLimit }}
        </span>
        <span class='rider-pill' :class='laneCompliant ? "ok" : "warn"'>
          {{ LANE_ZONE_LABEL[currentZone] }}
        </span>
      </div>

      <div class='rider-bar-group'>
        <button class='rider-btn' @click='overviewMap = !overviewMap'>
          <MapIcon :size='15'/> {{ overviewMap ? '跟随骑手 (M)' : '广州全城 (M)' }}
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

    <!-- 左下角下一站摘要与操控指引 -->
    <div class='rider-hud-left'>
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
            {{ shift.online ? '点击右下角「接单大厅」挑顺路多单，或等待后台强派。青绿线为非机动车道，黄虚线为电动车专属微巷。' : '上车不占班次。建议先佩戴头盔，再点「上线接单」开始跑外卖。' }}
          </p>
        </template>
      </div>

      <div class='rider-controls-hint'>
        <span>{{ formatKeyCode(bindings.drive_gas) }}/{{ formatKeyCode(bindings.drive_left) }}/{{ formatKeyCode(bindings.drive_brake) }}/{{ formatKeyCode(bindings.drive_right) }} 骑行 · {{ formatKeyCode(bindings.drive_handbrake) }} 刹车 · {{ formatKeyCode(bindings.rider_helmet) }} 头盔 · {{ formatKeyCode(bindings.rider_phone) }} 手机 · {{ formatKeyCode(bindings.rider_map) }} 全图</span>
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

    <!-- 右下角固定外卖工具栏：[佩戴头盔] [接单大厅] [在送] [联系] -->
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
