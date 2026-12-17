<script setup lang='ts'>
import { computed, ref, watch } from 'vue'
import {
  AlertTriangle,
  Bell,
  Camera,
  ChevronDown,
  ChevronUp,
  HardHat,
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
const history = ref<NoticeHistoryItem[]>([])
let seq = 1
let lastRecordedText = ''

function pushHistory(tone: NoticeHistoryItem['tone'], tag: string, text: string) {
  const clean = text.trim()
  if (!clean || clean === lastRecordedText) return
  lastRecordedText = clean
  history.value = [
    { id: seq++, tone, tag, text: clean },
    ...history.value.slice(0, 3),
  ]
}

// 监听高价值提示变更，自动归档至提示窗历史流，方便玩家回看刚闪过的路况或规则提示
watch(
  () => props.liveMessage,
  msg => {
    if (!msg) return
    pushHistory(props.liveTone ?? 'info', props.mode === 'taxi' ? '行车' : '配送', msg)
  },
)

watch(
  () => props.warning?.id,
  () => {
    if (!props.warning) return
    const w = props.warning
    const msg = w.category === 'red_light'
      ? `前方 ${w.distance}m ${w.label}，请减速停等`
      : w.category === 'pedestrian'
        ? `前方 ${w.distance}m 斑马线/路边行人，注意礼让`
        : w.category === 'roadwork'
          ? `前方 ${w.distance}m 道路施工占道，请提前变道`
          : w.category === 'puddle'
            ? `前方 ${w.distance}m 路面积水，请减速通过`
            : `前方 ${w.distance}m ${w.label}，注意安全车距`
    pushHistory(w.category === 'red_light' || w.category === 'pedestrian' ? 'danger' : 'warn', '预警', msg)
  },
)

const signalAdvice = computed(() => {
  const sig = props.upcomingSignal
  if (!sig) return ''
  if (sig.color === 'red') {
    return sig.distance <= 35 ? '红灯亮起 · 请立即刹停于停止线前' : '前方红灯 · 请提前松油减速准备停等'
  }
  if (sig.color === 'yellow') {
    return sig.distance <= 35 ? '黄灯闪烁 · 建议减速停等切勿抢行' : '前方黄灯即将变红 · 注意减速'
  }
  return sig.remainingSec <= 3 ? '绿灯即将结束 · 谨慎评估通过' : '绿灯畅行 · 过路口注意礼让行人'
})

const cameraOverspeed = computed(() => {
  const cam = props.nearbyCamera
  return Boolean(cam && cam.camera.kind === 'speed_line' && props.speedKmh > cam.camera.speedLimitKmh)
})

const activeAlerts = computed(() => {
  const list: { key: string; tone: 'danger' | 'warn' | 'ok' | 'info'; icon: 'camera' | 'warn' | 'police' | 'helmet' | 'info'; title: string; detail: string }[] = []

  // 1. 电子眼测速 / 闯红灯监控提示
  if (props.nearbyCamera) {
    const cam = props.nearbyCamera.camera
    if (cam.kind === 'speed_line') {
      list.push({
        key: 'cam',
        tone: cameraOverspeed.value ? 'danger' : 'warn',
        icon: 'camera',
        title: cameraOverspeed.value
          ? `超速警报！限速 ${cam.speedLimitKmh} km/h`
          : `前方 ${props.nearbyCamera.distance}m 测速电子眼`,
        detail: `${cam.name} · 当前 ${props.speedKmh} km/h，禁压双黄实线`,
      })
    } else {
      list.push({
        key: 'cam',
        tone: 'warn',
        icon: 'camera',
        title: `前方 ${props.nearbyCamera.distance}m 路口电子警察`,
        detail: `${cam.name} · 抓拍闯红灯与实线变道`,
      })
    }
  }

  // 2. 前方碰撞 / 行人 / 施工 / 积水实时预警
  if (props.warning && props.warning.category !== 'red_light') {
    const w = props.warning
    list.push({
      key: 'forward-warn',
      tone: w.category === 'pedestrian' ? 'danger' : 'warn',
      icon: 'warn',
      title: `前方 ${w.distance}m ${w.label}`,
      detail: w.category === 'pedestrian'
        ? '请减速避让行人，避免碰撞定责'
        : w.category === 'roadwork'
          ? '前方占道施工，请提前打灯变道绕行'
          : w.category === 'puddle'
            ? '路面深水易打滑溅水，请慢速通过'
            : '车距过近，请注意刹车避险',
    })
  }

  // 3. 骑手模式专项合规提醒（头盔 + 车道 + 执勤路口）
  if (props.mode === 'rider') {
    if (props.helmetOn === false) {
      list.push({
        key: 'rider-helmet',
        tone: props.upcomingSignal?.enforcement ? 'danger' : 'warn',
        icon: 'helmet',
        title: props.upcomingSignal?.enforcement ? '前方交警执勤 · 未戴头盔将受罚！' : '尚未佩戴骑手头盔',
        detail: '停稳后按 H 或点击右下角「佩戴头盔」即可安全通行',
      })
    }
    if (props.laneCompliant === false && props.speedKmh > 5) {
      list.push({
        key: 'rider-lane',
        tone: 'warn',
        icon: 'police',
        title: '当前偏离非机动车道',
        detail: '请靠右行驶在青绿色非机动车道或机动车道最右侧',
      })
    }
  }

  // 4. 低电量补能提醒
  if (props.batteryPct !== undefined && props.batteryPct <= 20) {
    list.push({
      key: 'low-bat',
      tone: props.batteryPct <= 10 ? 'danger' : 'warn',
      icon: 'warn',
      title: `电量偏低（剩余 ${Math.round(props.batteryPct)}%）`,
      detail: props.mode === 'taxi' ? '建议调高动能回收档位或前往超充站补电' : '请尽快前往附近共享换电柜换电',
    })
  }

  // 5. 当前重要系统/导演提示
  if (props.liveMessage) {
    list.push({
      key: 'live-msg',
      tone: props.liveTone ?? 'info',
      icon: 'info',
      title: props.mode === 'taxi' ? '实时路况提示' : '实时配送提示',
      detail: props.liveMessage,
    })
  }

  return list
})

const hasUrgent = computed(() =>
  Boolean(props.upcomingSignal?.mustStop || cameraOverspeed.value || activeAlerts.value.some(a => a.tone === 'danger')),
)
</script>

<template>
  <aside
    v-if='!hidden'
    class='dnw-window'
    :class='{ collapsed, urgent: hasUrgent, rider: mode === "rider" }'
    aria-label='行车与路况实时提示窗口'
  >
    <header class='dnw-head' @click='collapsed = !collapsed'>
      <div class='dnw-head-title'>
        <Siren v-if='hasUrgent' :size='15' class='dnw-ico-danger'/>
        <Bell v-else :size='15' class='dnw-ico-info'/>
        <strong>路况提示窗</strong>
        <span v-if='upcomingSignal' class='dnw-mini-pill' :class='upcomingSignal.color'>
          {{ upcomingSignal.color === 'red' ? '红灯' : upcomingSignal.color === 'yellow' ? '黄灯' : '绿灯' }}
          {{ upcomingSignal.remainingSec }}s · {{ upcomingSignal.distance }}m
        </span>
        <span v-else class='dnw-mini-pill clear'>畅行</span>
      </div>
      <button type='button' class='dnw-toggle' :title='collapsed ? "展开提示窗" : "收起提示窗"'>
        <ChevronDown v-if='collapsed' :size='15'/>
        <ChevronUp v-else :size='15'/>
      </button>
    </header>

    <div v-if='!collapsed' class='dnw-body'>
      <!-- 1. 红绿灯实时倒计时卡片 -->
      <section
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
            <ShieldAlert :size='12'/> 前方交警执勤检查路口
          </span>
        </div>
        <div class='dnw-sig-timer' :class='upcomingSignal.color'>
          <b>{{ upcomingSignal.remainingSec }}</b>
          <small>秒</small>
        </div>
      </section>
      <div v-else class='dnw-signal-idle'>
        <span class='dnw-dot-idle'/>
        <span>前方 140m 无红绿灯路口 · 保持安全车速</span>
      </div>

      <!-- 2. 多源实时提示卡片（电子眼 / 预警 / 合规 / 电量 / 事件） -->
      <div v-if='activeAlerts.length' class='dnw-alerts'>
        <div
          v-for='item in activeAlerts'
          :key='item.key'
          class='dnw-alert-row'
          :class='item.tone'
        >
          <Camera v-if='item.icon === "camera"' :size='15' class='dnw-row-ico'/>
          <HardHat v-else-if='item.icon === "helmet"' :size='15' class='dnw-row-ico'/>
          <ShieldAlert v-else-if='item.icon === "police"' :size='15' class='dnw-row-ico'/>
          <AlertTriangle v-else-if='item.icon === "warn"' :size='15' class='dnw-row-ico'/>
          <Info v-else :size='15' class='dnw-row-ico'/>
          <div class='dnw-row-text'>
            <strong>{{ item.title }}</strong>
            <small>{{ item.detail }}</small>
          </div>
        </div>
      </div>

      <!-- 3. 最近提示记录（最多 3 条，便于回看刚触发的提示） -->
      <div v-if='history.length' class='dnw-history'>
        <div class='dnw-hist-label'>最近提示</div>
        <div v-for='h in history.slice(0, 3)' :key='h.id' class='dnw-hist-row'>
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
  left: 16px;
  top: 96px;
  z-index: 26;
  width: 328px;
  max-width: calc(100vw - 32px);
  border-radius: 14px;
  background: rgba(14, 20, 30, 0.84);
  border: 1px solid rgba(148, 163, 184, 0.24);
  box-shadow: 0 12px 30px rgba(0, 0, 0, 0.38);
  backdrop-filter: blur(12px);
  color: #edf2f7;
  font-size: 12px;
  overflow: hidden;
  pointer-events: auto;
  transition: border-color 0.2s ease, box-shadow 0.2s ease;
}
.dnw-window.rider {
  top: 112px;
}
.dnw-window.urgent {
  border-color: rgba(248, 113, 113, 0.72);
  box-shadow: 0 10px 28px rgba(239, 68, 68, 0.28);
}

