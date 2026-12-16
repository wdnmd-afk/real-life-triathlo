<script setup lang='ts'>
import { computed, nextTick, onMounted, ref } from 'vue'
import { BookOpen, Home, Menu, Pause, Play, RefreshCw, Sun, Wallet, X } from 'lucide-vue-next'
import { slots, week } from '../shared/game'
import type { Entry } from '../shared/game'
import { useGame } from './useGame'
import Gate from './Gate.vue'
import Road from './Road.vue'
import GuangzhouDrive from './drive3d/GuangzhouDrive.vue'
import RiderWorkspace from './delivery/RiderWorkspace.vue'
import HomeHub from './home/HomeHub.vue'

const { game, busy, error, send, applyGame } = useGame()
const drive = computed(() => {
  const stage = game.value?.phase
  return stage === 'ride' ? stage : null
})
const taxiMode = computed(() => game.value?.phase === 'taxi' && !!game.value?.taxi)
const deliveryMode = computed(() => game.value?.phase === 'delivery' && !!game.value?.delivery)
const homeMode = computed(() => game.value?.phase === 'home')
const fullscreen = computed(() => taxiMode.value || deliveryMode.value || homeMode.value)

function entryScopeLabel(entry: Entry): string {
  if (entry.kind === 'living' || entry.kind === 'rent') return '日结'
  if (entry.kind === 'fine') return '执勤罚单'
  if (entry.kind === 'accident') return '事故账目'
  if (entry.kind === 'shop_buy') return '商店购置'
  if (entry.kind === 'taxi_order') return '网约车完单'
  if (entry.kind === 'taxi_tip') return '网约车奖励'
  if (entry.kind === 'taxi_penalty') return '网约车赔付'
  if (entry.job) return slots[entry.slot]
  return '日结'
}
const modal = ref<HTMLDialogElement>()
const panel = ref<'pause' | 'ledger' | 'restart' | 'return_home'>()
const locked = computed(() => busy.value || !!panel.value || !!error.value)
const canReturnHome = computed(() => !!game.value && game.value.phase !== 'home' && game.value.phase !== 'end')
async function open(view: 'pause' | 'ledger' | 'restart' | 'return_home') {
  panel.value = view
  await nextTick()
  if (!modal.value?.open) modal.value?.showModal()
}
function close() {
  modal.value?.close()
  panel.value = undefined
}
function restart() {
  close()
  send('reset')
}
function confirmReturnHome() {
  close()
  send('return_home')
}
onMounted(() => send())
</script>

