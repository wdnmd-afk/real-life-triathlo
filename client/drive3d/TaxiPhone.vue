<script setup lang='ts'>
import { computed } from 'vue'
import {
  Camera, CarFront, CheckCircle2, ClipboardList, Gauge, KeyRound, MapPin, Radio, RefreshCw,
  ShieldAlert, ShieldCheck, User, XCircle, Zap,
} from 'lucide-vue-next'
import {
  DRIVER_LICENSE_MAX_POINTS,
  REGEN_CONFIG,
  REGEN_ORDER,
  resolveTaxiStopGeometry,
  taxiVehicleSpec,
} from '../../shared/taxi'
import type { DriverLicenseState, RegenLevel, TaxiOrderStage, TaxiRideOrder } from '../../shared/taxi'
import { STEER_PRESETS, useDriveSettings } from '../driveSettings'
import VirtualPhoneShell from '../shared-ui/VirtualPhoneShell.vue'
import type { PhoneTabItem } from '../shared-ui/VirtualPhoneShell.vue'

const props = defineProps<{
  clockText: string
  batteryPct: number
  regenLevel: RegenLevel
  equippedCarId: string
  hasDashcam: boolean
  license: DriverLicenseState
  licenseSuspendDaysLeft: number
  activeTab: 'hall' | 'trip' | 'mine'
  listening: boolean
  orderStage: TaxiOrderStage
  currentOrder: TaxiRideOrder | null
  hallOffers: readonly TaxiRideOrder[]
  completedOrders: readonly TaxiRideOrder[]
  shiftIncome: number
  shiftPlatformFee: number
  shiftPenalties: number
  violationCount: number
  accidentCount: number
  comfort: number
  distanceText: string
  busy: boolean
}>()

const emit = defineEmits<{
  close: []
  'update:activeTab': [tab: 'hall' | 'trip' | 'mine']
  toggleListening: []
  refreshHall: []
  grabOrder: [orderId: string]
  cancelPickup: []
  remindSeatbelt: []
  setRegen: [level: RegenLevel]
  finishShift: []
  openLedger: []
}>()

const { settings: driveSettings, setSteerSensitivity, setSteerReturnSpeed, applyPreset } = useDriveSettings()

const vehicleSpec = computed(() => taxiVehicleSpec(props.equippedCarId))

const activeStopHint = computed(() => {
  if (!props.currentOrder) return ''
  if (props.orderStage === 'to_pickup' || props.orderStage === 'boarding' || props.orderStage === 'verify_tail') {
    return resolveTaxiStopGeometry(props.currentOrder.pickupPoiId).curbHint
  }
  return resolveTaxiStopGeometry(props.currentOrder.dropoffPoiId).curbHint
})

const appSubText = computed(() => {
  if (props.orderStage === 'idle') return '自主抢单或等待系统派单'
  if (props.orderStage === 'to_pickup') return '正在前往乘客上车泊位'
  if (props.orderStage === 'boarding') return '乘客正在走近车辆上车'
  if (props.orderStage === 'verify_tail') return '请核验乘客手机尾号后四位'
  if (props.orderStage === 'alighting') return '已达终点，乘客下车中'
  return '载客行驶中 · 严守交规'
})

const tabs = computed<PhoneTabItem[]>(() => [
  { id: 'hall', label: '接单大厅', icon: ClipboardList, badge: props.orderStage === 'idle' ? props.hallOffers.length : 0 },
  {
    id: 'trip',
    label: '当前行程',
    icon: CarFront,
    badge: props.currentOrder && (props.orderStage === 'verify_tail' || (props.orderStage === 'to_dropoff' && !props.currentOrder.seatbeltReminded)) ? 1 : 0,
  },
  { id: 'mine', label: '我的', icon: User, badge: props.completedOrders.filter(o => o.review && !o.review.good).length },
])

const goodRate = computed(() => {
  const reviewed = props.completedOrders.filter(o => o.review)
  if (!reviewed.length) return '100%'
  const good = reviewed.filter(o => o.review!.good).length
  return `${Math.round((good / reviewed.length) * 100)}%`
})

function orderNetAmount(item: TaxiRideOrder) {
  return item.baseFare - item.platformFee + item.tip + item.compensation
}
</script>

