<script setup lang='ts'>
import { computed, ref, watch } from 'vue'
import {
  AlertTriangle, Check, CheckCircle2, Delete, KeyRound, MapPin, Radio,
  ShieldAlert, ShieldCheck, Star, Volume2,
} from 'lucide-vue-next'
import type { TaxiEventOption, TaxiEventPrompt, TaxiReview, TaxiRideOrder } from '../../shared/taxi'

const props = defineProps<{
  /** 系统随机派单弹窗（空车听单时推送） */
  incomingDispatch: TaxiRideOrder | null
  dispatchCountdown: number
  /** 乘客已上车：手机尾号后四位核验 + 发车安全带确认 */
  verifyOrder: TaxiRideOrder | null
  verifyError: string
  verifyBusy: boolean
  /** 行驶途中或车内乘客交互事件卡片 */
  activeEvent: TaxiEventPrompt | null
  /** 刚刚完成一单的乘客好评/差评弹窗 */
  latestReview: { order: TaxiRideOrder; review: TaxiReview } | null
}>()

const emit = defineEmits<{
  acceptDispatch: []
  skipDispatch: []
  submitTailCode: [code: string]
  departTrip: [remindSeatbelt: boolean]
  chooseOption: [option: TaxiEventOption]
  dismissReview: []
}>()

const tailDigits = ref('')
const shakeError = ref(false)
const repeatPulse = ref(false)

watch(() => props.verifyOrder?.id, () => {
  tailDigits.value = ''
  shakeError.value = false
})

watch(() => props.verifyOrder?.tailVerified, verified => {
  if (verified && props.verifyOrder) {
    tailDigits.value = props.verifyOrder.tailCode
  }
})

watch(
  () => [props.verifyError, props.verifyOrder?.tailWrongAttempts ?? 0] as const,
  ([err]) => {
    if (err) {
      shakeError.value = false
      requestAnimationFrame(() => {
        shakeError.value = true
        tailDigits.value = ''
      })
    }
  },
)

const digitSlots = computed(() => {
  const src = props.verifyOrder?.tailVerified ? props.verifyOrder.tailCode : tailDigits.value
  return [0, 1, 2, 3].map(i => src[i] ?? '')
})

function pushDigit(d: string) {
  if (!props.verifyOrder || props.verifyOrder.tailVerified || props.verifyBusy) return
  if (tailDigits.value.length >= 4) return
  tailDigits.value += d
  if (tailDigits.value.length === 4) {
    emit('submitTailCode', tailDigits.value)
  }
}

function backspaceDigit() {
  if (!props.verifyOrder || props.verifyOrder.tailVerified || props.verifyBusy) return
  tailDigits.value = tailDigits.value.slice(0, -1)
}

function clearDigits() {
  if (!props.verifyOrder || props.verifyOrder.tailVerified || props.verifyBusy) return
  tailDigits.value = ''
}

function submitNow() {
  if (!props.verifyOrder || props.verifyOrder.tailVerified || props.verifyBusy) return
  if (tailDigits.value.length === 4) {
    emit('submitTailCode', tailDigits.value)
  }
}

function repeatVoice() {
  repeatPulse.value = false
  requestAnimationFrame(() => {
    repeatPulse.value = true
    window.setTimeout(() => { repeatPulse.value = false }, 900)
  })
}

defineExpose({
  pushDigit,
  backspaceDigit,
  clearDigits,
  submitNow,
})
</script>

