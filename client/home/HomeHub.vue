<script setup lang='ts'>
import { computed, onMounted, onUnmounted, ref, shallowRef, watch } from 'vue'
import {
  Bell, Bike, Building2, CarFront, CheckCircle2, ChevronRight, Coffee, Flame,
  Keyboard, Moon, Package, Pause, RotateCcw, Shield, ShoppingBag, Sparkles, Sun, Wallet, X,
} from 'lucide-vue-next'
import { DELIVERY_CONFIG } from '../../shared/delivery'
import { jobs, rent, slots, TEMP_DISABLE_PLAY_RESTRICTIONS, week } from '../../shared/game'
import type { Action, Entry, Game } from '../../shared/game'
import {
  defaultPlayerAssets,
  SHOP_CATALOG,
  SHOP_CATEGORY_LABEL,
  shopItemById,
} from '../../shared/shop'
import type { ShopCategory, ShopItem } from '../../shared/shop'
import {
  KEY_BINDING_DEFS,
  KEY_GROUP_LABEL,
  useKeybindings,
} from '../keybindings'
import type { KeyActionId, KeyGroup } from '../keybindings'
import { STEER_PRESETS, useDriveSettings } from '../driveSettings'
import { DRIVER_LICENSE_MAX_POINTS } from '../../shared/taxi'
import heroSunsetUrl from './hero-gz-sunset.png'
import { HomeAtmosphere } from './HomeAtmosphere'
import InboxModal from './InboxModal.vue'
import { useInbox } from './useInbox'
import { useShop } from './useShop'
import './home.css'

const props = defineProps<{
  game: Game
  locked: boolean
  applyGame: (next: Game) => void
}>()

const emit = defineEmits<{
  action: [action: Action]
  pause: []
}>()

type HomePanel = 'none' | 'work' | 'shop' | 'assets' | 'inbox' | 'keys'

const activePanel = ref<HomePanel>('none')
const shopCategory = ref<ShopCategory>('scooter')
const confirmBuyId = ref<string | null>(null)
const assetTab = ref<'summary' | 'garage' | 'ledger'>('summary')
const garageFocus = ref<'scooter' | 'car'>('scooter')

const gameRef = shallowRef<Game | undefined>(props.game)
watch(() => props.game, next => { gameRef.value = next })

const { shopBusy, shopMsg, shopMsgTone, sendShop } = useShop(gameRef, props.applyGame)
const { inboxBusy, inboxMsg, inboxTone, sendInbox } = useInbox(gameRef, props.applyGame)
const inboxMessages = computed(() => props.game.inbox?.messages ?? [])
const unreadInboxCount = computed(() => inboxMessages.value.filter(m => !m.read).length)
const unpaidFineCount = computed(() => inboxMessages.value.filter(m => m.fineMeta?.status === 'unpaid').length)
const unpaidFineTotal = computed(() => inboxMessages.value.reduce((s, m) => s + (m.fineMeta?.status === 'unpaid' ? m.fineMeta.amount : 0), 0))
const { bindings, rebind, resetAll, formatKeyCode } = useKeybindings()
const { settings: driveSettings, setCharacter, setSteerSensitivity, setSteerReturnSpeed, applyPreset, resetDriveSettings } = useDriveSettings()
const driverChoices = [{ id: 'male', label: '男主角' }, { id: 'female', label: '女主角' }] as const
const listeningKey = ref<KeyActionId | null>(null)
const keyNotice = ref('点击任意键帽后按下键盘按键即可重绑，按 Esc 取消；若与现有键位冲突将自动互换。')

const pointerX = ref(0)
const pointerY = ref(0)
const reducedMotion = typeof window !== 'undefined' && window.matchMedia('(prefers-reduced-motion: reduce)').matches

const fxCanvasRef = ref<HTMLCanvasElement>()
let atmosphere: HomeAtmosphere | null = null

const assets = computed(() => props.game.assets ?? defaultPlayerAssets())
const equippedScooter = computed(() => shopItemById(assets.value.equippedScooterId) ?? shopItemById('scooter.basic')!)
const equippedCar = computed(() => shopItemById(assets.value.equippedCarId) ?? shopItemById('car.aion_y')!)
const equippedHouse = computed(() => shopItemById(assets.value.equippedHouseId) ?? shopItemById('house.shipai_201')!)

const ownedItems = computed(() =>
  SHOP_CATALOG.filter(item => assets.value.ownedIds.includes(item.id)),
)
const ownedGears = computed(() => ownedItems.value.filter(item => item.category === 'gear'))
const ownedHouses = computed(() => ownedItems.value.filter(item => item.category === 'house'))
const ownedScooters = computed(() => ownedItems.value.filter(item => item.category === 'scooter'))
const ownedCars = computed(() => ownedItems.value.filter(item => item.category === 'car'))

const shopItemsInTab = computed(() =>
  SHOP_CATALOG.filter(item => item.category === shopCategory.value),
)

const riderBlockedReason = computed(() => {
  if (TEMP_DISABLE_PLAY_RESTRICTIONS) return ''
  if (props.game.riderDaily?.impoundedToday) return '今日因执勤违章 3 次被扣车'
  if (props.game.riderDaily?.suspendedToday) return '今日重伤停工休养中'
  return ''
})

