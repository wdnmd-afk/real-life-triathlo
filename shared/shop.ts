/**
 * 羊城首页商店权威商品目录与玩家资产契约（前后端共用，零 DOM / Three.js 依赖）。
 * 全部价格与加成为策划试配值，以服务端计算为准。
 */

export type ShopCategory = 'scooter' | 'car' | 'house' | 'gear'

export interface ShopItem {
  id: string
  category: ShopCategory
  name: string
  tagline: string
  price: number
  /** 开局自带基准项（不可重复购买，可用于切换回默认出勤/居住） */
  starter?: boolean
  /** 车库 3D/主视觉聚焦镜头提示 */
  previewFocus?: 'scooter' | 'car'
  /** 核心特性要点 */
  highlights: string[]
}

export interface PlayerAssets {
  ownedIds: string[]
  equippedScooterId: string
  equippedCarId: string
  equippedHouseId: string
  /** 商店请求幂等去重表（保留最近 32 条） */
  processedOpIds: string[]
}

export type ShopAction =
  | { type: 'buy'; itemId: string }
  | { type: 'equip'; itemId: string }

export interface ShopRequestBody {
  version: number
  opId: string
  action: ShopAction
}

export const SHOP_CATEGORY_LABEL: Record<ShopCategory, string> = {
  scooter: '电动车',
  car: '小汽车',
  house: '买房置业',
  gear: '生活与装备',
}

