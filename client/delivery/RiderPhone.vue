<script setup lang='ts'>
import { computed, ref, watch } from 'vue'
import {
  AlertTriangle, CheckCircle2, Clock, RefreshCw, ShieldAlert, ShoppingBag, X,
} from 'lucide-vue-next'
import {
  DELIVERY_CONFIG,
  dropoffEffort,
  estimateOrderPlan,
  formatClockMin,
} from '../../shared/delivery'
import type {
  DeliveryAction,
  DeliveryOrder,
  DeliveryShiftState,
  RiderDailyState,
} from '../../shared/delivery'
import { poiById } from '../../shared/gzMap'

const props = defineProps<{
  slot: number
  shift: DeliveryShiftState
  daily: RiderDailyState
  riderX: number
  riderZ: number
  initialTab: 'hall' | 'active' | 'records'
  busy: boolean
}>()

const emit = defineEmits<{
  action: [action: DeliveryAction]
  close: []
}>()

const tab = ref<'hall' | 'active' | 'records'>(props.initialTab)
watch(() => props.initialTab, value => { tab.value = value })

const selectedIds = ref<string[]>([])

// 候选池变化时清理失效勾选
watch(() => props.shift.hallOffers.map(o => o.id).join(','), () => {
  const valid = new Set(props.shift.hallOffers.map(o => o.id))
  selectedIds.value = selectedIds.value.filter(id => valid.has(id))
})

const selectedOffers = computed(() =>
  props.shift.hallOffers.filter(o => selectedIds.value.includes(o.id)),
)

const hallQuote = computed(() =>
  estimateOrderPlan(
    props.riderX,
    props.riderZ,
    props.shift.clockMin,
    props.shift.activeOrders,
    selectedOffers.value,
  ),
)

const pendingBadCount = computed(() =>
  props.shift.completedOrders.filter(o => o.reviewStatus === 'bad_pending').length,
)

function toggleSelect(orderId: string) {
  if (selectedIds.value.includes(orderId)) {
    selectedIds.value = selectedIds.value.filter(id => id !== orderId)
  } else {
    selectedIds.value = [...selectedIds.value, orderId]
  }
}

function submitHallAccept() {
  if (!selectedIds.value.length || !hallQuote.value.feasible || props.busy) return
  emit('action', { type: 'accept_hall', orderIds: [...selectedIds.value] })
  selectedIds.value = []
}

function distanceToOrderTarget(order: DeliveryOrder): { dist: number; inRange: boolean; targetName: string } {
  const poi = poiById(order.status === 'assigned' ? order.pickupPoiId : order.dropoffPoiId)
  const dist = Math.round(Math.hypot(props.riderX - poi.parkX, props.riderZ - poi.parkZ))
  return { dist, inRange: dist <= poi.parkRadius + 24, targetName: poi.name }
}

/** 生成两个固定但随订单编号变化的袋号按钮顺序，避免正确袋号总在左边 */
function bagChoices(order: DeliveryOrder): string[] {
  return order.bagCode.charCodeAt(0) % 2 === 0
    ? [order.bagCode, order.wrongBagCode]
    : [order.wrongBagCode, order.bagCode]
}

function floorLabel(order: DeliveryOrder): string {
  if (order.hasLocker) return '取餐柜 / 1 楼'
  if (order.floors <= 1) return '1 楼当面交付'
  return order.hasElevator
    ? `${order.floors} 楼 · 有电梯`
    : `${order.floors} 楼 · 无电梯楼梯房`
}

function reviewStatusText(order: DeliveryOrder): string {
  switch (order.reviewStatus) {
    case 'good': return '好评'
    case 'bad_pending': return `待处理差评（扣 ¥${order.deduction}）`
    case 'apologized_removed': return '致歉已撤评（已退款）'
    case 'appeal_approved': return '申诉成功（已退款）'
    case 'appeal_rejected': return '申诉未通过'
    case 'bad_kept': return `差评生效（扣 ¥${order.deduction}）`
    default: return order.status === 'cancelled' ? '已取消' : order.status === 'handed_over' ? '平台改派/接手' : '处理中'
  }
}
</script>

