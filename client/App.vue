<script setup lang='ts'>
import { computed, nextTick, onMounted, ref } from 'vue'
import { BookOpen, Pause, Play, RefreshCw, Sun, Wallet, X } from 'lucide-vue-next'
import { slots, week } from '../shared/game'
import { useGame } from './useGame'
import Gate from './Gate.vue'
import Road from './Road.vue'

const { game, busy, error, send } = useGame()
const drive = computed(() => {
  const stage = game.value?.phase
  return stage === 'pickup' || stage === 'hospital' || stage === 'ride' ? stage : null
})
const modal = ref<HTMLDialogElement>()
const panel = ref<'pause' | 'ledger' | 'restart'>()
const locked = computed(() => busy.value || !!panel.value || !!error.value)
async function open(view: 'pause' | 'ledger' | 'restart') {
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
onMounted(() => send())
</script>

<template>
  <main v-if='game' class='play' :class='{ driving: drive }'>
    <header>
      <div class='date'><Sun :size='21'/>{{ week[game.day] }} · {{ slots[game.slot] }}</div>
      <button title='收支账本' aria-label='收支账本' @click='open("ledger")'><Wallet :size='21'/>¥{{ game.cash }}<BookOpen :size='17'/></button>
      <h1 v-if='!drive'>跑完这单就回家</h1>
      <button class='pause' title='暂停' aria-label='暂停' @click='open("pause")'><Pause fill='currentColor'/></button>
    </header>
    <!-- 跨标签页读回的另一单可能处于同一阶段；只在存档版本变化时重建驾驶状态。 -->
    <Road v-if='drive' :key='`${drive}:${game.version}`' :stage='drive' :slot='game.slot' :stool='game.stool' :locked='locked' @action='send'/>
    <Gate v-else :key='game.version' :game='game' :locked='locked' @action='send' @restart='open("restart")'/>
    <dialog ref='modal' aria-labelledby='modal-title' @cancel.prevent='close'>
      <button class='dismiss' title='关闭' aria-label='关闭' @click='close'><X/></button>
      <template v-if='panel === "ledger"'>
        <h2 id='modal-title'>这一周的账</h2>
        <div class='row'><span>来榆川时</span><b>¥180</b></div>
        <div v-for='(entry, i) in game.ledger' :key='i' class='row'>
          <span>{{ week[entry.day] }} {{ entry.job ? slots[entry.slot] : '日结' }} · {{ entry.label }}</span>
          <b>{{ entry.amount > 0 ? '+' : '−' }}¥{{ Math.abs(entry.amount) }}</b>
        </div>
        <div class='row total'><span>现金 ¥{{ game.cash }}</span><span>欠款 ¥{{ game.debt }}</span></div>
      </template>
      <template v-else-if='panel === "restart"'>
        <h2 id='modal-title'>重过第一周？</h2>
        <p>本周的账单和进度会被清空，重新从 180 元开始。</p>
        <button class='primary' :disabled='busy' @click='restart'><RefreshCw/>确认重开</button>
        <button @click='close'>保留进度</button>
      </template>
      <template v-else>
        <h2 id='modal-title'>歇口气</h2>
        <button class='primary' @click='close'><Play/>继续</button>
        <button @click='open("ledger")'><BookOpen/>收支账本</button>
        <button @click='open("restart")'><RefreshCw/>重新开始</button>
      </template>
    </dialog>
  </main>
  <div v-if='error || !game' class='notice' role='alert'>
    {{ error || '正在回到榆川…' }}
    <button v-if='error' @click='send()'><RefreshCw/>读取进度</button>
  </div>
</template>