const licensePoints = computed(() => props.game.driverLicense?.points ?? DRIVER_LICENSE_MAX_POINTS)
const taxiSuspendDaysLeft = computed(() => {
  if (TEMP_DISABLE_PLAY_RESTRICTIONS) return 0
  const until = props.game.driverLicense?.suspendedUntilDay ?? null
  if (until === null) return 0
  return Math.max(0, until - props.game.day)
})
const taxiBlockedReason = computed(() =>
  taxiSuspendDaysLeft.value > 0
    ? `驾照 12 分已扣光 · 禁接单剩 ${taxiSuspendDaysLeft.value} 天`
    : '',
)

const rentPercent = computed(() => Math.min(100, Math.round((props.game.cash / rent) * 100)))
const shiftsFull = computed(() => !TEMP_DISABLE_PLAY_RESTRICTIONS && props.game.shifts >= 2)
const closing = computed(() => props.game.day === week.length - 1)
const staminaVal = computed(() => props.game.riderDaily?.stamina ?? DELIVERY_CONFIG.staminaMax)

const keyGroups: KeyGroup[] = ['drive', 'rider', 'system']
const shopCategories: ShopCategory[] = ['scooter', 'car', 'house', 'gear']

function defsByGroup(group: KeyGroup) {
  return KEY_BINDING_DEFS.filter(d => d.group === group)
}

function entryScopeLabel(entry: Entry): string {
  if (entry.kind === 'living' || entry.kind === 'rent') return '日结'
  if (entry.kind === 'fine') return '执勤罚单'
  if (entry.kind === 'accident') return '事故账目'
  if (entry.kind === 'shop_buy') return '商店购置'
  if (entry.kind === 'taxi_order') return '网约车完单'
  if (entry.kind === 'taxi_tip') return '网约车奖励'
  if (entry.kind === 'taxi_penalty') return '网约车罚单'
  if (entry.job) return slots[entry.slot]
  return '日结'
}

function isOwned(item: ShopItem): boolean {
  return assets.value.ownedIds.includes(item.id)
}

function isEquipped(item: ShopItem): boolean {
  return (
    assets.value.equippedScooterId === item.id ||
    assets.value.equippedCarId === item.id ||
    assets.value.equippedHouseId === item.id
  )
}

async function handleBuy(item: ShopItem) {
  if (confirmBuyId.value !== item.id) {
    confirmBuyId.value = item.id
    return
  }
  const ok = await sendShop({ type: 'buy', itemId: item.id })
  if (ok) confirmBuyId.value = null
}

async function handleEquip(item: ShopItem) {
  confirmBuyId.value = null
  if (item.previewFocus) garageFocus.value = item.previewFocus
  await sendShop({ type: 'equip', itemId: item.id })
}

/**
 * 根据当前页面焦点平滑推拉主视觉大片镜头：
 * - 首页：全幅 1.045x + 鼠标微视差；
 * - 我的资产（九号电动车 / 白色网约 SUV）：精准推镜放大对应实车落在右侧可视区，完全避让左侧抽屉。
 */
const stageTrackStyle = computed(() => {
  const px = reducedMotion ? 0 : -pointerX.value * (activePanel.value === 'none' ? 14 : 6)
  const py = reducedMotion ? 0 : -pointerY.value * (activePanel.value === 'none' ? 8 : 4)

  if (activePanel.value === 'assets') {
    if (garageFocus.value === 'car') {
      return {
        transform: `translate3d(calc(-26% + ${px}px), calc(-15% + ${py}px), 0) scale(1.56)`,
        filter: 'brightness(1.04) contrast(1.04)',
      }
    }
    return {
      transform: `translate3d(calc(-4% + ${px}px), calc(-18% + ${py}px), 0) scale(1.48)`,
      filter: 'brightness(1.04) contrast(1.04)',
    }
  }
  if (activePanel.value === 'work' || activePanel.value === 'shop' || activePanel.value === 'inbox') {
    return {
      transform: `translate3d(${px}px, ${py}px, 0) scale(1.09)`,
      filter: 'brightness(0.8) saturate(1.08)',
    }
  }
  if (activePanel.value === 'keys') {
    return {
      transform: `translate3d(${px}px, ${py}px, 0) scale(1.06)`,
      filter: 'brightness(0.74) blur(2px)',
    }
  }
  return {
    transform: `translate3d(${px}px, ${py}px, 0) scale(1.045)`,
    filter: 'brightness(1.0) contrast(1.02)',
  }
})

function openPanel(panel: HomePanel) {
  listeningKey.value = null
  confirmBuyId.value = null
  activePanel.value = panel
}

function closePanel() {
  listeningKey.value = null
  confirmBuyId.value = null
  activePanel.value = 'none'
}

function pickJob(action: Action) {
  if (props.locked) return
  closePanel()
  emit('action', action)
}

function startListening(id: KeyActionId) {
  listeningKey.value = id
  const meta = KEY_BINDING_DEFS.find(d => d.id === id)
  keyNotice.value = `正在等待为「${meta?.label ?? id}」按下新按键（按 Esc 取消）…`
}

function handleResetKeys() {
  listeningKey.value = null
  resetAll()
  resetDriveSettings()
  keyNotice.value = '已全部恢复为默认电脑键位与方向盘灵敏度设置。'
}