<template>
  <div class='iphone-backdrop' @click.self='emit("close")'>
    <div class='iphone-frame' role='dialog' aria-label='骑手虚拟手机'>
      <div class='iphone-screen'>
        <div class='iphone-status'>
          <span>{{ formatClockMin(slot, shift.clockMin) }}</span>
          <span class='iphone-island'>骑手助手 · 计时中</span>
          <span>体力 {{ daily.stamina }}%</span>
        </div>

        <div class='iphone-header'>
          <h3>羊城跑腿 · 骑手端</h3>
          <button class='phone-mini-btn' title='关闭手机' @click='emit("close")'>
            <X :size='14'/>
          </button>
        </div>

        <div class='iphone-tabs'>
          <button class='iphone-tab' :class='{ active: tab === "hall" }' @click='tab = "hall"'>
            派单大厅 ({{ shift.hallOffers.length }})
          </button>
          <button class='iphone-tab' :class='{ active: tab === "active" }' @click='tab = "active"'>
            在送 ({{ shift.activeOrders.length }}/{{ DELIVERY_CONFIG.maxActiveOrders }})
          </button>
          <button class='iphone-tab' :class='{ active: tab === "records" }' @click='tab = "records"'>
            回执{{ pendingBadCount ? ` · 差评${pendingBadCount}` : '' }}
          </button>
        </div>

        <!-- Tab 1：派单大厅 -->
        <template v-if='tab === "hall"'>
          <div class='iphone-body'>
            <div style='display:flex;justify-content:space-between;align-items:center'>
              <span class='order-meta'>勾选最多 {{ DELIVERY_CONFIG.maxActiveOrders - shift.activeOrders.length }} 单（拦截必晚组合）</span>
              <button class='phone-mini-btn' :disabled='busy' @click='emit("action", { type: "refresh_hall" })'>
                <RefreshCw :size='12'/> 刷新大厅
              </button>
            </div>

            <div v-if='shift.hallOffers.length === 0' class='order-card'>
              <div class='order-meta'>当前时段暂无新候选单，请先完成在手订单后收工。</div>
            </div>

            <div
              v-for='offer in shift.hallOffers'
              :key='offer.id'
              class='order-card'
              :class='{ selected: selectedIds.includes(offer.id) }'
              style='cursor:pointer'
              @click='toggleSelect(offer.id)'
            >
              <div class='order-top'>
                <span class='order-tag hall'>{{ selectedIds.includes(offer.id) ? '✓ 已选' : '大厅自选' }}</span>
                <span class='order-fee'>¥{{ offer.baseFee }}</span>
              </div>
              <div class='order-route'>{{ offer.pickupName }} → {{ offer.dropoffName }}</div>
              <div class='order-meta'>
                {{ offer.itemName }} · 约 {{ offer.routeMeters }}m · {{ floorLabel(offer) }}<br>
                承诺最晚 {{ formatClockMin(slot, offer.promisedAtMin) }}（剩 {{ Math.max(0, Math.round(offer.promisedAtMin - shift.clockMin)) }} 分）
                <span v-if='offer.floors >= DELIVERY_CONFIG.stairThresholdFloor && !offer.hasElevator'> · 爬楼需 {{ dropoffEffort(offer.floors, offer.hasElevator, offer.hasLocker).staminaCost }} 体力</span>
              </div>
            </div>
          </div>

          <div class='hall-quote-bar'>
            <div class='hall-quote-summary' :class='{ blocked: selectedOffers.length > 0 && !hallQuote.feasible }'>
              <template v-if='selectedOffers.length === 0'>
                勾选大厅订单后，实时逐单模拟真实骑行里程、等餐与楼层耗时。
              </template>
              <template v-else-if='hallQuote.feasible'>
                多赚 <b>¥{{ hallQuote.totalFee }}</b> ｜ 多用 <b>{{ hallQuote.extraMin }} 分</b> ｜ 最紧余量 <b>{{ hallQuote.worstMarginMin }} 分</b><br>
                最后一站：{{ hallQuote.endPoiName }}（{{ hallQuote.reason }}）
              </template>
              <template v-else>
                <AlertTriangle :size='13' style='vertical-align:middle'/> {{ hallQuote.reason }}
              </template>
            </div>
            <button
              class='phone-mini-btn amber'
              style='width:100%;padding:9px'
              :disabled='busy || selectedOffers.length === 0 || !hallQuote.feasible'
              @click='submitHallAccept'
            >
              {{ selectedOffers.length ? `确认接下 ${selectedOffers.length} 单（+¥${hallQuote.totalFee}）` : '请先勾选订单' }}
            </button>
          </div>
        </template>

        <!-- Tab 2：在送订单 -->
        <template v-else-if='tab === "active"'>
          <div class='iphone-body'>
            <div style='display:flex;justify-content:space-between;align-items:center'>
              <span class='order-meta'>今日强派取消剩余：<b>{{ daily.forcedCancelsRemaining }}/{{ DELIVERY_CONFIG.dailyForcedCancelLimit }}</b></span>
              <button
                class='phone-mini-btn'
                :disabled='busy || daily.stamina >= DELIVERY_CONFIG.staminaMax'
                @click='emit("action", { type: "rest_stamina", minutes: 1 })'
              >
                歇 1 分 (+{{ DELIVERY_CONFIG.restPerMinStamina }}体力)
              </button>
            </div>

            <div v-if='shift.activeOrders.length === 0' class='order-card'>
              <div class='order-meta'>
                {{ shift.online ? '当前没有在手订单，可去派单大厅接单或等待后台派单。' : '尚未上线接单，先在右下角佩戴头盔，再点击「上线接单」。' }}
              </div>
            </div>

            <div
              v-for='order in shift.activeOrders'
              :key='order.id'
              class='order-card'
              :class='{ focused: shift.focusOrderId === order.id }'
            >
              <div class='order-top'>
                <span class='order-tag' :class='order.channel'>
                  {{ order.channel === 'forced' ? '系统强派' : '大厅自选' }} · {{ order.status === 'assigned' ? '待取餐' : '配送中' }}
                </span>
                <span class='order-fee'>¥{{ order.baseFee }}</span>
              </div>
              <div class='order-route'>
                {{ order.status === 'assigned' ? `取：${order.pickupName}` : `送：${order.dropoffName}` }}
              </div>
              <div class='order-meta'>
                餐袋 <b>{{ order.bagCode }} 号</b> · {{ order.itemName }} · {{ floorLabel(order) }}<br>
                <Clock :size='11' style='vertical-align:middle'/> 最晚 {{ formatClockMin(slot, order.promisedAtMin) }}
                （{{ Math.round(order.promisedAtMin - shift.clockMin) >= 0 ? `还剩 ${Math.round(order.promisedAtMin - shift.clockMin)} 分` : `已超时 ${Math.abs(Math.round(order.promisedAtMin - shift.clockMin))} 分` }}）
                · 距目标 {{ distanceToOrderTarget(order).dist }}m
              </div>

              <!-- 导航切换与强派取消 -->
              <div class='order-actions'>
                <button
                  v-if='shift.focusOrderId !== order.id'
                  class='phone-mini-btn'
                  :disabled='busy'
                  @click='emit("action", { type: "set_focus", orderId: order.id })'
                >
                  设为导航目标
                </button>
                <button
                  v-if='order.channel === "forced" && order.status === "assigned"'
                  class='phone-mini-btn danger'
                  :disabled='busy || daily.forcedCancelsRemaining <= 0'
                  @click='emit("action", { type: "cancel_forced", orderId: order.id })'
                >
                  取消强派 ({{ daily.forcedCancelsRemaining }})
                </button>
              </div>

              <!-- 到店取餐交互 -->
              <template v-if='order.status === "assigned" && distanceToOrderTarget(order).inRange'>
                <div v-if='order.mealIssue === "merchant_delay" && !order.merchantResolved' class='order-actions'>
                  <span class='order-meta' style='color:#9a5400;width:100%'>商家出餐慢，还需多等 {{ order.merchantDelayMin }} 分钟：</span>
                  <button class='phone-mini-btn amber' :disabled='busy' @click='emit("action", { type: "report_merchant_delay", orderId: order.id, wait: true })'>
                    等餐 (+{{ order.merchantDelayMin }}分)
                  </button>
                  <button class='phone-mini-btn' :disabled='busy' @click='emit("action", { type: "report_merchant_delay", orderId: order.id, wait: false })'>
                    报备无责改派 (不扣次)
                  </button>
                </div>
                <div v-else class='order-actions'>
                  <span class='order-meta' style='width:100%'><ShoppingBag :size='12'/> 核对取餐袋（你的单是 <b>{{ order.bagCode }} 号</b>）：</span>
                  <button
                    v-for='code in bagChoices(order)'
                    :key='code'
                    class='phone-mini-btn primary'
                    :disabled='busy'
                    @click='emit("action", { type: "confirm_pickup", orderId: order.id, bagCode: code, x: riderX, z: riderZ })'
                  >
                    拿 {{ code }} 号袋
                  </button>
                </div>
              </template>

              <!-- 到交付点楼栋交接交互 -->
              <template v-else-if='order.status === "picked_up" && distanceToOrderTarget(order).inRange'>
                <template v-if='dropoffEffort(order.floors, order.hasElevator, order.hasLocker).needsStairDecision'>
                  <div class='order-meta' style='color:#9a5400'>
                    {{ order.floors }} 楼无电梯楼梯房（爬楼需 {{ dropoffEffort(order.floors, false, false).staminaCost }} 体力，当前 {{ daily.stamina }}）：
                  </div>
                  <div class='order-actions'>
                    <button
                      v-if='!order.customerTipOffered'
                      class='phone-mini-btn primary'
                      :disabled='busy'
                      @click='emit("action", { type: "dropoff_action", orderId: order.id, mode: "direct_climb", x: riderX, z: riderZ })'
                    >
                      直接爬楼交付
                    </button>
                    <button
                      v-if='order.waitStartedAtMin === undefined'
                      class='phone-mini-btn amber'
                      :disabled='busy'
                      @click='emit("action", { type: "dropoff_action", orderId: order.id, mode: "wait_downstairs", x: riderX, z: riderZ })'
                    >
                      一楼等候联系顾客 (2分)
                    </button>
                    <button
                      v-if='order.customerTipOffered'
                      class='phone-mini-btn amber'
                      :disabled='busy'
                      @click='emit("action", { type: "dropoff_action", orderId: order.id, mode: "accept_tip_climb", x: riderX, z: riderZ })'
                    >
                      接受加价 +¥{{ DELIVERY_CONFIG.stairTipAmount }} 送上楼
                    </button>
                    <button
                      v-if='order.customerRefusedDownstairs'
                      class='phone-mini-btn primary'
                      :disabled='busy'
                      @click='emit("action", { type: "dropoff_action", orderId: order.id, mode: "report_no_show", x: riderX, z: riderZ })'
                    >
                      上报平台免责放门岗
                    </button>
                  </div>
                </template>
                <div v-else class='order-actions'>
                  <button
                    class='phone-mini-btn primary'
                    :disabled='busy'
                    @click='emit("action", { type: "dropoff_action", orderId: order.id, mode: "standard", x: riderX, z: riderZ })'
                  >
                    确认交付（耗 {{ dropoffEffort(order.floors, order.hasElevator, order.hasLocker).staminaCost }} 体力）
                  </button>
                </div>
              </template>
            </div>
          </div>
        </template>

        <!-- Tab 3：回执、评价申诉、罚单与事故 -->
        <template v-else>
          <div class='iphone-body'>
            <div class='order-card'>
              <div class='order-route'>本班实时对账</div>
              <div class='order-meta'>
                配送费 +¥{{ shift.shiftOrderFees }} ｜ 打赏 +¥{{ shift.shiftTips }} ｜ 差评扣款 −¥{{ shift.shiftDeductions }}<br>
                罚单/事故 {{ shift.shiftFinesAndAccidents >= 0 ? `+¥${shift.shiftFinesAndAccidents}` : `−¥${Math.abs(shift.shiftFinesAndAccidents)}` }} ｜
                本班净收 <b>{{ shift.shiftNetIncome >= 0 ? `+¥${shift.shiftNetIncome}` : `−¥${Math.abs(shift.shiftNetIncome)}` }}</b>
              </div>
            </div>

            <div v-for='order in shift.completedOrders' :key='order.id' class='order-card'>
              <div class='order-top'>
                <span class='order-tag' :class='order.reviewStatus === "bad_pending" || order.reviewStatus === "bad_kept" ? "bad" : "good"'>
                  {{ reviewStatusText(order) }}
                </span>
                <span class='order-fee'>
                  {{ order.status === 'delivered' ? `+¥${order.baseFee + order.tipFee}` : '¥0' }}
                </span>
              </div>
              <div class='order-route'>{{ order.pickupName }} → {{ order.dropoffName }}</div>
              <div v-if='order.reviewReason' class='order-meta'>{{ order.reviewReason }}</div>
              <div v-if='order.reviewStatus === "bad_pending"' class='order-actions'>
                <button class='phone-mini-btn' :disabled='busy' @click='emit("action", { type: "review_action", orderId: order.id, decision: "accept" })'>
                  认栽
                </button>
                <button class='phone-mini-btn amber' :disabled='busy' @click='emit("action", { type: "review_action", orderId: order.id, decision: "apologize" })'>
                  电话致歉求撤评 (1分)
                </button>
                <button class='phone-mini-btn primary' :disabled='busy' @click='emit("action", { type: "review_action", orderId: order.id, decision: "appeal" })'>
                  恶意差评上报平台
                </button>
              </div>
            </div>

            <div v-if='shift.policeTickets.length' class='order-card'>
              <div class='order-route'><ShieldAlert :size='13'/> 执勤路口罚单（今日 {{ daily.policeViolationsToday }}/{{ DELIVERY_CONFIG.policeImpoundThreshold }}）</div>
              <div v-for='tk in shift.policeTickets' :key='tk.id' class='order-meta'>
                {{ formatClockMin(slot, tk.atMin) }} · {{ tk.intersectionName }}：{{ tk.reasons.join('、') }}（−¥{{ tk.fine }}{{ tk.impounded ? '，已暂扣用车' : '' }}）
              </div>
            </div>

            <div v-if='shift.accidents.length' class='order-card'>
              <div class='order-route'><AlertTriangle :size='13'/> 本班非致死事故记录</div>
              <div v-for='ac in shift.accidents' :key='ac.id' class='order-meta'>
                {{ formatClockMin(slot, ac.atMin) }} · {{ ac.note }}
              </div>
            </div>

            <div v-if='!shift.completedOrders.length && !shift.policeTickets.length && !shift.accidents.length' class='order-card'>
              <div class='order-meta'><CheckCircle2 :size='13' style='vertical-align:middle'/> 暂无已完结订单或异常记录。</div>
            </div>
          </div>
        </template>

        <div class='iphone-homebar'><span/></div>
      </div>
    </div>
  </div>
</template>
