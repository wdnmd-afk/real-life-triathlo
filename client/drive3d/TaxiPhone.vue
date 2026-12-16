<script setup lang='ts'>
import { computed } from 'vue'
import {
  CarFront, CheckCircle2, ClipboardList, Radio, RefreshCw, ShieldCheck,
  Sparkles, Star, User, Zap,
} from 'lucide-vue-next'
import { REGEN_CONFIG, REGEN_ORDER } from '../../shared/taxi'
import type { RegenLevel, TaxiOrderStage, TaxiRideOrder } from '../../shared/taxi'
import VirtualPhoneShell from '../shared-ui/VirtualPhoneShell.vue'
import type { PhoneTabItem } from '../shared-ui/VirtualPhoneShell.vue'

const props = defineProps<{
  clockText: string
  batteryPct: number
  regenLevel: RegenLevel
  activeTab: 'hall' | 'trip' | 'mine'
  listening: boolean
  orderStage: TaxiOrderStage
  currentOrder: TaxiRideOrder | null
  hallOffers: readonly TaxiRideOrder[]
  completedOrders: readonly TaxiRideOrder[]
  shiftIncome: number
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
  remindSeatbelt: []
  setRegen: [level: RegenLevel]
  triggerRandomEvent: []
  finishShift: []
  openLedger: []
}>()

const tabs = computed<PhoneTabItem[]>(() => [
  { id: 'hall', label: '接单大厅', icon: ClipboardList, badge: props.orderStage === 'idle' ? props.hallOffers.length : 0 },
  { id: 'trip', label: '当前行程', icon: CarFront, badge: props.currentOrder && !props.currentOrder.seatbeltReminded && props.orderStage === 'to_dropoff' ? 1 : 0 },
  { id: 'mine', label: '我的', icon: User, badge: props.completedOrders.filter(o => o.review && !o.review.good).length },
])

const goodRate = computed(() => {
  const reviewed = props.completedOrders.filter(o => o.review)
  if (!reviewed.length) return '100%'
  const good = reviewed.filter(o => o.review!.good).length
  return `${Math.round((good / reviewed.length) * 100)}%`
})
</script>

