import { BODY_DIMENSIONS } from './collision3d'
import type { ColliderCategory, OBB } from './collision3d'
import {
  GUANGZHOU_BRIDGE_X,
  HAIZHU_BRIDGE_X,
  INTERSECTIONS,
  LIEDE_BRIDGE_X,
  POIS,
  roadHeightAt,
  roadPitchAt,
  ROADS,
  signalStateAt,
} from './world'

export type DynamicVisual = 'coupe' | 'sedan' | 'suv' | 'truck' | 'bus' | 'ebike' | 'pedestrian' | 'roadwork' | 'puddle'

export interface DynamicEntity {
  id: string
  category: ColliderCategory
  visual: DynamicVisual
  label: string
  solid: boolean
  color: number
  hazardLights?: boolean
  /** 导演接管的真实物理演出实体标识（非空时跳过默认巡航，由 ScenarioDirector 实时驱动） */
  scripted?: 'rear_ender' | 'cut_offer' | 'jam_car' | 'scam_ped'
  axis?: 'x' | 'z'
  roadCoord?: number
  laneOffset?: number
  dir?: 1 | -1
  minPos?: number
  maxPos?: number
  baseX?: number
  baseZ?: number
  crossAxis?: 'x' | 'z'
  crossSpan?: number
  crossPhase?: number
  intersectionId?: string
  walkPhase?: number
  baseSpeed: number
  speed: number
  x: number
  y: number
  z: number
  yaw: number
  pitch: number
  halfLength: number
  halfWidth: number
  height: number
  vx: number
  vz: number
  pauseUntil: number
  cooldownUntil: number
  /** 早/晚高峰期广州大桥（中桥）缓行拥堵标记，引导玩家跨江博弈绕行猎德桥或海珠桥 */
  peakBridgeCongestion?: boolean
  /** 常驻广州大桥高峰队列车，不随玩家远离而回收到其他干道 */
  lockToBridge?: boolean
}

interface LaneDef {
  axis: 'x' | 'z'
  coord: number
  min: number
  max: number
  dir: 1 | -1
  laneShift: number
}

// 从 3.2km × 2.4km A/B 级主干道与三座跨江桥自动派生双向机动车道中心线
// 与 scene3d.ts 路面标线 1:1 数学对齐：
// - A级（28m 含 2.8m 非机动车道，单向机动幅 11.2m 均分 3 车道）：车道正中为 1.87m / 5.60m（外侧 9.33m 留给临停与右转）
// - B级（24m 含 2.6m 非机动车道，单向机动幅 9.4m 均分 2 车道）：车道正中为 2.35m / 7.05m
const TRAFFIC_LANES: LaneDef[] = []
for (const r of ROADS) {
  if (!r.allowCar || r.grade === 'C') continue
  const min = r.start + 45
  const max = r.end - 45
  const motorHalf = r.width / 2 - (r.hasBikeLane ? r.bikeLaneWidth : 0)
  const subLanes = r.grade === 'A' ? 3 : 2
  const laneW = motorHalf / subLanes
  const lane1 = Number((laneW * 0.5).toFixed(2)) // A: 1.87m, B: 2.35m
  const lane2 = Number((laneW * 1.5).toFixed(2)) // A: 5.60m, B: 7.05m
  if (r.axis === 'x') {
    TRAFFIC_LANES.push({ axis: 'x', coord: r.coord, min, max, dir: 1, laneShift: lane1 })
    TRAFFIC_LANES.push({ axis: 'x', coord: r.coord, min, max, dir: 1, laneShift: lane2 })
    TRAFFIC_LANES.push({ axis: 'x', coord: r.coord, min, max, dir: -1, laneShift: -lane1 })
    TRAFFIC_LANES.push({ axis: 'x', coord: r.coord, min, max, dir: -1, laneShift: -lane2 })
  } else {
    TRAFFIC_LANES.push({ axis: 'z', coord: r.coord, min, max, dir: 1, laneShift: -lane1 })
    TRAFFIC_LANES.push({ axis: 'z', coord: r.coord, min, max, dir: 1, laneShift: -lane2 })
    TRAFFIC_LANES.push({ axis: 'z', coord: r.coord, min, max, dir: -1, laneShift: lane1 })
    TRAFFIC_LANES.push({ axis: 'z', coord: r.coord, min, max, dir: -1, laneShift: lane2 })
  }
}

interface CurbStrip {
  axis: 'x' | 'z'
  coord: number
  sideOffset: number
  yaw: number
  min: number
  max: number
}

