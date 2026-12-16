/**
 * 广州 3D 网约车业务核心：共享接单逻辑（自主抢单 + 系统派单）、动能回收档位、
 * 6 大行驶突发路况 + 4 类车内乘客互动、以及完单好评/差评生成（零 DOM / Three.js 依赖）。
 */
import { findRoadRoute, GZ_POIS, poiById } from './gzMap'

export type RegenLevel = 'off' | 'low' | 'medium' | 'high'

export const REGEN_CONFIG: Record<RegenLevel, {
  label: string
  short: string
  /** 松油门时的减速度（m/s²） */
  decel: number
  /** 松油门回收电量系数（%/秒，在高速滑行时按速度比例回充） */
  chargeRate: number
  /** 刹车灯是否随松油门自动点亮 */
  lightsBrake: boolean
  desc: string
}> = {
  off: { label: '动能回收 · 关', short: '关', decel: 2.6, chargeRate: 0, lightsBrake: false, desc: '自然滑行，仅靠脚刹减速' },
  low: { label: '动能回收 · 低', short: '低', decel: 5.4, chargeRate: 0.25, lightsBrake: false, desc: '松油门轻度拖拽，平顺舒适' },
  medium: { label: '动能回收 · 中', short: '中', decel: 9.2, chargeRate: 0.55, lightsBrake: true, desc: '松油门明显制动，城市省电均衡' },
  high: { label: '动能回收 · 高', short: '高', decel: 14.5, chargeRate: 0.95, lightsBrake: true, desc: '单踏板强回收，松油门即重刹并高效回充' },
}

export const REGEN_ORDER: readonly RegenLevel[] = ['off', 'low', 'medium', 'high']

export type TaxiOrderChannel = 'hall' | 'dispatch'
export type TaxiOrderStage = 'idle' | 'to_pickup' | 'to_dropoff'

export interface TaxiReview {
  rating: 1 | 2 | 3 | 4 | 5
  good: boolean
  text: string
  tags: string[]
}

export interface TaxiRideOrder {
  id: string
  channel: TaxiOrderChannel
  passengerName: string
  passengerTag: string
  tailCode: string
  pickupPoiId: string
  pickupName: string
  dropoffPoiId: string
  dropoffName: string
  pickupDistanceM: number
  tripDistanceM: number
  baseFare: number
  tip: number
  compensation: number
  seatbeltReminded: boolean
  acAdjusted: boolean
  moodScore: number
  violationsInTrip: number
  accidentsInTrip: number
  note: string
  review?: TaxiReview
}

export type TaxiEventKind =
  | 'seatbelt_reminder'
  | 'rear_ended'
  | 'cut_off'
  | 'player_cut_crash'
  | 'traffic_jam'
  | 'hit_pedestrian'
  | 'scam_pedestrian'
  | 'ac_request'
  | 'rush_request'
  | 'lost_item'

export interface TaxiEventOption {
  id: string
  label: string
  hint: string
  tone?: 'primary' | 'danger' | 'neutral'
  cashDelta: number
  moodDelta: number
  comfortDelta: number
  batteryDelta?: number
  markSeatbelt?: boolean
  markAc?: boolean
  speedAction?: 'stop' | 'slow' | 'none'
  outcomeText: string
}

export interface TaxiEventPrompt {
  id: string
  kind: TaxiEventKind
  badge: string
  title: string
  description: string
  speaker?: string
  options: readonly TaxiEventOption[]
}

const PASSENGER_PROFILES = [
  { name: '方姨', tag: '拎热豆浆 · 怕颠簸', note: '师傅慢点开，手里的豆浆可别洒啦。' },
  { name: '陈先生', tag: '赶高铁 · 时间紧', note: '麻烦师傅按交规尽量快点，我要赶车。' },
  { name: '林小姐', tag: '商务通勤 · 爱安静', note: '车里空调挺舒服，麻烦开稳一点。' },
  { name: '王伯', tag: '医院复诊 · 行动慢', note: '年纪大了上下车慢，劳烦师傅等一下。' },
  { name: '阿强', tag: '老广街坊 · 健谈', note: '靓仔，行猎德桥定广州桥快啲呀？' },
  { name: '苏女士', tag: '带娃出行 · 重安全', note: '带小朋友坐后排，一定开稳守交规哦。' },
] as const

const CAR_ACCESSIBLE_POIS = GZ_POIS.filter(p => p.roadId !== 'shipai_alley' && p.roadId !== 'xiguan_alley' && p.roadId !== 'kecun_alley')

