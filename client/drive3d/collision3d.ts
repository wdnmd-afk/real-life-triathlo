export type ColliderCategory =
  | 'building'
  | 'bridge_rail'
  | 'river_wall'
  | 'traffic'
  | 'parked_car'
  | 'ebike'
  | 'pedestrian'
  | 'roadwork'
  | 'puddle'
  | 'red_light'

export type ImpactZone = 'front' | 'rear' | 'left' | 'right' | 'underbody'
export type AccidentSeverity = 'minor' | 'moderate' | 'severe'

/** 3D 空间中的定向包围盒（水平面任意偏航角 OBB + 垂直高度区间） */
export interface OBB {
  id: string
  category: ColliderCategory
  label: string
  solid: boolean
  x: number
  z: number
  /** 偏航角（弧度），0 表示朝 +Z（南），+PI/2 表示朝 +X（东），与 Three.js rotation.y 一致 */
  yaw: number
  /** 沿车身前后方向半长（Z 轴局部） */
  halfLength: number
  /** 沿车身左右方向半宽（X 轴局部） */
  halfWidth: number
  minY: number
  maxY: number
  vx: number
  vz: number
  cooldownUntil?: number
}

export interface SATResult {
  hit: boolean
  /** 将主体 A 推离 B 所需的最小分离向量（世界 XZ 平面） */
  mtvX: number
  mtvZ: number
  /** 单位碰撞法线（指向 A 脱离 B 的方向） */
  normalX: number
  normalZ: number
  overlap: number
}

/** 结构化 3D 事故/碰撞记录，后续接入修车费、保险理赔、交警定责时直接消费此结构 */
export interface AccidentRecord {
  id: number
  time: number
  road: string
  category: ColliderCategory
  label: string
  /** 关联的障碍/动态实体 ID（便于区分导演生成的追尾车、恶意别车或普通社会车辆） */
  entityId?: string
  zone: ImpactZone
  impactSpeed: number
  severity: AccidentSeverity
  carrying: boolean
  x: number
  z: number
}

export interface ForwardWarning {
  id: string
  category: ColliderCategory
  label: string
  distance: number
}

/** 玩家（广汽埃安 Aion Y）与动态实体的标准 3D 几何半尺寸（单位：米），渲染与碰撞共用 */
export const BODY_DIMENSIONS = {
  taxi: { halfLength: 2.26, halfWidth: 0.96, height: 1.66 },
  coupe: { halfLength: 2.32, halfWidth: 0.98, height: 1.38 },
  sedan: { halfLength: 2.3, halfWidth: 0.96, height: 1.5 },
  suv: { halfLength: 2.45, halfWidth: 1.04, height: 1.76 },
  truck: { halfLength: 3.1, halfWidth: 1.15, height: 2.38 },
  bus: { halfLength: 4.82, halfWidth: 1.48, height: 3.04 },
  ebike: { halfLength: 1.05, halfWidth: 0.45, height: 1.45 },
  pedestrian: { halfLength: 0.38, halfWidth: 0.38, height: 1.72 },
  roadwork: { halfLength: 1.9, halfWidth: 2.2, height: 1.1 },
  puddle: { halfLength: 3.8, halfWidth: 2.3, height: 0.3 },
} as const

// 返回 OBB 的局部前向单位向量 (fx, fz) 与局部左向单位向量 (rx, rz，Three.js 右手系中 +X 为左侧)
export function obbAxes(yaw: number) {
  const fx = Math.sin(yaw)
  const fz = Math.cos(yaw)
  const rx = Math.cos(yaw)
  const rz = -Math.sin(yaw)
  return { fx, fz, rx, rz }
}

function projectHalfExtent(
  ax: number,
  az: number,
  fx: number,
  fz: number,
  rx: number,
  rz: number,
  halfLength: number,
  halfWidth: number,
) {
  return Math.abs(ax * fx + az * fz) * halfLength + Math.abs(ax * rx + az * rz) * halfWidth
}

