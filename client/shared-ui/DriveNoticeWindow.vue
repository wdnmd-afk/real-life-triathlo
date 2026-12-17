<script setup lang='ts'>
import { computed, ref, watch } from 'vue'
import {
  AlertTriangle,
  Bell,
  Camera,
  ChevronDown,
  ChevronUp,
  HardHat,
  History,
  Info,
  ShieldAlert,
  Siren,
} from 'lucide-vue-next'
import type { ForwardWarning } from '../drive3d/collision3d'
import type { NearbyCameraHint, UpcomingSignalHint } from '../drive3d/physics3d'

export interface NoticeHistoryItem {
  id: number
  tone: 'danger' | 'warn' | 'ok' | 'info'
  tag: string
  key: string
  text: string
}

const props = defineProps<{
  mode: 'taxi' | 'rider'
  speedKmh: number
  upcomingSignal: UpcomingSignalHint | null
  nearbyCamera?: NearbyCameraHint | null
  warning?: ForwardWarning | null
  /** 当前最重要的实时事件/系统提示文案（如导演警报、罚单、取送餐通知等） */
  liveMessage?: string
  liveTone?: 'danger' | 'warn' | 'ok' | 'info'
  /** 骑手模式专用合规提示参数 */
  helmetOn?: boolean
  laneCompliant?: boolean
  /** 电池电量（用于低电量自动提示） */
  batteryPct?: number
  /** 隐藏条件（如打开全城大地图或虚拟手机时自动避让） */
  hidden?: boolean
}>()

const collapsed = ref(false)
const showHistory = ref(false)
const history = ref<NoticeHistoryItem[]>([])
let seq = 1

function pushHistory(tone: NoticeHistoryItem['tone'], tag: string, dedupKey: string, text: string) {
  const clean = text.trim()
  if (!clean) return
  // 同类/同目标去重，避免距离每次变化 1m 就刷满历史列表
  if (history.value[0]?.key === dedupKey || history.value[0]?.text === clean) return
  history.value = [
    { id: seq++, tone, tag, key: dedupKey, text: clean },
    ...history.value.filter(h => h.key !== dedupKey).slice(0, 4),
  ]
}

watch(
  () => props.liveMessage,
  msg => {
    if (!msg) return
    pushHistory(props.liveTone ?? 'info', props.mode === 'taxi' ? '行车' : '配送', `msg:${msg}`, msg)
  },
)

watch(
  () => (props.warning ? `${props.warning.category}:${props.warning.id}` : ''),
  key => {
    if (!key || !props.warning) return
    const w = props.warning
    const msg = w.category === 'red_light'
      ? `${w.label} · 减速停等`
      : w.category === 'pedestrian'
        ? `前方行人 · 礼让减速`
        : w.category === 'roadwork'
          ? `前方施工占道 · 提前变道`
          : w.category === 'puddle'
            ? `路面积水 · 慢速通过`
            : `${w.label} · 保持安全车距`
    pushHistory(w.category === 'red_light' || w.category === 'pedestrian' ? 'danger' : 'warn', '预警', key, msg)
  },
)

const signalAdvice = computed(() => {
  const sig = props.upcomingSignal
  if (!sig) return ''
  if (sig.color === 'red') {
    return sig.distance <= 35 ? '红灯停等 · 勿越停止线' : '前方红灯 · 提前减速'
  }
  if (sig.color === 'yellow') {
    return sig.distance <= 35 ? '黄灯亮起 · 减速勿抢行' : '即将变红 · 注意控速'
  }
  return sig.remainingSec <= 3 ? '绿灯将尽 · 谨慎通过' : '绿灯通行 · 礼让行人'
})

const cameraOverspeed = computed(() => {
  const cam = props.nearbyCamera
  return Boolean(cam && cam.camera.kind === 'speed_line' && props.speedKmh > cam.camera.speedLimitKmh)
})

