<script setup lang='ts'>
import { computed, ref } from 'vue'
import {
  Armchair, ArrowRight, Bike, CarFront, Check, ClipboardCheck,
  Coffee, MessageCircle, Moon, Shield, ShoppingBag, Store, Trees, Undo2,
} from 'lucide-vue-next'
import type { Action, Game, Place } from '../shared/game'
import { jobs, living, rent, slots, TEMP_DISABLE_PLAY_RESTRICTIONS, week } from '../shared/game'
import scene from './south-gate.svg?raw'

const props = defineProps<{ game: Game; locked: boolean }>()
const emit = defineEmits<{ action: [action: Action]; restart: [] }>()
const roles = { taxi: CarFront, rider: Bike, guard: Shield }
const phase = computed(() => props.game.phase)
const last = computed(() => props.game.ledger.at(-1))
const choice = ref<Place>()
const spot = computed(() => choice.value ?? props.game.stool)
const wrongBag = ref(false)
const hours = ['08', '12', '18']
const closing = computed(() => props.game.day === week.length - 1)
const panel = computed(() => {
  const time = hours[props.game.slot]
  switch (phase.value) {
    case 'door': return [`林姐的留言 · ${time}:16`, '娃刚睡，放南门红凳上，别打电话。']
    case 'shelf': return [`林姐 · ${time}:18`, '那就放蓝雨棚底下，架子最上面。']
    case 'wait': return [`方姨 · ${time}:20`, '车来了！小伙子，凳子让给你啦。']
    case 'kitchen': return ['小满面馆 · 取餐号 27', wrongBag.value ? '这份是隔壁桌的，你的是 27 号。' : '两袋都是汤面，别拿错喽。']
    case 'patrol': return ['老何 · 交班前', choice.value ? '给它定在这儿，以后都好找。' : '这凳子一天走八百米，给它安个家吧。']
    default: return []
  }
})
</script>

