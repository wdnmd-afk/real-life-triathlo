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

const graphNodes = new Map<string, GraphNode>()

function ensureNode(x: number, z: number): GraphNode {
  const key = `${Math.round(x)},${Math.round(z)}`
  const existing = graphNodes.get(key)
  if (existing) return existing
  const node: GraphNode = { id: key, x: Math.round(x), z: Math.round(z), edges: [] }
  graphNodes.set(key, node)
  return node
}

function initGraph() {
  const xRoads = GZ_ROADS.filter(r => r.axis === 'x')
  const zRoads = GZ_ROADS.filter(r => r.axis === 'z')

  for (const r of xRoads) {
    const splits = new Set<number>([r.start, r.end])
    for (const zr of zRoads) {
      if (zr.coord >= r.start && zr.coord <= r.end && r.coord >= zr.start && r.coord <= zr.end) {
        splits.add(zr.coord)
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
    }
  }

  for (const r of zRoads) {
    const splits = new Set<number>([r.start, r.end])
    for (const xr of xRoads) {
      if (xr.coord >= r.start && xr.coord <= r.end && r.coord >= xr.start && r.coord <= xr.end) {
        splits.add(xr.coord)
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
    }
  }
}

initGraph()

function nearestEligibleNode(x: number, z: number, mode: TravelMode): GraphNode {
  let best: GraphNode | null = null
  let bestDist = Infinity
  for (const node of graphNodes.values()) {
    const usable = node.edges.some(e => (mode === 'car' ? e.road.allowCar : e.road.allowScooter))
    if (!usable) continue
    const d = Math.hypot(node.x - x, node.z - z)
    if (d < bestDist) {
      bestDist = d
      best = node
    }
  }
  return best!
}

/**
 * 沿共享广州路网计算两坐标间的真实可通行折线与里程（米）。
 * 汽车自动绕开 D 级城中村微巷，电动车可利用 D 级微巷抄近路。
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
  if (sameSideOfRiver && straight < 55) {
    return {
      points: [{ x: fromX, z: fromZ }, { x: toX, z: toZ }],
      distanceMeters: Math.round(straight),
    }
  }

  const startNode = nearestEligibleNode(fromX, fromZ, mode)
  const endNode = nearestEligibleNode(toX, toZ, mode)

  const dist = new Map<GraphNode, number>([[startNode, 0]])
  const prev = new Map<GraphNode, GraphNode>()
  const open = new Set<GraphNode>([startNode])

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
    if (!here || here === endNode) break
    open.delete(here)

    for (const edge of here.edges) {
      if (mode === 'car' && !edge.road.allowCar) continue
      if (mode === 'scooter' && !edge.road.allowScooter) continue
      const nextCost = minD + edge.length
      if (nextCost < (dist.get(edge.to) ?? Infinity)) {
        dist.set(edge.to, nextCost)
        prev.set(edge.to, here)
        open.add(edge.to)
      }
    }
  }

  const chain: RoutePoint[] = []
  let cursor: GraphNode | undefined = endNode
  while (cursor) {
    chain.unshift({ x: cursor.x, z: cursor.z })
    if (cursor === startNode) break
    cursor = prev.get(cursor)
  }

  const points: RoutePoint[] = [{ x: fromX, z: fromZ }, ...chain, { x: toX, z: toZ }]
  let total = 0
  for (let i = 1; i < points.length; i++) {
    total += Math.hypot(points[i].x - points[i - 1].x, points[i].z - points[i - 1].z)
  }
  return { points, distanceMeters: Math.round(total) }
}