// 覆盖广州八大片区的路边随机停靠车带（A级主干道贴机动车道外缘 9.2m 不压机非护栏，B级 7.4m，C级老街 5.9m）
const CURB_STRIPS: readonly CurbStrip[] = [
  // 珠江新城 & 天河体育西
  { axis: 'x', coord: -240, sideOffset: 9.2, yaw: Math.PI / 2, min: -460, max: -165 },
  { axis: 'x', coord: -240, sideOffset: -9.2, yaw: -Math.PI / 2, min: -460, max: -165 },
  { axis: 'x', coord: -240, sideOffset: 9.2, yaw: Math.PI / 2, min: -75, max: 215 },
  { axis: 'x', coord: -240, sideOffset: 9.2, yaw: Math.PI / 2, min: 305, max: 575 },
  { axis: 'x', coord: -240, sideOffset: -9.2, yaw: -Math.PI / 2, min: 665, max: 990 },
  { axis: 'x', coord: -620, sideOffset: 9.2, yaw: Math.PI / 2, min: -460, max: 575 },
  { axis: 'x', coord: -620, sideOffset: -9.2, yaw: -Math.PI / 2, min: 665, max: 1380 },
  { axis: 'x', coord: -1020, sideOffset: 9.2, yaw: Math.PI / 2, min: -1380, max: 1380 },
  { axis: 'x', coord: 120, sideOffset: -9.2, yaw: -Math.PI / 2, min: -1380, max: 1380 },
  // 老西关 & 越秀骑楼老街
  { axis: 'x', coord: -620, sideOffset: 9.2, yaw: Math.PI / 2, min: -1380, max: -545 },
  { axis: 'x', coord: -240, sideOffset: 9.2, yaw: Math.PI / 2, min: -1380, max: -545 },
  { axis: 'z', coord: -1440, sideOffset: 5.9, yaw: Math.PI, min: -960, max: 70 },
  { axis: 'z', coord: -1150, sideOffset: -5.1, yaw: 0, min: -960, max: 70 },
  { axis: 'z', coord: -500, sideOffset: 5.9, yaw: Math.PI, min: -960, max: 70 },
  // 石牌东 & 员村城中村
  { axis: 'z', coord: 1040, sideOffset: 5.9, yaw: Math.PI, min: -960, max: -660 },
  { axis: 'z', coord: 1040, sideOffset: -5.9, yaw: 0, min: -190, max: 80 },
  { axis: 'z', coord: 1440, sideOffset: -5.9, yaw: 0, min: -960, max: 80 },
  // 南岸：海珠赤岗 / 客村 / 广州塔 / 琶洲西岸
  { axis: 'x', coord: 440, sideOffset: 9.2, yaw: Math.PI / 2, min: -1380, max: 1380 },
  { axis: 'x', coord: 1020, sideOffset: -7.4, yaw: -Math.PI / 2, min: -1380, max: 1380 },
  { axis: 'z', coord: -1440, sideOffset: -5.9, yaw: 0, min: 490, max: 960 },
  { axis: 'z', coord: -500, sideOffset: -5.9, yaw: 0, min: 490, max: 960 },
  { axis: 'z', coord: 1040, sideOffset: 7.4, yaw: Math.PI, min: 490, max: 960 },
  { axis: 'z', coord: 1440, sideOffset: -7.4, yaw: 0, min: 490, max: 960 },
]

// 覆盖全城八大片区与地铁口/商圈/广场的人行道散步行人巡游点（供初始布点与远离玩家后自动回收补位）
const WALKER_SPOTS: readonly { x: number; z: number; axis: 'x' | 'z' }[] = [
  { x: -240, z: -224.5, axis: 'x' },
  { x: 120, z: -255.5, axis: 'x' },
  { x: 260, z: -224.5, axis: 'x' },
  { x: 460, z: -224.5, axis: 'x' },
  { x: 840, z: -255.5, axis: 'x' },
  { x: 1030, z: -480, axis: 'z' },
  { x: 1030, z: -310, axis: 'z' },
  { x: 1220, z: -604.5, axis: 'x' },
  { x: 120, z: -604.5, axis: 'x' },
  { x: 165, z: -635.5, axis: 'x' },
  { x: 365, z: -635.5, axis: 'x' },
  { x: 18, z: -635.5, axis: 'x' },
  { x: -195, z: -635.5, axis: 'x' },
  { x: -320, z: -635.5, axis: 'x' },
  { x: -1150, z: -360, axis: 'z' },
  { x: -1300, z: -224.5, axis: 'x' },
  { x: -1000, z: -604.5, axis: 'x' },
  { x: -680, z: -224.5, axis: 'x' },
  { x: HAIZHU_BRIDGE_X + 180, z: 104.5, axis: 'x' },
  { x: 80, z: 104.5, axis: 'x' },
  { x: 350, z: 104.5, axis: 'x' },
  { x: 840, z: 104.5, axis: 'x' },
  { x: 140, z: 455.5, axis: 'x' },
  { x: 240, z: 455.5, axis: 'x' },
  { x: 390, z: 455.5, axis: 'x' },
  { x: -430, z: 455.5, axis: 'x' },
  { x: -500, z: 620, axis: 'z' },
  { x: -680, z: 455.5, axis: 'x' },
  { x: -1140, z: 455.5, axis: 'x' },
  { x: -320, z: 1004.5, axis: 'x' },
  { x: 840, z: 455.5, axis: 'x' },
  { x: 1026, z: 660, axis: 'z' },
  { x: 1180, z: 455.5, axis: 'x' },
  { x: 1240, z: 1004.5, axis: 'x' },
]

const EBIKE_SPOTS: readonly { x: number; z: number; crossAxis: 'x' | 'z' }[] = [
  { x: 100, z: -240, crossAxis: 'z' },
  { x: 820, z: -240, crossAxis: 'z' },
  { x: -310, z: 120, crossAxis: 'z' },
  { x: 260, z: 440, crossAxis: 'z' },
  { x: -500, z: 440, crossAxis: 'z' },
  { x: LIEDE_BRIDGE_X, z: -430, crossAxis: 'x' },
  { x: -1020, z: -620, crossAxis: 'z' },
  { x: 840, z: 440, crossAxis: 'z' },
]

