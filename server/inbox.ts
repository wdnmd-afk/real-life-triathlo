/**
 * 首页信息中心服务端权威引擎：
 * - 管理短信、平台/社区公告、交警 12123 扣分通知与「确认缴纳罚款」结算、以及 12315 投诉/申诉发送与回执；
 * - 严格保持幂等（opId）与老存档平滑兼容（ensureInbox 自动回填已有驾照违章记录）。
 */
import type { Entry, Game } from '../shared/game'
import { COMPLAINT_TARGET_LABEL } from '../shared/inbox'
import type { InboxAction, InboxMessage, InboxState } from '../shared/inbox'
import { CAMERA_PENALTIES, DRIVER_LICENSE_MAX_POINTS } from '../shared/taxi'
import type { DriverLicenseViolation } from '../shared/taxi'

export interface InboxAdvanceResult {
  ok: boolean
  game: Game
  duplicate?: boolean
  error?: string
  notice?: string
}

const MAX_COMPLAINTS_PER_DAY = 3

function recordOp(inbox: InboxState, opId: string) {
  inbox.processedOpIds = [...inbox.processedOpIds.slice(-39), opId]
}

function bookFinePayment(g: Game, entry: Omit<Entry, 'day' | 'slot'>) {
  g.ledger.push({ day: g.day, slot: g.slot, ...entry })
  g.cash += entry.amount
  if (g.cash < 0) {
    g.debt -= g.cash
    g.cash = 0
  }
}

function createInitialMessages(day: number, slot: number): InboxMessage[] {
  return [
    {
      id: 'msg-init-notice-gz',
      category: 'notice',
      sender: '羊城出行与城管通告',
      title: '【广州全城交通与执勤公告】电子监控与路口查盔已全面启用',
      body: '各位车主与骑手：珠江新城、天河路、花城大道、阅江西路及三大跨江桥已开启电子眼抓拍（闯红灯 -6 分/¥50，超速 -3 分/¥30，压实线 -1 分/¥20）。违章扣分与待缴罚款将通过「广州交警 12123」短信推送至本信息中心，请及时确认缴纳。如有异议，可在「12315 发送」栏目发起申诉维权。',
      day,
      slot,
      read: false,
    },
    {
      id: 'msg-init-sms-landlord',
      category: 'sms',
      sender: '房东 · 石牌东201阿叔',
      title: '201室水电与房租提醒',
      body: '靓仔/靓女，楼下雨棚新修好了，电瓶车停好记得锁车。周日结房租 ¥700，跑单注意安全，莫闯红灯扣分晒钱啦。',
      day,
      slot,
      read: false,
    },
    {
      id: 'msg-init-notice-platform',
      category: 'notice',
      sender: '羊城配送 & 粤A网约车平台',
      title: '【平台公告】高峰跨江补贴与五星好评激励上线',
      body: '早晚高峰广州大桥易缓行，建议灵活绕行猎德大桥或海珠桥；规范打转向灯、平稳驾驶及雨天准时送达均可获得额外好评打赏。',
      day,
      slot,
      read: true,
    },
  ]
}

/** 推送一条 12123 交警扣分/罚单短信到信息中心 */
export function pushTrafficFineMessage(
  g: Game,
  rec: DriverLicenseViolation,
  remainingPoints: number,
  source: 'taxi_camera' | 'rider_police' = 'taxi_camera',
) {
  const inbox = ensureInbox(g)
  const exists = inbox.messages.some(m => m.fineMeta?.recordId === rec.id)
  if (exists) return

  const ruleLabel = CAMERA_PENALTIES[rec.kind]?.label ?? '交通违章'
  const status = rec.fineStatus ?? 'unpaid'
  const msg: InboxMessage = {
    id: `msg-trf-${inbox.seq++}`,
    category: 'traffic',
    sender: '广州交警 12123',
    title: `【违法告知】${rec.roadName} · ${ruleLabel}（记 ${rec.points} 分 / 罚 ¥${rec.fine}）`,
    body: `【广州交警】您驾驶的粤A车辆在「${rec.roadName}」因「${rec.detail}」被电子监控记录：驾驶证记 ${rec.points} 分（当前剩余 ${remainingPoints}/${DRIVER_LICENSE_MAX_POINTS} 分），罚款金额 ¥${rec.fine}。请在下方核对并点击「确认缴纳罚款」，或通过 12315 通道提起申诉。`,
    day: rec.day,
    slot: rec.slot,
    read: false,
    fineMeta: {
      recordId: rec.id,
      source,
      roadName: rec.roadName,
      points: rec.points,
      amount: rec.fine,
      status,
    },
  }
  inbox.messages = [msg, ...inbox.messages].slice(0, 60)
}