const activeAlerts = computed(() => {
  const list: { key: string; tone: 'danger' | 'warn' | 'ok' | 'info'; icon: 'camera' | 'warn' | 'police' | 'helmet' | 'info'; title: string; detail: string }[] = []

  if (props.nearbyCamera) {
    const cam = props.nearbyCamera.camera
    if (cam.kind === 'speed_line') {
      list.push({
        key: 'cam',
        tone: cameraOverspeed.value ? 'danger' : 'warn',
        icon: 'camera',
        title: cameraOverspeed.value
          ? `超速！限速 ${cam.speedLimitKmh} km/h`
          : `前方 ${props.nearbyCamera.distance}m 测速监控`,
        detail: `${cam.name} · 限速 ${cam.speedLimitKmh} · 禁压实线`,
      })
    } else {
      list.push({
        key: 'cam',
        tone: 'warn',
        icon: 'camera',
        title: `前方 ${props.nearbyCamera.distance}m 电子警察`,
        detail: `${cam.name} · 抓拍闯红灯/实线变道`,
      })
    }
  }

  if (props.warning && props.warning.category !== 'red_light') {
    const w = props.warning
    list.push({
      key: 'forward-warn',
      tone: w.category === 'pedestrian' ? 'danger' : 'warn',
      icon: 'warn',
      title: `前方 ${w.distance}m ${w.label}`,
      detail: w.category === 'pedestrian'
        ? '礼让行人，减速慢行'
        : w.category === 'roadwork'
          ? '占道施工，请变道绕行'
          : w.category === 'puddle'
            ? '深水易滑，减速通过'
            : '车距偏近，注意刹车',
    })
  }

  if (props.mode === 'rider') {
    if (props.helmetOn === false) {
      list.push({
        key: 'rider-helmet',
        tone: props.upcomingSignal?.enforcement ? 'danger' : 'warn',
        icon: 'helmet',
        title: props.upcomingSignal?.enforcement ? '前方交警执勤 · 未戴头盔！' : '未佩戴骑手头盔',
        detail: '停稳按 H 或点右下角「佩戴头盔」',
      })
    }
    if (props.laneCompliant === false && props.speedKmh > 5) {
      list.push({
        key: 'rider-lane',
        tone: 'warn',
        icon: 'police',
        title: '偏离非机动车道',
        detail: '请靠右行驶在青绿非机动车道',
      })
    }
  }

  if (props.batteryPct !== undefined && props.batteryPct <= 20) {
    list.push({
      key: 'low-bat',
      tone: props.batteryPct <= 10 ? 'danger' : 'warn',
      icon: 'warn',
      title: `低电量 ${Math.round(props.batteryPct)}%`,
      detail: props.mode === 'taxi' ? '请调高动能回收或前往超充站' : '请前往共享换电柜补电',
    })
  }

  // 仅当当前无更紧急的红灯/电子眼同义重复时，显示精简系统提示
  if (props.liveMessage) {
    list.push({
      key: 'live-msg',
      tone: props.liveTone ?? 'info',
      icon: 'info',
      title: props.liveMessage,
      detail: '',
    })
  }

  // 控制最多同时展示 2 条高优提示，保持画面绝对干净清爽
  return list.slice(0, 2)
})

const hasContent = computed(() => Boolean(props.upcomingSignal || activeAlerts.value.length || showHistory.value))
const hasUrgent = computed(() =>
  Boolean(props.upcomingSignal?.mustStop || cameraOverspeed.value || activeAlerts.value.some(a => a.tone === 'danger')),
)
</script>

