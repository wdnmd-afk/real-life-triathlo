import { GZ_POIS } from './pois'

/**
 * 广州（羊城）3.2km × 2.4km 半写实开放城市道路网络定义（前后端共用，零 Three.js/DOM 依赖）。
 * 坐标系：1 单位 = 1 米，+X 东，-Z 北，+Z 南，+Y 上。
 */

export type TravelMode = 'car' | 'scooter' | 'walk'
export type RoadGrade = 'A' | 'B' | 'C' | 'D'
export type SignalColor = 'green' | 'yellow' | 'red'

export type LaneZone =
  | 'bike_lane'
  | 'motor_right'
  | 'motor_other'
  | 'sidewalk'
  | 'junction_transition'
  | 'offroad'

export const LANE_ZONE_LABEL: Record<LaneZone, string> = {
  bike_lane: '非机动车道（合规）',
  motor_right: '机动车道右侧（合规）',
  motor_other: '机动车道内侧 / 逆向',
  sidewalk: '人行道区域',
  junction_transition: '路口转弯过渡区',
  offroad: '非道路区域',
}

export const ROAD_GRADE_LABEL: Record<RoadGrade, string> = {
  A: 'A级主干道（6车道+非机动车道）',
  B: 'B级次干道/跨江桥（4车道+非机动车道）',
  C: 'C级老城街巷（无独立非机动车道）',
  D: 'D级城中村微巷（仅限电动车与步行）',
}

export interface GzRoad {
  id: string
  name: string
  grade: RoadGrade
  axis: 'x' | 'z'
  coord: number
  start: number
  end: number
  width: number
  hasBikeLane: boolean
  bikeLaneWidth: number
  allowCar: boolean
  allowScooter: boolean
  speedLimitKmh: number
  bridge?: 'haizhu' | 'guangzhou' | 'liede'
}

export interface GzIntersection {
  id: string
  name: string
  x: number
  z: number
  phaseOffset: number
  /** 是否开启方案 B 路口执勤检查 */
  enforcement: boolean
}

export const WORLD_HALF_X = 1600
export const WORLD_HALF_Z = 1200
export const CHUNK_SIZE = 400
export const RIVER_MIN_Z = 180
export const RIVER_MAX_Z = 380
export const BRIDGE_START_Z = 154
export const BRIDGE_END_Z = 406
export const HAIZHU_BRIDGE_X = -860
export const GUANGZHOU_BRIDGE_X = -120
export const LIEDE_BRIDGE_X = 620

/**
 * 广州 3.2km × 2.4km 四级道路骨架：
 * - A 级（28m）：双向 6 车道 + 两侧 2.8m 独立非机动车道
 * - B 级（24m）：双向 4 车道 + 两侧 2.6m 独立非机动车道（含三座跨珠江大桥）
 * - C 级（14~16m）：老城/城中村双向 2 车道，无独立非机动车道
 * - D 级（7m）：城中村穿行微巷，仅开放电动车与步行（汽车物理禁入）
 */