const ROADWORK_SPOTS: readonly { x: number; z: number; yaw: number }[] = [
  { x: 85, z: -232.8, yaw: Math.PI / 2 },
  { x: 780, z: -247.2, yaw: Math.PI / 2 },
  { x: 613.2, z: -60, yaw: 0 },
  { x: -290, z: 127.2, yaw: Math.PI / 2 },
  { x: 140, z: 447.2, yaw: Math.PI / 2 },
  { x: -1020, z: -232.8, yaw: Math.PI / 2 },
  { x: -680, z: 447.2, yaw: Math.PI / 2 },
]

const PUDDLE_SPOTS: readonly { x: number; z: number; yaw: number }[] = [
  { x: 430, z: -233.2, yaw: Math.PI / 2 },
  { x: -340, z: -613.2, yaw: Math.PI / 2 },
  { x: 350, z: 447.2, yaw: Math.PI / 2 },
  { x: -670, z: -233.2, yaw: Math.PI / 2 },
]

// 半写实自然都市车漆色板
const CAR_PALETTE = [0xe8ecf0, 0x262c34, 0x76828e, 0x2a4e73, 0x8f333a, 0x3b8071, 0xc7a368, 0x515866]

function shuffle<T>(list: readonly T[]): T[] {
  const arr = [...list]
  for (let i = arr.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1))
    ;[arr[i], arr[j]] = [arr[j], arr[i]]
  }
  return arr
}

function isSafeFromAll(
  x: number,
  z: number,
  avoid: readonly { x: number; z: number; radius: number }[],
  existing: readonly DynamicEntity[],
  minGap: number,
) {
  if (!avoid.every(p => Math.hypot(x - p.x, z - p.z) >= p.radius)) return false
  return existing.every(e => Math.hypot(x - e.x, z - e.z) >= minGap)
}

function laneCoords(lane: LaneDef, pos: number) {
  if (lane.axis === 'x') {
    return { x: pos, z: lane.coord + lane.laneShift, yaw: lane.dir === 1 ? Math.PI / 2 : -Math.PI / 2 }
  }
  return { x: lane.coord + lane.laneShift, z: pos, yaw: lane.dir === 1 ? 0 : Math.PI }
}

/** 判断候选生成点是否落在玩家肉眼直视的前方视锥内（彻底杜绝在马路正前方凭空突然闪现车辆） */
function isInFrontView(x: number, z: number, playerX: number, playerZ: number, playerYaw?: number): boolean {
  if (playerYaw === undefined) return false
  const dx = x - playerX
  const dz = z - playerZ
  const dist = Math.hypot(dx, dz)
  const fx = Math.sin(playerYaw)
  const fz = Math.cos(playerYaw)
  const rx = Math.cos(playerYaw)
  const rz = -Math.sin(playerYaw)
  const fwd = dx * fx + dz * fz
  const lat = Math.abs(dx * rx + dz * rz)
  // 玩家车头前方 310m 内且在视野扇区里禁止刷出新车
  return fwd > 12 && dist < 310 && lat < Math.max(70, fwd * 0.62)
}

/** 将远离玩家的巡航车无缝回收到玩家视野外（车后或 >310m 远雾外）的合法车道中心，绝不凭空闪现在马路上 */
function recycleTrafficNearPlayer(
  e: DynamicEntity,
  playerX: number,
  playerZ: number,
  all: readonly DynamicEntity[],
  playerYaw?: number,
) {
  const candidates = TRAFFIC_LANES.filter(l => {
    const d = l.axis === 'x' ? Math.abs(l.coord - playerZ) : Math.abs(l.coord - playerX)
    return d <= 440
  })
  const pool = candidates.length ? candidates : TRAFFIC_LANES
  for (let retry = 0; retry < 20; retry++) {
    const lane = pool[Math.floor(Math.random() * pool.length)]
    const centerAlong = lane.axis === 'x' ? playerX : playerZ
    const rawPos = centerAlong + (Math.random() > 0.5 ? 1 : -1) * (220 + Math.random() * 230)
    const pos = Math.max(lane.min, Math.min(lane.max, rawPos))
    const placed = laneCoords(lane, pos)
    const dist = Math.hypot(placed.x - playerX, placed.z - playerZ)
    if (dist < 190 || dist > 490) continue
    if (isInFrontView(placed.x, placed.z, playerX, playerZ, playerYaw)) continue
    if (INTERSECTIONS.some(ix => Math.hypot(placed.x - ix.x, placed.z - ix.z) < 24)) continue
    if (all.some(o => o !== e && Math.hypot(o.x - placed.x, o.z - placed.z) < 26)) continue
    e.axis = lane.axis
    e.roadCoord = lane.coord
    e.laneOffset = lane.laneShift
    e.dir = lane.dir
    e.minPos = lane.min
    e.maxPos = lane.max
    e.x = placed.x
    e.z = placed.z
    e.yaw = placed.yaw
    e.y = roadHeightAt(placed.x, placed.z)
    e.pitch = roadPitchAt(placed.x, placed.z, placed.yaw)
    e.speed = e.baseSpeed * 0.85
    return
  }
}

