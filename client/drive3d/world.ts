import type { DriveStage } from '../../shared/game'
import {
  BRIDGE_END_Z,
  BRIDGE_START_Z,
  CHUNK_SIZE,
  districtNameAt,
  findRoadRoute,
  GUANGZHOU_BRIDGE_X,
  GZ_BLOCKS,
  GZ_INTERSECTIONS,
  GZ_POIS,
  GZ_ROADS,
  HAIZHU_BRIDGE_X,
  laneZoneAt,
  LIEDE_BRIDGE_X,
  poiById,
  RIVER_MAX_Z,
  RIVER_MIN_Z,
  roadInfoAt,
  signalStateAt,
  WORLD_HALF_X,
  WORLD_HALF_Z,
} from '../../shared/gzMap'
import type {
  GzBlock,
  GzIntersection,
  GzPoi,
  GzRoad,
  LaneZone,
  RoadGrade,
  RoadRouteResult,
  SignalColor,
} from '../../shared/gzMap'
import type { OBB } from './collision3d'

export {
  BRIDGE_END_Z,
  BRIDGE_START_Z,
  CHUNK_SIZE,
  districtNameAt,
  findRoadRoute,
  GUANGZHOU_BRIDGE_X,
  GZ_BLOCKS as CITY_BLOCKS,
  GZ_INTERSECTIONS as INTERSECTIONS,
  GZ_POIS as POIS,
  GZ_ROADS as ROADS,
  HAIZHU_BRIDGE_X,
  laneZoneAt,
  LIEDE_BRIDGE_X,
  poiById,
  RIVER_MAX_Z,
  RIVER_MIN_Z,
  roadInfoAt,
  signalStateAt,
  WORLD_HALF_X,
  WORLD_HALF_Z,
}
export type {
  GzBlock as CityBlock,
  GzIntersection as IntersectionDef,
  GzPoi,
  GzRoad as RoadSegment,
  LaneZone,
  RoadGrade,
  RoadRouteResult,
  SignalColor,
}

export interface GzOrder {
  stage: DriveStage
  title: string
  task: string
  destinationName: string
  finishLabel: string
  passenger: string
  passengerNote: string
  startX: number
  startZ: number
  startYaw: number
  targetX: number
  targetZ: number
  targetRadius: number
}

/** 广州 3.2km × 2.4km 网约车跨区长单配置（串联珠城主干道非机动车道、石牌东老街与猎德大桥跨珠江） */
export function resolveGzOrder(stage: DriveStage): GzOrder {
  if (stage === 'pickup') {
    const xiaoman = poiById('shop.xiaoman')
    return {
      stage: 'pickup',
      title: '穿越珠江新城前往石牌东接乘客',
      task: '接方姨',
      destinationName: xiaoman.name,
      finishLabel: '接方姨上车',
      passenger: '方姨',
      passengerNote: '我在石牌东老街小满面馆门口等你，从花城大道往东拐进石牌东就到。',
      startX: -320,
      startZ: -233.5,
      startYaw: Math.PI / 2,
      targetX: xiaoman.parkX,
      targetZ: xiaoman.parkZ,
      targetRadius: xiaoman.parkRadius + 2,
    }
  }
  const canton = poiById('drop.canton_awning')
  return {
    stage: 'hospital',
    title: '跨猎德大桥送至阅江西路广州塔蓝棚',
    task: '送方姨',
    destinationName: canton.name,
    finishLabel: '平稳下客结算',
    passenger: '方姨',
    passengerNote: '走猎德大桥过珠江最快，桥上有非机动车道注意礼让电瓶车！',
    startX: 980,
    startZ: -246.5,
    startYaw: -Math.PI / 2,
    targetX: canton.parkX,
    targetZ: canton.parkZ,
    targetRadius: canton.parkRadius + 1,
  }
}

/** 平滑跨江桥面高度曲线，视觉网格与物理车辆共采此函数 */
export function bridgeDeckY(z: number, peak: number): number {
  if (z <= BRIDGE_START_Z || z >= BRIDGE_END_Z) return 0
  const t = (z - BRIDGE_START_Z) / (BRIDGE_END_Z - BRIDGE_START_Z)
  return Math.pow(Math.sin(t * Math.PI), 1.35) * peak
}

export function roadHeightAt(x: number, z: number): number {
  if (Math.abs(x - LIEDE_BRIDGE_X) <= 14) return bridgeDeckY(z, 11.4)
  if (Math.abs(x - GUANGZHOU_BRIDGE_X) <= 14) return bridgeDeckY(z, 9.2)
  if (Math.abs(x - HAIZHU_BRIDGE_X) <= 14) return bridgeDeckY(z, 8.6)
  return 0
}

export function roadPitchAt(x: number, z: number, yaw: number): number {
  const fx = Math.sin(yaw)
  const fz = Math.cos(yaw)
  const hFront = roadHeightAt(x + fx * 2.2, z + fz * 2.2)
  const hBack = roadHeightAt(x - fx * 2.2, z - fz * 2.2)
  return Math.atan2(hFront - hBack, 4.4)
}

export function roadNameAt(x: number, z: number): string {
  if (z > RIVER_MIN_Z - 16 && z < RIVER_MAX_Z + 16) {
    if (Math.abs(x - LIEDE_BRIDGE_X) <= 18) return '猎德大桥'
    if (Math.abs(x - GUANGZHOU_BRIDGE_X) <= 18) return '广州大桥'
    if (Math.abs(x - HAIZHU_BRIDGE_X) <= 18) return '海珠桥'
  }
  return roadInfoAt(x, z)?.name ?? '广州街区'
}