/**
 * 分离轴定理（SAT）检测两个 3D OBB 是否相交，并输出推离 A 的最小分离向量（MTV）。
 * 水平面用 4 条分离轴，垂直方向检查 [minY, maxY] 区间。
 */
export function testOBB(a: OBB, b: OBB): SATResult {
  if (a.maxY < b.minY || a.minY > b.maxY) {
    return { hit: false, mtvX: 0, mtvZ: 0, normalX: 0, normalZ: 0, overlap: 0 }
  }

  const aa = obbAxes(a.yaw)
  const ba = obbAxes(b.yaw)
  const dx = a.x - b.x
  const dz = a.z - b.z

  const axes: readonly [number, number][] = [
    [aa.fx, aa.fz],
    [aa.rx, aa.rz],
    [ba.fx, ba.fz],
    [ba.rx, ba.rz],
  ]

  let minOverlap = Infinity
  let bestX = 0
  let bestZ = 0

  for (const [ax, az] of axes) {
    const dist = Math.abs(dx * ax + dz * az)
    const rA = projectHalfExtent(ax, az, aa.fx, aa.fz, aa.rx, aa.rz, a.halfLength, a.halfWidth)
    const rB = projectHalfExtent(ax, az, ba.fx, ba.fz, ba.rx, ba.rz, b.halfLength, b.halfWidth)
    const overlap = rA + rB - dist
    if (overlap <= 0) {
      return { hit: false, mtvX: 0, mtvZ: 0, normalX: 0, normalZ: 0, overlap: 0 }
    }
    if (overlap < minOverlap) {
      minOverlap = overlap
      // 法线方向始终从 B 指向 A，使 MTV 直接把玩家车推出障碍物外侧。
      const sign = dx * ax + dz * az >= 0 ? 1 : -1
      bestX = ax * sign
      bestZ = az * sign
    }
  }

  return {
    hit: true,
    mtvX: bestX * minOverlap,
    mtvZ: bestZ * minOverlap,
    normalX: bestX,
    normalZ: bestZ,
    overlap: minOverlap,
  }
}

/** 根据碰撞法线与车身朝向判定撞击部位，供后续交警定责与定损细分 */
export function detectImpactZone(playerYaw: number, normalX: number, normalZ: number, solid: boolean): ImpactZone {
  if (!solid) return 'underbody'
  const { fx, fz, rx: lx, rz: lz } = obbAxes(playerYaw)
  // normal 指向玩家车（受力方向）：受力向后为车头撞击，受力向右（-left）为左侧刮擦。
  const forwardDot = normalX * fx + normalZ * fz
  const leftDot = normalX * lx + normalZ * lz
  if (Math.abs(forwardDot) >= Math.abs(leftDot)) {
    return forwardDot < 0 ? 'front' : 'rear'
  }
  return leftDot < 0 ? 'left' : 'right'
}

export function classifySeverity(category: ColliderCategory, impactSpeedKmh: number): AccidentSeverity {
  if (category === 'pedestrian' || category === 'red_light') return 'severe'
  if (category === 'puddle') return impactSpeedKmh >= 60 ? 'moderate' : 'minor'
  if (category === 'ebike') return impactSpeedKmh >= 20 ? 'severe' : 'moderate'
  if (impactSpeedKmh >= 42) return 'severe'
  if (impactSpeedKmh >= 18) return 'moderate'
  return 'minor'
}

/**
 * 3.2km × 2.4km 真尺度广州城市速度换算系数（1 物理 m/s = 3.6 km/h，真实比例）。
 */
export const SPEED_TO_KMH = 3.6

export function relativeImpactKmh(a: OBB, b: OBB, normalX: number, normalZ: number): number {
  const relVx = a.vx - b.vx
  const relVz = a.vz - b.vz
  const closingMs = Math.max(0, -(relVx * normalX + relVz * normalZ))
  const totalRelMs = Math.hypot(relVx, relVz)
  const effectiveMs = Math.max(closingMs, totalRelMs * 0.35)
  return Math.max(4, Math.round(effectiveMs * SPEED_TO_KMH))
}