/** 推送骑手路口执勤罚单短信（骑手罚单在执勤现场已扣款，记录在信息中心便于查询与 12315 申诉） */
export function pushRiderPoliceSms(g: Game, roadName: string, reasons: string, fine: number, countToday: number) {
  const inbox = ensureInbox(g)
  const msg: InboxMessage = {
    id: `msg-pol-${inbox.seq++}`,
    category: 'traffic',
    sender: '广州交警 · 路口执勤',
    title: `【现场处罚】${roadName} 非机动车执勤罚单 ¥${fine}`,
    body: `【广州交警】您在「${roadName}」执勤点因「${reasons}」被现场查处，当场缴纳罚款 ¥${fine}（今日第 ${countToday} 次）。请务必佩戴头盔并靠右走非机动车道。`,
    day: g.day,
    slot: g.slot,
    read: false,
    fineMeta: {
      recordId: `pol-${g.day}-${g.slot}-${inbox.seq}`,
      source: 'rider_police',
      roadName,
      points: 0,
      amount: fine,
      status: 'paid',
      paidDay: g.day,
    },
  }
  inbox.messages = [msg, ...inbox.messages].slice(0, 60)
}

/** 确保游戏存档包含完整 inbox，并自动补齐旧存档中尚未生成短信的历史违章记录 */
export function ensureInbox(g: Game): InboxState {
  if (!g.inbox) {
    g.inbox = {
      messages: createInitialMessages(g.day, g.slot),
      seq: 10,
      complaintsToday: 0,
      lastComplaintDay: g.day,
      processedOpIds: [],
    }
  }
  if (g.inbox.lastComplaintDay !== g.day) {
    g.inbox.complaintsToday = 0
    g.inbox.lastComplaintDay = g.day
  }
  // 把旧存档已有的 driverLicense.records 补齐为 12123 短信（老记录视为已扣款 paid，新记录保留 unpaid）
  const records = g.driverLicense?.records ?? []
  const remain = g.driverLicense?.points ?? DRIVER_LICENSE_MAX_POINTS
  for (const rec of records) {
    const exists = g.inbox.messages.some(m => m.fineMeta?.recordId === rec.id)
    if (!exists) {
      const legacyStatus = rec.fineStatus ?? 'paid'
      rec.fineStatus = legacyStatus
      const ruleLabel = CAMERA_PENALTIES[rec.kind]?.label ?? '交通违章'
      g.inbox.messages.push({
        id: `msg-trf-sync-${rec.id}`,
        category: 'traffic',
        sender: '广州交警 12123',
        title: `【违法告知】${rec.roadName} · ${ruleLabel}（记 ${rec.points} 分 / 罚 ¥${rec.fine}）`,
        body: `【广州交警】历史电子监控记录：在「${rec.roadName}」因「${rec.detail}」记 ${rec.points} 分（当前剩余 ${remain}/${DRIVER_LICENSE_MAX_POINTS} 分），罚款 ¥${rec.fine}。`,
        day: rec.day,
        slot: rec.slot,
        read: legacyStatus === 'paid',
        fineMeta: {
          recordId: rec.id,
          source: 'taxi_camera',
          roadName: rec.roadName,
          points: rec.points,
          amount: rec.fine,
          status: legacyStatus,
        },
      })
    }
  }
  return g.inbox
}