function onWindowKeyDown(e: KeyboardEvent) {
  if (props.locked) return
  if (listeningKey.value) {
    e.preventDefault()
    e.stopPropagation()
    if (e.code === 'Escape') {
      listeningKey.value = null
      keyNotice.value = '已取消本次改键。'
      return
    }
    const targetId = listeningKey.value
    const meta = KEY_BINDING_DEFS.find(d => d.id === targetId)
    const { swappedWith } = rebind(targetId, e.code)
    listeningKey.value = null
    keyNotice.value = swappedWith
      ? `已将「${meta?.label}」设为 [${formatKeyCode(e.code)}]，并自动与「${swappedWith}」互换原键位。`
      : `已将「${meta?.label}」设为 [${formatKeyCode(e.code)}]，已自动保存。`
    return
  }
  if (e.code === 'Escape' && activePanel.value !== 'none') {
    closePanel()
  }
}

function onMouseMove(e: MouseEvent) {
  pointerX.value = (e.clientX / Math.max(1, window.innerWidth)) * 2 - 1
  pointerY.value = (e.clientY / Math.max(1, window.innerHeight)) * 2 - 1
}

function onResize() {
  atmosphere?.resize()
}

onMounted(() => {
  if (fxCanvasRef.value) {
    atmosphere = new HomeAtmosphere(fxCanvasRef.value, reducedMotion)
  }
  window.addEventListener('resize', onResize)
  window.addEventListener('mousemove', onMouseMove)
  window.addEventListener('keydown', onWindowKeyDown)
})

onUnmounted(() => {
  atmosphere?.dispose()
  atmosphere = null
  window.removeEventListener('resize', onResize)
  window.removeEventListener('mousemove', onMouseMove)
  window.removeEventListener('keydown', onWindowKeyDown)
})
</script>