<template>
  <VirtualPhoneShell
    :clock-text='clockText'
    :island-text='listening ? "听单中 · 广州" : "休息中 · 广州"'
    :right-status='`电量 ${Math.round(batteryPct)}%`'
    app-title='羊城出行 · 司机端'
    :app-sub='orderStage === "idle" ? "自主抢单或等待系统派单" : orderStage === "to_pickup" ? "正在前往乘客上车点" : "载客行驶中 · 严守交规"'
    :tabs='tabs'
    :active-tab='activeTab'
    @update:active-tab='v => emit("update:activeTab", v as "hall" | "trip" | "mine")'
    @close='emit("close")'
  >
    <!-- Tab 1：接单大厅（自主抢单 + 系统随机派单开关） -->
    <template v-if='activeTab === "hall"'>
      <div class='tp-card tp-listen-row'>
        <div>
          <strong><Radio :size='15'/> 系统随机派单</strong>
          <p>{{ listening ? '已上线听单，空车时将自动推送顺路订单' : '当前仅支持在大厅自主抢单' }}</p>
        </div>
        <button type='button' class='tp-pill-btn' :class='{ on: listening }' @click='emit("toggleListening")'>
          {{ listening ? '听单中' : '开启听单' }}
        </button>
      </div>

      <div class='tp-section-bar'>
        <span>广州实时可抢订单（{{ hallOffers.length }}）</span>
        <button type='button' class='tp-link-btn' @click='emit("refreshHall")'>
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
          <strong class='tp-fare'>¥{{ o.baseFare }}</strong>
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
            :disabled='orderStage !== "idle" || busy'
            @click='emit("grabOrder", o.id)'
          >
            {{ orderStage === 'idle' ? '立即抢单' : '行程中' }}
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
          <span class='tp-dist'>尾号 {{ currentOrder.tailCode }} · 剩余 {{ distanceText }}</span>
          <strong class='tp-fare'>¥{{ currentOrder.baseFare }}</strong>
        </div>
        <div class='tp-route'>
          <div><i class='dot pick'/><b>上车</b> {{ currentOrder.pickupName }}</div>
          <div><i class='dot drop'/><b>终点</b> {{ currentOrder.dropoffName }}</div>
        </div>
        <p class='tp-quote'>{{ currentOrder.passengerName }}：「{{ currentOrder.note }}」</p>

        <div class='tp-status-grid'>
          <div class='tp-stat'>
            <small>安全带</small>
            <strong :class='currentOrder.seatbeltReminded ? "ok" : "warn"'>
              {{ currentOrder.seatbeltReminded ? '已提醒系好' : '未提醒' }}
            </strong>
          </div>
          <div class='tp-stat'>
            <small>乘客满意</small>
            <strong>{{ currentOrder.moodScore }} 分</strong>
          </div>
          <div class='tp-stat'>
            <small>平稳度</small>
            <strong>{{ comfort }} 分</strong>
          </div>
        </div>

        <div class='tp-trip-actions'>
          <button
            v-if='orderStage === "to_dropoff" && !currentOrder.seatbeltReminded'
            type='button'
            class='tp-grab-btn'
            @click='emit("remindSeatbelt")'
          >
            <ShieldCheck :size='15'/>提醒乘客系安全带
          </button>
          <button type='button' class='tp-sec-btn' @click='emit("triggerRandomEvent")'>
            <Sparkles :size='15'/>触发一次途中互动 / 路况
          </button>
        </div>
      </div>
      <div v-else class='tp-card tp-empty'>
        <CarFront :size='30'/>
        <strong>当前空车待命</strong>
        <p>前往「接单大厅」自主抢单，或开启听单等待系统随机派单。</p>
        <button type='button' class='tp-grab-btn' @click='emit("update:activeTab", "hall")'>去接单大厅</button>
      </div>

      <!-- 动能回收档位控制卡（关 / 低 / 中 / 高） -->
      <div class='tp-card'>
        <div class='tp-regen-head'>
          <strong><Zap :size='15'/> Aion Y 动能回收模式</strong>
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
    </template>

    <!-- Tab 3：我的（收入、好评/差评、违章事故、收工结算） -->
    <template v-else>
      <div class='tp-card tp-mine-summary'>
        <div><small>本班完单</small><strong>{{ completedOrders.length }} 单</strong></div>
        <div><small>本班净入</small><strong class='ok'>¥{{ shiftIncome }}</strong></div>
        <div><small>好评率</small><strong>{{ goodRate }}</strong></div>
        <div><small>违章/事故</small><strong :class='{ warn: violationCount + accidentCount > 0 }'>{{ violationCount }}/{{ accidentCount }}</strong></div>
      </div>

      <div class='tp-section-bar'>
        <span>乘客评价记录（{{ completedOrders.length }}）</span>
        <button type='button' class='tp-link-btn' @click='emit("openLedger")'>查看周账本</button>
      </div>

      <div v-if='!completedOrders.length' class='tp-notice'>
        完成首笔网约车订单后，乘客的好评、差评与车费明细会记录在这里。
      </div>

      <div v-for='item in completedOrders' :key='item.id' class='tp-card tp-review-card'>
        <div class='tp-order-top'>
          <span class='tp-review-badge' :class='item.review?.good ? "good" : "bad"'>
            {{ item.review?.good ? '好评' : '差评' }} · {{ item.review?.rating ?? 5 }}★
          </span>
          <span class='tp-dist'>{{ item.pickupName }} → {{ item.dropoffName }}</span>
          <strong class='tp-fare'>+¥{{ item.baseFare + item.tip + item.compensation }}</strong>
        </div>
        <p class='tp-quote'>{{ item.review?.text }}</p>
        <div v-if='item.review?.tags.length' class='tp-tags-row'>
          <span v-for='t in item.review.tags' :key='t'>{{ t }}</span>
        </div>
      </div>

      <div class='tp-card tp-finish-card'>
        <p>本班已累计净收益 <b>¥{{ shiftIncome }}</b>（含赔付/奖励 {{ shiftPenalties >= 0 ? `+¥${shiftPenalties}` : `-¥${Math.abs(shiftPenalties)}` }}）。收工后将按服务端规则结算本班入账。</p>
        <button type='button' class='tp-grab-btn full' :disabled='busy' @click='emit("finishShift")'>
          <CheckCircle2 :size='16'/>收工结算本班
        </button>
      </div>
    </template>
  </VirtualPhoneShell>
</template>
