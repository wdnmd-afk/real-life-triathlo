<script setup lang='ts'>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { ArrowDown, ArrowLeft, ArrowRight, ArrowUp, CircleParking, MapPin } from 'lucide-vue-next'
import type { Action, DriveStage, Place } from '../shared/game'

const props = defineProps<{ stage: DriveStage; stool: Place; locked: boolean }>()
const emit = defineEmits<{ action: [action: Action] }>()
const names = ['合租楼', '小满面馆', '槐安里', '公交站', '租车行', '菜场', '榕树路', '市立医院']
const colors = ['#ea886b', '#eab252', '#528478', '#609ab3', '#ce795c', '#e6a555', '#619179', '#6296a9']
const directions = [
  { delta: -1, name: '向西', icon: ArrowLeft, keys: ['ArrowLeft', 'KeyA'], angle: 180 },
  { delta: -4, name: '向北', icon: ArrowUp, keys: ['ArrowUp', 'KeyW'], angle: -90 },
  { delta: 4, name: '向南', icon: ArrowDown, keys: ['ArrowDown', 'KeyS'], angle: 90 },
  { delta: 1, name: '向东', icon: ArrowRight, keys: ['ArrowRight', 'KeyD'], angle: 0 },
]
const riding = props.stage === 'ride'
const start = { pickup: 4, hospital: 2, ride: 1 }[props.stage]
const target = props.stage === 'hospital' ? 7 : 2
const pos = ref(start)
const angle = ref(0)
const moving = ref(false)
const brake = ref(0)
const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches
const arrived = computed(() => !moving.value && pos.value === target)
const x = (i: number) => 110 + i % 4 * 260
const y = (i: number) => i < 4 ? 145 : 376
const destination = computed(() => target === 7 ? '市立医院' : '槐安里 · 南门')

function canMove(delta: number) {
  const end = pos.value + delta
  if (end < 0 || end > 7 || moving.value || props.locked || arrived.value) return false
  // 横向移动不能从上一排最右侧跳到下一排最左侧；面馆旁的小巷只通电动车。
  if (Math.abs(delta) === 1) return y(end) === y(pos.value)
  return riding || pos.value % 4 !== 1
}

let travel: ReturnType<typeof setTimeout>
let timer: ReturnType<typeof setInterval>
function move(dir: typeof directions[number]) {
  if (!canMove(dir.delta)) return
  angle.value = dir.angle
  moving.value = true
  pos.value += dir.delta
  travel = setTimeout(() => { moving.value = false }, reduced ? 0 : 620)
}
function stop() {
  if (!arrived.value || props.locked) return
  if (target !== 7) return emit('action', 'arrive')
  emit('action', reduced || Math.abs(brake.value - 50) <= 18 ? 'smooth' : 'hard')
}
function onKey(event: KeyboardEvent) {
  if (event.altKey || event.ctrlKey || event.metaKey || props.locked) return
  const dir = directions.find(d => d.keys.includes(event.code))
  if (dir) {
    event.preventDefault()
    if (!event.repeat) move(dir)
  } else if (event.code === 'Space' && arrived.value && !(event.target instanceof HTMLButtonElement)) {
    event.preventDefault()
    stop()
  }
}
onMounted(() => {
  window.addEventListener('keydown', onKey)
  if (target !== 7 || reduced) return
  let step = 2
  timer = setInterval(() => {
    if (props.locked || !arrived.value || document.hidden) return
    brake.value += step
    if (brake.value >= 100 || brake.value <= 0) step *= -1
  }, 25)
})
onUnmounted(() => {
  clearInterval(timer)
  clearTimeout(travel)
  window.removeEventListener('keydown', onKey)
})
</script>