function isNearIntersectionOrPoi(x: number, z: number, stripAxis?: 'x' | 'z'): boolean {
  if (POIS.some(p => Math.hypot(x - p.parkX, z - p.parkZ) < p.parkRadius + 10)) return true
  if (INTERSECTIONS.some(ix => Math.hypot(x - ix.x, z - ix.z) < 32)) return true
  if (stripAxis) {
    for (const r of ROADS) {
      if (r.axis === stripAxis) continue
      const along = stripAxis === 'x' ? x : z
      const cross = stripAxis === 'x' ? z : x
      if (cross >= r.start - 18 && cross <= r.end + 18 && Math.abs(along - r.coord) < r.width / 2 + 16) {
        return true
      }
    }
  }
  return false
}

/** 将远离玩家超过 580m 的路边临停车无缝回收到玩家视野外的合法临停带，严禁在玩家前方突然闪现 */
function recycleParkedCarNearPlayer(
  e: DynamicEntity,
  playerX: number,
  playerZ: number,
  all: readonly DynamicEntity[],
  playerYaw?: number,
) {
  const nearStrips = CURB_STRIPS.filter(s => {
    const crossDist = s.axis === 'x' ? Math.abs(s.coord - playerZ) : Math.abs(s.coord - playerX)
    const along = s.axis === 'x' ? playerX : playerZ
    return crossDist <= 460 && along >= s.min - 460 && along <= s.max + 460
  })
  if (!nearStrips.length) return
  for (let retry = 0; retry < 16; retry++) {
    const strip = nearStrips[Math.floor(Math.random() * nearStrips.length)]
    const center = strip.axis === 'x' ? playerX : playerZ
    const rawPos = center + (Math.random() > 0.5 ? 1 : -1) * (220 + Math.random() * 240)
    const pos = Math.max(strip.min, Math.min(strip.max, rawPos))
    const x = strip.axis === 'x' ? pos : strip.coord + strip.sideOffset
    const z = strip.axis === 'x' ? strip.coord + strip.sideOffset : pos
    const distP = Math.hypot(x - playerX, z - playerZ)
    if (distP < 200 || distP > 500) continue
    if (isInFrontView(x, z, playerX, playerZ, playerYaw)) continue
    if (isNearIntersectionOrPoi(x, z, strip.axis)) continue
    if (all.some(o => o !== e && Math.hypot(o.x - x, o.z - z) < 18)) continue
    e.x = x
    e.z = z
    e.y = roadHeightAt(x, z)
    e.yaw = strip.yaw + (Math.random() - 0.5) * 0.04
    e.pitch = 0
    return
  }
}

/** 将远离玩家超过 540m 的非路口人行道行人回收到玩家周边 150~430m 的人行道巡游点 */
function recycleWalkerNearPlayer(e: DynamicEntity, playerX: number, playerZ: number, all: readonly DynamicEntity[]) {
  const candidates = WALKER_SPOTS.filter(w => {
    const d = Math.hypot(w.x - playerX, w.z - playerZ)
    return d >= 155 && d <= 440
  })
  if (!candidates.length) return
  for (let retry = 0; retry < 6; retry++) {
    const spot = candidates[Math.floor(Math.random() * candidates.length)]
    if (all.some(o => o !== e && Math.hypot(o.x - spot.x, o.z - spot.z) < 14)) continue
    const dir: 1 | -1 = Math.random() > 0.5 ? 1 : -1
    e.baseX = spot.x
    e.baseZ = spot.z
    e.crossAxis = spot.axis
    e.dir = dir
    e.x = spot.x
    e.z = spot.z
    e.y = roadHeightAt(spot.x, spot.z)
    e.yaw = spot.axis === 'x' ? (dir === 1 ? Math.PI / 2 : -Math.PI / 2) : (dir === 1 ? 0 : Math.PI)
    return
  }
}

