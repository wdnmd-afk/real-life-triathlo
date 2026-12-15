<script setup lang='ts'>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import {
  ArrowUp, ArrowLeft, ArrowRight, ChevronsUp, CircleParking, CircleStop,
  CornerUpLeft, CornerUpRight, LocateFixed, Map, RotateCcw, Coffee, Flag,
} from 'lucide-vue-next'
import { jobs, type Action, type DriveStage, type Place } from '../shared/game'
import { useDrive } from './drive/drive'
import StreetMap from './drive/StreetMap.vue'
import './drive/drive.css'

const props = defineProps<{ stage: DriveStage; slot: number; stool: Place; locked: boolean }>()
const emit = defineEmits<{ action: [action: Action] }>()
const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches
const {
  order, rider, carrying, edge, position, speed, comfort, signal, gas, brake, elapsed,
  feedback, inside, parked, waiting, jam, guidance, route, select, reverse, step,
} = useDrive(props.stage, props.slot, reduced)
const overview = ref(false)
const inactive = ref(false)
const paused = computed(() => props.locked || overview.value || inactive.value)
const turns = [ArrowUp, CornerUpRight, RotateCcw, CornerUpLeft]
const cue = computed(() => {
  if (overview.value) return '榆川 · 双桥街区'
  if (parked.value) return '已停稳'
  if (inside.value) return '靠边停稳'
  if (waiting.value) return guidance.value.direction === 3 ? '路口左转' : guidance.value.direction === 1 ? '路口右转' : '路口待转'
  return guidance.value.text
})
const message = computed(() => {
  if (overview.value) return props.slot === 0 ? '望江桥慢行，白鹭桥畅通' : '两桥畅通'
  if (parked.value) return order.label
  if (feedback.value) return feedback.value
  if (inside.value) return '停稳再开门。'
  if (jam.value) return '望江桥车流缓慢'
  if (signal.value) return signal.value === 3 ? '左转灯已亮' : '右转灯已亮'
  if (rider) return '27 号汤面，送到南门。'
  if (carrying) return '师傅，豆浆可别洒啦。'
  return `我在${props.stool === 'south_gate.tree' ? '榕树' : '雨棚'}下的红凳这儿。`
})
function finish() {
  if (!parked.value || paused.value) return
  emit('action', carrying ? (comfort.value >= 60 ? 'smooth' : 'hard') : 'arrive')
}

const pedals = ['brake', 'gas'] as const
type Pedal = typeof pedals[number]
const buttons: Record<Pedal, Set<string>> = { gas: new Set(), brake: new Set() }
function press(pedal: Pedal, key: string, down: boolean) {
  if (down && !paused.value) buttons[pedal].add(key)
  else buttons[pedal].delete(key)
  gas.value = !!buttons.gas.size
  brake.value = !!buttons.brake.size
}
function touch(event: PointerEvent, pedal: Pedal) {
  if (event.button !== 0 || paused.value) return
  const button = event.currentTarget as HTMLElement
  button.setPointerCapture(event.pointerId)
  press(pedal, String(event.pointerId), true)
}
function release() {
  buttons.gas.clear()
  buttons.brake.clear()
  gas.value = brake.value = false
}
function focusChanged() {
  inactive.value = document.hidden || !document.hasFocus()
  if (inactive.value) release()
}
const pedalKeys: Record<string, Pedal> = {
  ArrowUp: 'gas', KeyW: 'gas', ArrowDown: 'brake', KeyS: 'brake', Space: 'brake',
}
function keyboard(e: KeyboardEvent) {
  const key = e.code
  const pedal = pedalKeys[key]
  if (e.type === 'keyup') {
    if (pedal) press(pedal, key, false)
    return
  }
  if (props.locked || e.ctrlKey || e.altKey || e.metaKey) return
  if (e.repeat) {
    if (pedal || key === 'ArrowLeft' || key === 'ArrowRight') e.preventDefault()
    return
  }
  if (key === 'KeyM' || (key === 'Escape' && overview.value)) {
    overview.value = !overview.value
    return
  }
  if (paused.value) return
  if (key === 'Enter' && parked.value && !(e.target instanceof HTMLButtonElement)) finish()
  else if (key === 'KeyA' || key === 'ArrowLeft') select(3)
  else if (key === 'KeyD' || key === 'ArrowRight') select(1)
  else if (key === 'KeyX') reverse()
  else if (pedal) press(pedal, key, true)
  else return
  e.preventDefault()
}

