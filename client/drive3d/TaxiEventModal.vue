<script setup lang='ts'>
import { AlertTriangle, Check, Radio, ShieldAlert, Star } from 'lucide-vue-next'
import type { TaxiEventOption, TaxiEventPrompt, TaxiReview, TaxiRideOrder } from '../../shared/taxi'

defineProps<{
  /** 系统随机派单弹窗（空车听单时推送） */
  incomingDispatch: TaxiRideOrder | null
  dispatchCountdown: number
  /** 行驶途中或车内乘客交互事件卡片 */
  activeEvent: TaxiEventPrompt | null
  /** 刚刚完成一单的乘客好评/差评弹窗 */
  latestReview: { order: TaxiRideOrder; review: TaxiReview } | null
}>()

const emit = defineEmits<{
  acceptDispatch: []
  skipDispatch: []
  chooseOption: [option: TaxiEventOption]
  dismissReview: []
}>()
</script>

<template>
  <!-- 1. 系统随机派单播报卡（悬浮在画面中下，不挡住前方道路） -->
  <div v-if='incomingDispatch && !activeEvent' class='taxi-dispatch-toast' role='dialog' aria-label='系统派单'>
    <div class='td-head'>
      <span class='td-pill'><Radio :size='14'/>系统派单 · {{ dispatchCountdown }}s</span>
      <strong class='td-price'>预估 ¥{{ incomingDispatch.baseFare }}</strong>
    </div>
    <div class='td-route'>
      <div><b>接</b> {{ incomingDispatch.pickupName }}（距 {{ (incomingDispatch.pickupDistanceM / 1000).toFixed(2) }}km）</div>
      <div><b>送</b> {{ incomingDispatch.dropoffName }}（程 {{ (incomingDispatch.tripDistanceM / 1000).toFixed(2) }}km）</div>
    </div>
    <div class='td-sub'>{{ incomingDispatch.passengerName }} · {{ incomingDispatch.passengerTag }}</div>
    <div class='td-actions'>
      <button type='button' class='td-skip' @click='emit("skipDispatch")'>跳过</button>
      <button type='button' class='td-accept' @click='emit("acceptDispatch")'><Check :size='16'/>立即接单 (Enter)</button>
    </div>
  </div>

  <!-- 2. 乘客交互 / 6 大行驶突发事件决策卡（弹出时自动暂停车速，支持 1/2/3 键快速决策） -->
  <div v-if='activeEvent' class='taxi-event-backdrop'>
    <div class='taxi-event-card' role='dialog' :aria-label='activeEvent.title'>
      <div class='te-head'>
        <span class='te-badge' :class='{ danger: activeEvent.kind === "hit_pedestrian" || activeEvent.kind === "rear_ended" || activeEvent.kind === "player_cut_crash" || activeEvent.kind === "scam_pedestrian" }'>
          <ShieldAlert v-if='activeEvent.kind === "hit_pedestrian" || activeEvent.kind === "scam_pedestrian"' :size='14'/>
          <AlertTriangle v-else :size='14'/>
          {{ activeEvent.badge }}
        </span>
        <span v-if='activeEvent.speaker' class='te-speaker'>{{ activeEvent.speaker }}</span>
      </div>
      <h3>{{ activeEvent.title }}</h3>
      <p class='te-desc'>{{ activeEvent.description }}</p>
      <div class='te-options'>
        <button
          v-for='(opt, idx) in activeEvent.options'
          :key='opt.id'
          type='button'
          class='te-opt'
          :class='opt.tone || "neutral"'
          @click='emit("chooseOption", opt)'
        >
          <span class='te-key'>{{ idx + 1 }}</span>
          <span class='te-opt-text'>
            <strong>{{ opt.label }}</strong>
            <small>{{ opt.hint }}</small>
          </span>
        </button>
      </div>
    </div>
  </div>

  <!-- 3. 刚完成的订单好评 / 差评回执条 -->
  <div v-if='latestReview && !activeEvent' class='taxi-review-toast' :class='{ bad: !latestReview.review.good }'>
    <div class='tr-head'>
      <strong>
        <Star :size='15' fill='currentColor'/>
        {{ latestReview.review.good ? '收到乘客好评' : '收到乘客差评' }}（{{ latestReview.review.rating }}★）
      </strong>
      <span>+¥{{ latestReview.order.baseFare + latestReview.order.tip + latestReview.order.compensation }}</span>
    </div>
    <p>{{ latestReview.review.text }}</p>
    <button type='button' class='tr-close' @click='emit("dismissReview")'>知道了</button>
  </div>
</template>