export const GZ_ROADS: readonly GzRoad[] = [
  // 北岸东西主干道（A级）
  { id: 'huangpu', name: '黄埔大道', grade: 'A', axis: 'x', coord: -1020, start: -1480, end: 1480, width: 28, hasBikeLane: true, bikeLaneWidth: 2.8, allowCar: true, allowScooter: true, speedLimitKmh: 80 },
  { id: 'tianhe', name: '天河路', grade: 'A', axis: 'x', coord: -620, start: -1480, end: 1480, width: 28, hasBikeLane: true, bikeLaneWidth: 2.8, allowCar: true, allowScooter: true, speedLimitKmh: 70 },
  { id: 'huacheng', name: '花城大道', grade: 'A', axis: 'x', coord: -240, start: -1480, end: 1480, width: 28, hasBikeLane: true, bikeLaneWidth: 2.8, allowCar: true, allowScooter: true, speedLimitKmh: 70 },
  { id: 'linjiang', name: '临江大道', grade: 'A', axis: 'x', coord: 120, start: -1480, end: 1480, width: 28, hasBikeLane: true, bikeLaneWidth: 2.8, allowCar: true, allowScooter: true, speedLimitKmh: 80 },
  // 北岸城中村 D 级微巷（汽车禁入，九号电动车抄近路专线）
  { id: 'shipai_alley', name: '石牌东穿村微巷', grade: 'D', axis: 'x', coord: -430, start: 620, end: 1440, width: 7, hasBikeLane: false, bikeLaneWidth: 0, allowCar: false, allowScooter: true, speedLimitKmh: 30 },
  { id: 'xiguan_alley', name: '西关麻石里弄', grade: 'D', axis: 'x', coord: -430, start: -1440, end: -860, width: 7, hasBikeLane: false, bikeLaneWidth: 0, allowCar: false, allowScooter: true, speedLimitKmh: 30 },
  // 南岸东西干道与微巷
  { id: 'yuejiang', name: '阅江西路', grade: 'A', axis: 'x', coord: 440, start: -1480, end: 1480, width: 28, hasBikeLane: true, bikeLaneWidth: 2.8, allowCar: true, allowScooter: true, speedLimitKmh: 70 },
  { id: 'kecun_alley', name: '客村捷径微巷', grade: 'D', axis: 'x', coord: 730, start: -860, end: -120, width: 7, hasBikeLane: false, bikeLaneWidth: 0, allowCar: false, allowScooter: true, speedLimitKmh: 30 },
  { id: 'xingang', name: '新港中路', grade: 'B', axis: 'x', coord: 1020, start: -1480, end: 1480, width: 24, hasBikeLane: true, bikeLaneWidth: 2.6, allowCar: true, allowScooter: true, speedLimitKmh: 65 },
  // 北岸南北干道、老街与三座跨珠江大桥
  { id: 'xiguan_w', name: '西关骑楼西街', grade: 'C', axis: 'z', coord: -1440, start: -1020, end: 120, width: 16, hasBikeLane: false, bikeLaneWidth: 0, allowCar: true, allowScooter: true, speedLimitKmh: 40 },
  { id: 'shangxiajiu', name: '上下九外街', grade: 'C', axis: 'z', coord: -1150, start: -1020, end: 120, width: 14, hasBikeLane: false, bikeLaneWidth: 0, allowCar: true, allowScooter: true, speedLimitKmh: 40 },
  { id: 'haizhu_ave', name: '人民南 · 海珠桥', grade: 'B', axis: 'z', coord: HAIZHU_BRIDGE_X, start: -1020, end: 1020, width: 24, hasBikeLane: true, bikeLaneWidth: 2.6, allowCar: true, allowScooter: true, speedLimitKmh: 65, bridge: 'haizhu' },
  { id: 'yuexiu', name: '越秀南路', grade: 'C', axis: 'z', coord: -500, start: -1020, end: 120, width: 16, hasBikeLane: false, bikeLaneWidth: 0, allowCar: true, allowScooter: true, speedLimitKmh: 50 },
  { id: 'guangzhou_ave', name: '广州大道 · 广州大桥', grade: 'B', axis: 'z', coord: GUANGZHOU_BRIDGE_X, start: -1020, end: 1020, width: 24, hasBikeLane: true, bikeLaneWidth: 2.6, allowCar: true, allowScooter: true, speedLimitKmh: 80, bridge: 'guangzhou' },
  { id: 'huaxia', name: '华夏路', grade: 'B', axis: 'z', coord: 260, start: -1020, end: 120, width: 24, hasBikeLane: true, bikeLaneWidth: 2.6, allowCar: true, allowScooter: true, speedLimitKmh: 60 },
  { id: 'liede_ave', name: '猎德大道 · 猎德大桥', grade: 'B', axis: 'z', coord: LIEDE_BRIDGE_X, start: -1020, end: 1020, width: 24, hasBikeLane: true, bikeLaneWidth: 2.6, allowCar: true, allowScooter: true, speedLimitKmh: 80, bridge: 'liede' },
  { id: 'shipai', name: '石牌东老街', grade: 'C', axis: 'z', coord: 1040, start: -1020, end: 120, width: 16, hasBikeLane: false, bikeLaneWidth: 0, allowCar: true, allowScooter: true, speedLimitKmh: 40 },
  { id: 'yuancun', name: '员村西街', grade: 'C', axis: 'z', coord: 1440, start: -1020, end: 120, width: 16, hasBikeLane: false, bikeLaneWidth: 0, allowCar: true, allowScooter: true, speedLimitKmh: 45 },
  // 南岸南北支路
  { id: 'chigang', name: '赤岗西路', grade: 'C', axis: 'z', coord: -1440, start: 440, end: 1020, width: 16, hasBikeLane: false, bikeLaneWidth: 0, allowCar: true, allowScooter: true, speedLimitKmh: 45 },
  { id: 'kecun', name: '客村老街', grade: 'C', axis: 'z', coord: -500, start: 440, end: 1020, width: 16, hasBikeLane: false, bikeLaneWidth: 0, allowCar: true, allowScooter: true, speedLimitKmh: 40 },
  { id: 'yizhou', name: '艺洲路', grade: 'B', axis: 'z', coord: 1040, start: 440, end: 1020, width: 24, hasBikeLane: true, bikeLaneWidth: 2.6, allowCar: true, allowScooter: true, speedLimitKmh: 60 },
  { id: 'pazhou_e', name: '琶洲东路', grade: 'B', axis: 'z', coord: 1440, start: 440, end: 1020, width: 24, hasBikeLane: true, bikeLaneWidth: 2.6, allowCar: true, allowScooter: true, speedLimitKmh: 60 },
]