export function advanceInbox(g: Game, action: InboxAction, opId: string): InboxAdvanceResult {
  const inbox = ensureInbox(g)
  if (inbox.processedOpIds.includes(opId)) {
    return { ok: true, game: g, duplicate: true }
  }

  switch (action.type) {
    case 'mark_read': {
      const target = inbox.messages.find(m => m.id === action.messageId)
      if (!target) return { ok: false, game: g, error: '未找到指定消息。' }
      target.read = true
      recordOp(inbox, opId)
      return { ok: true, game: g }
    }

    case 'mark_all_read': {
      for (const m of inbox.messages) m.read = true
      recordOp(inbox, opId)
      return { ok: true, game: g, notice: '已全部标为已读。' }
    }

    case 'pay_fine': {
      const msg = inbox.messages.find(m => m.id === action.messageId)
      if (!msg?.fineMeta) return { ok: false, game: g, error: '该消息不含待缴罚款。' }
      if (msg.fineMeta.status !== 'unpaid') {
        return { ok: false, game: g, error: '该笔罚款已处理，无需重复缴纳。' }
      }
      const amt = msg.fineMeta.amount
      if (g.cash < amt) {
        return { ok: false, game: g, error: `现金不足（需 ¥${amt}，当前仅 ¥${g.cash}），请跑单攒够后再缴。` }
      }

      msg.fineMeta.status = 'paid'
      msg.fineMeta.paidDay = g.day
      msg.read = true

      // 同步回写驾照违章记录状态
      const licRec = g.driverLicense?.records.find(r => r.id === msg.fineMeta!.recordId)
      if (licRec) licRec.fineStatus = 'paid'

      bookFinePayment(g, {
        job: 'taxi',
        kind: 'fine',
        label: `12123 缴罚 · ${msg.fineMeta.roadName}`,
        amount: -amt,
        note: `信息中心确认缴纳电子监控罚款 ¥${amt}（已扣 ${msg.fineMeta.points} 分）`,
      })

      recordOp(inbox, opId)
      return { ok: true, game: g, notice: `已确认缴纳 ¥${amt} 罚款，12123 罚单状态已更新为「已缴清」。` }
    }

    case 'pay_all_fines': {
      const unpaid = inbox.messages.filter(m => m.fineMeta?.status === 'unpaid')
      if (unpaid.length === 0) {
        return { ok: false, game: g, error: '当前没有待缴纳的交通罚单。' }
      }
      const total = unpaid.reduce((sum, m) => sum + (m.fineMeta?.amount ?? 0), 0)
      if (g.cash < total) {
        return { ok: false, game: g, error: `一键缴清共需 ¥${total}，当前现金 ¥${g.cash} 不足，可先逐笔缴纳。` }
      }

      for (const m of unpaid) {
        if (!m.fineMeta) continue
        m.fineMeta.status = 'paid'
        m.fineMeta.paidDay = g.day
        m.read = true
        const licRec = g.driverLicense?.records.find(r => r.id === m.fineMeta.recordId)
        if (licRec) licRec.fineStatus = 'paid'
      }

      bookFinePayment(g, {
        job: 'taxi',
        kind: 'fine',
        label: `12123 批量缴罚（${unpaid.length} 笔）`,
        amount: -total,
        note: `信息中心一键确认缴清 ${unpaid.length} 笔电子监控罚款`,
      })

      recordOp(inbox, opId)
      return { ok: true, game: g, notice: `已一键确认缴清 ${unpaid.length} 笔罚款，合计 ¥${total}。` }
    }

    case 'send_12315': {
      if (inbox.complaintsToday >= MAX_COMPLAINTS_PER_DAY) {
        return { ok: false, game: g, error: `今日 12315 发送已达上限（${MAX_COMPLAINTS_PER_DAY} 次/天），请明日再试。` }
      }
      const title = action.title.trim().slice(0, 48)
      const content = action.content.trim().slice(0, 300)
      if (!title || content.length < 4) {
        return { ok: false, game: g, error: '请填写完整的投诉/申诉标题与至少 4 字的情况说明。' }
      }

      const targetLabel = COMPLAINT_TARGET_LABEL[action.target] ?? '综合维权反馈'
      const caseNo = `12315-GZ-${String(g.day + 1).padStart(2, '0')}${String(inbox.seq + 1).padStart(4, '0')}`
      let reply = ''
      let status: 'accepted' | 'resolved' = 'accepted'

      // 针对不同 12315 申诉类型给出真实可感知的权威核查结果
      if (action.target === 'traffic_appeal') {
        const targetFine = action.relatedMessageId
          ? inbox.messages.find(m => m.id === action.relatedMessageId && m.fineMeta?.status === 'unpaid')
          : inbox.messages.find(m => m.fineMeta?.status === 'unpaid')

        if (targetFine?.fineMeta && inbox.complaintsToday === 0) {
          // 每日首次针对未缴罚单的合情申诉：12315 转交复核成功减免 50% 罚款（最低 10 元）
          const oldAmt = targetFine.fineMeta.amount
          const reduced = Math.max(10, Math.round(oldAmt * 0.5))
          targetFine.fineMeta.amount = reduced
          const licRec = g.driverLicense?.records.find(r => r.id === targetFine.fineMeta!.recordId)
          if (licRec) licRec.fine = reduced
          status = 'resolved'
          reply = `【广州 12315 / 交管复核回执】工单 ${caseNo} 已复核：结合路段施工/视线遮挡说明，决定对「${targetFine.fineMeta.roadName}」待缴罚款由 ¥${oldAmt} 酌情减免至 ¥${reduced}（记分不变），请返回「交警扣分与罚款」确认缴纳。`
        } else {
          reply = `【广州 12315 受理回执】工单 ${caseNo} 已登记转交广州交管核查部门，电子监控抓拍影像核验中，请留意后续短信通知。`
        }
      } else if (action.target === 'platform_fee' || action.target === 'shop_delay') {
        if (inbox.complaintsToday === 0) {
          const subsidy = 12
          bookFinePayment(g, {
            kind: 'delivery_refund',
            label: `12315 维权调解补贴（${caseNo}）`,
            amount: subsidy,
            note: `${targetLabel} · 平台核实后退补 ¥${subsidy}`,
          })
          status = 'resolved'
          reply = `【广州 12315 调解办结】工单 ${caseNo} 经与平台核实，已督促平台为您发放申诉补贴 ¥${subsidy}，资金已即时退入余额账本。`
        } else {
          reply = `【广州 12315 受理回执】工单 ${caseNo} 已登记并转派市场监管辖区所跟进，预计 1-3 个工作日内反馈处理进展。`
        }
      } else {
        reply = `【广州 12315 受理回执】工单 ${caseNo}（${targetLabel}）已受理，已向石牌街道社区网格发出规范收费核查提醒。`
      }

      const msg: InboxMessage = {
        id: `msg-12315-${inbox.seq++}`,
        category: '12315',
        sender: '12315 消费者维权平台',
        title: `【${status === 'resolved' ? '已办结' : '已受理'}】${title}`,
        body: `您提交的诉求（${targetLabel}）：「${content}」\n\n${reply}`,
        day: g.day,
        slot: g.slot,
        read: false,
        complaintMeta: {
          caseNo,
          target: targetLabel,
          status,
          reply,
        },
      }
      inbox.messages = [msg, ...inbox.messages].slice(0, 60)
      inbox.complaintsToday += 1
      inbox.lastComplaintDay = g.day

      recordOp(inbox, opId)
      return { ok: true, game: g, notice: `已成功发送至 12315（工单 ${caseNo}），回执已送达信息中心！` }
    }

    default:
      return { ok: false, game: g, error: '不支持的信息中心操作。' }
  }
}