.dnw-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 8px 11px;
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
  gap: 7px;
  min-width: 0;
}
.dnw-head-title strong {
  font-size: 12.5px;
  letter-spacing: 0.02em;
  color: #f8fafc;
}
.dnw-ico-info {
  color: #38bdf8;
  flex-shrink: 0;
}
.dnw-ico-danger {
  color: #f87171;
  flex-shrink: 0;
  animation: dnw-pulse 0.9s infinite;
}
.dnw-mini-pill {
  padding: 2px 7px;
  border-radius: 999px;
  font-size: 11px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}
.dnw-mini-pill.red {
  background: rgba(239, 68, 68, 0.24);
  color: #fca5a5;
  border: 1px solid rgba(248, 113, 113, 0.45);
}
.dnw-mini-pill.yellow {
  background: rgba(245, 158, 11, 0.24);
  color: #fde68a;
  border: 1px solid rgba(251, 191, 36, 0.45);
}
.dnw-mini-pill.green {
  background: rgba(34, 197, 94, 0.22);
  color: #86efac;
  border: 1px solid rgba(74, 222, 128, 0.42);
}
.dnw-mini-pill.clear {
  background: rgba(148, 163, 184, 0.16);
  color: #cbd5e1;
}
.dnw-toggle {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 24px;
  height: 24px;
  border: none;
  border-radius: 6px;
  background: rgba(255, 255, 255, 0.07);
  color: #cbd5e1;
  cursor: pointer;
}
.dnw-toggle:hover {
  background: rgba(255, 255, 255, 0.14);
}