/** 14 个核心红绿灯十字路口（含方案 B 严管执勤路口标记） */
export const GZ_INTERSECTIONS: readonly GzIntersection[] = [
  { id: 'ix-th-hz', name: '天河路·人民南口', x: HAIZHU_BRIDGE_X, z: -620, phaseOffset: 3, enforcement: true },
  { id: 'ix-th-gz', name: '天河路·广州大道口', x: GUANGZHOU_BRIDGE_X, z: -620, phaseOffset: 12, enforcement: true },
  { id: 'ix-th-ld', name: '天河路·猎德大道口', x: LIEDE_BRIDGE_X, z: -620, phaseOffset: 6, enforcement: true },
  { id: 'ix-hc-hz', name: '花城大道·人民南口', x: HAIZHU_BRIDGE_X, z: -240, phaseOffset: 9, enforcement: false },
  { id: 'ix-hc-gz', name: '花城大道·广州大道口', x: GUANGZHOU_BRIDGE_X, z: -240, phaseOffset: 0, enforcement: true },
  { id: 'ix-hc-hx', name: '花城大道·华夏路口', x: 260, z: -240, phaseOffset: 14, enforcement: false },
  { id: 'ix-hc-ld', name: '花城大道·猎德大道口', x: LIEDE_BRIDGE_X, z: -240, phaseOffset: 5, enforcement: true },
  { id: 'ix-hc-sp', name: '花城大道·石牌东口', x: 1040, z: -240, phaseOffset: 18, enforcement: false },
  { id: 'ix-lj-hz', name: '临江大道·海珠桥北口', x: HAIZHU_BRIDGE_X, z: 120, phaseOffset: 4, enforcement: true },
  { id: 'ix-lj-gz', name: '临江大道·广州桥北口', x: GUANGZHOU_BRIDGE_X, z: 120, phaseOffset: 11, enforcement: true },
  { id: 'ix-lj-ld', name: '临江大道·猎德桥北口', x: LIEDE_BRIDGE_X, z: 120, phaseOffset: 16, enforcement: true },
  { id: 'ix-yj-hz', name: '阅江西路·海珠桥南口', x: HAIZHU_BRIDGE_X, z: 440, phaseOffset: 7, enforcement: false },
  { id: 'ix-yj-gz', name: '阅江西路·广州桥南口', x: GUANGZHOU_BRIDGE_X, z: 440, phaseOffset: 13, enforcement: false },
  { id: 'ix-yj-ld', name: '阅江西路·猎德桥南口', x: LIEDE_BRIDGE_X, z: 440, phaseOffset: 20, enforcement: false },
]

