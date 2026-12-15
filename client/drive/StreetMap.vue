<script setup lang='ts'>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import type { Place } from '../../shared/game'
import { bounds, gate } from './city'
import type { Point } from './city'
import type { Signal } from './drive'
import city from './yuchuan.svg?url'

const props = defineProps<{
  position: Point; target: Point; route: string; heading: number; signal: Signal | null
  brake: boolean; rider: boolean; parked: boolean; stool: Place; overview: boolean
  reduced: boolean; slot: number; time: number; label: string
}>()
const viewport = ref<SVGSVGElement>()
const trafficColors = ['#7eb8c9', '#e7986b', '#fff6d5']
const bayColor = computed(() => props.parked ? '#70e1b5' : '#ffce3c')
const tailLight = computed(() => props.brake ? '#ff382d' : '#bf5143')
const size = ref({ width: 1200, height: 650 })
const observer = new ResizeObserver(([entry]) => {
  const { width, height } = entry.contentRect
  if (width && height) size.value = { width, height }
})
onMounted(() => observer.observe(viewport.value!))
onUnmounted(() => observer.disconnect())

const horizontal = [1, 0, -1, 0]
const vertical = [0, 1, 0, -1]
const lookX = ref(horizontal[props.heading])
const lookY = ref(vertical[props.heading])
// 使用游戏时钟平滑镜头前视，暂停期间不单独移动镜头。
watch(() => props.time, (time, previous) => {
  if (props.reduced) return
  const blend = 1 - Math.exp(-6 * (time - previous))
  lookX.value += (horizontal[props.heading] - lookX.value) * blend
  lookY.value += (vertical[props.heading] - lookY.value) * blend
})
const camera = computed(() => {
  const { width, height } = size.value
  const top = width <= 800 || height < 400 ? 96 : 140
  if (props.overview) {
    const zoom = Math.min((width - 16) / bounds.width, Math.max(height - top - 8, 1) / bounds.height)
    const w = width / zoom, h = height / zoom
    return `${(bounds.width - w) / 2} ${(bounds.height - h - top / zoom) / 2} ${w} ${h}`
  }
  // 取景向车头留出一段路，边缘收住。竖屏和短横屏不把黄车压在导航条下。
  const zoom = Math.max(width / 1240, height / 790, Math.min(.95, height / 380))
  const w = width / zoom, h = height / zoom
  const lead = props.reduced ? 0 : Math.min(w * .14, h * .11, 80)
  const dx = lookX.value * lead
  const dy = lookY.value * lead
  const x = Math.max(0, Math.min(bounds.width - w, props.position.x - w / 2 + dx))
  const y = Math.max(0, Math.min(bounds.height - h, props.position.y - h / 2 - top / zoom / 3 + dy))
  return `${x} ${y} ${w} ${h}`
})
const atGate = computed(() => props.target === gate)
const shade = computed(() => props.stool === 'south_gate.tree')
const vehicleAngle = computed(() => props.heading * 90)
const vehicleY = computed(() => {
  const distance = Math.hypot(props.position.x - props.target.x, props.position.y - props.target.y)
  return -17 * Math.min(1, Math.max(0, (110 - distance) / 67))
})
</script>