<template>
  <VirtualPhoneShell
    :clock-text='clockText'
    :island-text='listening ? "听单中 · 广州" : "休息中 · 广州"'
    :right-status='`电量 ${Math.round(batteryPct)}%`'
    app-title='羊城出行 · 司机端'
    :app-sub='appSubText'
    :tabs='tabs'
    :active-tab='activeTab'
    @update:active-tab='v => emit("update:activeTab", v as "hall" | "trip" | "mine")'
    @close='emit("close")'
  >
    <!-- Tab 1：接单大厅（自主抢单 + 系统随机派单开关） -->
    <template v-if='activeTab === "hall"'>
      <div class='tp-card tp-car-banner'>
        <div>
          <strong>{{ vehicleSpec.name }}</strong>
          <p>{{ vehicleSpec.tierLabel }}<span v-if='hasDashcam'> · 已装 4K 双录记录仪</span></p>
        </div>
      </div>

      <div v-if='licenseSuspendDaysLeft > 0' class='tp-notice tp-license-ban'>
        <ShieldAlert :size='15'/>
        <span>驾驶证 12 分已扣光！未来 <b>{{ licenseSuspendDaysLeft }} 天</b>内无法接网约车单，请前往「我的」收工返家。</span>
      </div>

      <div class='tp-card tp-listen-row'>
        <div>
          <strong><Radio :size='15'/> 系统随机派单</strong>
          <p>{{ licenseSuspendDaysLeft > 0 ? '驾驶证停运期禁止听单' : listening ? '已上线听单，空车时将自动推送顺路订单' : '当前仅支持在大厅自主抢单' }}</p>
        </div>
        <button type='button' class='tp-pill-btn' :class='{ on: listening }' :disabled='busy || licenseSuspendDaysLeft > 0' @click='emit("toggleListening")'>
          {{ listening ? '听单中' : '开启听单' }}
        </button>
      </div>

      <div class='tp-section-bar'>
        <span>广州实时可抢订单（{{ hallOffers.length }}）</span>
        <button type='button' class='tp-link-btn' :disabled='busy' @click='emit("refreshHall")'>
          <RefreshCw :size='13'/>换一批
        </button>
      </div>

      <div v-if='orderStage !== "idle"' class='tp-notice'>
        当前正在执行「{{ currentOrder?.passengerName }}」的行程，完成后可继续抢下一单。
      </div>

      <div v-for='o in hallOffers' :key='o.id' class='tp-card tp-order-card'>
        <div class='tp-order-top'>
          <span class='tp-tag'>自主抢单</span>
          <span class='tp-dist'>距上车 {{ (o.pickupDistanceM / 1000).toFixed(2) }}km · 行程 {{ (o.tripDistanceM / 1000).toFixed(2) }}km</span>
          <strong class='tp-fare'>¥{{ o.baseFare - o.platformFee }}</strong>
        </div>
        <div class='tp-route'>
          <div><i class='dot pick'/><b>上车</b> {{ o.pickupName }}</div>
          <div><i class='dot drop'/><b>终点</b> {{ o.dropoffName }}</div>
        </div>
        <div class='tp-order-foot'>
          <span class='tp-pax'>{{ o.passengerName }} · {{ o.passengerTag }}</span>
          <button
            type='button'
            class='tp-grab-btn'
            :disabled='orderStage !== "idle" || busy || licenseSuspendDaysLeft > 0'
            @click='emit("grabOrder", o.id)'
          >
            {{ licenseSuspendDaysLeft > 0 ? '驾照停运' : orderStage === 'idle' ? '立即抢单' : '行程中' }}
          </button>
        </div>
      </div>
    </template>

    <!-- Tab 2：当前行程 & 动能回收设置 -->
    <template v-else-if='activeTab === "trip"'>
      <div v-if='currentOrder' class='tp-card'>
        <div class='tp-order-top'>
          <span class='tp-tag' :class='{ dispatch: currentOrder.channel === "dispatch" }'>
            {{ currentOrder.channel === 'dispatch' ? '系统派单' : '大厅抢单' }}
          </span>
          <span class='tp-dist'>
            {{ currentOrder.tailVerified ? `尾号 ${currentOrder.tailCode} 已验` : '待上车核验尾号' }} · 剩 {{ distanceText }}
          </span>
          <strong class='tp-fare'>¥{{ currentOrder.baseFare - currentOrder.platformFee }}</strong>
        </div>
        <div class='tp-route'>
          <div><i class='dot pick'/><b>上车</b> {{ currentOrder.pickupName }}</div>
          <div><i class='dot drop'/><b>终点</b> {{ currentOrder.dropoffName }}</div>
        </div>
        <div class='tp-stop-guide'>
          <MapPin :size='13'/>
          <span>{{ orderStage === 'to_dropoff' ? '下客泊位：' : '停靠泊位：' }}{{ activeStopHint }}</span>
        </div>
        <div v-if='orderStage === "to_pickup"' class='tp-look-hint'>
          候车乘客特征：<b>{{ currentOrder.passengerName }}</b>（{{ currentOrder.passengerLook.feature }}），在路边挥手等车。
        </div>
        <p class='tp-quote'>{{ currentOrder.passengerName }}：「{{ currentOrder.note }}」</p>

        <div class='tp-status-grid'>
          <div class='tp-stat'>
            <small>尾号核验</small>
            <strong :class='currentOrder.tailVerified ? "ok" : "warn"'>
              <KeyRound :size='11'/> {{ currentOrder.tailVerified ? '已通过' : '待核验' }}
            </strong>
          </div>
          <div class='tp-stat'>
            <small>安全带</small>
            <strong :class='currentOrder.seatbeltReminded ? "ok" : "warn"'>
              {{ currentOrder.seatbeltReminded ? '已提醒' : '未提醒' }}
            </strong>
          </div>
          <div class='tp-stat'>
            <small>满意度/平稳</small>
            <strong>{{ currentOrder.moodScore }} / {{ comfort }}</strong>
          </div>
        </div>

        <div class='tp-trip-actions'>
          <button
            v-if='orderStage === "to_dropoff" && !currentOrder.seatbeltReminded'
            type='button'
            class='tp-grab-btn'
            :disabled='busy'
            @click='emit("remindSeatbelt")'
          >
            <ShieldCheck :size='15'/>提醒乘客系安全带
          </button>
          <button
            v-if='orderStage === "to_pickup"'
            type='button'
            class='tp-sec-btn danger'
            :disabled='busy'
            @click='emit("cancelPickup")'
          >
            <XCircle :size='15'/>取消此接驾单（空驶改接别单）
          </button>
        </div>
      </div>
      <div v-else class='tp-card tp-empty'>
        <CarFront :size='30'/>
        <strong>{{ licenseSuspendDaysLeft > 0 ? '驾照满分停运中' : '当前空车待命' }}</strong>
        <p>{{ licenseSuspendDaysLeft > 0 ? `驾驶证 12 分已扣光，还需 ${licenseSuspendDaysLeft} 天恢复 12 分。` : '前往「接单大厅」自主抢单，或开启听单等待系统随机派单。' }}</p>
        <button v-if='licenseSuspendDaysLeft === 0' type='button' class='tp-grab-btn' @click='emit("update:activeTab", "hall")'>去接单大厅</button>
      </div>

      <!-- 动能回收档位控制卡（关 / 低 / 中 / 高） -->
      <div class='tp-card'>
        <div class='tp-regen-head'>
          <strong><Zap :size='15'/> 电车动能回收模式</strong>
          <span>电量 {{ Math.round(batteryPct) }}%</span>
        </div>
        <p class='tp-regen-desc'>{{ REGEN_CONFIG[regenLevel].desc }}</p>
        <div class='tp-regen-grid'>
          <button
            v-for='lv in REGEN_ORDER'
            :key='lv'
            type='button'
            :class='{ active: regenLevel === lv }'
            @click='emit("setRegen", lv)'
          >
            {{ REGEN_CONFIG[lv].short }}
          </button>
        </div>
      </div>

      <!-- 方向盘转向灵敏度与自动回正实时调节 -->
      <div class='tp-card tp-steer-card'>
        <div class='tp-regen-head'>
          <strong><Gauge :size='15'/> 方向盘灵敏度设置</strong>
          <span>{{ Math.round(driveSettings.steerSensitivity * 100) }}%</span>
        </div>
        <div class='tp-steer-presets'>
          <button
            v-for='p in STEER_PRESETS'
            :key='p.label'
            type='button'
            :class='{ active: Math.abs(driveSettings.steerSensitivity - p.sens) < 0.06 }'
            @click='applyPreset(p.sens, p.ret)'
          >
            {{ p.label }}
          </button>
        </div>
        <label class='tp-slider-row'>
          <span>转向灵敏度</span>
          <input
            type='range'
            min='0.5'
            max='2.0'
            step='0.05'
            :value='driveSettings.steerSensitivity'
            @input='setSteerSensitivity(Number(($event.target as HTMLInputElement).value))'
          >
          <b>{{ driveSettings.steerSensitivity.toFixed(2) }}x</b>
        </label>
        <label class='tp-slider-row'>
          <span>自动回正速度</span>
          <input
            type='range'
            min='0.6'
            max='1.8'
            step='0.05'
            :value='driveSettings.steerReturnSpeed'
            @input='setSteerReturnSpeed(Number(($event.target as HTMLInputElement).value))'
          >
          <b>{{ driveSettings.steerReturnSpeed.toFixed(2) }}x</b>
        </label>
      </div>
    </template>

    <!-- Tab 3：我的（驾驶证 12 分、收入、好评/差评、电子眼违章、收工结算） -->
    <template v-else>
      <div class='tp-card tp-license-card' :class='{ danger: license.points <= 3, warn: license.points > 3 && license.points <= 6 }'>
        <div class='tp-regen-head'>
          <strong><Camera :size='15'/> 驾驶证记分状态</strong>
          <span>{{ license.points }} / {{ DRIVER_LICENSE_MAX_POINTS }} 分</span>
        </div>
        <div class='tp-license-bar'>
          <i :style='{ width: `${Math.round((license.points / DRIVER_LICENSE_MAX_POINTS) * 100)}%` }'/>
        </div>
        <p v-if='licenseSuspendDaysLeft > 0' class='tp-license-tip danger'>
          12 分已扣光！已暂停接单资格，还需等待 {{ licenseSuspendDaysLeft }} 个游戏日恢复 12 分。
        </p>
        <p v-else class='tp-license-tip'>
          闯红灯 −6 分/¥50 · 超速 −3 分/¥30 · 压实线 −1 分/¥20；扣光 12 分将禁接网约车单一周（7 天）。
        </p>
      </div>

      <div class='tp-card tp-mine-summary'>
        <div><small>本班完单</small><strong>{{ completedOrders.length }} 单</strong></div>
        <div><small>本班净入</small><strong class='ok'>¥{{ shiftIncome }}</strong></div>
        <div><small>好评率</small><strong>{{ goodRate }}</strong></div>
        <div><small>违章/事故</small><strong :class='{ warn: violationCount + accidentCount > 0 }'>{{ violationCount }}/{{ accidentCount }}</strong></div>
      </div>

      <div class='tp-section-bar'>
        <span>乘客评价记录（{{ completedOrders.length }}）</span>
        <button type='button' class='tp-link-btn' @click='emit("openLedger")'>查看账本</button>
      </div>

      <div v-if='!completedOrders.length' class='tp-notice'>
        完成首笔网约车订单后，车费会实时入账，乘客的好评、差评与收入明细也会记录在这里。
      </div>

      <div v-for='item in completedOrders' :key='item.id' class='tp-card tp-review-card'>
        <div class='tp-order-top'>
          <span class='tp-review-badge' :class='item.review?.good ? "good" : "bad"'>
            {{ item.review?.good ? '好评' : '差评' }} · {{ item.review?.rating ?? 5 }}★
          </span>
          <span class='tp-dist'>{{ item.pickupName }} → {{ item.dropoffName }}</span>
          <strong class='tp-fare'>{{ orderNetAmount(item) >= 0 ? '+' : '−' }}¥{{ Math.abs(orderNetAmount(item)) }}</strong>
        </div>
        <p class='tp-quote'>{{ item.review?.text }}</p>
        <div v-if='item.review?.tags.length' class='tp-tags-row'>
          <span v-for='t in item.review.tags' :key='t'>{{ t }}</span>
        </div>
      </div>

      <div v-if='license.records.length' class='tp-section-bar'>
        <span>电子监控抓拍违章记录（{{ license.records.length }}）</span>
      </div>
      <div v-for='rec in license.records.slice(0, 5)' :key='rec.id' class='tp-card tp-cam-rec'>
        <div class='tp-order-top'>
          <span class='tp-review-badge bad'>−{{ rec.points }} 分 · −¥{{ rec.fine }}</span>
          <span class='tp-dist'>{{ rec.roadName }}</span>
        </div>
        <p class='tp-quote'>{{ rec.detail }}</p>
      </div>

      <div class='tp-card tp-finish-card'>
        <p>
          每笔订单完单即实时入账。本班累计净入 <b>¥{{ shiftIncome }}</b>
          <span v-if='shiftPlatformFee > 0'>（已扣平台抽成 ¥{{ shiftPlatformFee }}）</span>
          <span v-if='shiftPenalties !== 0'>，路况奖惩 {{ shiftPenalties > 0 ? `+¥${shiftPenalties}` : `−¥${Math.abs(shiftPenalties)}` }}</span>。
        </p>
        <button
          type='button'
          class='tp-grab-btn full'
          :disabled='busy || orderStage !== "idle"'
          @click='emit("finishShift")'
        >
          <CheckCircle2 :size='16'/>{{ orderStage !== 'idle' ? '请先完成当前订单再收工' : completedOrders.length ? '收工结算本班小票' : '空车收工返回大厅' }}
        </button>
      </div>
    </template>
  </VirtualPhoneShell>
</template>
