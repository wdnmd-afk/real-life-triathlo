import citySvg from './yuchuan.svg?raw'
import type { DriveStage } from '../../shared/game'

export interface Point { x: number; y: number }
export interface Junction extends Point { exits: Street[] }
export interface Street {
  from: Junction
  to: Junction
  heading: number
  length: number
  name: string
  cycle: boolean
}

const junctions = new Map<string, Junction>()
const svg = new DOMParser().parseFromString(citySvg, 'image/svg+xml')
const [, , width, height] = svg.documentElement.getAttribute('viewBox')!.split(' ').map(Number)
export const bounds = { width, height }

function junction(key: string) {
  const found = junctions.get(key)
  if (found) return found
  const [x, y] = key.split(',').map(Number)
  const value: Junction = { x, y, exits: [] }
  junctions.set(key, value)
  return value
}

// 路口只在相同坐标处连接；桥下的河和人行道等装饰不会加入通行图。
for (const line of svg.querySelectorAll('polyline[data-road]')) {
  const name = line.getAttribute('data-road')!
  const cycle = line.id === 'cycle'
  const nodes = line.getAttribute('points')!.trim().split(/\s+/).map(junction)
  for (let i = 1; i < nodes.length; i++) {
    const from = nodes[i - 1], to = nodes[i]
    const dx = to.x - from.x, dy = to.y - from.y
    const length = Math.hypot(dx, dy)
    if (!length || dx * dy !== 0) throw new Error(`${name} 必须使用非零正交路段`)
    // 0、1、2、3 顺时针分别表示东、南、西、北。
    const heading = dx ? (dx > 0 ? 0 : 2) : (dy > 0 ? 1 : 3)
    from.exits.push({ name, cycle, length, heading, from, to })
    to.exits.push({ name, cycle, length, heading: (heading + 2) % 4, from: to, to: from })
  }
}

function stop(key: string) {
  const point = junctions.get(key)
  if (!point) throw new Error(`车站不在路网上：${key}`)
  return point
}

export const gate = stop('750,435')
export const hospital = stop('1560,725')
export const orders = {
  pickup: { start: stop('350,1000'), target: gate, label: '槐安里 · 南门', task: '接方姨', finish: '接方姨上车' },
  hospital: { start: gate, target: hospital, label: '市立医院', task: '送方姨', finish: '确认下客' },
  ride: { start: stop('360,725'), target: gate, label: '槐安里 · 南门', task: '送餐', finish: '停车送餐' },
} satisfies Record<DriveStage, object>

export function exits(node: Junction, rider: boolean) {
  return node.exits.filter(street => rider || !street.cycle)
}

export function turn(incoming: Street, outgoing: Street) {
  return (outgoing.heading - incoming.heading + 4) % 4
}

export function congested(edge: Street, slot: number) {
  return slot === 0 && edge.name === '望江桥'
}

export function speedLimit(edge: Street, rider: boolean, slot: number) {
  if (congested(edge, slot)) return 18
  return edge.cycle ? 42 : rider ? 64 : 84
}

// 仅在进入新路段时按通行时间求路径，途经慢行桥时会有比最短距离更快的走法。
export function fastest(start: Junction, target: Junction, rider: boolean, slot: number) {
  const costs = new Map([[start, 0]])
  const prev = new Map<Junction, Street>()
  const todo = new Set([start])
  while (todo.size) {
    const here = [...todo].reduce((a, b) => costs.get(a)! <= costs.get(b)! ? a : b)
    if (here === target) break
    todo.delete(here)
    for (const edge of exits(here, rider)) {
      const time = costs.get(here)! + edge.length / speedLimit(edge, rider, slot)
      if (time >= (costs.get(edge.to) ?? Infinity)) continue
      costs.set(edge.to, time)
      prev.set(edge.to, edge)
      todo.add(edge.to)
    }
  }
  const path: Street[] = []
  for (let node = target; node !== start;) {
    const step = prev.get(node)
    if (!step) throw new Error('目的地不通，请检查地图路口')
    path.unshift(step)
    node = step.from
  }
  return path
}