export const SHOP_CATALOG: readonly ShopItem[] = [
  // === 1. 电动车 ===
  {
    id: 'scooter.basic',
    category: 'scooter',
    name: '九号基础款外卖电动车',
    tagline: '开局自有 · 灵活穿行城中村微巷',
    price: 0,
    starter: true,
    previewFocus: 'scooter',
    highlights: ['满电参考续航 2,400m', '无字亮黄牛津布软质保温箱', '全城 D 级微巷可抄近路'],
  },
  {
    id: 'scooter.long',
    category: 'scooter',
    name: '九号长续航款电动车',
    tagline: '双电池仓扩容 · 跨江连跑少补电',
    price: 90,
    previewFocus: 'scooter',
    highlights: ['满电参考续航 4,200m（提升 75%）', '深海蓝灰金属漆 + 挡风护手', '长距跨江与连续两班更从容'],
  },
  {
    id: 'scooter.steady',
    category: 'scooter',
    name: '九号稳送高配款电动车',
    tagline: '弹簧减震硬壳餐箱 · 稳送防洒漏',
    price: 150,
    previewFocus: 'scooter',
    highlights: ['满电参考续航 3,600m', '防倾倒减震硬壳餐箱保护汤面', '钛银护杠 + 双透镜 LED 大灯'],
  },

  // === 2. 小汽车（网约车按单计件 + 私人座驾） ===
  {
    id: 'car.aion_y',
    category: 'car',
    name: '平台网约车 · 广汽埃安 Aion Y',
    tagline: '默认出勤 · 按单计费免购车门槛',
    price: 0,
    starter: true,
    previewFocus: 'car',
    highlights: ['粤A·D8688 新能源纯电 SUV', '自由抢单 + 系统派单按单实时结算', '平稳送客享乘客好评与服务奖'],
  },
  {
    id: 'car.econ',
    category: 'car',
    name: '自有经济型纯电轿车',
    tagline: '告别租车抽成 · 每单实得显著提升',
    price: 210,
    previewFocus: 'car',
    highlights: ['自有产权免平台日租成本', '低风阻三厢纯电，能耗更省', '长期跑网约车约 7~8 班回本（试配）'],
  },
  {
    id: 'car.comfort',
    category: 'car',
    name: '自有舒适型商务纯电专车',
    tagline: '升级专车档位 · 解锁高单价与服务奖',
    price: 360,
    previewFocus: 'car',
    highlights: ['曜石蓝灰商务座舱，静谧宽敞', '高分平稳完成每单享额外专车服务奖', '支持高端商务区机场/CBD 优质订单'],
  },
  {
    id: 'car.gt',
    category: 'car',
    name: '珠城高配新能源轿跑 GT',
    tagline: '羊城夜景排面 · 长期攒钱梦想座驾',
    price: 1200,
    previewFocus: 'car',
    highlights: ['低趴流线双电机轿跑姿态', '贯穿尾灯 + 顶级操控手感', '自有资产永久保留，见证人生跃升'],
  },

  // === 3. 买房置业 ===
  {
    id: 'house.shipai_201',
    category: 'house',
    name: '石牌东握手楼 201 室（租住）',
    tagline: '初始落脚点 · 充满烟火气的城中村单间',
    price: 0,
    starter: true,
    highlights: ['临近石牌东小满面馆与换电站', '楼下雨棚方便停放电动车', '需定期支付房租'],
  },
  {
    id: 'house.kecun_apt',
    category: 'house',
    name: '海珠客村 · 精装电梯一居',
    tagline: '人生第一套自有房 · 告别交租焦虑',
    price: 2800,
    highlights: ['自有产权小户型，采光通透', '下楼直达阅江西路与广州大桥', '居家休息恢复更舒适'],
  },
  {
    id: 'house.liede_loft',
    category: 'house',
    name: '猎德滨江 · 复式江景公寓',
    tagline: '毗邻珠江新城 CBD · 推窗见猎德大桥',
    price: 6800,
    highlights: ['双层挑高复式 + 专属地下充电车位', '通勤天河、珠城与海珠效率拉满', '羊城站稳脚跟的标志资产'],
  },
  {
    id: 'house.zhujiang_penthouse',
    category: 'house',
    name: '珠江新城 · 小蛮腰一线江景大平层',
    tagline: '羊城终极置业 · 尽览珠江华灯璀璨',
    price: 16800,
    highlights: ['270° 俯瞰广州塔与珠江双塔夜景', '豪华私人车库可停放多台座驾', '从 180 元起步的长期人生巅峰目标'],
  },

  // === 4. 其余生活与职业装备 ===
  {
    id: 'gear.powerbank',
    category: 'gear',
    name: '20000mAh 超级快充充电宝',
    tagline: '跑单不断电 · 全天候稳守派单大厅',
    price: 38,
    highlights: ['虚拟 iPhone 持续亮屏不焦虑', '兼顾外卖与网约车全天听单'],
  },
  {
    id: 'gear.raincoat',
    category: 'gear',
    name: '高可视反光冲锋雨衣',
    tagline: '广式雷阵雨必备 · 保持干爽体面',
    price: 45,
    highlights: ['夜间反光条提升主干道骑行安全', '减少雨天跑单衣服污渍与狼狈感'],
  },
  {
    id: 'gear.smart_lock',
    category: 'gear',
    name: '蓝牙 GPS 智能防盗车锁',
    tagline: '老街临停更安心 · 降低失窃风险',
    price: 55,
    highlights: ['老西关、客村无人看管点临停防护', '手机端随时查看车辆定位'],
  },
  {
    id: 'gear.thermos',
    category: 'gear',
    name: '恒温防洒分隔餐箱内胆',
    tagline: '汤面冷饮分舱固定 · 守护好评率',
    price: 68,
    highlights: ['冷热分隔保温，减少杯盖松动', '多单连跑稳住准时与餐品完整度'],
  },
  {
    id: 'gear.dashcam',
    category: 'gear',
    name: '4K 双录高清行车记录仪',
    tagline: '网约车防碰瓷神器 · 一键还原真相',
    price: 85,
    highlights: ['遇碰瓷、恶意别车或纠纷直接提供铁证', '车内前后双录保障司乘权益'],
  },
  {
    id: 'gear.massage_gun',
    category: 'gear',
    name: '专业筋膜枪 + 护膝套装',
    tagline: '楼梯房跑单回血利器 · 保护膝盖体力',
    price: 120,
    highlights: ['6~8 楼无电梯爬楼后缓解酸痛', '居家休整更快恢复满格体力'],
  },
]

export function shopItemById(id: string): ShopItem | undefined {
  return SHOP_CATALOG.find(item => item.id === id)
}

/** 首页车库电动车装备 ID -> manifest.json 3D 模型资产 ID 映射 */
export function scooterAssetIdByShopId(shopId?: string): string {
  if (shopId === 'scooter.long') return 'gz-scooter-03'
  if (shopId === 'scooter.steady') return 'gz-scooter-04'
  return 'gz-scooter-02'
}

export function defaultPlayerAssets(): PlayerAssets {
  return {
    ownedIds: ['scooter.basic', 'car.aion_y', 'house.shipai_201'],
    equippedScooterId: 'scooter.basic',
    equippedCarId: 'car.aion_y',
    equippedHouseId: 'house.shipai_201',
    processedOpIds: [],
  }
}