<template>
  <section class='home-hub'>
    <!-- 电影主视觉舞台：高清广州落日珠江大片 + 同坐标系实时霓虹氛围 Canvas -->
    <div class='home-stage-viewport'>
      <div class='home-stage-track' :style='stageTrackStyle'>
        <img :src='heroSunsetUrl' alt='' class='home-hero-img' draggable='false'/>
        <canvas ref='fxCanvasRef' class='home-fx-canvas'/>
      </div>
    </div>
    <div class='home-vignette'/>

    <!-- 顶部极简状态栏 -->
    <div class='home-topbar'>
      <div class='home-status-group'>
        <span class='home-chip'>
          <Sun :size='15'/> {{ week[game.day] }} · {{ slots[game.slot] }}
        </span>
        <span class='home-chip'>
          今日班次 {{ game.shifts }}/2
          <span class='shift-dots'>
            <span class='shift-dot' :class='{ used: game.shifts >= 1 }'/>
            <span class='shift-dot' :class='{ used: game.shifts >= 2 }'/>
          </span>
        </span>
        <span class='home-chip'>
          体力 {{ staminaVal }}/{{ DELIVERY_CONFIG.staminaMax }}
        </span>
      </div>

      <div class='home-status-group'>
        <span class='home-chip cash'>
          <Wallet :size='15'/> ¥{{ game.cash }}
        </span>
        <span class='home-chip rent'>
          房租 ¥{{ rent }} · {{ game.cash >= rent ? '已攒够' : `差 ¥${rent - game.cash}` }}
        </span>
        <button class='home-icon-btn' @click='openPanel("inbox")'>
          <Bell :size='14'/> 信息
          <span v-if='unpaidFineCount > 0' style='margin-left:4px;padding:0 6px;border-radius:999px;background:#ef4444;color:#fff;font-size:11px;font-weight:800'>
            {{ unpaidFineCount }}罚单
          </span>
          <span v-else-if='unreadInboxCount > 0' style='margin-left:4px;padding:0 6px;border-radius:999px;background:#38e8d4;color:#06211e;font-size:11px;font-weight:800'>
            {{ unreadInboxCount }}
          </span>
        </button>
        <button class='home-icon-btn' @click='emit("pause")'>
          <Pause :size='14'/> 主菜单
        </button>
      </div>
    </div>

    <!-- 左侧主标题 + 四大核心入口 -->
    <div class='home-hero-col' :class='{ dimmed: activePanel !== "none" }'>
      <div class='home-brand'>
        <div class='home-eyebrow'>GUANGZHOU · ONE LAST ORDER</div>
        <h1 class='home-title'>跑完这单就回家</h1>
        <div class='home-title-rule'/>
        <p class='home-subtitle'>
          珠江暮色与霓虹已亮。跨上电动车或坐进驾驶舱，按单攒钱，买车置业，把日子过稳。
        </p>
      </div>

      <nav class='home-menu' aria-label='首页主菜单'>
        <button class='menu-entry primary' :disabled='locked' @click='openPanel("work")'>
          <div class='menu-entry-main'>
            <Flame :size='23'/>
            <div>
              <div class='menu-entry-title'>开始劳累</div>
              <div class='menu-entry-desc'>
                {{ shiftsFull ? '今日两班已满 · 可回家休息或交租' : '选择今日职业：送外卖 / 开网约车 / 当保安' }}
              </div>
            </div>
          </div>
          <ChevronRight :size='21' class='menu-entry-arrow'/>
        </button>

        <button class='menu-entry shop' :disabled='locked' @click='openPanel("shop")'>
          <div class='menu-entry-main'>
            <ShoppingBag :size='21'/>
            <div>
              <div class='menu-entry-title'>羊城商店</div>
              <div class='menu-entry-desc'>
                购买电动车 / 小汽车 / 买房置业与生活装备
              </div>
            </div>
          </div>
          <ChevronRight :size='19' class='menu-entry-arrow'/>
        </button>

        <button class='menu-entry' :disabled='locked' @click='openPanel("assets")'>
          <div class='menu-entry-main'>
            <Wallet :size='21'/>
            <div>
              <div class='menu-entry-title'>我的资产</div>
              <div class='menu-entry-desc'>
                现金 ¥{{ game.cash }} · 名下 {{ ownedItems.length }} 项资产与收支账本
              </div>
            </div>
          </div>
          <ChevronRight :size='19' class='menu-entry-arrow'/>
        </button>

        <button class='menu-entry' :disabled='locked' @click='openPanel("inbox")'>
          <div class='menu-entry-main'>
            <Bell :size='21' :style='{ color: unpaidFineCount > 0 ? "#f87171" : "#38e8d4" }'/>
            <div>
              <div class='menu-entry-title'>
                信息中心
                <span v-if='unpaidFineCount > 0' style='margin-left:6px;padding:1px 7px;border-radius:999px;background:rgba(239,68,68,.26);color:#fca5a5;font-size:11px;font-weight:800'>
                  待缴 {{ unpaidFineCount }} 笔 · ¥{{ unpaidFineTotal }}
                </span>
                <span v-else-if='unreadInboxCount > 0' style='margin-left:6px;padding:1px 7px;border-radius:999px;background:rgba(56,232,212,.22);color:#5eead4;font-size:11px;font-weight:800'>
                  {{ unreadInboxCount }} 未读
                </span>
              </div>
              <div class='menu-entry-desc'>
                短信公告 · 驾照 {{ licensePoints }}/{{ DRIVER_LICENSE_MAX_POINTS }} 分缴罚 · 12315 发送
              </div>
            </div>
          </div>
          <ChevronRight :size='19' class='menu-entry-arrow'/>
        </button>

        <button class='menu-entry keys' :disabled='locked' @click='openPanel("keys")'>
          <div class='menu-entry-main'>
            <Keyboard :size='21'/>
            <div>
              <div class='menu-entry-title'>按键设置</div>
              <div class='menu-entry-desc'>
                驾驶角色 · 方向盘手感 · 键鼠快捷键
              </div>
            </div>
          </div>
          <ChevronRight :size='19' class='menu-entry-arrow'/>
        </button>
      </nav>
    </div>

    <div v-if='activePanel === "none"' class='home-footer-tag'>
      <Sparkles :size='13' style='color:#ff9e44'/>
      <span>当前住所：{{ equippedHouse.name }}</span>
    </div>

    <!-- 弹窗 4：信息中心（短信 / 公告 / 12123 扣分缴罚 / 12315 发送） -->
    <InboxModal
      v-if='activePanel === "inbox"'
      :game='game'
      :busy='inboxBusy'
      :notice='inboxMsg'
      :notice-tone='inboxTone'
      :send-inbox='sendInbox'
      @close='closePanel'
    />

    <!-- 弹窗 1：开始劳累 → 三职业选择（外卖与网约车均按单计件） -->
    <div v-if='activePanel === "work"' class='home-overlay' @click.self='closePanel'>
      <div class='home-modal' role='dialog' aria-label='选择今日职业'>
        <div class='home-modal-head'>
          <div>
            <h2 style='display:inline'>开始劳累 · 选择本班去向</h2>
            <small>{{ week[game.day] }} {{ slots[game.slot] }} · 今日已跑 {{ game.shifts }}/2 班</small>
          </div>
          <button class='home-icon-btn' @click='closePanel'><X :size='15'/> 关闭</button>
        </div>

        <div class='home-modal-body'>
          <div class='job-grid'>
            <!-- 职业 1：送外卖 -->
            <article class='job-card rider'>
              <div>
                <div class='job-card-head'>
                  <Bike :size='28' style='color:#ff9e44'/>
                  <span class='job-badge'>按单计件 · 开放路网</span>
                </div>
                <h3>{{ jobs.rider.name }}</h3>
                <div class='job-pay'>按单实时结算 + 楼层打赏</div>
                <p class='job-desc'>
                  骑行穿城跑单，通过虚拟 iPhone 接强派与大厅多单，自由走 D 级微巷抄近路，遵守方案 B 戴盔靠右规则。
                </p>
              </div>
              <div>
                <div class='job-meta-list'>
                  <span>• 当前出勤：{{ equippedScooter.name }}</span>
                  <span>• 当前体力：{{ staminaVal }}/{{ DELIVERY_CONFIG.staminaMax }}（6 楼+ 无电梯耗体力）</span>
                  <span>• 今日强派退单额度：{{ game.riderDaily?.forcedCancelsRemaining ?? 3 }}/3 次</span>
                </div>
                <button
                  class='job-go-btn'
                  style='margin-top:14px'
                  :disabled='locked || shiftsFull || !!riderBlockedReason'
                  @click='pickJob("rider")'
                >
                  {{ riderBlockedReason ? riderBlockedReason : shiftsFull ? '今日两班已满' : '跨上电动车 · 去跑外卖' }}
                </button>
              </div>
            </article>

            <!-- 职业 2：开网约车（按单计算） -->
            <article class='job-card taxi'>
              <div>
                <div class='job-card-head'>
                  <CarFront :size='28' style='color:#48e5ff'/>
                  <span class='job-badge'>按单计件 · 3D 珠江驾驶</span>
                </div>
                <h3>{{ jobs.taxi.name }}</h3>
                <div class='job-pay'>按单自由抢单 + 好评服务奖</div>
                <p class='job-desc'>
                  驾驶粤A纯电网约车穿行珠江两岸，在虚拟手机大厅自由抢单与系统听单，支持动能回收、车内互动与逐单结算。
                </p>
              </div>
              <div>
                <div class='job-meta-list'>
                  <span>• 当前出勤：{{ equippedCar.name }}</span>
                  <span>• 驾驶证记分：{{ licensePoints }} / {{ DRIVER_LICENSE_MAX_POINTS }} 分（扣光停运 7 天）</span>
                  <span>• 含真实动态车流、尾号核验与电子眼抓拍</span>
                </div>
                <button
                  class='job-go-btn'
                  style='margin-top:14px'
                  :disabled='locked || shiftsFull || !!taxiBlockedReason'
                  @click='pickJob("taxi")'
                >
                  {{ taxiBlockedReason ? taxiBlockedReason : shiftsFull ? '今日两班已满' : '启动网约车 · 上线听单' }}
                </button>
              </div>
            </article>

            <!-- 职业 3：当保安 -->
            <article class='job-card guard'>
              <div>
                <div class='job-card-head'>
                  <Shield :size='28' style='color:#e879f9'/>
                  <span class='job-badge'>社区门岗 · 稳健保底</span>
                </div>
                <h3>{{ jobs.guard.name }}</h3>
                <div class='job-pay'>¥{{ jobs.guard.gross }} 固定 / 班</div>
                <p class='job-desc'>
                  步行前往社区南门岗接班执勤，整理岗亭红凳并交接班次，不依赖车辆、无赔付风险，稳稳攒房租。
                </p>
              </div>
              <div>
                <div class='job-meta-list'>
                  <span>• 零车辆运营成本，扣车期间也能接班</span>
                  <span>• 红凳位置将持久化影响后续街区剧情</span>
                  <span>• 适合稳住现金流或低体力时段</span>
                </div>
                <button
                  class='job-go-btn'
                  style='margin-top:14px'
                  :disabled='locked || shiftsFull'
                  @click='pickJob("guard")'
                >
                  {{ shiftsFull ? '今日两班已满' : '步行到岗 · 开始当保安' }}
                </button>
              </div>
            </article>
          </div>
        </div>

        <div class='work-footer'>
          <span style='font-size:13px;color:#b4a7ce'>
            {{ shiftsFull ? '今天两班已经跑满，点右侧回家睡觉进入次日（生活费 ¥35）。' : '也可以选择跳过本时段，或提前回家睡觉结束今天。' }}
          </span>
          <div class='work-footer-actions'>
            <button
              v-if='game.slot < 2 && !shiftsFull'
              class='home-icon-btn'
              :disabled='locked'
              @click='pickJob("skip")'
            >
              <Coffee :size='14'/> 歇到{{ slots[game.slot + 1] }}
            </button>
            <button
              class='home-icon-btn'
              :style='shiftsFull ? "border-color:#ff9e44;color:#ffd08a" : ""'
              :disabled='locked'
              @click='pickJob("sleep")'
            >
              <Moon :size='14'/> {{ closing ? '回家交租' : '回家睡觉' }}
            </button>
          </div>
        </div>
      </div>
    </div>

    <!-- 弹窗 2：羊城商店（电动车 / 小汽车 / 买房置业 / 生活装备） -->
    <div v-if='activePanel === "shop"' class='home-overlay' @click.self='closePanel'>
      <div class='home-modal' role='dialog' aria-label='羊城商店'>
        <div class='home-modal-head'>
          <div>
            <h2 style='display:inline'>羊城商店 · 置车、买房与装备</h2>
            <small>所有资产永久保留 · 购买与切换不消耗今日班次</small>
          </div>
          <div style='display:flex;align-items:center;gap:10px'>
            <span class='home-chip cash'><Wallet :size='14'/> 可用现金 ¥{{ game.cash }}</span>
            <button class='home-icon-btn' @click='closePanel'><X :size='15'/> 关闭</button>
          </div>
        </div>

        <div class='shop-tabs'>
          <button
            v-for='cat in shopCategories'
            :key='cat'
            class='shop-tab'
            :class='{ active: shopCategory === cat }'
            @click='shopCategory = cat; confirmBuyId = null'
          >
            <Bike v-if='cat === "scooter"' :size='15'/>
            <CarFront v-else-if='cat === "car"' :size='15'/>
            <Building2 v-else-if='cat === "house"' :size='15'/>
            <Package v-else :size='15'/>
            {{ SHOP_CATEGORY_LABEL[cat] }}
          </button>
        </div>

        <div class='home-modal-body'>
          <div v-if='shopMsg' class='shop-feedback' :class='shopMsgTone'>
            {{ shopMsg }}
          </div>

          <div class='shop-grid'>
            <article
              v-for='item in shopItemsInTab'
              :key='item.id'
              class='shop-card'
              :class='{ equipped: isEquipped(item) }'
            >
              <div>
                <div class='shop-card-top'>
                  <div>
                    <h3>{{ item.name }}</h3>
                    <div class='shop-tagline'>{{ item.tagline }}</div>
                  </div>
                  <div class='shop-price' :class='{ free: item.price === 0 }'>
                    {{ item.price === 0 ? '开局自带' : `¥${item.price.toLocaleString()}` }}
                  </div>
                </div>
                <ul class='shop-highlights' style='margin-top:10px'>
                  <li v-for='(line, idx) in item.highlights' :key='idx'>{{ line }}</li>
                </ul>
              </div>

              <div class='shop-card-actions'>
                <!-- 已拥有 -->
                <template v-if='isOwned(item)'>
                  <span v-if='isEquipped(item)' style='font-size:12px;color:#7eeeff;font-weight:700'>
                    <CheckCircle2 :size='13' style='vertical-align:middle'/>
                    {{ item.category === 'house' ? '当前居住中' : '当前出勤中' }}
                  </span>
                  <span v-else-if='item.category === "gear"' style='font-size:12px;color:#7ef7b4;font-weight:700'>
                    <CheckCircle2 :size='13' style='vertical-align:middle'/> 已拥有 · 随身生效
                  </span>
                  <span v-else style='font-size:12px;color:#c4b5dc'>已存入资产</span>

                  <button
                    v-if='item.category !== "gear" && !isEquipped(item)'
                    class='shop-act-btn equip'
                    :disabled='shopBusy'
                    @click='handleEquip(item)'
                  >
                    {{ item.category === 'house' ? '搬入居住' : '设为出勤车' }}
                  </button>
                </template>

                <!-- 未拥有：二次内联确认购买，杜绝误点 -->
                <template v-else>
                  <span v-if='game.cash < item.price' style='font-size:12px;color:#ff8fa3'>
                    现金还差 ¥{{ (item.price - game.cash).toLocaleString() }}（不支持欠款）
                  </span>
                  <span v-else-if='confirmBuyId === item.id' style='font-size:12px;color:#ffd08a'>
                    购后剩余 ¥{{ (game.cash - item.price).toLocaleString() }}，确认购买？
                  </span>
                  <span v-else style='font-size:12px;color:#7ef7b4'>
                    当前现金足够购置
                  </span>

                  <div style='display:flex;gap:6px'>
                    <button
                      v-if='confirmBuyId === item.id'
                      class='shop-act-btn'
                      :disabled='shopBusy'
                      @click='confirmBuyId = null'
                    >
                      取消
                    </button>
                    <button
                      class='shop-act-btn buy'
                      :disabled='shopBusy || game.cash < item.price'
                      @click='handleBuy(item)'
                    >
                      {{ confirmBuyId === item.id ? '确认付款' : `购买 ¥${item.price.toLocaleString()}` }}
                    </button>
                  </div>
                </template>
              </div>
            </article>
          </div>
        </div>
      </div>
    </div>

    <!-- 弹窗 3：我的资产（左侧毛玻璃抽屉 + 右侧推镜特写主视觉实车） -->
    <div v-if='activePanel === "assets"' class='assets-drawer-wrap'>
      <div class='assets-stage-hint'>
        <span style='font-size:12px;color:#a5f3fc'>实车镜头聚焦：</span>
        <button
          class='home-icon-btn'
          :style='garageFocus === "scooter" ? "border-color:#ff9e44;color:#ffd08a" : ""'
          @click='garageFocus = "scooter"'
        >
          <Bike :size='14'/> 电动车
        </button>
        <button
          class='home-icon-btn'
          :style='garageFocus === "car" ? "border-color:#48e5ff;color:#7eeeff" : ""'
          @click='garageFocus = "car"'
        >
          <CarFront :size='14'/> 网约车
        </button>
      </div>

      <aside class='assets-drawer' role='dialog' aria-label='我的资产'>
        <div class='home-modal-head' style='padding:16px 20px'>
          <h2 style='font-size:19px'>我的资产 · 车库房产与账本</h2>
          <button class='home-icon-btn' @click='closePanel'><X :size='14'/> 返回</button>
        </div>

        <div class='assets-tabs'>
          <button class='assets-tab' :class='{ active: assetTab === "summary" }' @click='assetTab = "summary"'>
            资产总览
          </button>
          <button class='assets-tab' :class='{ active: assetTab === "garage" }' @click='assetTab = "garage"'>
            车库与房产
          </button>
          <button class='assets-tab' :class='{ active: assetTab === "ledger" }' @click='assetTab = "ledger"'>
            收支账本 ({{ game.ledger.length }})
          </button>
        </div>

        <div class='assets-body'>
          <!-- Tab A：资产总览 -->
          <template v-if='assetTab === "summary"'>
            <div class='stat-grid'>
              <div class='stat-box cash'>
                <small>当前可用现金</small>
                <b>¥{{ game.cash }}</b>
              </div>
              <div class='stat-box debt'>
                <small>累计欠款</small>
                <b>¥{{ game.debt }}</b>
              </div>
            </div>

            <div class='rent-progress-card'>
              <div style='display:flex;justify-content:space-between;font-size:13px;font-weight:700'>
                <span>本期房租目标：¥{{ rent }}</span>
                <span style='color:#ffd08a'>{{ rentPercent }}%</span>
              </div>
              <div class='rent-bar-track'>
                <div class='rent-bar-fill' :style='{ width: `${rentPercent}%` }'/>
              </div>
              <div style='margin-top:8px;font-size:12px;color:#d8d0ec'>
                {{ game.cash >= rent ? '当前现金已足够支付本期房租，盈余可去羊城商店升级座驾或攒钱买房。' : `距离本期房租还差 ¥${rent - game.cash}，建议合理安排早午晚两班。` }}
              </div>
            </div>

            <div class='stat-box'>
              <small>当前启用资产</small>
              <div style='font-size:13px;line-height:1.85;color:#d8d0ec'>
                出勤电动车：<b>{{ equippedScooter.name }}</b><br>
                出勤小汽车：<b>{{ equippedCar.name }}</b><br>
                当前住所：<b>{{ equippedHouse.name }}</b><br>
                生活与职业装备：<b>已拥有 {{ ownedGears.length }} 件</b>
              </div>
            </div>

            <div class='stat-box'>
              <small>今日身体与执勤记录</small>
              <div style='font-size:13px;line-height:1.8;color:#d8d0ec'>
                体力值：<b>{{ staminaVal }} / {{ DELIVERY_CONFIG.staminaMax }}</b><br>
                执勤违章：{{ game.riderDaily?.policeViolationsToday ?? 0 }} / {{ DELIVERY_CONFIG.policeImpoundThreshold }} 次{{ game.riderDaily?.impoundedToday ? '（今日已扣车）' : '' }}<br>
                强派退单剩余：{{ game.riderDaily?.forcedCancelsRemaining ?? DELIVERY_CONFIG.dailyForcedCancelLimit }} / {{ DELIVERY_CONFIG.dailyForcedCancelLimit }} 次
              </div>
            </div>
          </template>

          <!-- Tab B：名下车库、房产与装备（真实读取 game.assets，可切换出勤/入住） -->
          <template v-else-if='assetTab === "garage"'>
            <div style='display:flex;justify-content:space-between;align-items:center'>
              <span style='font-size:12px;color:#b4a7ce'>点击名下车辆可联动右侧镜头特写：</span>
              <button class='home-icon-btn' style='padding:5px 12px;font-size:12px;border-color:#ff9e44;color:#ffd08a' @click='openPanel("shop")'>
                <ShoppingBag :size='13'/> 去逛商店
              </button>
            </div>

            <div style='font-size:12px;font-weight:700;color:#ffd08a'>名下电动车 ({{ ownedScooters.length }})</div>
            <div
              v-for='item in ownedScooters'
              :key='item.id'
              class='vehicle-card'
              :class='{ active: isEquipped(item) }'
              @click='garageFocus = "scooter"'
            >
              <div style='display:flex;justify-content:space-between;align-items:center;gap:8px'>
                <b>{{ item.name }}</b>
                <span v-if='isEquipped(item)' class='job-badge'>当前出勤</span>
                <button v-else class='shop-act-btn equip' style='padding:4px 10px;font-size:11px' :disabled='shopBusy' @click.stop='handleEquip(item)'>
                  设为出勤
                </button>
              </div>
              <div style='margin-top:5px;font-size:12px;color:#d8d0ec'>{{ item.tagline }}</div>
            </div>

            <div style='font-size:12px;font-weight:700;color:#7eeeff;margin-top:4px'>名下小汽车 ({{ ownedCars.length }})</div>
            <div
              v-for='item in ownedCars'
              :key='item.id'
              class='vehicle-card'
              :class='{ active: isEquipped(item) }'
              @click='garageFocus = "car"'
            >
              <div style='display:flex;justify-content:space-between;align-items:center;gap:8px'>
                <b>{{ item.name }}</b>
                <span v-if='isEquipped(item)' class='job-badge' style='background:rgba(72,229,255,0.16);color:#7eeeff'>当前出勤</span>
                <button v-else class='shop-act-btn equip' style='padding:4px 10px;font-size:11px' :disabled='shopBusy' @click.stop='handleEquip(item)'>
                  设为出勤
                </button>
              </div>
              <div style='margin-top:5px;font-size:12px;color:#d8d0ec'>{{ item.tagline }}</div>
            </div>

            <div style='font-size:12px;font-weight:700;color:#f0abfc;margin-top:4px'>名下房产 ({{ ownedHouses.length }})</div>
            <div
              v-for='item in ownedHouses'
              :key='item.id'
              class='vehicle-card'
              :class='{ active: isEquipped(item) }'
            >
              <div style='display:flex;justify-content:space-between;align-items:center;gap:8px'>
                <b>{{ item.name }}</b>
                <span v-if='isEquipped(item)' class='job-badge' style='background:rgba(232,121,249,0.2);color:#f0abfc'>当前居住</span>
                <button v-else class='shop-act-btn equip' style='padding:4px 10px;font-size:11px' :disabled='shopBusy' @click.stop='handleEquip(item)'>
                  搬入居住
                </button>
              </div>
              <div style='margin-top:5px;font-size:12px;color:#d8d0ec'>{{ item.tagline }}</div>
            </div>

            <template v-if='ownedGears.length'>
              <div style='font-size:12px;font-weight:700;color:#7ef7b4;margin-top:4px'>已购生活与职业装备 ({{ ownedGears.length }})</div>
              <div v-for='item in ownedGears' :key='item.id' class='vehicle-card' style='cursor:default'>
                <b>{{ item.name }}</b>
                <div style='margin-top:4px;font-size:12px;color:#d8d0ec'>{{ item.tagline }}</div>
              </div>
            </template>
          </template>

          <!-- Tab C：收支账本 -->
          <template v-else>
            <div class='ledger-row'>
              <span>初始起步资金</span>
              <b class='pos'>+¥180</b>
            </div>
            <div v-for='(entry, idx) in [...game.ledger].reverse()' :key='idx' class='ledger-row'>
              <div>
                <div>{{ week[entry.day] }} {{ entryScopeLabel(entry) }} · {{ entry.label }}</div>
                <div v-if='entry.note' style='font-size:11px;color:#b4a7ce;margin-top:2px'>{{ entry.note }}</div>
              </div>
              <b :class='entry.amount >= 0 ? "pos" : "neg"'>
                {{ entry.amount >= 0 ? '+' : '−' }}¥{{ Math.abs(entry.amount) }}
              </b>
            </div>
            <div v-if='game.ledger.length === 0' style='font-size:13px;color:#b4a7ce;text-align:center;padding:24px 0'>
              还没有收支记录，点「开始劳累」赚下第一笔收入吧。
            </div>
          </template>
        </div>
      </aside>
    </div>

    <!-- 弹窗 4：按键设置 -->
    <div v-if='activePanel === "keys"' class='home-overlay' @click.self='closePanel'>
      <div class='home-modal' role='dialog' aria-label='电脑端按键设置'>
        <div class='home-modal-head'>
          <div>
            <h2 style='display:inline'>按键设置 · 驾驶与骑行</h2>
            <small>自动保存至本机浏览器，外卖与驾驶操作即时读取</small>
          </div>
          <button class='home-icon-btn' @click='closePanel'><X :size='15'/> 关闭</button>
        </div>

        <div class='home-modal-body'>
          <div class='home-steer-box'>
            <div class='hsb-head'>
              <div>
                <h3>驾驶角色</h3>
                <small>骑电动车和开网约车时使用同一角色</small>
              </div>
              <div class='hsb-presets' role='group' aria-label='驾驶角色'>
                <button v-for='choice in driverChoices' :key='choice.id' type='button' class='hsb-preset-btn'
                  :class='{ active: driveSettings.character === choice.id }'
                  :aria-pressed='driveSettings.character === choice.id' @click='setCharacter(choice.id)'>
                  {{ choice.label }}
                </button>
              </div>
            </div>
          </div>
          <div class='home-steer-box'>
            <div class='hsb-head'>
              <div>
                <h3>方向盘转向手感设置</h3>
                <small>实时作用于广州 3D 网约车转向灵敏度与松手回正速度，驾驶途中也可随时微调</small>
              </div>
              <div class='hsb-presets'>
                <button
                  v-for='p in STEER_PRESETS'
                  :key='p.label'
                  type='button'
                  class='hsb-preset-btn'
                  :class='{ active: Math.abs(driveSettings.steerSensitivity - p.sens) < 0.06 }'
                  :title='p.desc'
                  @click='applyPreset(p.sens, p.ret)'
                >
                  {{ p.label }}
                </button>
              </div>
            </div>
            <div class='hsb-sliders'>
              <label class='hsb-slider'>
                <span>方向盘灵敏度</span>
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
              <label class='hsb-slider'>
                <span>松手回正速度</span>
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
          </div>

          <div class='keys-notice'>{{ keyNotice }}</div>
          <div class='keys-groups'>
            <div v-for='group in keyGroups' :key='group' class='keys-col'>
              <h3>{{ KEY_GROUP_LABEL[group] }}</h3>
              <div v-for='def in defsByGroup(group)' :key='def.id' class='key-row'>
                <div>
                  <div class='key-label'>{{ def.label }}</div>
                  <div class='key-hint'>{{ def.hint }}</div>
                </div>
                <button
                  class='keycap-btn'
                  :class='{ listening: listeningKey === def.id }'
                  @click='startListening(def.id)'
                >
                  {{ listeningKey === def.id ? '按新键…' : formatKeyCode(bindings[def.id]) }}
                </button>
              </div>
            </div>
          </div>
        </div>

        <div class='work-footer'>
          <span style='font-size:12px;color:#b4a7ce'>提示：驾驶方向仍同时兼容键盘方向键 ↑ ↓ ← →。</span>
          <div class='work-footer-actions'>
            <button class='home-icon-btn' @click='handleResetKeys'>
              <RotateCcw :size='14'/> 恢复默认键位
            </button>
            <button class='home-icon-btn' style='border-color:#48e5ff;color:#7eeeff' @click='closePanel'>
              完成设置
            </button>
          </div>
        </div>
      </div>
    </div>
  </section>
</template>