.dnw-body {
  padding: 10px 11px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

/* 红绿灯实时倒计时卡 */
.dnw-signal-card {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 9px 10px;
  border-radius: 10px;
  background: rgba(30, 41, 59, 0.72);
  border: 1px solid rgba(148, 163, 184, 0.22);
}
.dnw-signal-card.red {
  background: rgba(127, 29, 29, 0.36);
  border-color: rgba(248, 113, 113, 0.56);
}
.dnw-signal-card.yellow {
  background: rgba(120, 53, 15, 0.36);
  border-color: rgba(251, 191, 36, 0.52);
}
.dnw-signal-card.green {
  background: rgba(20, 83, 45, 0.34);
  border-color: rgba(74, 222, 128, 0.46);
}

.dnw-lamps {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 5px 5px;
  border-radius: 8px;
  background: #0b1018;
  border: 1px solid rgba(255, 255, 255, 0.1);
  flex-shrink: 0;
}
.dnw-lamp {
  width: 11px;
  height: 11px;
  border-radius: 50%;
  opacity: 0.22;
  transition: opacity 0.15s ease, transform 0.15s ease;
}
.dnw-lamp.red { background: #ff453a; }
.dnw-lamp.yellow { background: #ffd60a; }
.dnw-lamp.green { background: #30d158; }
.dnw-lamp.lit {
  opacity: 1;
  transform: scale(1.12);
}
.dnw-lamp.red.lit { box-shadow: 0 0 10px #ff453a; }
.dnw-lamp.yellow.lit { box-shadow: 0 0 10px #ffd60a; }
.dnw-lamp.green.lit { box-shadow: 0 0 10px #30d158; }

.dnw-sig-info {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 3px;
}
.dnw-sig-top {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 6px;
}
.dnw-sig-name {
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
  font-size: 11.5px;
  line-height: 1.35;
  color: #e2e8f0;
}
.dnw-enforce-badge {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  align-self: flex-start;
  margin-top: 2px;
  padding: 1px 6px;
  border-radius: 5px;
  font-size: 10.5px;
  font-weight: 700;
  background: rgba(56, 189, 248, 0.2);
  color: #7dd3fc;
  border: 1px solid rgba(56, 189, 248, 0.4);
}
.dnw-sig-timer {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  min-width: 42px;
  padding: 4px 6px;
  border-radius: 8px;
  background: rgba(9, 13, 21, 0.72);
  font-variant-numeric: tabular-nums;
  flex-shrink: 0;
}
.dnw-sig-timer b {
  font-size: 20px;
  line-height: 1.05;
}
.dnw-sig-timer small {
  font-size: 10px;
  opacity: 0.78;
}
.dnw-sig-timer.red { color: #ff6b6b; }
.dnw-sig-timer.yellow { color: #ffd43b; }
.dnw-sig-timer.green { color: #4ade80; }

.dnw-signal-idle {
  display: flex;
  align-items: center;
  gap: 7px;
  padding: 6px 9px;
  border-radius: 8px;
  background: rgba(30, 41, 59, 0.5);
  color: #94a3b8;
  font-size: 11.5px;
}
.dnw-dot-idle {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #38bdf8;
  flex-shrink: 0;
}

/* 实时预警卡片 */
.dnw-alerts {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.dnw-alert-row {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  padding: 7px 9px;
  border-radius: 8px;
  border: 1px solid rgba(148, 163, 184, 0.18);
  background: rgba(30, 41, 59, 0.58);
}
.dnw-alert-row.danger {
  background: rgba(153, 27, 27, 0.34);
  border-color: rgba(248, 113, 113, 0.52);
  color: #fecaca;
}
.dnw-alert-row.warn {
  background: rgba(146, 64, 14, 0.30);
  border-color: rgba(251, 191, 36, 0.45);
  color: #fef08a;
}
.dnw-alert-row.ok {
  background: rgba(20, 83, 45, 0.30);
  border-color: rgba(74, 222, 128, 0.42);
  color: #bbf7d0;
}
.dnw-row-ico {
  margin-top: 2px;
  flex-shrink: 0;
}
.dnw-row-text {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}
.dnw-row-text strong {
  font-size: 12px;
  color: #f8fafc;
}
.dnw-row-text small {
  font-size: 11px;
  line-height: 1.35;
  color: rgba(226, 232, 240, 0.88);
}

/* 最近提示记录 */
.dnw-history {
  border-top: 1px solid rgba(148, 163, 184, 0.15);
  padding-top: 6px;
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.dnw-hist-label {
  font-size: 10.5px;
  color: #94a3b8;
  letter-spacing: 0.04em;
}
.dnw-hist-row {
  display: flex;
  align-items: baseline;
  gap: 6px;
  font-size: 11px;
  line-height: 1.35;
  color: #cbd5e1;
}
.dnw-hist-tag {
  padding: 0 5px;
  border-radius: 4px;
  font-size: 10px;
  font-weight: 700;
  flex-shrink: 0;
}
.dnw-hist-tag.danger { background: rgba(239, 68, 68, 0.25); color: #fca5a5; }
.dnw-hist-tag.warn { background: rgba(245, 158, 11, 0.25); color: #fde68a; }
.dnw-hist-tag.ok { background: rgba(34, 197, 94, 0.24); color: #86efac; }
.dnw-hist-tag.info { background: rgba(56, 189, 248, 0.22); color: #bae6fd; }
.dnw-hist-text {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

@keyframes dnw-pulse {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.45; }
}
</style>