let last = 0
let frame = 0
function animate(now: number) {
  let seconds = Math.min((now - last) / 1000, .08)
  last = now
  while (seconds > 0) {
    const dt = Math.min(seconds, 1 / 60)
    step(dt)
    seconds -= dt
  }
  frame = requestAnimationFrame(animate)
}
function toggleLoop(frozen: boolean) {
  cancelAnimationFrame(frame)
  release()
  if (!frozen) {
    last = performance.now()
    frame = requestAnimationFrame(animate)
  }
}
watch(paused, toggleLoop)
onMounted(() => {
  window.addEventListener('keydown', keyboard)
  window.addEventListener('keyup', keyboard)
  window.addEventListener('focus', focusChanged)
  window.addEventListener('blur', focusChanged)
  document.addEventListener('visibilitychange', focusChanged)
  toggleLoop(paused.value)
})
onUnmounted(() => {
  toggleLoop(true)
  window.removeEventListener('keydown', keyboard)
  window.removeEventListener('keyup', keyboard)
  window.removeEventListener('focus', focusChanged)
  window.removeEventListener('blur', focusChanged)
  document.removeEventListener('visibilitychange', focusChanged)
})
</script>

<template>
  <div class='city-view'>
    <StreetMap :position='position' :route='route' :target='order.target' :label='order.label'
      :heading='edge.heading' :signal='signal' :rider='rider' :parked='parked' :stool='stool'
      :overview='overview' :reduced='reduced' :brake='brake' :slot='slot' :time='elapsed'/>
    <section class='directions-panel' aria-label='导航'>
      <div class='maneuver'>
        <component :is='overview ? Map : inside ? CircleParking : turns[guidance.direction]' :size='33' :stroke-width='2.7'/>
      </div>
      <div>
        <small>{{ order.task }} · {{ order.label }}</small>
        <h2>{{ cue }}</h2>
        <div class='road-info'>{{ !overview && !inside && guidance.road ? `转入${guidance.road}` : edge.name }} · 剩余 {{ guidance.total }} 米</div>
      </div>
    </section>
    <button class='overview-toggle' :aria-pressed='overview' :aria-label='overview ? "恢复跟车" : "街区全图"'
      :title='overview ? "恢复跟车" : "街区全图"' @click='overview = !overview'>
      <LocateFixed v-if='overview'/><Map v-else/>
    </button>
  </div>
  <section class='cockpit' aria-label='驾驶台'>
    <div class='turns'>
      <button title='下个路口左转' aria-label='左转' :aria-pressed='signal === 3' :disabled='paused' @click='select(3)'><ArrowLeft/></button>
      <button title='低速掉头' aria-label='掉头' :disabled='paused' @click='reverse'><RotateCcw/></button>
      <button title='下个路口右转' aria-label='右转' :aria-pressed='signal === 1' :disabled='paused' @click='select(1)'><ArrowRight/></button>
    </div>
    <div class='speedometer'>
      <strong>{{ Math.round(speed) }}</strong><small>km/h</small>
      <div class='tach'><i :style='{ width: `${speed / 84 * 100}%` }'/></div>
    </div>
    <div class='rider-note'>
      <div v-if='carrying' class='comfort'><Coffee :size='17'/> 平稳度 {{ Math.floor(comfort) }} · {{ comfort >= 60 ? `奖励 ¥${jobs.taxi.bonus}` : '奖励暂停' }}</div>
      <div v-else class='comfort'><Flag :size='16'/> {{ rider ? '小满面馆' : '方姨' }}</div>
      <span aria-live='polite'>{{ message }}</span>
    </div>
    <div class='pedals' @contextmenu.prevent>
      <button v-if='overview' class='primary' @click='overview = false'><LocateFixed/>继续驾驶</button>
      <button v-else-if='parked' class='primary' :disabled='paused' @click='finish'><CircleParking/>{{ order.finish }}</button>
      <template v-else>
        <button v-for='pedal in pedals' :key='pedal' :class='pedal'
          :aria-pressed='pedal === "gas" ? gas : brake' :disabled='paused'
          @pointerdown='touch($event, pedal)' @lostpointercapture='press(pedal, String($event.pointerId), false)'
          @pointerup='press(pedal, String($event.pointerId), false)' @pointercancel='press(pedal, String($event.pointerId), false)'
          @keydown.enter.prevent='press(pedal, "enter", true)' @keyup.enter.prevent='press(pedal, "enter", false)'
          @blur='press(pedal, "enter", false)'>
          <ChevronsUp v-if='pedal === "gas"'/><CircleStop v-else/>
          {{ pedal === 'gas' ? '油门' : '刹车' }}
        </button>
      </template>
    </div>
  </section>
</template>
