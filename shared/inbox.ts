/**
 * 首页信息中心前后端共享类型契约（短信 / 公告 / 交警 12123 扣分与罚款缴纳 / 12315 投诉维权发送）。
 * 零 DOM / Three.js 依赖。
 */

export type InboxCategory = 'traffic' | 'sms' | 'notice' | '12315'

export type FinePayStatus = 'unpaid' | 'paid' | 'waived'

export interface InboxMessage {
  id: string
  category: InboxCategory
  sender: string
  title: string
  body: string
  day: number
  slot: number
  read: boolean
  /** 关联的交通违章罚单（仅交通扣分/罚款类短信携带） */
  fineMeta?: {
    /** 对应 driverLicense.records[i].id（网约车电子眼）或执勤单号 */
    recordId: string
    source: 'taxi_camera' | 'rider_police'
    roadName: string
    points: number
    amount: number
    status: FinePayStatus
    paidDay?: number
  }
  /** 12315 维权工单元数据 */
  complaintMeta?: {
    caseNo: string
    target: string
    status: 'accepted' | 'resolved'
    reply: string
  }
}

export interface InboxState {
  messages: InboxMessage[]
  seq: number
  /** 当日已发送 12315 次数（服务端限流防刷） */
  complaintsToday: number
  lastComplaintDay: number
  processedOpIds: string[]
}

export type ComplaintTargetKind = 'traffic_appeal' | 'platform_fee' | 'shop_delay' | 'landlord_rent'

export const COMPLAINT_TARGET_LABEL: Record<ComplaintTargetKind, string> = {
  traffic_appeal: '交通电子眼违章复议 / 减免申诉',
  platform_fee: '外卖/网约车平台不合理抽成与扣款',
  shop_delay: '餐饮商家严重卡餐 / 虚假出餐',
  landlord_rent: '城中村房东违规加收水电费',
}

export type InboxAction =
  | { type: 'mark_read'; messageId: string }
  | { type: 'mark_all_read' }
  | { type: 'pay_fine'; messageId: string }
  | { type: 'pay_all_fines' }
  | { type: 'send_12315'; target: ComplaintTargetKind; title: string; content: string; relatedMessageId?: string }

export interface InboxRequestBody {
  version: number
  opId: string
  action: InboxAction
}