<template>
  <!-- 仅插入随项目打包的本地原画；界面和动态文本不拼进 SVG。 -->
  <div class='gate' :class='[phase, { awning: spot === "south_gate.awning" }]' v-html='scene'/>
  <section v-if='phase === "home"' class='strip work'>
    <div class='speech'>
      <small>周日房租 ¥{{ rent }} · {{ game.cash >= rent ? '租金已够' : `还差 ¥${rent - game.cash}` }}</small>
      <h2>{{ game.shifts === 2 ? '两班都跑完了，歇歇吧。' : game.shifts ? '再上一班吗？' : '今天，干点什么？' }}</h2>
    </div>
    <div v-if='TEMP_DISABLE_PLAY_RESTRICTIONS || game.shifts < 2' class='roles'>
      <button
        v-for='(icon, job) in roles'
        :key='job'
        :disabled='locked || (!TEMP_DISABLE_PLAY_RESTRICTIONS && ((job === "rider" && (game.riderDaily?.impoundedToday || game.riderDaily?.suspendedToday)) || (job === "taxi" && game.driverLicense?.suspendedUntilDay !== null && game.driverLicense?.suspendedUntilDay !== undefined && game.day < game.driverLicense.suspendedUntilDay)))'
        @click='emit("action", job)'
      >
        <component :is='icon' :size='28'/>
        <span>
          {{ jobs[job].name }}
          <small v-if='job === "rider" && game.riderDaily?.impoundedToday'>今日已扣车</small>
          <small v-else-if='job === "rider" && game.riderDaily?.suspendedToday'>今日重伤停工</small>
          <small v-else-if='job === "rider"'>多单计件 · 广州路网</small>
          <small v-else-if='job === "taxi" && game.driverLicense?.suspendedUntilDay !== null && game.driverLicense?.suspendedUntilDay !== undefined && game.day < game.driverLicense.suspendedUntilDay'>
            驾照 12 分扣光 · 禁接单剩 {{ game.driverLicense.suspendedUntilDay - game.day }} 天
          </small>
          <small v-else-if='job === "taxi"'>驾照 {{ game.driverLicense?.points ?? 12 }}/12 分 · 按单计件</small>
          <small v-else>¥{{ jobs[job].gross - jobs[job].cost }}{{ jobs[job].bonus ? ` 至 ${jobs[job].gross - jobs[job].cost + jobs[job].bonus}` : ' 固定' }}</small>
        </span>
      </button>
    </div>
    <div class='rest'>
      <button v-if='game.slot < 2 && game.shifts < 2' :disabled='locked' @click='emit("action", "skip")'><Coffee :size='18'/>歇到{{ slots[game.slot + 1] }}</button>
      <button :disabled='locked' @click='emit("action", "sleep")'><Moon :size='18'/>{{ closing ? '回家交租' : '回家睡觉' }}</button>
    </div>
  </section>
  <section v-else-if='phase === "receipt" && game.lastReceipt' class='strip ticket'>
    <div class='speech'>
      <template v-if='game.lastReceipt.job === "taxi"'>
        <small>
          开网约车<template v-if='game.lastReceipt.carLabel'> · {{ game.lastReceipt.carLabel }}</template>
          · 完成 {{ game.lastReceipt.deliveredCount }} 单
          <template v-if='game.lastReceipt.goodRatePct !== undefined'> · 好评率 {{ game.lastReceipt.goodRatePct }}%</template>
          · 本班净收 {{ game.lastReceipt.netIncome >= 0 ? `+¥${game.lastReceipt.netIncome}` : `−¥${Math.abs(game.lastReceipt.netIncome)}` }}
        </small>
        <h2>{{ game.lastReceipt.note }}</h2>
        <p>
          车费总额 ¥{{ game.lastReceipt.orderFees }}
          <template v-if='(game.lastReceipt.platformFee ?? game.lastReceipt.deductions) > 0'>
            　平台抽成 −¥{{ game.lastReceipt.platformFee ?? game.lastReceipt.deductions }}
          </template>
          <template v-else>　自有车免抽成</template>
          　奖赏/服务奖 ¥{{ game.lastReceipt.tips }}
          <template v-if='game.lastReceipt.finesAndAccidents !== 0'>
            　路况奖惩 {{ game.lastReceipt.finesAndAccidents > 0 ? `+¥${game.lastReceipt.finesAndAccidents}` : `−¥${Math.abs(game.lastReceipt.finesAndAccidents)}` }}
          </template>
        </p>
      </template>
      <template v-else>
        <small>送外卖 · 完成 {{ game.lastReceipt.deliveredCount }} 单 · 本班净收 {{ game.lastReceipt.netIncome >= 0 ? `+¥${game.lastReceipt.netIncome}` : `−¥${Math.abs(game.lastReceipt.netIncome)}` }}</small>
        <h2>{{ game.lastReceipt.note }}</h2>
        <p>
          配送费 ¥{{ game.lastReceipt.orderFees }}　打赏 ¥{{ game.lastReceipt.tips }}　差评扣款 ¥{{ game.lastReceipt.deductions }}
          <template v-if='game.lastReceipt.finesAndAccidents !== 0'>
            　罚单/事故 {{ game.lastReceipt.finesAndAccidents > 0 ? `+¥${game.lastReceipt.finesAndAccidents}` : `−¥${Math.abs(game.lastReceipt.finesAndAccidents)}` }}
          </template>
        </p>
      </template>
    </div>
    <button class='primary' :disabled='locked' @click='emit("action", "next")'>{{ game.slot < 2 && !game.riderDaily?.suspendedToday ? '收下小票' : closing ? '收工交租' : '收工回家' }}<ArrowRight/></button>
  </section>
  <section v-else-if='phase === "receipt" && last?.job' class='strip ticket'>
    <div class='speech'>
      <small>{{ last.label }} · 本班收入 +¥{{ last.amount }}</small>
      <h2>{{ last.note }}</h2>
      <p>班薪 ¥{{ jobs[last.job].gross }}　成本 ¥{{ jobs[last.job].cost }}　奖励 ¥{{ last.amount + jobs[last.job].cost - jobs[last.job].gross }}</p>
    </div>
    <button class='primary' :disabled='locked' @click='emit("action", "next")'>{{ game.slot < 2 ? '收下小票' : closing ? '收工交租' : '收工回家' }}<ArrowRight/></button>
  </section>
  <section v-else-if='phase === "end"' class='strip ticket'>
    <div class='speech'>
      <small>榆川的第一周 · 回家了</small>
      <h2>{{ game.debt ? `还欠 ¥${game.debt}，房东答应再宽限几天。` : `房租交上了，兜里还有 ¥${game.cash}。` }}</h2>
      <p>本周生活费 ¥{{ week.length * living }}　房租 ¥{{ rent }}</p>
    </div>
    <button class='primary' @click='emit("restart")'><Undo2/>再过一周</button>
  </section>
  <section v-else class='strip story'>
    <div class='speech' aria-live='polite'>
      <small>{{ panel[0] }}</small><h2>{{ panel[1] }}</h2>
      <p v-if='phase === "door"'>方姨正坐在{{ spot === 'south_gate.tree' ? '榕树' : '雨棚' }}下的红凳上。最晚 {{ hours[game.slot] }}:20 送达。</p>
    </div>
    <div class='actions' :inert='locked'>
      <template v-if='phase === "kitchen"'>
        <button @click='wrongBag = true'><ShoppingBag/>21 号</button>
        <button @click='emit("action", "collect")'><ShoppingBag/>27 号</button>
      </template>
      <template v-else-if='phase === "door"'>
        <button class='primary' @click='emit("action", "message")'><MessageCircle/>发消息 · 2 分</button>
        <button @click='emit("action", "stay")'><Armchair/>陪方姨等 · 4 分</button>
      </template>
      <button v-else-if='phase === "shelf" || phase === "wait"' class='primary' @click='emit("action", "deliver")'>
        <Check/>{{ phase === 'shelf' ? '放到上层' : '擦凳放餐' }} · 1 分
      </button>
      <template v-else-if='phase === "patrol"'>
        <button :aria-pressed='choice === "south_gate.tree"' @click='choice = "south_gate.tree"'><Trees/>树下</button>
        <button :aria-pressed='choice === "south_gate.awning"' @click='choice = "south_gate.awning"'><Store/>雨棚</button>
        <button class='primary' :disabled='!choice || locked' @click='choice && emit("action", choice)'><ClipboardCheck/>交班</button>
      </template>
    </div>
  </section>
</template>