/** 基于广州 3.2km 真实路网生成一批网约车候选单（自主抢单大厅与系统随机派单共用） */
export function generateTaxiOffers(
  carX: number,
  carZ: number,
  count: number,
  channel: TaxiOrderChannel,
  seqStart: number,
): TaxiRideOrder[] {
  const result: TaxiRideOrder[] = []
  let seq = seqStart
  for (let i = 0; i < count; i++) {
    let pickup = CAR_ACCESSIBLE_POIS[Math.floor(Math.random() * CAR_ACCESSIBLE_POIS.length)]
    let dropoff = CAR_ACCESSIBLE_POIS[Math.floor(Math.random() * CAR_ACCESSIBLE_POIS.length)]
    // 确保起止点拉开有意思的真实车程（650m ~ 2,900m）
    for (let retry = 0; retry < 14; retry++) {
      if (pickup.id !== dropoff.id) {
        const direct = Math.hypot(dropoff.parkX - pickup.parkX, dropoff.parkZ - pickup.parkZ)
        if (direct >= 520 && direct <= 2400) break
      }
      pickup = CAR_ACCESSIBLE_POIS[Math.floor(Math.random() * CAR_ACCESSIBLE_POIS.length)]
      dropoff = CAR_ACCESSIBLE_POIS[Math.floor(Math.random() * CAR_ACCESSIBLE_POIS.length)]
    }
    if (pickup.id === dropoff.id) continue

    const toPickup = findRoadRoute(carX, carZ, pickup.parkX, pickup.parkZ, 'car')
    const trip = findRoadRoute(pickup.parkX, pickup.parkZ, dropoff.parkX, dropoff.parkZ, 'car')
    const profile = PASSENGER_PROFILES[(seq + Math.floor(Math.random() * PASSENGER_PROFILES.length)) % PASSENGER_PROFILES.length]
    const tailCode = String(1000 + ((seq * 7919 + Math.floor(Math.random() * 9000)) % 9000))
    // 广州网约车试配运价：起步 12 元 + 每 100m 约 1.25 元（短单 ¥20~¥30，跨江长单 ¥38~¥62）
    const baseFare = Math.max(16, Math.round(12 + (trip.distanceMeters / 100) * 1.35))

    result.push({
      id: `tx-${seq++}`,
      channel,
      passengerName: profile.name,
      passengerTag: profile.tag,
      tailCode,
      pickupPoiId: pickup.id,
      pickupName: pickup.name,
      dropoffPoiId: dropoff.id,
      dropoffName: dropoff.name,
      pickupDistanceM: toPickup.distanceMeters,
      tripDistanceM: trip.distanceMeters,
      baseFare,
      tip: 0,
      compensation: 0,
      seatbeltReminded: false,
      acAdjusted: false,
      moodScore: 82,
      violationsInTrip: 0,
      accidentsInTrip: 0,
      note: profile.note,
    })
  }
  return result
}