<template>
  <!-- 注意：外层与头部均使用 div，彻底隔离 client/style.css 全局 header { position: fixed } 样式污染 -->
  <aside
    v-if='!hidden'
    class='dnw-window'
    :class='{ collapsed: collapsed || !hasContent, urgent: hasUrgent, rider: mode === "rider" }'
    aria-label='行车与路况实时提示窗口'
  >
    <div class='dnw-head' @click='collapsed = !collapsed'>
      <div class='dnw-head-title'>
        <Siren v-if='hasUrgent' :size='14' class='dnw-ico-danger'/>
        <Bell v-else :size='14' class='dnw-ico-info'/>
        <strong>路况提示</strong>
        <span v-if='upcomingSignal' class='dnw-mini-pill' :class='upcomingSignal.color'>
          {{ upcomingSignal.color === 'red' ? '红' : upcomingSignal.color === 'yellow' ? '黄' : '绿' }}
          {{ upcomingSignal.remainingSec }}s · {{ upcomingSignal.distance }}m
        </span>
        <span v-else class='dnw-mini-pill clear'>道路畅通</span>
      </div>
      <div class='dnw-head-actions'>
        <button
          v-if='history.length'
          type='button'
          class='dnw-hist-btn'
          :class='{ active: showHistory }'
          title='查看最近提示记录'
          @click.stop='showHistory = !showHistory; if (showHistory) collapsed = false'
        >
          <History :size='12'/>
          <span>{{ history.length }}</span>
        </button>
        <button type='button' class='dnw-toggle' :title='collapsed ? "展开提示窗" : "收起提示窗"'>
          <ChevronDown v-if='collapsed || !hasContent' :size='14'/>
          <ChevronUp v-else :size='14'/>
        </button>
      </div>
    </div>

    <div v-if='!collapsed && hasContent' class='dnw-body'>
      <!-- 1. 红绿灯实时倒计时卡（仅靠近路口 145m 内出现） -->
      <div
        v-if='upcomingSignal'
        class='dnw-signal-card'
        :class='[upcomingSignal.color, { stop: upcomingSignal.mustStop }]'
      >
        <div class='dnw-lamps' aria-hidden='true'>
          <span class='dnw-lamp red' :class='{ lit: upcomingSignal.color === "red" }'/>
          <span class='dnw-lamp yellow' :class='{ lit: upcomingSignal.color === "yellow" }'/>
          <span class='dnw-lamp green' :class='{ lit: upcomingSignal.color === "green" }'/>
        </div>
        <div class='dnw-sig-info'>
          <div class='dnw-sig-top'>
            <span class='dnw-sig-name'>{{ upcomingSignal.intersectionName }}</span>
            <span class='dnw-sig-dist'>{{ upcomingSignal.distance }}m</span>
          </div>
          <p class='dnw-sig-advice'>{{ signalAdvice }}</p>
          <span v-if='upcomingSignal.enforcement' class='dnw-enforce-badge'>
            <ShieldAlert :size='11'/> 交警执勤路口
          </span>
        </div>
        <div class='dnw-sig-timer' :class='upcomingSignal.color'>
          <b>{{ upcomingSignal.remainingSec }}</b>
          <small>s</small>
        </div>
      </div>

      <!-- 2. 高优实时预警（最多 2 条，杜绝满屏红黄框） -->
      <div v-if='activeAlerts.length' class='dnw-alerts'>
        <div
          v-for='item in activeAlerts'
          :key='item.key'
          class='dnw-alert-row'
          :class='item.tone'
        >
          <Camera v-if='item.icon === "camera"' :size='14' class='dnw-row-ico'/>
          <HardHat v-else-if='item.icon === "helmet"' :size='14' class='dnw-row-ico'/>
          <ShieldAlert v-else-if='item.icon === "police"' :size='14' class='dnw-row-ico'/>
          <AlertTriangle v-else-if='item.icon === "warn"' :size='14' class='dnw-row-ico'/>
          <Info v-else :size='14' class='dnw-row-ico'/>
          <div class='dnw-row-text'>
            <strong>{{ item.title }}</strong>
            <small v-if='item.detail'>{{ item.detail }}</small>
          </div>
        </div>
      </div>

      <!-- 3. 最近提示记录（默认折叠，点右上角历史图标按需展开） -->
      <div v-if='showHistory && history.length' class='dnw-history'>
        <div v-for='h in history.slice(0, 4)' :key='h.id' class='dnw-hist-row'>
          <span class='dnw-hist-tag' :class='h.tone'>{{ h.tag }}</span>
          <span class='dnw-hist-text'>{{ h.text }}</span>
        </div>
      </div>
    </div>
  </aside>
</template>