<template>
  <svg ref='viewport' class='street-map' :viewBox='camera' role='img' :aria-label='`榆川双桥街区，沿标线前往${label}`'>
    <image :href='city' :width='bounds.width' :height='bounds.height'/>
    <!-- 晚班只降低静态底色亮度，车辆和导航的对比度不随时段变化。 -->
    <rect v-if='slot === 2' :width='bounds.width' :height='bounds.height' fill='#353465' opacity='.23'/>
    <g v-if='slot === 0'>
      <path d='M1007 460H1320' stroke='#ffb08e' stroke-width='5' stroke-dasharray='9 7'/>
      <g v-for='n in 4' :key='n' :transform='`translate(${1318 - ((n * 75 + (reduced ? 0 : time * 21)) % 300)} 416)`'>
        <rect x='-18' y='-9' width='36' height='18' rx='6' stroke='#2e4751' stroke-width='2' :fill='trafficColors[n % trafficColors.length]'/>
        <path d='M-11-7v14M8-7v14' stroke='#335161' stroke-width='6'/>
      </g>
      <path d='M1106 470h118v29h-118Z' fill='#964328'/>
      <text x='1165' y='491' fill='#fff8e4' text-anchor='middle' font-weight='700' font-size='17'>早高峰慢行</text>
    </g>
    <g :transform='`translate(${shade ? 680 : 827} 373)`'>
      <path d='M-9 10l2-14H7L9 10m-21-15h24' fill='none' stroke='#c13327' stroke-width='5'/>
      <g v-if='atGate && !rider' transform='translate(-19 -1)'>
        <ellipse rx='12' ry='7' cy='7' fill='#5b6a48' opacity='.4'/>
        <path d='M-6 7V-7H6L7 7' stroke='#624746' stroke-width='2' fill='#f3755e'/>
        <circle cy='-12' r='8' fill='#ffc098' stroke='#543e36' stroke-width='2'/>
        <path d='M-9-13q0-12 11-9 10 1 7 11L4-15l-7 3Z' fill='#f3efda' stroke='#5a615b' stroke-width='2'/>
      </g>
    </g>
    <g fill='none' stroke-linejoin='round' stroke-linecap='round'>
      <polyline :points='route' stroke='#14585b' :stroke-width='overview ? 21 : 15'/>
      <polyline :points='route' stroke='#77f6cd' :stroke-width='overview ? 13 : 9'/>
      <polyline :points='route' stroke='#257269' stroke-width='3' stroke-dasharray='5 26'/>
    </g>
    <g :transform='`translate(${target.x} ${target.y})`'>
      <rect x='-66' y='-36' width='132' height='37' rx='7' :fill='bayColor' fill-opacity='.42' stroke='#fff5bd' stroke-width='3' stroke-dasharray='11 5'/>
      <path d='M-4-38l-23-33a33 33 0 1 1 54 0L4-38Q0-32-4-38Z' fill='#123e43' stroke='#fff9da' stroke-width='4'/>
      <circle cy='-89' r='24' fill='#ffd457'/>
      <text y='-80' fill='#123e43' font-size='26' font-weight='900' text-anchor='middle'>{{ rider ? '餐' : atGate ? '接' : '送' }}</text>
    </g>
    <g :transform='`translate(${position.x} ${position.y + vehicleY})`'>
      <circle v-if='overview' r='50' fill='#ffdc50' fill-opacity='.55' stroke='#fff9de' stroke-width='8'/>
      <g :transform='`rotate(${vehicleAngle})`' stroke='#173846' stroke-width='2.5'>
        <path v-if='slot === 2' d='M22-11l82-20v62l-82-20Z' fill='#fff7ac' opacity='.39' stroke='none'/>
        <path d='M35-8l10 8-10 8Z' stroke='#fff6d7' stroke-linejoin='round' fill='#ffd042'/>
        <g v-if='rider'>
          <rect x='-25' y='-6' width='51' height='12' rx='5' fill='#334351'/>
          <path d='M16-15v30' stroke-width='5'/><rect x='-25' y='-14' width='23' height='28' rx='3' fill='#ffa126'/>
          <path d='M-18-4h9m-9 6h9' stroke='#fff4cc'/><circle cx='6' r='13' fill='#ffdd3d'/>
          <path d='M3-7q6-2 8 3' fill='none' stroke='#fff9c6'/>
        </g>
        <g v-else>
          <rect x='-28' y='-13' width='62' height='34' rx='11' fill='#183947' opacity='.45' stroke='none'/>
          <path d='M-21-14h7m-7 28h7m27-28h7m-7 28h7M8-17v34' stroke-width='7' stroke-linecap='round'/>
          <rect x='-30' y='-15' width='60' height='30' rx='9' fill='#ffb71e' stroke='#fff8da' stroke-width='2'/>
          <rect x='-27' y='-13' width='54' height='24' rx='8' fill='#ffdc4c' stroke='none'/>
          <path d='M-20-10h31l6 3V7l-6 3h-31Z' fill='#2d5366'/>
          <path d='M10-9l5 3v5L10 6Z' fill='#97cee0' stroke='none'/>
          <rect x='-14' y='-11' width='22' height='22' rx='4' fill='#ffd343' stroke='#dc891c' stroke-width='1'/>
          <rect x='-6' y='-7' width='6' height='14' rx='2' fill='#fff5c3'/>
          <path d='M25-10v5m0 10v5' stroke='#fffce2' stroke-width='4'/>
          <path d='M-27-10v6m0 8v6' :stroke='tailLight' :stroke-width='brake ? 6 : 3'/>
        </g>
        <circle v-if='signal' cx='15' :cy='signal === 3 ? -18 : 18' r='6' fill='#ff852e' stroke='#fff'/>
      </g>
    </g>
  </svg>
</template>
