<script setup lang='ts'>
import { computed, ref } from 'vue'
import {
  AlertTriangle,
  Bell,
  CheckCheck,
  CheckCircle2,
  CreditCard,
  Megaphone,
  MessageSquare,
  Send,
  ShieldAlert,
  X,
} from 'lucide-vue-next'
import { slots, week } from '../../shared/game'
import type { Game } from '../../shared/game'
import { COMPLAINT_TARGET_LABEL } from '../../shared/inbox'
import type { ComplaintTargetKind, InboxAction, InboxMessage } from '../../shared/inbox'
import { DRIVER_LICENSE_MAX_POINTS } from '../../shared/taxi'

const props = defineProps<{
  game: Game
  busy: boolean
  notice: string
  noticeTone: 'ok' | 'warn' | 'error'
  sendInbox: (action: InboxAction) => Promise<boolean>
}>()

const emit = defineEmits<{ close: [] }>()

type InboxTab = 'all' | 'traffic' | 'sms_notice' | '12315'

const tab = ref<InboxTab>('all')
const confirmPayId = ref<string | null>(null)
const confirmPayAll = ref(false)

// 12315 表单状态
const complaintTarget = ref<ComplaintTargetKind>('traffic_appeal')
const complaintTitle = ref('')
const complaintContent = ref('')
const relatedMessageId = ref('')

const messages = computed<InboxMessage[]>(() => props.game.inbox?.messages ?? [])
const licensePoints = computed(() => props.game.driverLicense?.points ?? DRIVER_LICENSE_MAX_POINTS)
const unpaidFines = computed(() => messages.value.filter(m => m.fineMeta?.status === 'unpaid'))
const unpaidTotal = computed(() => unpaidFines.value.reduce((s, m) => s + (m.fineMeta?.amount ?? 0), 0))
const unreadCount = computed(() => messages.value.filter(m => !m.read).length)
const complaintsToday = computed(() => props.game.inbox?.complaintsToday ?? 0)

const filteredMessages = computed(() => {
  if (tab.value === 'traffic') return messages.value.filter(m => m.category === 'traffic')
  if (tab.value === 'sms_notice') return messages.value.filter(m => m.category === 'sms' || m.category === 'notice')
  if (tab.value === '12315') return messages.value.filter(m => m.category === '12315')
  return messages.value
})

const complaintTargets: ComplaintTargetKind[] = [
  'traffic_appeal',
  'platform_fee',
  'shop_delay',
  'landlord_rent',
]

function categoryLabel(cat: InboxMessage['category']) {
  if (cat === 'traffic') return '12123 交警'
  if (cat === 'notice') return '官方公告'
  if (cat === '12315') return '12315 回执'
  return '短信'
}

async function handleMarkRead(msg: InboxMessage) {
  if (msg.read || props.busy) return
  await props.sendInbox({ type: 'mark_read', messageId: msg.id })
}

async function handleMarkAllRead() {
  if (unreadCount.value === 0 || props.busy) return
  await props.sendInbox({ type: 'mark_all_read' })
}

async function handlePayFine(msg: InboxMessage) {
  if (confirmPayId.value !== msg.id) {
    confirmPayId.value = msg.id
    confirmPayAll.value = false
    return
  }
  const ok = await props.sendInbox({ type: 'pay_fine', messageId: msg.id })
  if (ok) confirmPayId.value = null
}

async function handlePayAll() {
  if (!confirmPayAll.value) {
    confirmPayAll.value = true
    confirmPayId.value = null
    return
  }
  const ok = await props.sendInbox({ type: 'pay_all_fines' })
  if (ok) confirmPayAll.value = false
}

function jumpAppeal12315(msg: InboxMessage) {
  complaintTarget.value = 'traffic_appeal'
  relatedMessageId.value = msg.id
  complaintTitle.value = `申诉复核：${msg.fineMeta?.roadName ?? '电子眼'}违章罚款`
  complaintContent.value = `我在「${msg.fineMeta?.roadName ?? '该路段'}」通行时遇路面施工/视线受阻，申请 12315 转交复核并酌情减免 ¥${msg.fineMeta?.amount ?? 0} 罚款。`
  tab.value = '12315'
}