<style scoped>
.dnw-window {
  position: fixed;
  left: 18px;
  top: 64px;
  z-index: 26;
  width: 288px;
  max-width: calc(100vw - 36px);
  border-radius: 12px;
  background: rgba(12, 17, 26, 0.78);
  border: 1px solid rgba(148, 163, 184, 0.22);
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.34);
  backdrop-filter: blur(12px);
  color: #edf2f7;
  font-size: 12px;
  overflow: hidden;
  pointer-events: auto;
  transition: border-color 0.2s ease, box-shadow 0.2s ease;
}
.dnw-window.rider {
  top: 108px;
}
.dnw-window.urgent {
  border-color: rgba(248, 113, 113, 0.68);
  box-shadow: 0 8px 24px rgba(239, 68, 68, 0.24);
}

.dnw-head {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  padding: 6px 10px;
  background: rgba(255, 255, 255, 0.04);
  border-bottom: 1px solid rgba(148, 163, 184, 0.14);
  cursor: pointer;
  user-select: none;
}
.dnw-window.collapsed .dnw-head {
  border-bottom: none;
}
.dnw-head-title {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
}
.dnw-head-title strong {
  font-size: 12px;
  font-weight: 700;
  color: #f8fafc;
  white-space: nowrap;
}
.dnw-head-actions {
  display: flex;
  align-items: center;
  gap: 4px;
  flex-shrink: 0;
}
.dnw-ico-info { color: #38bdf8; flex-shrink: 0; }
.dnw-ico-danger { color: #f87171; flex-shrink: 0; animation: dnw-pulse 0.9s infinite; }

.dnw-mini-pill {
  padding: 1px 6px;
  border-radius: 999px;
  font-size: 10.5px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}
.dnw-mini-pill.red { background: rgba(239, 68, 68, 0.24); color: #fca5a5; border: 1px solid rgba(248, 113, 113, 0.44); }
.dnw-mini-pill.yellow { background: rgba(245, 158, 11, 0.24); color: #fde68a; border: 1px solid rgba(251, 191, 36, 0.44); }
.dnw-mini-pill.green { background: rgba(34, 197, 94, 0.22); color: #86efac; border: 1px solid rgba(74, 222, 128, 0.40); }
.dnw-mini-pill.clear { background: rgba(148, 163, 184, 0.14); color: #cbd5e1; }

.dnw-hist-btn,
.dnw-toggle {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 3px;
  min-width: 22px;
  height: 22px;
  padding: 0 5px;
  border: none;
  border-radius: 6px;
  background: rgba(255, 255, 255, 0.07);
  color: #cbd5e1;
  font-size: 10.5px;
  font-weight: 700;
  cursor: pointer;
}
.dnw-hist-btn.active {
  background: rgba(56, 189, 248, 0.24);
  color: #7dd3fc;
}
.dnw-hist-btn:hover,
.dnw-toggle:hover {
  background: rgba(255, 255, 255, 0.14);
}

.dnw-body {
  padding: 8px 9px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.dnw-signal-card {
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 7px 9px;
  border-radius: 9px;
  background: rgba(30, 41, 59, 0.68);
  border: 1px solid rgba(148, 163, 184, 0.20);
}
.dnw-signal-card.red { background: rgba(127, 29, 29, 0.34); border-color: rgba(248, 113, 113, 0.54); }
.dnw-signal-card.yellow { background: rgba(120, 53, 15, 0.34); border-color: rgba(251, 191, 36, 0.50); }
.dnw-signal-card.green { background: rgba(20, 83, 45, 0.30); border-color: rgba(74, 222, 128, 0.44); }

.dnw-lamps {
  display: flex;
  flex-direction: column;
  gap: 3px;
  padding: 4px;
  border-radius: 7px;
  background: #0a0f17;
  border: 1px solid rgba(255, 255, 255, 0.1);
  flex-shrink: 0;
}
.dnw-lamp {
  width: 9px;
  height: 9px;
  border-radius: 50%;
  opacity: 0.22;
}
.dnw-lamp.red { background: #ff453a; }
.dnw-lamp.yellow { background: #ffd60a; }
.dnw-lamp.green { background: #30d158; }
.dnw-lamp.lit { opacity: 1; }
.dnw-lamp.red.lit { box-shadow: 0 0 8px #ff453a; }
.dnw-lamp.yellow.lit { box-shadow: 0 0 8px #ffd60a; }
.dnw-lamp.green.lit { box-shadow: 0 0 8px #30d158; }

.dnw-sig-info {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.dnw-sig-top {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 6px;
}
.dnw-sig-name {
  font-size: 12px;
  font-weight: 700;
  color: #f8fafc;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.dnw-sig-dist {
  font-size: 11px;
  color: #cbd5e1;
  font-variant-numeric: tabular-nums;
  flex-shrink: 0;
}
.dnw-sig-advice {
  margin: 0;
  font-size: 11px;
  line-height: 1.3;
  color: #e2e8f0;
}
.dnw-enforce-badge {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  align-self: flex-start;
  margin-top: 1px;
  padding: 1px 5px;
  border-radius: 4px;
  font-size: 10px;
  font-weight: 700;
  background: rgba(56, 189, 248, 0.2);
  color: #7dd3fc;
}
.dnw-sig-timer {
  display: flex;
  align-items: baseline;
  justify-content: center;
  gap: 1px;
  min-width: 36px;
  padding: 4px 5px;
  border-radius: 7px;
  background: rgba(9, 13, 21, 0.72);
  font-variant-numeric: tabular-nums;
  flex-shrink: 0;
}
.dnw-sig-timer b { font-size: 18px; line-height: 1; }
.dnw-sig-timer small { font-size: 10px; opacity: 0.78; }
.dnw-sig-timer.red { color: #ff6b6b; }
.dnw-sig-timer.yellow { color: #ffd43b; }
.dnw-sig-timer.green { color: #4ade80; }

.dnw-alerts {
  display: flex;
  flex-direction: column;
  gap: 5px;
}
.dnw-alert-row {
  display: flex;
  align-items: flex-start;
  gap: 7px;
  padding: 6px 8px;
  border-radius: 8px;
  border: 1px solid rgba(148, 163, 184, 0.16);
  background: rgba(30, 41, 59, 0.56);
}
.dnw-alert-row.danger { background: rgba(153, 27, 27, 0.34); border-color: rgba(248, 113, 113, 0.50); color: #fecaca; }
.dnw-alert-row.warn { background: rgba(146, 64, 14, 0.28); border-color: rgba(251, 191, 36, 0.42); color: #fef08a; }
.dnw-alert-row.ok { background: rgba(20, 83, 45, 0.28); border-color: rgba(74, 222, 128, 0.40); color: #bbf7d0; }
.dnw-row-ico { margin-top: 2px; flex-shrink: 0; }
.dnw-row-text { display: flex; flex-direction: column; gap: 1px; min-width: 0; }
.dnw-row-text strong { font-size: 11.5px; color: #f8fafc; line-height: 1.3; }
.dnw-row-text small { font-size: 10.5px; line-height: 1.3; color: rgba(226, 232, 240, 0.84); }

.dnw-history {
  border-top: 1px solid rgba(148, 163, 184, 0.15);
  padding-top: 5px;
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.dnw-hist-row {
  display: flex;
  align-items: baseline;
  gap: 5px;
  font-size: 10.5px;
  line-height: 1.3;
  color: #cbd5e1;
}
.dnw-hist-tag {
  padding: 0 4px;
  border-radius: 4px;
  font-size: 9.5px;
  font-weight: 700;
  flex-shrink: 0;
}
.dnw-hist-tag.danger { background: rgba(239, 68, 68, 0.24); color: #fca5a5; }
.dnw-hist-tag.warn { background: rgba(245, 158, 11, 0.24); color: #fde68a; }
.dnw-hist-tag.ok { background: rgba(34, 197, 94, 0.24); color: #86efac; }
.dnw-hist-tag.info { background: rgba(56, 189, 248, 0.22); color: #bae6fd; }
.dnw-hist-text { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

@keyframes dnw-pulse {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.45; }
}
</style>