/** 构造网约车各类互动与突发路况事件卡片 */
export function buildTaxiEvent(kind: TaxiEventKind, order: TaxiRideOrder | null, roadName: string): TaxiEventPrompt {
  const uid = `ev-${Date.now()}-${Math.floor(Math.random() * 999)}`
  const pname = order?.passengerName ?? '乘客'

  switch (kind) {
    case 'seatbelt_reminder':
      return {
        id: uid,
        kind,
        badge: '上车核验',
        speaker: `${pname}（尾号 ${order?.tailCode ?? '8848'}）`,
        title: `${pname}已上车，准备前往 ${order?.dropoffName ?? '终点'}`,
        description: `「师傅您好，尾号 ${order?.tailCode ?? '8848'}！${order?.note ?? '出发吧。'}」后排安全带目前未系，是否先提醒再发车？`,
        options: [
          {
            id: 'remind',
            label: '礼貌提醒系好后排安全带',
            hint: '安全合规 · 乘客好感 +10',
            tone: 'primary',
            cashDelta: 0,
            moodDelta: 10,
            comfortDelta: 4,
            markSeatbelt: true,
            outcomeText: `${pname}扣好了安全带：「谢谢师傅提醒，安全第一！」`,
          },
          {
            id: 'skip',
            label: '不提醒，直接挂挡发车',
            hint: '省事但存在违章与急刹差评风险',
            tone: 'neutral',
            cashDelta: 0,
            moodDelta: -10,
            comfortDelta: 0,
            outcomeText: '未提醒乘客系安全带，途中急刹或检查将加重扣分。',
          },
        ],
      }

    case 'rear_ended':
      return {
        id: uid,
        kind,
        badge: '突发追尾',
        title: `在${roadName}被后车追尾了！`,
        description: '你刚稳稳减速，后方一辆低头看手机的轿车“咚”地追了你车尾！Aion Y 后保险杠刮花，对方下车连声道歉。',
        options: [
          {
            id: 'police',
            label: '拍照报警走保险 · 对方全责赔误工费',
            hint: '获赔 ¥45 · 乘客认可处理专业',
            tone: 'primary',
            cashDelta: 45,
            moodDelta: 6,
            comfortDelta: -8,
            speedAction: 'stop',
            outcomeText: '交警认定后车全责，保险直赔修车并补发误工费 +¥45。',
          },
          {
            id: 'private',
            label: '赶时间收对方 ¥30 微信私了继续开',
            hint: '快但自担后续小划痕 · 实收 +¥30',
            tone: 'neutral',
            cashDelta: 30,
            moodDelta: 2,
            comfortDelta: -10,
            speedAction: 'stop',
            outcomeText: '收下对方 ¥30 快速私了，安抚乘客后继续前往终点。',
          },
          {
            id: 'argue',
            label: '下车大声理论争执',
            hint: '耽误行程 · 乘客满意度大降',
            tone: 'danger',
            cashDelta: 15,
            moodDelta: -22,
            comfortDelta: -12,
            speedAction: 'stop',
            outcomeText: '争执耽误了不少时间，乘客在后排直叹气。',
          },
        ],
      }

    case 'cut_off':
      return {
        id: uid,
        kind,
        badge: '危险路况',
        title: `在${roadName}被旁车恶意强行别车！`,
        description: '左侧一辆加塞车不打转向灯猛地斜插进你的车头，距离不到两米，情况十分惊险！',
        options: [
          {
            id: 'yield',
            label: '果断减速让行 + 轻声安抚乘客',
            hint: '零事故 · 乘客安全感 +12',
            tone: 'primary',
            cashDelta: 0,
            moodDelta: 12,
            comfortDelta: -4,
            speedAction: 'slow',
            outcomeText: `你稳稳让过加塞车，${pname}夸赞：「师傅反应真稳，不跟这种人斗气！」`,
          },
          {
            id: 'dashcam',
            label: '减速避让并一键保存行车记录仪举报',
            hint: '安全通过 · 平台安全奖励 +¥10',
            tone: 'primary',
            cashDelta: 10,
            moodDelta: 8,
            comfortDelta: -5,
            speedAction: 'slow',
            outcomeText: '已保存恶意别车录像提交交管，获平台安全驾驶激励 +¥10。',
          },
          {
            id: 'fight',
            label: '一脚电门顶上去死守车道',
            hint: '高风险剐蹭 · 赔付 ¥30 且乘客惊吓',
            tone: 'danger',
            cashDelta: -30,
            moodDelta: -24,
            comfortDelta: -26,
            speedAction: 'stop',
            outcomeText: '双方互不相让蹭掉一块漆，花 ¥30 处理，乘客吓得不轻！',
          },
        ],
      }

    case 'player_cut_crash':
      return {
        id: uid,
        kind,
        badge: '变道撞车',
        title: `在${roadName}主动变道别车发生碰撞！`,
        description: '变道/超车时未留足安全车距，车侧与旁车道社会车辆发生剐蹭碰撞，对方鸣笛拦停要求定责。',
        options: [
          {
            id: 'admit',
            label: '主动认责赔付 ¥35 并诚恳向乘客致歉',
            hint: '快速了结 · 降低差评概率',
            tone: 'primary',
            cashDelta: -35,
            moodDelta: -10,
            comfortDelta: -14,
            speedAction: 'stop',
            outcomeText: '你承担变道全责赔付 ¥35 并向乘客道歉，继续小心驾驶。',
          },
          {
            id: 'deny',
            label: '嘴硬推诿说对方开太快',
            hint: '交警仍判变道全责 · 赔 ¥55 且易收差评',
            tone: 'danger',
            cashDelta: -55,
            moodDelta: -28,
            comfortDelta: -18,
            speedAction: 'stop',
            outcomeText: '录像回放清晰显示你变道未让直行，多赔 ¥20 且乘客非常不满。',
          },
        ],
      }

    case 'traffic_jam':
      return {
        id: uid,
        kind,
        badge: '路况拥堵',
        title: `${roadName}前方突遇严重塞车！`,
        description: '前方跨江引桥/主干道车流排起长龙，红尾灯连成一片，车速只能维持在龟速蠕行。',
        options: [
          {
            id: 'regen_wait',
            label: '开启高动能回收单踏板缓行 + 告知乘客',
            hint: '省电稳情绪 · 电量 +4% · 好感 +6',
            tone: 'primary',
            cashDelta: 0,
            moodDelta: 6,
            comfortDelta: 4,
            batteryDelta: 4,
            speedAction: 'slow',
            outcomeText: '单踏板跟车顺滑省电，乘客理解广州高峰塞车，表示不急。',
          },
          {
            id: 'detour',
            label: '征询乘客同意后改道旁路/另一座桥绕行',
            hint: '避开死堵 · 乘客赞赏加打赏 +¥8',
            tone: 'primary',
            cashDelta: 8,
            moodDelta: 10,
            comfortDelta: 0,
            speedAction: 'none',
            outcomeText: `${pname}爽快答应绕路：「还是老广司机熟路，给你加点辛苦费！」`,
          },
          {
            id: 'horn',
            label: '烦躁猛按喇叭频繁穿插',
            hint: '乘客不适 · 平稳度与好感双降',
            tone: 'danger',
            cashDelta: 0,
            moodDelta: -18,
            comfortDelta: -14,
            speedAction: 'slow',
            outcomeText: '不断鸣笛急起急停，乘客皱着眉戴上了耳机。',
          },
        ],
      }

    case 'hit_pedestrian':
      return {
        id: uid,
        kind,
        badge: '重大事故',
        title: `在${roadName}碰撞到路边/过街行人！`,
        description: '紧急刹停！所幸车速受控未危及生命（非致死安全规则），行人擦伤坐倒在地，必须立刻下车处置。',
        options: [
          {
            id: 'rescue',
            label: '立即拨打 120 救助 + 报警报保险',
            hint: '规范处置 · 医药误工赔付 ¥80 · 诚实担责',
            tone: 'primary',
            cashDelta: -80,
            moodDelta: -18,
            comfortDelta: -30,
            speedAction: 'stop',
            outcomeText: '伤者已送医检查无大碍，已承担 ¥80 医疗赔付并记录事故档案。',
          },
          {
            id: 'settle_fast',
            label: '陪同检查并当场赔付 ¥110 诚恳致歉',
            hint: '避免平台封停 · 赔付 ¥110',
            tone: 'danger',
            cashDelta: -110,
            moodDelta: -22,
            comfortDelta: -30,
            speedAction: 'stop',
            outcomeText: '确认行人仅皮外擦伤后赔付 ¥110 达成和解，切记礼让斑马线！',
          },
        ],
      }

    case 'scam_pedestrian':
      return {
        id: uid,
        kind,
        badge: '警惕碰瓷',
        title: `${roadName}路边有人突然扑倒喊你撞人！`,
        description: '你明明提前两米就刹停了，对方却顺势躺在你 Aion Y 车头前大喊：「哎哟腿断了！不给五百块别想走！」',
        options: [
          {
            id: 'dashcam_110',
            label: '锁好车门指着行车记录仪，直接拨打 110',
            hint: '拆穿碰瓷零赔付 · 乘客拍手叫好 +14 好感',
            tone: 'primary',
            cashDelta: 0,
            moodDelta: 14,
            comfortDelta: 0,
            speedAction: 'stop',
            outcomeText: '对方一听有高清行车记录仪和 110，立马爬起来灰溜溜跑了！乘客狂赞你冷静！',
          },
          {
            id: 'pay_scam',
            label: '怕耽误接单，破财消灾掏 ¥80 打发',
            hint: '白亏 ¥80 · 乘客觉得窝囊',
            tone: 'danger',
            cashDelta: -80,
            moodDelta: -8,
            comfortDelta: -5,
            speedAction: 'stop',
            outcomeText: '白白被碰瓷讹走 ¥80，气得直拍方向盘。',
          },
        ],
      }

    case 'ac_request':
      return {
        id: uid,
        kind,
        badge: '乘客互动',
        speaker: pname,
        title: `${pname}请求调节车内空调`,
        description: '「师傅，广州今天挺闷热的，麻烦把空调风量开大一点、温度调到 23 度行吗？」',
        options: [
          {
            id: 'ac_yes',
            label: '马上调至 23°C 舒适风',
            hint: '微耗电 -2% · 乘客好感 +10 · 提升好评率',
            tone: 'primary',
            cashDelta: 0,
            moodDelta: 10,
            comfortDelta: 4,
            batteryDelta: -2,
            markAc: true,
            outcomeText: `${pname}满意点头：「凉快多了，谢谢师傅！」`,
          },
          {
            id: 'ac_no',
            label: '省电婉拒，说开窗通风就行',
            hint: '省电但乘客体验下降',
            tone: 'neutral',
            cashDelta: 0,
            moodDelta: -12,
            comfortDelta: 0,
            outcomeText: '车外热浪灌进来，乘客擦着汗没再说话。',
          },
        ],
      }

    case 'rush_request':
      return {
        id: uid,
        kind,
        badge: '乘客催促',
        speaker: pname,
        title: `${pname}焦急催促开快点`,
        description: '「师傅我真赶时间！前面黄灯要不冲一下？快点到我给你多发 ¥10 红包！」',
        options: [
          {
            id: 'safe_fast',
            label: '坚持守交规绝不闯灯，但在限速内高效变道',
            hint: '零违章 · 既保安全又争取好评',
            tone: 'primary',
            cashDelta: 6,
            moodDelta: 8,
            comfortDelta: 0,
            outcomeText: '你解释闯灯危险并丝滑走完最优路线，乘客理解并补发了 ¥6 感谢费。',
          },
          {
            id: 'refuse_cold',
            label: '冷淡回复“急的话早点出门”',
            hint: '守交规但容易引发口角差评',
            tone: 'danger',
            cashDelta: 0,
            moodDelta: -16,
            comfortDelta: 0,
            outcomeText: '车厢瞬间陷入尴尬沉默，乘客一路黑着脸。',
          },
        ],
      }

    case 'lost_item':
      return {
        id: uid,
        kind,
        badge: '下车提醒',
        speaker: pname,
        title: '发现后座遗落了一部手机与雨伞！',
        description: `${pname}刚推门下车，你回头扫了一眼后排座椅，发现对方把手机和折伞忘在座上了。`,
        options: [
          {
            id: 'return_item',
            label: '立刻摇窗喊住乘客归还物品',
            hint: '必获五星好评 + 感谢小费 ¥10',
            tone: 'primary',
            cashDelta: 10,
            moodDelta: 20,
            comfortDelta: 5,
            outcomeText: `${pname}感激不尽：「太感谢师傅了！差点丢了工作手机，这点心意一定收下！」`,
          },
          {
            id: 'ignore_item',
            label: '没注意直接开走',
            hint: '事后遭平台报失投诉扣款 ¥20',
            tone: 'danger',
            cashDelta: -20,
            moodDelta: -30,
            comfortDelta: 0,
            outcomeText: '刚开出两条街就接到平台失物追责与投诉扣款 -¥20。',
          },
        ],
      }
  }
}