function fillQuickTemplate(target: ComplaintTargetKind) {
  complaintTarget.value = target
  if (target === 'traffic_appeal') {
    const first = unpaidFines.value[0]
    relatedMessageId.value = first?.id ?? ''
    complaintTitle.value = first ? `复核申诉：${first.fineMeta?.roadName}电子监控罚单` : '交通违章电子监控复核申请'
    complaintContent.value = first
      ? `关于「${first.fineMeta?.roadName}」¥${first.fineMeta?.amount} 罚单，当时避让突发障碍物导致压线/缓停，恳请核查减免罚款。`
      : '申请复核近期主干道电子监控抓拍记录，路面标线受施工影响。'
  } else if (target === 'platform_fee') {
    relatedMessageId.value = ''
    complaintTitle.value = '反馈平台异常扣款与抽成过高'
    complaintContent.value = '近期高峰期跑单遇到不合理判定扣款与高额服务费，申请 12315 介入督促平台核查补贴。'
  } else if (target === 'shop_delay') {
    relatedMessageId.value = ''
    complaintTitle.value = '反映餐饮商家虚假点出餐导致卡单超时'
    complaintContent.value = '商家未做好餐品却提前点击出餐，导致骑手被迫干等并承担超时风险，请求规范出餐秩序。'
  } else {
    relatedMessageId.value = ''
    complaintTitle.value = '反映城中村出租屋违规加收水电费'
    complaintContent.value = '石牌东片区部分自建房水电单价高于市政指导标准，申请社区与市场监管部门核查。'
  }
}

async function submit12315() {
  const ok = await props.sendInbox({
    type: 'send_12315',
    target: complaintTarget.value,
    title: complaintTitle.value,
    content: complaintContent.value,
    relatedMessageId: relatedMessageId.value || undefined,
  })
  if (ok) {
    complaintTitle.value = ''
    complaintContent.value = ''
    relatedMessageId.value = ''
  }
}
</script>