/** 构造车头前向探测 OBB（用于前车防追尾与横穿电瓶车预警） */
export function buildForwardProbe(player: OBB, lookAheadMeters: number): OBB {
  const { fx, fz } = obbAxes(player.yaw)
  const centerOffset = player.halfLength + lookAheadMeters / 2
  return {
    id: 'player-probe',
    category: 'traffic',
    label: '前向探测区',
    solid: false,
    x: player.x + fx * centerOffset,
    z: player.z + fz * centerOffset,
    yaw: player.yaw,
    halfLength: lookAheadMeters / 2,
    halfWidth: player.halfWidth + 0.55,
    minY: player.minY - 0.5,
    maxY: player.maxY + 0.8,
    vx: 0,
    vz: 0,
  }
}

export function detectForwardWarning(
  player: OBB,
  probe: OBB,
  obstacles: readonly OBB[],
): ForwardWarning | null {
  let nearest: ForwardWarning | null = null
  let bestScore = Infinity
  for (const item of obstacles) {
    if (item.category === 'building' || item.category === 'bridge_rail' || item.category === 'river_wall') continue
    if (!testOBB(probe, item).hit) continue
    const dist = Math.max(0, Math.hypot(item.x - player.x, item.z - player.z) - player.halfLength - item.halfLength)
    const score = item.solid ? dist : dist + 14
    if (score < bestScore) {
      bestScore = score
      nearest = { id: item.id, category: item.category, label: item.label, distance: Math.round(dist) }
    }
  }
  return nearest
}

export const ZONE_LABEL: Record<ImpactZone, string> = {
  front: '车头碰撞',
  rear: '车尾被撞',
  left: '左侧刮擦',
  right: '右侧刮擦',
  underbody: '底盘涉水',
}

export const SEVERITY_LABEL: Record<AccidentSeverity, string> = {
  minor: '轻微',
  moderate: '一般',
  severe: '严重',
}

/**
 * 50m × 50m 静态碰撞体空间哈希索引，确保 3.2km × 2.4km 大地图每帧仅检测玩家周边少量候选 OBB（O(1) 耗时）。
 */
export class SpatialHashOBB {
  private readonly cellSize: number
  private readonly cells = new Map<string, OBB[]>()

  constructor(items: readonly OBB[], cellSize = 50) {
    this.cellSize = cellSize
    for (const item of items) {
      const r = Math.hypot(item.halfLength, item.halfWidth) + 2
      const minCx = Math.floor((item.x - r) / cellSize)
      const maxCx = Math.floor((item.x + r) / cellSize)
      const minCz = Math.floor((item.z - r) / cellSize)
      const maxCz = Math.floor((item.z + r) / cellSize)
      for (let cx = minCx; cx <= maxCx; cx++) {
        for (let cz = minCz; cz <= maxCz; cz++) {
          const key = `${cx},${cz}`
          let bucket = this.cells.get(key)
          if (!bucket) {
            bucket = []
            this.cells.set(key, bucket)
          }
          bucket.push(item)
        }
      }
    }
  }

  query(box: OBB): OBB[] {
    const r = Math.hypot(box.halfLength, box.halfWidth) + 4
    const minCx = Math.floor((box.x - r) / this.cellSize)
    const maxCx = Math.floor((box.x + r) / this.cellSize)
    const minCz = Math.floor((box.z - r) / this.cellSize)
    const maxCz = Math.floor((box.z + r) / this.cellSize)
    const seen = new Set<string>()
    const out: OBB[] = []
    for (let cx = minCx; cx <= maxCx; cx++) {
      for (let cz = minCz; cz <= maxCz; cz++) {
        const bucket = this.cells.get(`${cx},${cz}`)
        if (!bucket) continue
        for (const item of bucket) {
          if (seen.has(item.id)) continue
          seen.add(item.id)
          out.push(item)
        }
      }
    }
    return out
  }
}