/** 路口红绿灯实时相位（周期 30s：东西绿 12s -> 东西黄 3s -> 南北绿 12s -> 南北黄 3s） */
export interface SignalDetail {
  color: SignalColor
  /** 当前灯色剩余秒数（向上取整，供游戏内红绿灯提示窗口倒计时显示） */
  remainingSec: number
}

export function signalDetailAt(inter: GzIntersection, elapsed: number, axis: 'x' | 'z'): SignalDetail {
  const t = ((elapsed + inter.phaseOffset) % 30 + 30) % 30
  if (axis === 'x') {
    if (t < 12) return { color: 'green', remainingSec: Math.max(1, Math.ceil(12 - t)) }
    if (t < 15) return { color: 'yellow', remainingSec: Math.max(1, Math.ceil(15 - t)) }
    return { color: 'red', remainingSec: Math.max(1, Math.ceil(30 - t)) }
  }
  if (t >= 15 && t < 27) return { color: 'green', remainingSec: Math.max(1, Math.ceil(27 - t)) }
  if (t >= 27) return { color: 'yellow', remainingSec: Math.max(1, Math.ceil(30 - t)) }
  return { color: 'red', remainingSec: Math.max(1, Math.ceil(15 - t)) }
}

export function signalStateAt(inter: GzIntersection, elapsed: number, axis: 'x' | 'z'): SignalColor {
  return signalDetailAt(inter, elapsed, axis).color
}

export function roadInfoAt(x: number, z: number): GzRoad | null {
  let best: GzRoad | null = null
  let bestDist = Infinity
  for (const r of GZ_ROADS) {
    const along = r.axis === 'x' ? x : z
    if (along < r.start - 14 || along > r.end + 14) continue
    const d = Math.abs((r.axis === 'x' ? z : x) - r.coord)
    if (d <= r.width / 2 + 4 && d < bestDist) {
      bestDist = d
      best = r
    }
  }
  return best
}

/**
 * 精确判定车辆/骑手当前所处横向道路断面（直接支撑方案 B 路口检查）：
 * - 路口过渡区（中心 18m 内）豁免误罚；
 * - D 级微巷整体属于慢行骑行合法区；
 * - A/B 级道路：顺行最外侧 bikeLaneWidth 区间为 bike_lane，次外侧机动车道为 motor_right；
 * - C 级老街：顺行靠外侧 52% 为 motor_right。
 */
export function laneZoneAt(x: number, z: number, yaw: number): LaneZone {
  for (const inter of GZ_INTERSECTIONS) {
    if (Math.hypot(x - inter.x, z - inter.z) <= 18) return 'junction_transition'
  }

  let bestRoad: GzRoad | null = null
  let bestAbsOffset = Infinity
  let signedOffset = 0

  for (const r of GZ_ROADS) {
    const along = r.axis === 'x' ? x : z
    if (along < r.start - 4 || along > r.end + 4) continue
    const offset = r.axis === 'x' ? z - r.coord : x - r.coord
    const absOff = Math.abs(offset)
    if (absOff <= r.width / 2 + 4 && absOff < bestAbsOffset) {
      bestAbsOffset = absOff
      signedOffset = offset
      bestRoad = r
    }
  }

  if (!bestRoad) return 'offroad'
  const half = bestRoad.width / 2
  if (bestAbsOffset > half) return 'sidewalk'
  if (bestRoad.grade === 'D') return 'bike_lane'

  const fx = Math.sin(yaw)
  const fz = Math.cos(yaw)
  const onRightHalf = bestRoad.axis === 'x'
    ? (fx >= 0 ? signedOffset >= 0 : signedOffset <= 0)
    : (fz >= 0 ? signedOffset <= 0 : signedOffset >= 0)

  if (bestRoad.hasBikeLane) {
    const bikeInner = half - bestRoad.bikeLaneWidth
    if (bestAbsOffset >= bikeInner) {
      return onRightHalf ? 'bike_lane' : 'motor_other'
    }
    if (onRightHalf && bestAbsOffset >= half * 0.44) return 'motor_right'
    return 'motor_other'
  }

  if (onRightHalf && bestAbsOffset >= half * 0.48) return 'motor_right'
  return 'motor_other'
}