<template>
  <main v-if='game' class='play' :class='{ driving: drive, "gz-fullscreen": fullscreen }'>
    <header v-if='!fullscreen'>
      <div class='date'><Sun :size='21'/>{{ week[game.day] }} · {{ slots[game.slot] }}</div>
      <button title='收支账本' aria-label='收支账本' @click='open("ledger")'><Wallet :size='21'/>¥{{ game.cash }}<BookOpen :size='17'/></button>
      <h1 v-if='!drive'>跑完这单就回家</h1>
      <button class='pause' title='暂停' aria-label='暂停' @click='open("pause")'><Pause fill='currentColor'/></button>
    </header>
    <!-- 网约车与外卖均以 shiftId 保持同班连续视口，不因存档 version 变化重挂组件。 -->
    <GuangzhouDrive v-if='taxiMode && game.taxi' :key='game.taxi.shiftId'
      :game='game' :locked='locked' :apply-game='applyGame'
      @ledger='open("ledger")' @pause='open("pause")'/>
    <RiderWorkspace v-else-if='deliveryMode && game.delivery' :key='game.delivery.shiftId'
      :game='game' :locked='locked' :apply-game='applyGame'
      @ledger='open("ledger")' @pause='open("pause")'/>
    <HomeHub v-else-if='homeMode' :game='game' :locked='locked' :apply-game='applyGame'
      @action='send' @pause='open("pause")'/>
    <Road v-else-if='drive' :key='`${drive}:${game.version}`' :stage='drive' :slot='game.slot' :stool='game.stool' :locked='locked' @action='send'/>
    <Gate v-else :key='game.version' :game='game' :locked='locked' @action='send' @restart='open("restart")'/>
    <!-- 非全屏模式（如保安门岗、小票、旧2D路段）同样在右下角提供统一主菜单入口，确保随时可返回大厅 -->
    <button
      v-if='!fullscreen && canReturnHome'
      class='corner-menu-fab'
      title='主菜单（可返回大厅）'
      aria-label='主菜单'
      @click='open("pause")'
    >
      <Menu :size='16'/> 主菜单
    </button>
    <dialog ref='modal' class='gz-menu-dialog' aria-labelledby='modal-title' @cancel.prevent='close'>
      <div class='gz-dialog-accent'/>
      <div class='gz-dialog-head'>
        <h2 id='modal-title'>
          {{ panel === 'ledger' ? '收支账本' : panel === 'return_home' ? '返回大厅' : panel === 'restart' ? '重新开始人生' : '主菜单' }}
        </h2>
        <button class='gz-dialog-close' title='关闭' aria-label='关闭' @click='close'><X :size='16'/></button>
      </div>

      <template v-if='panel === "ledger"'>
        <div class='gz-ledger-list'>
          <div class='gz-ledger-item'>
            <span>初始起步资金</span>
            <b class='pos'>+¥180</b>
          </div>
          <div v-for='(entry, i) in [...game.ledger].reverse()' :key='i' class='gz-ledger-item'>
            <div>
              <div>{{ week[entry.day] }} {{ entryScopeLabel(entry) }} · {{ entry.label }}</div>
              <small v-if='entry.note'>{{ entry.note }}</small>
            </div>
            <b :class='entry.amount >= 0 ? "pos" : "neg"'>{{ entry.amount >= 0 ? '+' : '−' }}¥{{ Math.abs(entry.amount) }}</b>
          </div>
        </div>
        <div class='gz-ledger-foot'>
          <span>可用现金 <b class='pos'>¥{{ game.cash }}</b></span>
          <span>累计欠款 <b class='neg'>¥{{ game.debt }}</b></span>
        </div>
        <div class='gz-dialog-actions'>
          <button class='gz-menu-btn ghost' @click='open("pause")'>返回主菜单</button>
        </div>
      </template>

      <template v-else-if='panel === "return_home"'>
        <p class='gz-dialog-desc'>
          {{ game.phase === 'delivery' && game.delivery?.activeOrders.length
            ? `当前还有 ${game.delivery.activeOrders.length} 笔未送完外卖订单，返回大厅将结束本次行程，已入账的现金、资产与今日记录都会保留。`
            : game.phase === 'taxi' && game.taxi?.currentOrder
              ? `当前还有乘客「${game.taxi.currentOrder.passengerName}」的在途行程，返回大厅将结束本次出车，已入账的车费、资产与今日记录都会保留。`
              : '将离开当前工作场景返回羊城主大厅，已入账的现金、车辆房产和今日进度均会完整保留。' }}
        </p>
        <div class='gz-dialog-actions'>
          <button class='gz-menu-btn cyan' :disabled='busy' @click='confirmReturnHome'><Home :size='17'/> 确认返回大厅</button>
          <button class='gz-menu-btn ghost' @click='open("pause")'>留在这里</button>
        </div>
      </template>

      <template v-else-if='panel === "restart"'>
        <p class='gz-dialog-desc'>
          此操作会清空当前全部现金、车辆、房产、装备与账单记录，从 ¥180 重新开始，不可撤销。
        </p>
        <div class='gz-dialog-actions'>
          <button class='gz-menu-btn danger' :disabled='busy' @click='restart'><RefreshCw :size='16'/> 确认清空并重开</button>
          <button class='gz-menu-btn ghost' @click='open("pause")'>取消，保留进度</button>
        </div>
      </template>

      <template v-else>
        <p class='gz-dialog-sub'>
          {{ week[game.day] }} · {{ slots[game.slot] }}　｜　现金 ¥{{ game.cash }}
        </p>
        <div class='gz-dialog-actions'>
          <button class='gz-menu-btn primary' @click='close'><Play :size='17'/> 继续游戏</button>
          <button v-if='canReturnHome' class='gz-menu-btn cyan' :disabled='busy' @click='open("return_home")'><Home :size='17'/> 返回大厅</button>
          <button class='gz-menu-btn ghost' @click='open("ledger")'><BookOpen :size='17'/> 收支账本</button>
        </div>
        <div class='gz-dialog-divider'/>
        <button class='gz-menu-subtle-danger' @click='open("restart")'><RefreshCw :size='13'/> 清空存档 · 重新开始人生</button>
      </template>
    </dialog>
  </main>
  <div v-if='error || !game' class='notice' role='alert'>
    {{ error || '正在回到榆川…' }}
    <button v-if='error' @click='send()'><RefreshCw/>读取进度</button>
  </div>
</template>