/** 为 3.2km × 2.4km 广州开放城市初始化流式交通池、路边停靠车、横穿电瓶车、施工、积水与行人 */
export function generateGuangzhouScenarios(
  slot: number,
  avoid: readonly { x: number; z: number; radius: number }[],
): DynamicEntity[] {
  const list: DynamicEntity[] = []
  let seq = 1

  const anchor = avoid[0] ?? { x: -320, z: -233.5 }
  const fullAvoid = [
    ...avoid,
    ...POIS.map(p => ({ x: p.parkX, z: p.parkZ, radius: p.parkRadius + 6 })),
  ]

  // 1. 玩家周边流式行驶车流（30 辆，优先生成在玩家周边 500m，驶远自动回收重投；含广州纯电公交车）
  const movingCount = slot === 0 ? 32 : 28
  const vehicleKinds: readonly ('coupe' | 'sedan' | 'suv' | 'truck' | 'bus')[] = ['sedan', 'coupe', 'suv', 'sedan', 'suv', 'truck', 'bus']
  const nearLanes = TRAFFIC_LANES.filter(l => (l.axis === 'x' ? Math.abs(l.coord - anchor.z) : Math.abs(l.coord - anchor.x)) <= 450)
  const spawnPool = nearLanes.length ? nearLanes : TRAFFIC_LANES

  for (let i = 0; i < movingCount; i++) {
    const lane = spawnPool[i % spawnPool.length]
    // 控制公交车比例在 ~10% 且避免生成在偏窄内道（优先安排在最外侧车流或偶数主干道）
    let visual = vehicleKinds[Math.floor(Math.random() * vehicleKinds.length)]
    if (visual === 'bus' && i % 7 !== 0) {
      visual = 'sedan'
    }
    const dim = BODY_DIMENSIONS[visual]
    const label = visual === 'bus'
      ? '广州纯电公交车'
      : visual === 'truck'
        ? '粤A轻卡货车'
        : visual === 'suv'
          ? '粤A社会SUV'
          : visual === 'coupe'
            ? '粤A运动轿跑'
            : '粤A社会轿车'

    let placed = laneCoords(lane, 0)
    let ok = false
    for (let retry = 0; retry < 12; retry++) {
      const center = lane.axis === 'x' ? anchor.x : anchor.z
      const pos = Math.max(lane.min, Math.min(lane.max, center + (Math.random() - 0.5) * 760))
      placed = laneCoords(lane, pos)
      if (isSafeFromAll(placed.x, placed.z, avoid, list, visual === 'bus' ? 28 : 22)) {
        ok = true
        break
      }
    }
    if (!ok) continue

    const baseSpeed = visual === 'bus'
      ? 7.2 + Math.random() * 1.8
      : visual === 'truck'
        ? 8.0 + Math.random() * 2.2
        : (slot === 0 ? 9.5 : 11.5) + Math.random() * 3.5
    const y = roadHeightAt(placed.x, placed.z)
    const pitch = roadPitchAt(placed.x, placed.z, placed.yaw)
    list.push({
      id: `car-${seq++}`,
      category: 'traffic',
      visual,
      label,
      solid: true,
      color: CAR_PALETTE[Math.floor(Math.random() * CAR_PALETTE.length)],
      axis: lane.axis,
      roadCoord: lane.coord,
      laneOffset: lane.laneShift,
      dir: lane.dir,
      minPos: lane.min,
      maxPos: lane.max,
      baseSpeed,
      speed: baseSpeed,
      x: placed.x,
      y,
      z: placed.z,
      yaw: placed.yaw,
      pitch,
      halfLength: dim.halfLength,
      halfWidth: dim.halfWidth,
      height: dim.height,
      vx: Math.sin(placed.yaw) * baseSpeed,
      vz: Math.cos(placed.yaw) * baseSpeed,
      pauseUntil: 0,
      cooldownUntil: 0,
      peakBridgeCongestion: slot === 0 || slot === 2,
    })
  }

  // 1.5 早班（slot=0）与晚班（slot=2）中桥广州大桥高峰缓行车队（创造“堵中桥绕东/西桥”跨江博弈）
  if (slot === 0 || slot === 2) {
    const bridgeSpecs: readonly { z: number; dir: 1 | -1; laneShift: number; visual: 'sedan' | 'suv' | 'truck' }[] = [
      { z: 168, dir: 1, laneShift: -3.4, visual: 'sedan' },
      { z: 252, dir: 1, laneShift: -3.4, visual: 'suv' },
      { z: 332, dir: -1, laneShift: 3.4, visual: 'sedan' },
      { z: 224, dir: -1, laneShift: 3.4, visual: 'truck' },
    ]
    for (const sp of bridgeSpecs) {
      const bx = GUANGZHOU_BRIDGE_X + sp.laneShift
      if (!isSafeFromAll(bx, sp.z, avoid, list, 16)) continue
      const dim = BODY_DIMENSIONS[sp.visual]
      const yaw = sp.dir === 1 ? 0 : Math.PI
      const spd = 4.3 + Math.random() * 1.1
      list.push({
        id: `car-jam-${seq++}`,
        category: 'traffic',
        visual: sp.visual,
        label: sp.visual === 'truck' ? '广州大桥缓行货车' : '广州大桥高峰车流',
        solid: true,
        color: CAR_PALETTE[Math.floor(Math.random() * CAR_PALETTE.length)],
        axis: 'z',
        roadCoord: GUANGZHOU_BRIDGE_X,
        laneOffset: sp.laneShift,
        dir: sp.dir,
        minPos: -60,
        maxPos: 580,
        baseSpeed: spd,
        speed: spd,
        x: bx,
        y: roadHeightAt(bx, sp.z),
        z: sp.z,
        yaw,
        pitch: roadPitchAt(bx, sp.z, yaw),
        halfLength: dim.halfLength,
        halfWidth: dim.halfWidth,
        height: dim.height,
        vx: 0,
        vz: sp.dir * spd,
        pauseUntil: 0,
        cooldownUntil: 0,
        peakBridgeCongestion: true,
        lockToBridge: true,
      })
    }
  }

  // 2. 路边随机停靠车辆（22 辆，严禁堵住任何 POI 门前或压进非机动车道）
  const parkedKinds: readonly ('coupe' | 'sedan' | 'suv')[] = ['sedan', 'suv', 'coupe']
  const strips = shuffle(CURB_STRIPS)
  for (let attempt = 0; attempt < 96 && list.filter(e => e.category === 'parked_car').length < 22; attempt++) {
    const strip = strips[attempt % strips.length]
    const pos = strip.min + Math.random() * (strip.max - strip.min)
    const x = strip.axis === 'x' ? pos : strip.coord + strip.sideOffset
    const z = strip.axis === 'x' ? strip.coord + strip.sideOffset : pos
    if (isNearIntersectionOrPoi(x, z, strip.axis) || !isSafeFromAll(x, z, fullAvoid, list, 14)) continue
    const visual = parkedKinds[Math.floor(Math.random() * parkedKinds.length)]
    const dim = BODY_DIMENSIONS[visual]
    const hazardLights = Math.random() < 0.35
    list.push({
      id: `parked-${seq++}`,
      category: 'parked_car',
      visual,
      label: hazardLights ? '路边双闪临停车' : '路边停靠车辆',
      solid: true,
      color: CAR_PALETTE[Math.floor(Math.random() * CAR_PALETTE.length)],
      hazardLights,
      baseSpeed: 0,
      speed: 0,
      x,
      y: roadHeightAt(x, z),
      z,
      yaw: strip.yaw + (Math.random() - 0.5) * 0.05,
      pitch: 0,
      halfLength: dim.halfLength,
      halfWidth: dim.halfWidth,
      height: dim.height,
      vx: 0,
      vz: 0,
      pauseUntil: 0,
      cooldownUntil: 0,
    })
  }

  // 3. 横穿电瓶车与同行外卖骑手（7 处，奇偶混编市民电瓶车与外卖同行骑手）
  const ebikes = shuffle(EBIKE_SPOTS).filter(s => isSafeFromAll(s.x, s.z, fullAvoid, list, 16)).slice(0, 7)
  ebikes.forEach((spot, idx) => {
    const dim = BODY_DIMENSIONS.ebike
    const isRider = idx % 2 === 1
    list.push({
      id: `${isRider ? 'rider' : 'ebike'}-${seq++}`,
      category: 'ebike',
      visual: 'ebike',
      label: isRider ? '外卖骑手' : '横穿电瓶车',
      solid: true,
      color: isRider ? (idx % 4 === 1 ? 0xf2b632 : 0x2b85e4) : 0x2f6673,
      baseX: spot.x,
      baseZ: spot.z,
      crossAxis: spot.crossAxis,
      crossSpan: 14,
      crossPhase: Math.random() * Math.PI * 2,
      baseSpeed: isRider ? 6.2 : 5.0,
      speed: isRider ? 6.2 : 5.0,
      x: spot.x,
      y: roadHeightAt(spot.x, spot.z),
      z: spot.z,
      yaw: spot.crossAxis === 'z' ? 0 : Math.PI / 2,
      pitch: 0,
      halfLength: dim.halfLength,
      halfWidth: dim.halfWidth,
      height: dim.height,
      vx: 0,
      vz: 0,
      pauseUntil: 0,
      cooldownUntil: 0,
    })
  })

  // 4. 单车道施工水马（3 处）
  const roadworks = shuffle(ROADWORK_SPOTS).filter(s => isSafeFromAll(s.x, s.z, fullAvoid, list, 14)).slice(0, 3)
  for (const spot of roadworks) {
    const dim = BODY_DIMENSIONS.roadwork
    list.push({
      id: `work-${seq++}`,
      category: 'roadwork',
      visual: 'roadwork',
      label: '占道施工水马',
      solid: true,
      color: 0xe8a82e,
      baseSpeed: 0,
      speed: 0,
      x: spot.x,
      y: roadHeightAt(spot.x, spot.z),
      z: spot.z,
      yaw: spot.yaw,
      pitch: 0,
      halfLength: dim.halfLength,
      halfWidth: dim.halfWidth,
      height: dim.height,
      vx: 0,
      vz: 0,
      pauseUntil: 0,
      cooldownUntil: 0,
    })
  }

  // 5. 路面积水深坑（3 处）
  const puddles = shuffle(PUDDLE_SPOTS).filter(s => isSafeFromAll(s.x, s.z, fullAvoid, list, 12)).slice(0, 3)
  for (const spot of puddles) {
    const dim = BODY_DIMENSIONS.puddle
    list.push({
      id: `puddle-${seq++}`,
      category: 'puddle',
      visual: 'puddle',
      label: '路面积水深坑',
      solid: false,
      color: 0x3b849c,
      baseSpeed: 0,
      speed: 0,
      x: spot.x,
      y: roadHeightAt(spot.x, spot.z),
      z: spot.z,
      yaw: spot.yaw,
      pitch: 0,
      halfLength: dim.halfLength,
      halfWidth: dim.halfWidth,
      height: dim.height,
      vx: 0,
      vz: 0,
      pauseUntil: 0,
      cooldownUntil: 0,
    })
  }

  // 6. 路口斑马线过街行人 + 人行道散步行人（24 名）
  const pedPalette = [0xe8e4d8, 0x3b6e94, 0xc75c48, 0xd4a948, 0x458a66, 0x6c6582]
  const pedDim = BODY_DIMENSIONS.pedestrian
  for (const inter of INTERSECTIONS) {
    const crossAxis = Math.random() > 0.5 ? 'z' : 'x'
    const side = Math.random() > 0.5 ? 1 : -1
    const baseX = crossAxis === 'z' ? inter.x + side * 16.5 : inter.x
    const baseZ = crossAxis === 'z' ? inter.z : inter.z + side * 16.5
    if (!isSafeFromAll(baseX, baseZ, avoid, list, 6)) continue
    const dir: 1 | -1 = Math.random() > 0.5 ? 1 : -1
    const startShift = dir === 1 ? -14 : 14
    const px = crossAxis === 'x' ? baseX + startShift : baseX
    const pz = crossAxis === 'z' ? baseZ + startShift : baseZ
    list.push({
      id: `ped-${seq++}`,
      category: 'pedestrian',
      visual: 'pedestrian',
      label: '过街行人',
      solid: true,
      color: pedPalette[Math.floor(Math.random() * pedPalette.length)],
      baseX,
      baseZ,
      crossAxis,
      crossSpan: 14.2,
      dir,
      intersectionId: inter.id,
      walkPhase: Math.random() * Math.PI * 2,
      baseSpeed: 1.7 + Math.random() * 0.55,
      speed: 0,
      x: px,
      y: roadHeightAt(px, pz),
      z: pz,
      yaw: crossAxis === 'z' ? (dir === 1 ? 0 : Math.PI) : (dir === 1 ? Math.PI / 2 : -Math.PI / 2),
      pitch: 0,
      halfLength: pedDim.halfLength,
      halfWidth: pedDim.halfWidth,
      height: pedDim.height,
      vx: 0,
      vz: 0,
      pauseUntil: 0,
      cooldownUntil: 0,
    })
  }

  for (const w of shuffle(WALKER_SPOTS).slice(0, 24)) {
    if (!isSafeFromAll(w.x, w.z, avoid, list, 6)) continue
    const dir: 1 | -1 = Math.random() > 0.5 ? 1 : -1
    list.push({
      id: `ped-${seq++}`,
      category: 'pedestrian',
      visual: 'pedestrian',
      label: '路边行人',
      solid: true,
      color: pedPalette[Math.floor(Math.random() * pedPalette.length)],
      baseX: w.x,
      baseZ: w.z,
      crossAxis: w.axis,
      crossSpan: 34,
      dir,
      walkPhase: Math.random() * Math.PI * 2,
      baseSpeed: 1.45 + Math.random() * 0.4,
      speed: 1.5,
      x: w.x,
      y: roadHeightAt(w.x, w.z),
      z: w.z,
      yaw: w.axis === 'x' ? (dir === 1 ? Math.PI / 2 : -Math.PI / 2) : (dir === 1 ? 0 : Math.PI),
      pitch: 0,
      halfLength: pedDim.halfLength,
      halfWidth: pedDim.halfWidth,
      height: pedDim.height,
      vx: 0,
      vz: 0,
      pauseUntil: 0,
      cooldownUntil: 0,
    })
  }

  return list
}

