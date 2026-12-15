import { computed, ref, shallowRef } from 'vue'
import type { DriveStage } from '../../shared/game'
import { congested, exits, fastest, orders, speedLimit, turn } from './city'
import type { Street } from './city'

export type Signal = 1 | 3
const metres = (pixels: number) => Math.round(pixels / 2)

export function useDrive(stage: DriveStage, slot: number, reduced: boolean) {
  const order = orders[stage]
  const rider = stage === 'ride'
  const carrying = stage === 'hospital'
  const edge = shallowRef(exits(order.start, rider).find(e => e.heading === 0)!)
  const offset = ref(0)
  const speed = ref(0)
  const comfort = ref(100)
  const signal = ref<Signal | null>(null)
  const gas = ref(false)
  const brake = ref(false)
  const elapsed = ref(0)
  const stopped = ref(0)
  const feedback = ref('')
  let expires = 0
  let hardBrake = false

  const upcoming = computed(() => exits(edge.value.to, rider).filter(e => e.to !== edge.value.from))
  const remaining = computed(() => edge.value.length - offset.value)
  const position = computed(() => {
    const { from, to, length } = edge.value
    const t = offset.value / length
    return { x: from.x + (to.x - from.x) * t, y: from.y + (to.y - from.y) * t }
  })
  const gap = computed(() => Math.hypot(position.value.x - order.target.x, position.value.y - order.target.y))
  const inside = computed(() => gap.value <= 43)
  const parked = computed(() => inside.value && stopped.value >= .32)
  const waiting = computed(() => remaining.value === 0 && !signal.value && upcoming.value.length > 1
    && !upcoming.value.some(e => turn(edge.value, e) === 0))
  const jam = computed(() => congested(edge.value, slot))
  const path = computed(() => fastest(edge.value.to, order.target, rider, slot))
  const behind = computed(() => path.value[0]?.to === edge.value.from)
  const route = computed(() => {
    // 错过目的地时，路线从车身向后折返，不多画一趟去路口的往返线。
    const rest = behind.value ? path.value.map(s => s.to) : [edge.value.to, ...path.value.map(s => s.to)]
    return [position.value, ...rest].map(p => `${p.x},${p.y}`).join(' ')
  })
  const guidance = computed(() => {
    const route = path.value
    let distance = behind.value ? -remaining.value : remaining.value
    let next = remaining.value
    let direction = 0
    let road = ''
    for (const street of route) {
      distance += street.length
      if (!direction) {
        direction = turn(edge.value, street)
        if (direction) road = street.name
        else next += street.length
      }
    }
    // 远处的转向灯可能会被眼前的岔路消耗，先指引通过当前路口。
    const straight = next > remaining.value && upcoming.value.length > 1 && direction !== 2
    const label = ['靠边停车', '右转', '掉头', '左转'][direction]
    let text = `${metres(next)} 米后${label}`
    if (straight) text = `直行 ${metres(remaining.value)} 米`
    else if (direction === 2) text = '前方择机掉头'
    else if (!direction && next < 145 && speed.value > 32) text = '前方停靠，减速'
    return { direction: straight ? 0 : direction, text, road: straight ? '' : road, total: metres(distance) }
  })

  function tell(message: string) {
    feedback.value = message
    expires = elapsed.value + 2.2
  }
  function penalty(points: number, reason: string) {
    if (!carrying) return
    comfort.value = Math.max(0, comfort.value - points)
    tell(reason)
  }
  function select(side: Signal) {
    signal.value = signal.value === side ? null : side
    if (waiting.value) return
    if (remaining.value === 0 && !upcoming.value.some(e => turn(edge.value, e) === signal.value)) {
      signal.value = null
      tell('这个方向没有路')
    }
  }
  function reverse() {
    if (speed.value > 12) return tell('车速过快，减到 12 km/h 再掉头')
    const old = edge.value
    offset.value = remaining.value
    edge.value = old.to.exits.find(e => e.to === old.from)!
    signal.value = null
    feedback.value = ''
    speed.value = 0
  }

  function enter(next: Street) {
    if (turn(edge.value, next)) {
      if (speed.value > 50) penalty(23, '转弯太急，豆浆洒了点')
      speed.value = Math.min(speed.value, 38)
    }
    offset.value -= edge.value.length
    edge.value = next
  }

  function cross() {
    const options = upcoming.value
    const chosen = options.find(e => turn(edge.value, e) === signal.value)
    const straight = options.find(e => !turn(edge.value, e))
    // 门口与停靠点只把直路分段，不应提前消耗为下一处岔口打的灯。
    if (options.length > 1 || !straight) {
      if (signal.value && !chosen) tell('此路口不能这样转弯')
      signal.value = null
    }
    const next = chosen ?? straight ?? (options.length === 1 ? options[0] : undefined)
    if (next) enter(next)
    else {
      offset.value = edge.value.length
      speed.value = 0
    }
  }

  function step(dt: number) {
    elapsed.value += dt
    if (elapsed.value >= expires) feedback.value = ''
    if (waiting.value || parked.value) return
    if (brake.value && !hardBrake && speed.value > 60) {
      hardBrake = true
      penalty(21, '急刹了一下，方姨扶住了杯子')
    }
    if (!brake.value) hardBrake = false
    const limit = Math.min(speedLimit(edge.value, rider, slot), reduced ? 42 : 84)
    const settling = inside.value && !gas.value && speed.value < 14
    const rate = brake.value || settling ? -68 : !gas.value ? -24 : speed.value > limit ? -50 : 27
    const previous = speed.value
    speed.value = Math.max(0, previous + rate * dt)
    if (rate > 0) speed.value = Math.min(limit, speed.value)
    else if (gas.value && !brake.value) speed.value = Math.max(limit, speed.value)
    // 游戏内行程压缩；地图两个单位为一米，分步推进以免后台恢复时跳过路口。
    const travelled = (speed.value + previous) * dt
    offset.value += travelled
    if (offset.value >= edge.value.length) cross()
    if (carrying && speed.value > 5 && speed.value <= 48 && !brake.value) {
      comfort.value = Math.min(100, comfort.value + travelled * .012)
    }
    stopped.value = inside.value && speed.value === 0 ? stopped.value + dt : 0
  }

  return {
    order, rider, carrying, edge, position, speed, comfort, signal, gas, brake, elapsed,
    feedback, inside, parked, waiting, jam, guidance, route, select, reverse, step,
  }
}