export interface BikeLaneBarrierSegment {
  id: string
  roadId: string
  axis: 'x' | 'z'
  /** 护栏中心线垂直坐标（axis === 'x' 时为 z，axis === 'z' 时为 x） */
  coord: number
  start: number
  end: number
}

function subtractInterval(
  intervals: readonly [number, number][],
  cutStart: number,
  cutEnd: number,
): [number, number][] {
  const next: [number, number][] = []
  for (const [a, b] of intervals) {
    if (cutEnd <= a || cutStart >= b) {
      next.push([a, b])
      continue
    }
    if (cutStart > a) next.push([a, cutStart])
    if (cutEnd < b) next.push([cutEnd, b])
  }
  return next
}

let cachedBarrierSegments: readonly BikeLaneBarrierSegment[] | null = null

/**
 * 计算全城 A 级主干道机非隔离护栏段（供 world.ts 静态碰撞与 scene3d.ts InstancedMesh 1:1 共用）：
 * - 严格布置在机非分隔白线（±(width/2 - bikeLaneWidth) = ±11.2m）处；
 * - 所有交叉路口前后留足 24~28m 渐变开口，所有邻近 POI 停靠点前后留足 22m 进出开口，避免车辆进出卡死。
 */
export function getBikeLaneBarrierSegments(): readonly BikeLaneBarrierSegment[] {
  if (cachedBarrierSegments) return cachedBarrierSegments

  const segments: BikeLaneBarrierSegment[] = []
  for (const road of GZ_ROADS) {
    if (road.grade !== 'A' || !road.hasBikeLane) continue
    const lateral = road.width / 2 - road.bikeLaneWidth
    const crossRoads = GZ_ROADS.filter(other => {
      if (other.axis === road.axis) return false
      const otherInSpan = other.coord >= road.start - 20 && other.coord <= road.end + 20
      const roadInOther = road.coord >= other.start - 24 && road.coord <= other.end + 24
      return otherInSpan && roadInOther
    })

    for (const side of [-1, 1] as const) {
      const barrierCoord = road.coord + side * lateral
      let spans: [number, number][] = [[road.start + 26, road.end - 26]]

      // 1) 每个垂直道路交汇处前后留出过渡开口（不堵转弯、斑马线与微巷出入口）
      for (const cr of crossRoads) {
        const halfGap = Math.max(24, cr.width / 2 + 16)
        spans = subtractInterval(spans, cr.coord - halfGap, cr.coord + halfGap)
      }

      // 2) 同侧临近 POI 停靠点前后留出 22m 进出开口，确保网约车/骑手靠边上下客与取餐零阻碍
      for (const poi of GZ_POIS) {
        const poiCross = road.axis === 'x' ? poi.parkZ : poi.parkX
        const poiAlong = road.axis === 'x' ? poi.parkX : poi.parkZ
        if (Math.abs(poiCross - barrierCoord) <= 16) {
          spans = subtractInterval(spans, poiAlong - 22, poiAlong + 22)
        }
      }

      spans.forEach(([a, b], idx) => {
        if (b - a < 16) return
        segments.push({
          id: `barrier-${road.id}-${side > 0 ? 'p' : 'n'}-${idx}`,
          roadId: road.id,
          axis: road.axis,
          coord: barrierCoord,
          start: Math.round(a * 10) / 10,
          end: Math.round(b * 10) / 10,
        })
      })
    }
  }

  cachedBarrierSegments = segments
  return segments
}