/** 根据本趟行程真实表现生成乘客好评 / 差评 */
export function evaluateTaxiReview(order: TaxiRideOrder, comfort: number): TaxiReview {
  let score = order.moodScore
  const tags: string[] = []

  if (order.seatbeltReminded) {
    score += 8
    tags.push('贴心提醒安全带')
  } else {
    score -= 10
    tags.push('未提醒系安全带')
  }
  if (order.acAdjusted) tags.push('空调舒适')

  if (comfort >= 85) {
    score += 10
    tags.push('驾驶超稳')
  } else if (comfort < 60) {
    score -= 18
    tags.push('急刹颠簸')
  }

  if (order.violationsInTrip > 0) {
    score -= order.violationsInTrip * 14
    tags.push(`交通违章×${order.violationsInTrip}`)
  } else {
    tags.push('严守交规')
  }

  if (order.accidentsInTrip > 0) {
    score -= order.accidentsInTrip * 18
    tags.push('途中碰撞')
  }

  const clamped = Math.max(0, Math.min(100, score))
  if (clamped >= 86) {
    return {
      rating: 5,
      good: true,
      tags,
      text: `${order.passengerName}给出五星好评：「Aion Y 空间宽敞，师傅提醒系安全带又守交规，开得稳当！」`,
    }
  }
  if (clamped >= 68) {
    return {
      rating: 4,
      good: true,
      tags,
      text: `${order.passengerName}给出四星好评：「整体挺顺利的，按时送达，辛苦师傅啦。」`,
    }
  }
  if (clamped >= 48) {
    return {
      rating: 3,
      good: false,
      tags,
      text: `${order.passengerName}给出中差评：「路上有些颠簸或小状况，希望下次开更稳点。」`,
    }
  }
  return {
    rating: clamped >= 25 ? 2 : 1,
    good: false,
    tags,
    text: `${order.passengerName}给出差评：「这趟坐得提心吊胆，有违章或碰撞，体验不好。」`,
  }
}

export function taxiPoiTarget(poiId: string) {
  return poiById(poiId)
}