export function entityToOBB(e: DynamicEntity): OBB {
  return {
    id: e.id,
    category: e.category,
    label: e.label,
    solid: e.solid,
    x: e.x,
    z: e.z,
    yaw: e.yaw,
    halfLength: e.halfLength,
    halfWidth: e.halfWidth,
    minY: e.y,
    maxY: e.y + e.height,
    vx: e.vx,
    vz: e.vz,
    cooldownUntil: e.cooldownUntil,
  }
}

export function stepDynamicEntities(
  entities: readonly DynamicEntity[],
  playerX: number,
  playerZ: number,
  dt: number,
  elapsed: number,
  reduced: boolean,
  playerYaw?: number,
) {
  const pace = reduced ? 0.65 : 1
  for (const e of entities) {
    if (e.scripted) continue
    if (e.category === 'traffic' && e.axis && e.roadCoord !== undefined && e.dir && e.minPos !== undefined && e.maxPos !== undefined && e.laneOffset !== undefined) {
      // 超出玩家半径 520m 的社会车自动回收并重投至玩家视野外合法车道中心（广州大桥高峰队列车除外）
      if (!e.lockToBridge && Math.hypot(e.x - playerX, e.z - playerZ) > 520) {
        recycleTrafficNearPlayer(e, playerX, playerZ, entities, playerYaw)
        continue
      }
      if (elapsed < e.pauseUntil) {
        e.speed = 0
        e.vx = 0
        e.vz = 0
        continue
      }
      const fx = Math.sin(e.yaw)
      const fz = Math.cos(e.yaw)
      const rx = Math.cos(e.yaw)
      const rz = -Math.sin(e.yaw)

      let blocked = false
      const toPx = playerX - e.x
      const toPz = playerZ - e.z
      const pFwd = toPx * fx + toPz * fz
      const pLat = Math.abs(toPx * rx + toPz * rz)
      if (pFwd > 2.8 && pFwd < 15 && pLat < 2.2) blocked = true

      if (!blocked) {
        for (const other of entities) {
          if (other === e || !other.solid) continue
          const ox = other.x - e.x
          const oz = other.z - e.z
          const oFwd = ox * fx + oz * fz
          if (oFwd <= 2.5 || oFwd >= 14) continue
          const oLat = Math.abs(ox * rx + oz * rz)
          if (oLat < 2.1) {
            blocked = true
            break
          }
        }
      }

      if (!blocked) {
        for (const inter of INTERSECTIONS) {
          const ix = inter.x - e.x
          const iz = inter.z - e.z
          const iFwd = ix * fx + iz * fz
          const iLat = Math.abs(ix * rx + iz * rz)
          if (iFwd > 17 && iFwd < 31 && iLat < 14) {
            if (signalStateAt(inter, elapsed, e.axis) !== 'green') {
              blocked = true
              break
            }
          }
        }
      }

      const onPeakGzBridge =
        Boolean(e.peakBridgeCongestion) &&
        Math.abs(e.x - GUANGZHOU_BRIDGE_X) <= 16 &&
        e.z >= 95 &&
        e.z <= 465
      const cruiseCap = onPeakGzBridge ? Math.min(e.baseSpeed, 4.8) : e.baseSpeed
      const targetSpeed = blocked ? 0 : cruiseCap * pace
      e.speed += (targetSpeed - e.speed) * Math.min(1, dt * 4.8)

      const step = e.speed * dt
      if (e.axis === 'x') {
        e.x += e.dir * step
        if (e.dir === 1 && e.x >= e.maxPos) {
          e.dir = -1
          e.laneOffset = -Math.abs(e.laneOffset)
          e.z = e.roadCoord + e.laneOffset
          e.yaw = -Math.PI / 2
        } else if (e.dir === -1 && e.x <= e.minPos) {
          e.dir = 1
          e.laneOffset = Math.abs(e.laneOffset)
          e.z = e.roadCoord + e.laneOffset
          e.yaw = Math.PI / 2
        }
      } else {
        e.z += e.dir * step
        if (e.dir === 1 && e.z >= e.maxPos) {
          e.dir = -1
          e.laneOffset = Math.abs(e.laneOffset)
          e.x = e.roadCoord + e.laneOffset
          e.yaw = Math.PI
        } else if (e.dir === -1 && e.z <= e.minPos) {
          e.dir = 1
          e.laneOffset = -Math.abs(e.laneOffset)
          e.x = e.roadCoord + e.laneOffset
          e.yaw = 0
        }
      }

      e.y = roadHeightAt(e.x, e.z)
      e.pitch = roadPitchAt(e.x, e.z, e.yaw)
      e.vx = Math.sin(e.yaw) * e.speed
      e.vz = Math.cos(e.yaw) * e.speed
      continue
    }

    if (e.category === 'ebike' && e.baseX !== undefined && e.baseZ !== undefined && e.crossAxis && e.crossSpan !== undefined) {
      if (elapsed < e.pauseUntil) {
        e.speed = 0
        e.vx = 0
        e.vz = 0
        continue
      }
      e.crossPhase = (e.crossPhase ?? 0) + dt * (reduced ? 0.45 : 0.72)
      const wave = Math.max(-1, Math.min(1, Math.sin(e.crossPhase) * 1.45))
      const nextOffset = wave * e.crossSpan
      const prevX = e.x
      const prevZ = e.z
      if (e.crossAxis === 'z') {
        e.x = e.baseX
        e.z = e.baseZ + nextOffset
      } else {
        e.x = e.baseX + nextOffset
        e.z = e.baseZ
      }
      const dx = e.x - prevX
      const dz = e.z - prevZ
      const moved = Math.hypot(dx, dz)
      if (moved > 0.005) {
        e.yaw = Math.atan2(dx, dz)
        e.vx = dx / Math.max(dt, 0.001)
        e.vz = dz / Math.max(dt, 0.001)
        e.speed = Math.hypot(e.vx, e.vz)
      } else {
        e.vx = 0
        e.vz = 0
        e.speed = 0
      }
      e.y = roadHeightAt(e.x, e.z)
      continue
    }

    if (e.category === 'parked_car') {
      if (Math.hypot(e.x - playerX, e.z - playerZ) > 580) {
        recycleParkedCarNearPlayer(e, playerX, playerZ, entities, playerYaw)
      }
      continue
    }

    if (e.category === 'pedestrian' && e.baseX !== undefined && e.baseZ !== undefined && e.crossAxis && e.crossSpan !== undefined && e.dir) {
      if (!e.intersectionId && Math.hypot(e.x - playerX, e.z - playerZ) > 540) {
        recycleWalkerNearPlayer(e, playerX, playerZ, entities)
        continue
      }
      if (elapsed < e.pauseUntil) {
        e.speed = 0
        e.vx = 0
        e.vz = 0
        continue
      }
      const curOffset = e.crossAxis === 'z' ? e.z - e.baseZ : e.x - e.baseX
      let canWalk = true
      if (e.intersectionId) {
        const inter = INTERSECTIONS.find(item => item.id === e.intersectionId)
        if (inter) {
          const atCurb = Math.abs(curOffset) >= e.crossSpan - 0.8 && Math.sign(curOffset) !== e.dir
          const pedGreen = signalStateAt(inter, elapsed, e.crossAxis) === 'green'
          if (atCurb && !pedGreen) canWalk = false
        }
      }
      if (!canWalk) {
        e.speed = 0
        e.vx = 0
        e.vz = 0
        continue
      }
      const spd = e.baseSpeed * pace
      e.speed = spd
      e.walkPhase = (e.walkPhase ?? 0) + dt * spd * 4.2
      const nextOffset = curOffset + e.dir * spd * dt
      if (nextOffset >= e.crossSpan) e.dir = -1
      else if (nextOffset <= -e.crossSpan) e.dir = 1
      const clamped = Math.max(-e.crossSpan, Math.min(e.crossSpan, nextOffset))
      if (e.crossAxis === 'z') {
        e.z = e.baseZ + clamped
        e.yaw = e.dir === 1 ? 0 : Math.PI
        e.vx = 0
        e.vz = e.dir * spd
      } else {
        e.x = e.baseX + clamped
        e.yaw = e.dir === 1 ? Math.PI / 2 : -Math.PI / 2
        e.vx = e.dir * spd
        e.vz = 0
      }
      e.y = roadHeightAt(e.x, e.z)
    }
  }
}