export function chunkCoordAt(x: number, z: number): { cx: number; cz: number } {
  return {
    cx: Math.floor((x + WORLD_HALF_X) / CHUNK_SIZE),
    cz: Math.floor((z + WORLD_HALF_Z) / CHUNK_SIZE),
  }
}

function makeStaticBox(
  id: string,
  category: OBB['category'],
  label: string,
  minX: number,
  maxX: number,
  minZ: number,
  maxZ: number,
  maxY = 16,
): OBB {
  return {
    id,
    category,
    label,
    solid: true,
    x: (minX + maxX) / 2,
    z: (minZ + maxZ) / 2,
    yaw: 0,
    halfWidth: (maxX - minX) / 2,
    halfLength: (maxZ - minZ) / 2,
    minY: -2,
    maxY,
    vx: 0,
    vz: 0,
  }
}

/**
 * 生成 3.2km × 2.4km 全城静态碰撞体（供 50m SpatialHashOBB 索引）：
 * 包含 33 个街区外框、三座跨江桥护栏、珠江两岸江堤（三桥口精确开口）、D 级微巷汽车限宽石墩与城市外围边界。
 */
export function buildStaticColliders(): OBB[] {
  const list: OBB[] = []

  // 1. 全部城市街区外框
  for (const b of GZ_BLOCKS) {
    list.push(makeStaticBox(`blk-${b.id}`, 'building', b.name, b.minX, b.maxX, b.minZ, b.maxZ, 32))
  }

  // 2. 珠江两岸防撞江堤（三座 24m 宽大桥处精确留出 ±12.8m 通道）
  const riverSpans: readonly [number, number][] = [
    [-WORLD_HALF_X, HAIZHU_BRIDGE_X - 12.8],
    [HAIZHU_BRIDGE_X + 12.8, GUANGZHOU_BRIDGE_X - 12.8],
    [GUANGZHOU_BRIDGE_X + 12.8, LIEDE_BRIDGE_X - 12.8],
    [LIEDE_BRIDGE_X + 12.8, WORLD_HALF_X],
  ]
  riverSpans.forEach(([a, b], idx) => {
    list.push(makeStaticBox(`rw-n-${idx}`, 'river_wall', '临江防撞堤栏', a, b, 152, 180, 10))
    list.push(makeStaticBox(`rw-s-${idx}`, 'river_wall', '阅江防撞堤栏', a, b, 380, 408, 10))
  })

  // 3. 三座跨江大桥左右护栏
  for (const [id, name, bx] of [
    ['hzb', '海珠桥护栏', HAIZHU_BRIDGE_X],
    ['gzb', '广州大桥护栏', GUANGZHOU_BRIDGE_X],
    ['ldb', '猎德大桥护栏', LIEDE_BRIDGE_X],
  ] as const) {
    list.push(makeStaticBox(`${id}-l`, 'bridge_rail', name, bx - 14.5, bx - 12.2, BRIDGE_START_Z + 2, BRIDGE_END_Z - 2, 16))
    list.push(makeStaticBox(`${id}-r`, 'bridge_rail', name, bx + 12.2, bx + 14.5, BRIDGE_START_Z + 2, BRIDGE_END_Z - 2, 16))
  }

  // 4. D 级城中村微巷入口限宽石墩（阻止汽车硬闯，保留给后续九号电动车穿行）
  for (const r of GZ_ROADS) {
    if (r.grade !== 'D') continue
    const entrances = r.axis === 'x'
      ? [{ x: r.start + 14, z: r.coord }, { x: r.end - 14, z: r.coord }]
      : [{ x: r.coord, z: r.start + 14 }, { x: r.coord, z: r.end - 14 }]
    entrances.forEach((pt, idx) => {
      list.push(makeStaticBox(`bollard-${r.id}-${idx}`, 'roadwork', `${r.name}汽车禁行石墩`, pt.x - 1.2, pt.x + 1.2, pt.z - 2.6, pt.z + 2.6, 2))
    })
  }

  // 5. 城市四周外边界围栏
  list.push(makeStaticBox('edge-n', 'building', '黄埔大道北侧楼群', -WORLD_HALF_X, WORLD_HALF_X, -WORLD_HALF_Z, -1042, 24))
  list.push(makeStaticBox('edge-s', 'building', '新港中路南侧楼群', -WORLD_HALF_X, WORLD_HALF_X, 1040, WORLD_HALF_Z, 24))
  list.push(makeStaticBox('edge-w', 'building', '老西关西侧骑楼群', -WORLD_HALF_X, -1458, -WORLD_HALF_Z, WORLD_HALF_Z, 24))
  list.push(makeStaticBox('edge-e', 'building', '员村琶洲东侧楼群', 1458, WORLD_HALF_X, -WORLD_HALF_Z, WORLD_HALF_Z, 24))

  return list
}

export function nearestRoadSpot(x: number, z: number): { x: number; z: number; yaw: number } {
  let best = { x: -320, z: -233.5, yaw: Math.PI / 2, dist: Infinity }
  for (const r of GZ_ROADS) {
    if (!r.allowCar) continue
    if (r.axis === 'x') {
      const cx = Math.max(r.start + 24, Math.min(r.end - 24, x))
      const d = Math.hypot(cx - x, r.coord - z)
      if (d < best.dist) best = { x: cx, z: r.coord + 5.5, yaw: Math.PI / 2, dist: d }
    } else {
      const cz = Math.max(r.start + 24, Math.min(r.end - 24, z))
      const d = Math.hypot(r.coord - x, cz - z)
      if (d < best.dist) best = { x: r.coord - 5.5, z: cz, yaw: 0, dist: d }
    }
  }
  return { x: best.x, z: best.z, yaw: best.yaw }
}