<template>
  <div class='home-overlay' @click.self='emit("close")'>
    <div class='home-modal inbox-modal' role='dialog' aria-label='信息中心'>
      <div class='home-modal-head'>
        <div class='inbox-head-left'>
          <h2><Bell :size='18' style='color:#38e8d4'/> 信息中心 · 短信 / 公告 / 12123 / 12315</h2>
          <small>
            现金 ¥{{ game.cash }} · 驾驶证 {{ licensePoints }}/{{ DRIVER_LICENSE_MAX_POINTS }} 分
            <template v-if='unpaidFines.length'>
              · <b class='inbox-warn-text'>待缴罚款 {{ unpaidFines.length }} 笔（共 ¥{{ unpaidTotal }}）</b>
            </template>
          </small>
        </div>
        <div class='inbox-head-right'>
          <button v-if='unreadCount > 0' type='button' class='home-icon-btn' :disabled='busy' @click='handleMarkAllRead'>
            <CheckCheck :size='14'/> 全部已读 ({{ unreadCount }})
          </button>
          <button type='button' class='home-icon-btn' @click='emit("close")'><X :size='15'/> 关闭</button>
        </div>
      </div>

      <!-- 分类 Tab 栏 -->
      <div class='inbox-tabs'>
        <button type='button' class='inbox-tab' :class='{ active: tab === "all" }' @click='tab = "all"'>
          全部消息 <span>{{ messages.length }}</span>
        </button>
        <button type='button' class='inbox-tab' :class='{ active: tab === "traffic" }' @click='tab = "traffic"'>
          <ShieldAlert :size='14'/> 扣分与罚款
          <span :class='{ danger: unpaidFines.length > 0 }'>{{ unpaidFines.length > 0 ? `${unpaidFines.length} 待缴` : '已清' }}</span>
        </button>
        <button type='button' class='inbox-tab' :class='{ active: tab === "sms_notice" }' @click='tab = "sms_notice"'>
          <Megaphone :size='14'/> 短信与公告
        </button>
        <button type='button' class='inbox-tab accent' :class='{ active: tab === "12315" }' @click='tab = "12315"'>
          <Send :size='14'/> 12315 发送
        </button>
      </div>

      <!-- 服务端反馈横幅 -->
      <div v-if='notice' class='inbox-feedback' :class='noticeTone'>
        {{ notice }}
      </div>

      <div class='home-modal-body inbox-body'>
        <!-- 驾照扣分与待缴罚单总览条（在「全部」与「扣分与罚款」页显示） -->
        <div v-if='tab === "all" || tab === "traffic"' class='inbox-license-banner'>
          <div class='ilb-left'>
            <div class='ilb-score' :class='{ danger: licensePoints <= 3, warn: licensePoints > 3 && licensePoints <= 6 }'>
              <b>{{ licensePoints }}</b>
              <small>/ {{ DRIVER_LICENSE_MAX_POINTS }} 分</small>
            </div>
            <div>
              <strong>粤A 驾驶证计分状态与 12123 罚单</strong>
              <p v-if='unpaidFines.length'>
                当前有 <b>{{ unpaidFines.length }}</b> 笔电子监控罚款未缴纳，合计 <b>¥{{ unpaidTotal }}</b>，请核对后确认缴纳或向 12315 申诉复核。
              </p>
              <p v-else>
                当前无待缴交通罚款，继续保持安全文明驾驶！
              </p>
            </div>
          </div>
          <div v-if='unpaidFines.length' class='ilb-actions'>
            <button
              type='button'
              class='inbox-pay-all-btn'
              :class='{ confirm: confirmPayAll }'
              :disabled='busy'
              @click='handlePayAll'
            >
              <CreditCard :size='14'/>
              {{ confirmPayAll ? `确认扣款 ¥${unpaidTotal}？` : `一键缴清 ¥${unpaidTotal}` }}
            </button>
          </div>
        </div>

        <!-- 12315 发送表单区 -->
        <section v-if='tab === "12315"' class='c12315-box'>
          <div class='c12315-head'>
            <div>
              <h3>全国 12315 广州维权 / 申诉发送平台</h3>
              <p>可就交通电子眼误拍、平台不合理抽成扣款、商家卡餐或城中村水电加价发起申诉（今日已发 {{ complaintsToday }}/3 次）。</p>
            </div>
            <div class='c12315-presets'>
              <button
                v-for='t in complaintTargets'
                :key='t'
                type='button'
                class='preset-chip'
                :class='{ active: complaintTarget === t }'
                @click='fillQuickTemplate(t)'
              >
                {{ COMPLAINT_TARGET_LABEL[t].split(' ')[0] }}
              </button>
            </div>
          </div>

          <div class='c12315-form'>
            <label>
              <span>申诉类型</span>
              <select v-model='complaintTarget'>
                <option v-for='t in complaintTargets' :key='t' :value='t'>{{ COMPLAINT_TARGET_LABEL[t] }}</option>
              </select>
            </label>
            <label v-if='complaintTarget === "traffic_appeal" && unpaidFines.length'>
              <span>关联待缴罚单</span>
              <select v-model='relatedMessageId'>
                <option value=''>自动匹配最新未缴罚单</option>
                <option v-for='m in unpaidFines' :key='m.id' :value='m.id'>
                  {{ m.fineMeta?.roadName }} · 记 {{ m.fineMeta?.points }} 分 · 罚 ¥{{ m.fineMeta?.amount }}
                </option>
              </select>
            </label>
            <label>
              <span>投诉/申诉标题</span>
              <input v-model='complaintTitle' type='text' maxlength='48' placeholder='例如：复核花城大道电子眼压线罚单 / 平台异常扣款申诉'/>
            </label>
            <label>
              <span>详细情况说明</span>
              <textarea v-model='complaintContent' rows='3' maxlength='300' placeholder='请简述经过、路段或订单情况（不少于 4 字）…'/>
            </label>
            <div class='c12315-submit-row'>
              <span class='c12315-tip'>提示：每日首次 12315 有效申诉可触发复核减免罚金或平台调解补贴。</span>
              <button
                type='button'
                class='c12315-send-btn'
                :disabled='busy || complaintsToday >= 3 || !complaintTitle.trim() || complaintContent.trim().length < 4'
                @click='submit12315'
              >
                <Send :size='14'/> 发送至 12315
              </button>
            </div>
          </div>
        </section>

        <!-- 消息卡片列表 -->
        <div v-if='filteredMessages.length' class='inbox-list'>
          <article
            v-for='msg in filteredMessages'
            :key='msg.id'
            class='inbox-card'
            :class='[msg.category, { unread: !msg.read }]'
            @click='handleMarkRead(msg)'
          >
            <div class='ic-top'>
              <div class='ic-sender-row'>
                <span class='ic-tag' :class='msg.category'>{{ categoryLabel(msg.category) }}</span>
                <strong>{{ msg.sender }}</strong>
                <span v-if='!msg.read' class='ic-unread-dot'>未读</span>
              </div>
              <span class='ic-time'>{{ week[msg.day] ?? `第${msg.day + 1}天` }} · {{ slots[msg.slot] ?? '' }}</span>
            </div>

            <h4 class='ic-title'>{{ msg.title }}</h4>
            <p class='ic-body'>{{ msg.body }}</p>

            <!-- 12123 交通罚单交互栏 -->
            <div v-if='msg.fineMeta' class='ic-fine-bar' @click.stop>
              <div class='ic-fine-chips'>
                <span v-if='msg.fineMeta.points > 0' class='fine-chip pts'>
                  <AlertTriangle :size='12'/> 驾照 −{{ msg.fineMeta.points }} 分
                </span>
                <span class='fine-chip money'>罚款 ¥{{ msg.fineMeta.amount }}</span>
                <span class='fine-chip status' :class='msg.fineMeta.status'>
                  <CheckCircle2 v-if='msg.fineMeta.status === "paid"' :size='12'/>
                  {{ msg.fineMeta.status === 'unpaid' ? '待确认缴纳' : msg.fineMeta.status === 'paid' ? '已缴清' : '已减免' }}
                </span>
              </div>
              <div v-if='msg.fineMeta.status === "unpaid"' class='ic-fine-btns'>
                <button
                  type='button'
                  class='fine-appeal-btn'
                  :disabled='busy'
                  @click='jumpAppeal12315(msg)'
                >
                  去 12315 申诉
                </button>
                <button
                  type='button'
                  class='fine-pay-btn'
                  :class='{ confirm: confirmPayId === msg.id }'
                  :disabled='busy'
                  @click='handlePayFine(msg)'
                >
                  <CreditCard :size='13'/>
                  {{ confirmPayId === msg.id ? `再点确认缴 ¥${msg.fineMeta.amount}` : `确认缴纳 ¥${msg.fineMeta.amount}` }}
                </button>
              </div>
            </div>

            <!-- 12315 工单状态条 -->
            <div v-if='msg.complaintMeta' class='ic-case-bar'>
              <span>工单号：<b>{{ msg.complaintMeta.caseNo }}</b></span>
              <span class='case-status' :class='msg.complaintMeta.status'>
                {{ msg.complaintMeta.status === 'resolved' ? '已调解办结' : '官方已受理' }}
              </span>
            </div>
          </article>
        </div>

        <div v-else class='inbox-empty'>
          <MessageSquare :size='26'/>
          <span>当前分类暂无消息</span>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.inbox-modal {
  width: min(920px, 94vw);
  max-height: 86vh;
  display: flex;
  flex-direction: column;
}
.inbox-head-left h2 {
  display: flex;
  align-items: center;
  gap: 8px;
  margin: 0;
  font-size: 18px;
}
.inbox-head-left small {
  display: block;
  margin-top: 4px;
  color: rgba(226, 232, 240, 0.78);
}
.inbox-warn-text { color: #fca5a5; }
.inbox-head-right {
  display: flex;
  align-items: center;
  gap: 8px;
}

.inbox-tabs {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  padding: 12px 20px 0;
  border-bottom: 1px solid rgba(148, 163, 184, 0.16);
}
.inbox-tab {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 8px 14px;
  border: none;
  border-bottom: 2px solid transparent;
  background: transparent;
  color: rgba(226, 232, 240, 0.74);
  font-size: 13px;
  font-weight: 700;
  cursor: pointer;
}
.inbox-tab.active {
  color: #f8fafc;
  border-bottom-color: #38e8d4;
}
.inbox-tab.accent.active {
  border-bottom-color: #fb923c;
  color: #fed7aa;
}
.inbox-tab span {
  padding: 1px 7px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.1);
  font-size: 11px;
}
.inbox-tab span.danger {
  background: rgba(239, 68, 68, 0.28);
  color: #fca5a5;
}