<template>
  <div class='street'>
    <svg viewBox='0 0 1000 520' role='img' :aria-label='`榆川街区，当前在${names[pos]}，目的地${destination}`'>
      <defs>
        <g id='trees'>
          <circle cx='6' cy='8' r='21' fill='#4a866b'/><circle r='20' fill='#499064'/>
          <circle cx='-5' cy='-7' r='14' fill='#8ac460'/><circle cx='-9' cy='-12' r='6' fill='#c7df74'/>
        </g>
        <path id='avenue' d='M-10 145H1010M-10 376H1010M110 145V376M630 145V376M890 145V376'/>
        <pattern id='marking' width='10' height='44' patternUnits='userSpaceOnUse'><path d='M3 0v44' stroke='#fff3ce' stroke-width='5'/></pattern>
      </defs>
      <rect width='1000' height='520' fill='#a7d28a'/>
      <path d='M370 145V376' stroke='#efd39a' stroke-width='38'/>
      <use href='#avenue' stroke='#ead3a1' stroke-width='93' fill='none'/>
      <use href='#avenue' stroke='#43656a' stroke-width='66' fill='none'/>
      <use href='#avenue' stroke='#fff9cf' stroke-width='3' stroke-dasharray='19 18' fill='none'/>
      <g v-for='(name, i) in names' :key='name' :transform='`translate(${x(i)} ${i < 4 ? y(i) : y(i) + 177})`'>
        <rect x='-68' y='-98' width='146' height='54' rx='4' fill='#79976b'/>
        <rect x='-74' y='-104' width='148' height='54' rx='4' fill='#ffedbf' stroke='#325655' stroke-width='3'/>
        <path d='M-78-101l8-16H70l8 16v9H-78Z' :fill='colors[i]' stroke='#325655' stroke-width='3'/>
        <path d='M-56-114v18m22-18v18m22-18v18m22-18v18m22-18v18m22-18v18' stroke='#fff5be' opacity='.45' stroke-width='4'/>
        <text y='-61' fill='#163f42' font-size='26' font-weight='bold' text-anchor='middle'>{{ name }}</text>
        <rect x='-69' :y='i < 4 ? -24 : -201' width='32' height='48' fill='url(#marking)'/>
        <use href='#trees' x='-96' y='-67'/>
        <use href='#trees' x='98' y='-82'/>
        <use href='#trees' x='78' :y='i < 4 ? 62 : -245'/>
        <use href='#trees' x='110' :y='i < 4 ? 76 : -260'/>
      </g>
      <path d='M370 181v158' stroke='#b7814d' stroke-width='3' stroke-dasharray='7 6'/>
      <text x='404' y='228' font-size='20' font-weight='bold' fill='#234634'>骑行巷</text>
      <g :transform='`translate(${stool === "south_gate.tree" ? 536 : 721} 93)`'>
        <path d='M-9 9l2-15H7L9 9M-12-6h24' fill='none' stroke='#df442c' stroke-width='6'/>
      </g>
      <g :transform='`translate(${x(target)} ${y(target)})`'>
        <rect x='-36' y='-27' width='72' height='54' rx='8' fill='#ffd457' fill-opacity='.33' stroke='#ffd457' stroke-width='4'/>
        <g :transform='target === 7 ? "translate(-124 -55)" : "translate(124 -55)"'>
          <rect x='-62' y='36' width='124' height='38' rx='6' fill='#153e42'/>
          <text text-anchor='middle' y='63' font-size='23' font-weight='bold' fill='#ffdc67'>{{ riding ? '送餐' : target === 2 ? '接人' : '下客' }}</text>
        </g>
      </g>
      <g :style='{ transform: `translate(${x(pos)}px,${y(pos)}px)` }' class='vehicle'>
        <g :transform='`rotate(${angle})`' stroke='#153e42' stroke-width='3'>
          <path d='M27-11L44 0 27 11Z' fill='#fff3af'/>
          <g v-if='riding'>
            <rect x='-24' y='-6' width='50' height='12' rx='5' fill='#2a4d57'/>
            <rect x='-24' y='-13' width='21' height='26' rx='3' fill='#ffbf28'/>
            <path d='M18-15v30' stroke-width='6'/><circle cx='5' r='13' fill='#ffde54'/>
          </g>
          <g v-else>
            <rect x='-29' y='-17' width='58' height='34' rx='10' fill='#fffce2'/>
            <rect x='-20' y='-13' width='37' height='26' rx='7' fill='#407780'/>
            <rect x='-13' y='-13' width='21' height='26' rx='2' fill='#ffcd47'/>
            <path d='M23-10v6m0 8v6' stroke='#ffd457'/>
          </g>
        </g>
      </g>
    </svg>
  </div>
  <section class='strip'>
    <div class='speech' aria-live='polite'>
      <small><MapPin :size='18'/> {{ names[pos] }} → {{ destination }}</small>
      <h2 v-if='target === 7'>{{ arrived ? '停稳了再下车。' : '师傅，麻烦开稳点，我端着豆浆呢。' }}</h2>
      <h2 v-else-if='riding'>27 号汤面，送到南门。</h2>
      <h2 v-else>我就在{{ stool === 'south_gate.tree' ? '树' : '雨棚' }}下的红凳这儿。</h2>
    </div>
    <div v-if='!arrived' class='directions'>
      <button v-for='dir in directions' :key='dir.delta' :disabled='!canMove(dir.delta)' :aria-label='dir.name' :title='dir.name' @click='move(dir)'>
        <component :is='dir.icon'/>
      </button>
    </div>
    <div v-else class='parking'>
      <div v-if='target === 7 && !reduced' class='meter'><i :style='{ left: brake + "%" }'/></div>
      <button class='primary' :disabled='locked' @click='stop'><CircleParking/>{{ riding ? '停车送餐' : target === 7 ? '刹车靠站' : '接方姨上车' }}</button>
    </div>
  </section>
</template>
