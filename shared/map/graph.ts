import { GZ_POIS } from './pois'
import { GZ_ROADS, RIVER_MAX_Z, RIVER_MIN_Z } from './roads'
import type { GzRoad, TravelMode } from './roads'

export interface RoutePoint {
  x: number
  z: number
}

export interface RoadRouteResult {
  points: RoutePoint[]
  distanceMeters: number
}

interface GraphNode {
  id: string
  x: number
  z: number
  edges: { to: GraphNode; length: number; road: GzRoad }[]
}

interface UndirectedEdge {
  a: GraphNode
  b: GraphNode
  length: number
  road: GzRoad
}

interface EdgeProjection {
  edge: UndirectedEdge
  x: number
  z: number
  distToA: number
  distToB: number
  perpDist: number
}

const graphNodes = new Map<string, GraphNode>()
const undirectedEdges: UndirectedEdge[] = []

function ensureNode(x: number, z: number): GraphNode {
  const rx = Math.round(x)
  const rz = Math.round(z)
  const key = `${rx},${rz}`
  const existing = graphNodes.get(key)
  if (existing) return existing
  const node: GraphNode = { id: key, x: rx, z: rz, edges: [] }
  graphNodes.set(key, node)
  return node
}

function initGraph() {
  const xRoads = GZ_ROADS.filter(r => r.axis === 'x')
  const zRoads = GZ_ROADS.filter(r => r.axis === 'z')

  // 将全部交叉口与 28 处 POI 在所属道路上的投影点统一切分为路网节点，保证中段 POI 导航零斜穿、零折返。
  for (const r of xRoads) {
    const splits = new Set<number>([r.start, r.end])
    for (const zr of zRoads) {
      if (zr.coord >= r.start && zr.coord <= r.end && r.coord >= zr.start && r.coord <= zr.end) {
        splits.add(zr.coord)
      }
    }
    for (const poi of GZ_POIS) {
      if (poi.roadId === r.id) {
        const clamped = Math.max(r.start, Math.min(r.end, Math.round(poi.parkX)))
        splits.add(clamped)
      }
    }
    const sorted = [...splits].sort((a, b) => a - b)
    for (let i = 1; i < sorted.length; i++) {
      const a = ensureNode(sorted[i - 1], r.coord)
      const b = ensureNode(sorted[i], r.coord)
      const length = sorted[i] - sorted[i - 1]
      if (length <= 0) continue
      a.edges.push({ to: b, length, road: r })
      b.edges.push({ to: a, length, road: r })
      undirectedEdges.push({ a, b, length, road: r })
    }
  }

  for (const r of zRoads) {
    const splits = new Set<number>([r.start, r.end])
    for (const xr of xRoads) {
      if (xr.coord >= r.start && xr.coord <= r.end && r.coord >= xr.start && r.coord <= xr.end) {
        splits.add(xr.coord)
      }
    }
    for (const poi of GZ_POIS) {
      if (poi.roadId === r.id) {
        const clamped = Math.max(r.start, Math.min(r.end, Math.round(poi.parkZ)))
        splits.add(clamped)
      }
    }
    const sorted = [...splits].sort((a, b) => a - b)
    for (let i = 1; i < sorted.length; i++) {
      const a = ensureNode(r.coord, sorted[i - 1])
      const b = ensureNode(r.coord, sorted[i])
      const length = sorted[i] - sorted[i - 1]
      if (length <= 0) continue
      a.edges.push({ to: b, length, road: r })
      b.edges.push({ to: a, length, road: r })
      undirectedEdges.push({ a, b, length, road: r })
    }
  }
}

initGraph()

function edgeAllowed(road: GzRoad, mode: TravelMode): boolean {
  if (mode === 'car') return road.allowCar
  if (mode === 'scooter') return road.allowScooter
  return true
}

function projectOntoRoadEdge(x: number, z: number, mode: TravelMode): EdgeProjection {
  let best: EdgeProjection | null = null
  for (const edge of undirectedEdges) {
    if (!edgeAllowed(edge.road, mode)) continue
    const ax = edge.a.x
    const az = edge.a.z
    const dx = edge.b.x - ax
    const dz = edge.b.z - az
    const lenSq = dx * dx + dz * dz
    if (lenSq <= 0) continue
    const t = Math.max(0, Math.min(1, ((x - ax) * dx + (z - az) * dz) / lenSq))
    const px = ax + dx * t
    const pz = az + dz * t
    const perpDist = Math.hypot(x - px, z - pz)
    if (!best || perpDist < best.perpDist) {
      best = {
        edge,
        x: px,
        z: pz,
        distToA: edge.length * t,
        distToB: edge.length * (1 - t),
        perpDist,
      }
    }
  }
  return best!
}