<template>
  <!-- 1. 系统随机派单播报卡（悬浮在画面中下，不挡住前方道路） -->
  <div v-if='incomingDispatch && !activeEvent && !verifyOrder' class='taxi-dispatch-toast' role='dialog' aria-label='系统派单'>
    <div class='td-head'>
      <span class='td-pill'><Radio :size='14'/>系统派单 · {{ dispatchCountdown }}s</span>
      <strong class='td-price'>预估 ¥{{ incomingDispatch.baseFare - incomingDispatch.platformFee }}</strong>
    </div>
    <div class='td-route'>
      <div><b>接</b> {{ incomingDispatch.pickupName }}（距 {{ (incomingDispatch.pickupDistanceM / 1000).toFixed(2) }}km）</div>
      <div><b>送</b> {{ incomingDispatch.dropoffName }}（程 {{ (incomingDispatch.tripDistanceM / 1000).toFixed(2) }}km）</div>
    </div>
    <div class='td-sub'>
      {{ incomingDispatch.passengerName }} · {{ incomingDispatch.passengerTag }}
      <span v-if='incomingDispatch.platformFee > 0'> ｜ 含平台车租抽成 ¥{{ incomingDispatch.platformFee }}</span>
      <span v-else> ｜ 自有车免抽成</span>
    </div>
    <div class='td-actions'>
      <button type='button' class='td-skip' @click='emit("skipDispatch")'>跳过</button>
      <button type='button' class='td-accept' @click='emit("acceptDispatch")'><Check :size='16'/>立即接单 (Enter)</button>
    </div>
  </div>

  <!-- 2. 乘客已上车：输入手机尾号后四位核验 + 发车安全带确认 -->
  <div v-if='verifyOrder && !activeEvent' class='taxi-event-backdrop'>
    <div class='taxi-event-card taxi-verify-card' role='dialog' aria-label='乘客上车手机尾号核验'>
      <div class='te-head'>
        <span class='te-badge' :class='{ ok: verifyOrder.tailVerified }'>
          <CheckCircle2 v-if='verifyOrder.tailVerified' :size='14'/>
          <KeyRound v-else :size='14'/>
          {{ verifyOrder.tailVerified ? '尾号核验通过' : '乘客已上车 · 尾号核验' }}
        </span>
        <span class='te-speaker'>{{ verifyOrder.passengerName }} · {{ verifyOrder.passengerTag }}</span>
      </div>

      <div class='tv-trip-summary'>
        <span><MapPin :size='14'/>前往：<b>{{ verifyOrder.dropoffName }}</b>（{{ (verifyOrder.tripDistanceM / 1000).toFixed(2) }}km）</span>
        <strong class='tv-fare'>实得预估 ¥{{ verifyOrder.baseFare - verifyOrder.platformFee }}</strong>
      </div>

      <!-- 乘客口述语音气泡 -->
      <div class='tv-speech' :class='{ pulse: repeatPulse }'>
        <div class='tv-speech-head'>
          <span>{{ verifyOrder.passengerName }}（坐上后排）</span>
          <button type='button' class='tv-repeat-btn' @click='repeatVoice'>
            <Volume2 :size='13'/>再报一遍
          </button>
        </div>
        <p>
          「师傅您好，去<b>{{ verifyOrder.dropoffName }}</b>，我手机尾号是
          <mark class='tv-tail-highlight'>{{ verifyOrder.tailCode }}</mark>！{{ verifyOrder.note }}」
        </p>
      </div>

      <!-- 4 位尾号输入槽 -->
      <div class='tv-code-section'>
        <div class='tv-code-label'>
          <span>{{ verifyOrder.tailVerified ? '已核验乘客手机尾号后四位' : '请在车机输入乘客手机尾号后四位' }}</span>
          <small v-if='!verifyOrder.tailVerified'>支持键盘 0-9 直输</small>
        </div>
        <div class='tv-slots' :class='{ verified: verifyOrder.tailVerified, shake: shakeError }'>
          <div
            v-for='(ch, idx) in digitSlots'
            :key='idx'
            class='tv-slot'
            :class='{ filled: !!ch, active: !verifyOrder.tailVerified && idx === tailDigits.length }'
          >
            {{ ch || '•' }}
          </div>
        </div>
        <div v-if='verifyError && !verifyOrder.tailVerified' class='tv-error' role='alert'>
          <AlertTriangle :size='14'/>{{ verifyError }}
        </div>
      </div>

      <!-- 步骤 A：数字小键盘（未核验前显示） -->
      <div v-if='!verifyOrder.tailVerified' class='tv-keypad'>
        <button v-for='d in ["1","2","3","4","5","6","7","8","9"]' :key='d' type='button' class='tv-key' :disabled='verifyBusy' @click='pushDigit(d)'>
          {{ d }}
        </button>
        <button type='button' class='tv-key util' :disabled='verifyBusy || !tailDigits.length' @click='clearDigits'>清空</button>
        <button type='button' class='tv-key' :disabled='verifyBusy' @click='pushDigit("0")'>0</button>
        <button type='button' class='tv-key util' :disabled='verifyBusy || !tailDigits.length' @click='backspaceDigit'>
          <Delete :size='16'/>
        </button>
      </div>

      <!-- 步骤 B：核验通过后选择是否提醒系安全带并开始计费出发 -->
      <div v-else class='te-options'>
        <div class='tv-verified-banner'>
          <ShieldCheck :size='16'/>身份确认无误！后排安全带目前未系，请选择发车方式：
        </div>
        <button type='button' class='te-opt primary' :disabled='verifyBusy' @click='emit("departTrip", true)'>
          <span class='te-key'>1</span>
          <span class='te-opt-text'>
            <strong>礼貌提醒系好后排安全带 · 开始计费出发</strong>
            <small>安全合规 · 乘客好感 +10 · 大幅提升五星好评率</small>
          </span>
        </button>
        <button type='button' class='te-opt neutral' :disabled='verifyBusy' @click='emit("departTrip", false)'>
          <span class='te-key'>2</span>
          <span class='te-opt-text'>
            <strong>不提醒，直接挂挡开始计费出发</strong>
            <small>省事但途中急刹或违章将加重扣分</small>
          </span>
        </button>
      </div>
    </div>
  </div>

  <!-- 3. 乘客交互 / 6 大行驶突发事件决策卡（弹出时自动暂停车速，支持 1/2/3 键快速决策） -->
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

  <!-- 4. 刚完成的订单好评 / 差评回执条 -->
  <div v-if='latestReview && !activeEvent && !verifyOrder' class='taxi-review-toast' :class='{ bad: !latestReview.review.good }'>
    <div class='tr-head'>
      <strong>
        <Star :size='15' fill='currentColor'/>
        {{ latestReview.review.good ? '收到乘客好评' : '收到乘客差评' }}（{{ latestReview.review.rating }}★）
      </strong>
      <span>
        {{ (latestReview.order.baseFare - latestReview.order.platformFee + latestReview.order.tip + latestReview.order.compensation) >= 0 ? '+' : '−' }}¥{{ Math.abs(latestReview.order.baseFare - latestReview.order.platformFee + latestReview.order.tip + latestReview.order.compensation) }}
      </span>
    </div>
    <p>{{ latestReview.review.text }}</p>
    <div v-if='latestReview.review.tags.length' class='tr-tags'>
      <span v-for='tag in latestReview.review.tags' :key='tag'>{{ tag }}</span>
    </div>
    <button type='button' class='tr-close' @click='emit("dismissReview")'>知道了</button>
  </div>
</template>