.inbox-feedback {
  margin: 10px 20px 0;
  padding: 9px 13px;
  border-radius: 10px;
  font-size: 13px;
  font-weight: 600;
}
.inbox-feedback.ok { background: rgba(20, 83, 45, 0.45); border: 1px solid rgba(74, 222, 128, 0.45); color: #bbf7d0; }
.inbox-feedback.warn { background: rgba(120, 53, 15, 0.45); border: 1px solid rgba(251, 191, 36, 0.45); color: #fde68a; }
.inbox-feedback.error { background: rgba(127, 29, 29, 0.48); border: 1px solid rgba(248, 113, 113, 0.5); color: #fecaca; }

.inbox-body {
  display: flex;
  flex-direction: column;
  gap: 14px;
  overflow-y: auto;
}

.inbox-license-banner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  padding: 13px 16px;
  border-radius: 12px;
  background: linear-gradient(135deg, rgba(16, 42, 67, 0.72), rgba(20, 29, 44, 0.84));
  border: 1px solid rgba(56, 189, 248, 0.32);
}
.ilb-left {
  display: flex;
  align-items: center;
  gap: 14px;
}
.ilb-score {
  display: flex;
  align-items: baseline;
  gap: 2px;
  padding: 8px 12px;
  border-radius: 10px;
  background: rgba(34, 197, 94, 0.16);
  border: 1px solid rgba(74, 222, 128, 0.42);
  color: #4ade80;
  flex-shrink: 0;
}
.ilb-score.warn { background: rgba(245, 158, 11, 0.18); border-color: rgba(251, 191, 36, 0.45); color: #fcd34d; }
.ilb-score.danger { background: rgba(239, 68, 68, 0.22); border-color: rgba(248, 113, 113, 0.55); color: #fca5a5; }
.ilb-score b { font-size: 24px; line-height: 1; }
.ilb-score small { font-size: 11px; opacity: 0.85; }
.ilb-left strong { font-size: 14px; color: #f8fafc; }
.ilb-left p { margin: 4px 0 0; font-size: 12.5px; color: #cbd5e1; }
.inbox-pay-all-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 9px 15px;
  border-radius: 9px;
  border: 1px solid rgba(56, 232, 212, 0.5);
  background: rgba(20, 184, 166, 0.22);
  color: #ccfbf1;
  font-size: 13px;
  font-weight: 700;
  cursor: pointer;
  white-space: nowrap;
}
.inbox-pay-all-btn.confirm {
  background: #ef4444;
  border-color: #fca5a5;
  color: #ffffff;
}

.c12315-box {
  padding: 15px 16px;
  border-radius: 12px;
  background: rgba(30, 41, 59, 0.62);
  border: 1px solid rgba(251, 146, 60, 0.36);
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.c12315-head h3 { margin: 0; font-size: 15px; color: #fed7aa; }
.c12315-head p { margin: 4px 0 0; font-size: 12px; color: #cbd5e1; }
.c12315-presets {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 8px;
}
.preset-chip {
  padding: 4px 10px;
  border-radius: 999px;
  border: 1px solid rgba(148, 163, 184, 0.28);
  background: rgba(15, 23, 42, 0.6);
  color: #e2e8f0;
  font-size: 11.5px;
  cursor: pointer;
}
.preset-chip.active {
  background: rgba(251, 146, 60, 0.22);
  border-color: #fb923c;
  color: #ffedd5;
}
.c12315-form {
  display: grid;
  gap: 10px;
}
.c12315-form label {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: 12px;
  color: #cbd5e1;
}
.c12315-form select,
.c12315-form input,
.c12315-form textarea {
  padding: 8px 11px;
  border-radius: 8px;
  border: 1px solid rgba(148, 163, 184, 0.28);
  background: rgba(10, 15, 25, 0.85);
  color: #f8fafc;
  font: inherit;
  font-size: 13px;
}
.c12315-submit-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
}
.c12315-tip { font-size: 11.5px; color: #94a3b8; }
.c12315-send-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 9px 18px;
  border-radius: 9px;
  border: none;
  background: linear-gradient(135deg, #f97316, #ea580c);
  color: #fff;
  font-size: 13px;
  font-weight: 700;
  cursor: pointer;
}
.c12315-send-btn:disabled { opacity: 0.48; cursor: not-allowed; }

.inbox-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.inbox-card {
  padding: 13px 15px;
  border-radius: 12px;
  background: rgba(15, 23, 42, 0.68);
  border: 1px solid rgba(148, 163, 184, 0.18);
  display: flex;
  flex-direction: column;
  gap: 7px;
  cursor: pointer;
  transition: border-color 0.16s ease;
}
.inbox-card.unread {
  border-color: rgba(56, 232, 212, 0.46);
  background: rgba(18, 32, 48, 0.78);
}
.inbox-card.traffic.unread {
  border-color: rgba(248, 113, 113, 0.54);
}
.ic-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  font-size: 12px;
}
.ic-sender-row {
  display: flex;
  align-items: center;
  gap: 7px;
}
.ic-tag {
  padding: 2px 7px;
  border-radius: 5px;
  font-size: 11px;
  font-weight: 700;
}
.ic-tag.traffic { background: rgba(239, 68, 68, 0.25); color: #fca5a5; }
.ic-tag.notice { background: rgba(56, 189, 248, 0.22); color: #7dd3fc; }
.ic-tag.sms { background: rgba(34, 197, 94, 0.22); color: #86efac; }
.ic-tag.\31 2315 { background: rgba(251, 146, 60, 0.24); color: #fed7aa; }
.ic-unread-dot {
  padding: 1px 6px;
  border-radius: 999px;
  background: #38e8d4;
  color: #06211e;
  font-size: 10px;
  font-weight: 800;
}
.ic-time { color: #94a3b8; font-size: 11.5px; }
.ic-title { margin: 0; font-size: 14px; color: #f8fafc; }
.ic-body { margin: 0; font-size: 12.5px; line-height: 1.55; color: #cbd5e1; white-space: pre-line; }

.ic-fine-bar {
  margin-top: 4px;
  padding-top: 9px;
  border-top: 1px dashed rgba(148, 163, 184, 0.2);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
}
.ic-fine-chips { display: flex; flex-wrap: wrap; gap: 6px; }
.fine-chip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 3px 9px;
  border-radius: 6px;
  font-size: 11.5px;
  font-weight: 700;
}
.fine-chip.pts { background: rgba(239, 68, 68, 0.22); color: #fca5a5; }
.fine-chip.money { background: rgba(245, 158, 11, 0.20); color: #fde68a; }
.fine-chip.status.unpaid { background: rgba(239, 68, 68, 0.16); color: #fecaca; border: 1px solid rgba(248, 113, 113, 0.4); }
.fine-chip.status.paid { background: rgba(34, 197, 94, 0.18); color: #86efac; }

.ic-fine-btns { display: flex; gap: 8px; }
.fine-appeal-btn {
  padding: 6px 11px;
  border-radius: 7px;
  border: 1px solid rgba(251, 146, 60, 0.48);
  background: rgba(251, 146, 60, 0.14);
  color: #fed7aa;
  font-size: 12px;
  font-weight: 700;
  cursor: pointer;
}
.fine-pay-btn {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 6px 12px;
  border-radius: 7px;
  border: 1px solid rgba(56, 232, 212, 0.5);
  background: rgba(20, 184, 166, 0.24);
  color: #ccfbf1;
  font-size: 12px;
  font-weight: 700;
  cursor: pointer;
}
.fine-pay-btn.confirm {
  background: #ef4444;
  border-color: #fca5a5;
  color: #fff;
}

.ic-case-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding-top: 6px;
  border-top: 1px solid rgba(148, 163, 184, 0.14);
  font-size: 11.5px;
  color: #94a3b8;
}
.case-status {
  padding: 2px 8px;
  border-radius: 999px;
  font-weight: 700;
}
.case-status.resolved { background: rgba(34, 197, 94, 0.2); color: #86efac; }
.case-status.accepted { background: rgba(56, 189, 248, 0.2); color: #7dd3fc; }

.inbox-empty {
  padding: 36px 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  color: #94a3b8;
}
</style>