function compactPoints(raw: readonly RoutePoint[]): RoutePoint[] {
  const out: RoutePoint[] = []
  for (const pt of raw) {
    const prev = out[out.length - 1]
    if (!prev || Math.hypot(pt.x - prev.x, pt.z - prev.z) >= 1.2) {
      out.push(pt)
    }
  }
  // 清理三点共线的多余中间点，让雷达与大地图折线更干脆利落
  if (out.length <= 2) return out
  const simplified: RoutePoint[] = [out[0]]
  for (let i = 1; i < out.length - 1; i++) {
    const p0 = simplified[simplified.length - 1]
    const p1 = out[i]
    const p2 = out[i + 1]
    const cross = Math.abs((p1.x - p0.x) * (p2.z - p1.z) - (p1.z - p0.z) * (p2.x - p1.x))
    const dot = (p1.x - p0.x) * (p2.x - p1.x) + (p1.z - p0.z) * (p2.z - p1.z)
    if (cross < 0.5 && dot > 0) continue
    simplified.push(p1)
  }
  simplified.push(out[out.length - 1])
  return simplified
}

function measurePolyline(points: readonly RoutePoint[]): number {
  let total = 0
  for (let i = 1; i < points.length; i++) {
    total += Math.hypot(points[i].x - points[i - 1].x, points[i].z - points[i - 1].z)
  }
  return Math.round(total)
}

/**
 * 沿共享广州路网计算两坐标间的真实可通行折线与里程（米）：
 * - 起终点实时投影至最近合法道路边，避免吸附到远端交叉口产生折返或斜穿街区；
 * - 全部 28 处 POI 已切分为精确路网节点；
 * - 汽车自动绕开 D 级城中村微巷，电动车可利用 D 级微巷抄近路。
 */
export function findRoadRoute(
  fromX: number,
  fromZ: number,
  toX: number,
  toZ: number,
  mode: TravelMode = 'car',
): RoadRouteResult {
  const sameSideOfRiver = (fromZ < RIVER_MIN_Z && toZ < RIVER_MIN_Z) || (fromZ > RIVER_MAX_Z && toZ > RIVER_MAX_Z)
  const straight = Math.hypot(toX - fromX, toZ - fromZ)
  if (sameSideOfRiver && straight < 32) {
    return {
      points: [{ x: fromX, z: fromZ }, { x: toX, z: toZ }],
      distanceMeters: Math.round(straight),
    }
  }

  const startProj = projectOntoRoadEdge(fromX, fromZ, mode)
  const endProj = projectOntoRoadEdge(toX, toZ, mode)

  // 起终点投影在同一条边上时直接沿该道路直达（绝不绕行交叉口）
  if (startProj.edge === endProj.edge) {
    const pts = compactPoints([
      { x: fromX, z: fromZ },
      { x: startProj.x, z: startProj.z },
      { x: endProj.x, z: endProj.z },
      { x: toX, z: toZ },
    ])
    return { points: pts, distanceMeters: measurePolyline(pts) }
  }

  // 多源 Dijkstra：同时从起点所在边的两端点出发，并比较终点所在边的两端点，取严格最短路径
  const dist = new Map<GraphNode, number>()
  const prev = new Map<GraphNode, GraphNode>()
  const open = new Set<GraphNode>()

  const seedStart = (node: GraphNode, cost: number) => {
    const cur = dist.get(node)
    if (cur === undefined || cost < cur) {
      dist.set(node, cost)
      open.add(node)
    }
  }
  seedStart(startProj.edge.a, startProj.distToA)
  seedStart(startProj.edge.b, startProj.distToB)

  const targetA = endProj.edge.a
  const targetB = endProj.edge.b
  let settledA = false
  let settledB = false

  while (open.size) {
    let here: GraphNode | null = null
    let minD = Infinity
    for (const candidate of open) {
      const d = dist.get(candidate) ?? Infinity
      if (d < minD) {
        minD = d
        here = candidate
      }
    }
    if (!here) break
    open.delete(here)
    if (here === targetA) settledA = true
    if (here === targetB) settledB = true
    if (settledA && settledB) break

    for (const edge of here.edges) {
      if (!edgeAllowed(edge.road, mode)) continue
      const nextCost = minD + edge.length
      if (nextCost < (dist.get(edge.to) ?? Infinity)) {
        dist.set(edge.to, nextCost)
        prev.set(edge.to, here)
        open.add(edge.to)
      }
    }
  }

  const costA = (dist.get(targetA) ?? Infinity) + endProj.distToA
  const costB = (dist.get(targetB) ?? Infinity) + endProj.distToB
  const bestEndNode = costA <= costB ? targetA : targetB

  const chain: RoutePoint[] = []
  let cursor: GraphNode | undefined = bestEndNode
  while (cursor) {
    chain.unshift({ x: cursor.x, z: cursor.z })
    cursor = prev.get(cursor)
  }

  const points = compactPoints([
    { x: fromX, z: fromZ },
    { x: startProj.x, z: startProj.z },
    ...chain,
    { x: endProj.x, z: endProj.z },
    { x: toX, z: toZ },
  ])
  return { points, distanceMeters: measurePolyline(points) }
}
