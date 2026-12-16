export type PoiKind = 'home' | 'shop' | 'dropoff' | 'charger' | 'repair' | 'guard'

export interface GzPoi {
  id: string
  name: string
  kind: PoiKind
  roadId: string
  /** 路边可停靠/触发坐标（严格位于所有街区建筑碰撞盒外部） */
  parkX: number
  parkZ: number
  parkRadius: number
  /** 建筑临街前沿地面锚点与朝向（对齐 06 半写实 Blender GLB 槽位规范） */
  anchorX: number
  anchorZ: number
  facingYaw: number
  /** 安全车位标记（false 表示无人看管点，供 07 未锁车失窃判定） */
  safeParking: boolean
  buildingMeta?: {
    floors: number
    hasElevator: boolean
    hasLocker?: boolean
    hasGuardPost?: boolean
  }
}

/** 覆盖广州八大片区的 28 个核心语义 POI（均锚定街区外缘，零压墙、全连通） */
export const GZ_POIS: readonly GzPoi[] = [
  // === 1. 住所（石牌东老街握手楼 201 室） ===
  {
    id: 'home.shipai_201',
    name: '石牌东 201 住处',
    kind: 'home',
    roadId: 'shipai',
    parkX: 1034,
    parkZ: -520,
    parkRadius: 10,
    anchorX: 1028,
    anchorZ: -520,
    facingYaw: Math.PI / 2,
    safeParking: true,
    buildingMeta: { floors: 2, hasElevator: false },
  },

  // === 2. 餐饮与商铺（8 处） ===
  {
    id: 'shop.xiaoman',
    name: '石牌东 · 小满面馆',
    kind: 'shop',
    roadId: 'shipai',
    parkX: 1034,
    parkZ: -345,
    parkRadius: 10,
    anchorX: 1028,
    anchorZ: -345,
    facingYaw: Math.PI / 2,
    safeParking: true,
  },
  {
    id: 'shop.tangshui',
    name: '花城大道 · 糖水铺',
    kind: 'shop',
    roadId: 'huacheng',
    parkX: 460,
    parkZ: -229,
    parkRadius: 11,
    anchorX: 460,
    anchorZ: -222,
    facingYaw: Math.PI,
    safeParking: true,
  },
  {
    id: 'shop.tianhe_tea',
    name: '天河城 · 茶饮站',
    kind: 'shop',
    roadId: 'tianhe',
    parkX: 80,
    parkZ: -631,
    parkRadius: 11,
    anchorX: 80,
    anchorZ: -638,
    facingYaw: 0,
    safeParking: true,
  },
  {
    id: 'shop.tiyuxi_roast',
    name: '体育西 · 广式烧腊',
    kind: 'shop',
    roadId: 'tianhe',
    parkX: -320,
    parkZ: -631,
    parkRadius: 11,
    anchorX: -320,
    anchorZ: -638,
    facingYaw: 0,
    safeParking: true,
  },
  {
    id: 'shop.zaocha',
    name: '老西关 · 骑楼早茶',
    kind: 'shop',
    roadId: 'xiguan_w',
    parkX: -1434,
    parkZ: -110,
    parkRadius: 10,
    anchorX: -1428,
    anchorZ: -110,
    facingYaw: -Math.PI / 2,
    safeParking: false,
  },
  {
    id: 'shop.niuzabao',
    name: '上下九 · 牛杂煲',
    kind: 'shop',
    roadId: 'shangxiajiu',
    parkX: -1145,
    parkZ: -520,
    parkRadius: 10,
    anchorX: -1139,
    anchorZ: -520,
    facingYaw: -Math.PI / 2,
    safeParking: false,
  },
  {
    id: 'shop.kecun_beef',
    name: '客村 · 潮汕牛肉粉',
    kind: 'shop',
    roadId: 'kecun',
    parkX: -506,
    parkZ: 600,
    parkRadius: 10,
    anchorX: -512,
    anchorZ: 600,
    facingYaw: Math.PI / 2,
    safeParking: false,
  },
  {
    id: 'shop.liede_salad',
    name: '猎德 · 轻食坊',
    kind: 'shop',
    roadId: 'liede_ave',
    parkX: 629,
    parkZ: -120,
    parkRadius: 10,
    anchorX: 636,
    anchorZ: -120,
    facingYaw: -Math.PI / 2,
    safeParking: true,
  },

  // === 3. 交付楼栋、写字楼与取餐柜（10 处） ===
  {
    id: 'drop.liede_north_locker',
    name: '猎德桥北取餐柜',
    kind: 'dropoff',
    roadId: 'linjiang',
    parkX: 520,
    parkZ: 109,
    parkRadius: 11,
    anchorX: 520,
    anchorZ: 102,
    facingYaw: 0,
    safeParking: true,
    buildingMeta: { floors: 1, hasElevator: false, hasLocker: true },
  },
  {
    id: 'drop.canton_awning',
    name: '阅江西路 · 广州塔蓝棚',
    kind: 'dropoff',
    roadId: 'yuejiang',
    parkX: 240,
    parkZ: 451,
    parkRadius: 12,
    anchorX: 240,
    anchorZ: 458,
    facingYaw: Math.PI,
    safeParking: true,
    buildingMeta: { floors: 1, hasElevator: false, hasGuardPost: true },
  },
  {
    id: 'drop.xiguan_office',
    name: '西关写字楼前台',
    kind: 'dropoff',
    roadId: 'xiguan_w',
    parkX: -1434,
    parkZ: -515,
    parkRadius: 11,
    anchorX: -1428,
    anchorZ: -515,
    facingYaw: -Math.PI / 2,
    safeParking: true,
    buildingMeta: { floors: 12, hasElevator: true, hasGuardPost: true },
  },
  {
    id: 'drop.kecun_7f',
    name: '客村 · 7楼无电梯房',
    kind: 'dropoff',
    roadId: 'kecun',
    parkX: -494,
    parkZ: 860,
    parkRadius: 11,
    anchorX: -488,
    anchorZ: 860,
    facingYaw: -Math.PI / 2,
    safeParking: false,
    buildingMeta: { floors: 7, hasElevator: false, hasGuardPost: true },
  },
  {
    id: 'drop.chigang_8f',
    name: '赤岗 · 8楼老步梯房',
    kind: 'dropoff',
    roadId: 'chigang',
    parkX: -1434,
    parkZ: 720,
    parkRadius: 11,
    anchorX: -1428,
    anchorZ: 720,
    facingYaw: -Math.PI / 2,
    safeParking: false,
    buildingMeta: { floors: 8, hasElevator: false, hasGuardPost: true },
  },
  {
    id: 'drop.pazhou_tower',
    name: '琶洲西总部写字楼',
    kind: 'dropoff',
    roadId: 'yizhou',
    parkX: 1031,
    parkZ: 720,
    parkRadius: 12,
    anchorX: 1024,
    anchorZ: 720,
    facingYaw: Math.PI / 2,
    safeParking: true,
    buildingMeta: { floors: 22, hasElevator: true, hasLocker: true },
  },
  {
    id: 'drop.east_tower',
    name: '珠城东塔大堂',
    kind: 'dropoff',
    roadId: 'huacheng',
    parkX: 360,
    parkZ: -229,
    parkRadius: 11,
    anchorX: 360,
    anchorZ: -222,
    facingYaw: Math.PI,
    safeParking: true,
    buildingMeta: { floors: 36, hasElevator: true, hasLocker: true },
  },
  {
    id: 'drop.liede_apt',
    name: '猎德高层电梯小区',
    kind: 'dropoff',
    roadId: 'linjiang',
    parkX: 830,
    parkZ: 109,
    parkRadius: 11,
    anchorX: 830,
    anchorZ: 102,
    facingYaw: 0,
    safeParking: true,
    buildingMeta: { floors: 18, hasElevator: true, hasGuardPost: true },
  },
  {
    id: 'drop.tiyuxi_cbd',
    name: '体育西商务楼',
    kind: 'dropoff',
    roadId: 'huacheng',
    parkX: -310,
    parkZ: -251,
    parkRadius: 11,
    anchorX: -310,
    anchorZ: -258,
    facingYaw: 0,
    safeParking: true,
    buildingMeta: { floors: 24, hasElevator: true, hasLocker: true },
  },
  {
    id: 'drop.yuancun_6f',
    name: '员村 · 6楼老居民楼',
    kind: 'dropoff',
    roadId: 'yuancun',
    parkX: 1434,
    parkZ: -330,
    parkRadius: 10,
    anchorX: 1428,
    anchorZ: -330,
    facingYaw: Math.PI / 2,
    safeParking: false,
    buildingMeta: { floors: 6, hasElevator: false, hasGuardPost: true },
  },

  // === 4. 新能源充换电站（6 处，覆盖全城每 700~900m 可达） ===
  { id: 'charge.shipai', name: '石牌东换电站', kind: 'charger', roadId: 'huacheng', parkX: 820, parkZ: -251, parkRadius: 10, anchorX: 820, anchorZ: -258, facingYaw: 0, safeParking: true },
  { id: 'charge.tianhe', name: '天河城换电站', kind: 'charger', roadId: 'tianhe', parkX: 430, parkZ: -631, parkRadius: 10, anchorX: 430, anchorZ: -638, facingYaw: 0, safeParking: true },
  { id: 'charge.liede_north', name: '猎德桥北换电站', kind: 'charger', roadId: 'linjiang', parkX: 740, parkZ: 109, parkRadius: 10, anchorX: 740, anchorZ: 102, facingYaw: 0, safeParking: true },
  { id: 'charge.xiguan', name: '老西关换电站', kind: 'charger', roadId: 'huacheng', parkX: -1010, parkZ: -251, parkRadius: 10, anchorX: -1010, anchorZ: -258, facingYaw: 0, safeParking: true },
  { id: 'charge.yuejiang', name: '阅江西路换电站', kind: 'charger', roadId: 'yuejiang', parkX: 450, parkZ: 451, parkRadius: 10, anchorX: 450, anchorZ: 458, facingYaw: Math.PI, safeParking: true },
  { id: 'charge.kecun', name: '海珠客村换电站', kind: 'charger', roadId: 'xingang', parkX: -320, parkZ: 1011, parkRadius: 10, anchorX: -320, anchorZ: 1004, facingYaw: 0, safeParking: true },

  // === 5. 补胎与车辆快修点（2 处） ===
  { id: 'repair.liede', name: '猎德快修补胎点', kind: 'repair', roadId: 'liede_ave', parkX: 629, parkZ: -330, parkRadius: 10, anchorX: 636, anchorZ: -330, facingYaw: -Math.PI / 2, safeParking: true },
  { id: 'repair.yuexiu', name: '越秀南修车档', kind: 'repair', roadId: 'yuexiu', parkX: -506, parkZ: -330, parkRadius: 10, anchorX: -512, anchorZ: -330, facingYaw: Math.PI / 2, safeParking: true },

  // === 6. 社区保安门岗（2 处，保留红凳联动） ===
  { id: 'guard.south_gate', name: '石牌东社区南门岗', kind: 'guard', roadId: 'huacheng', parkX: 1230, parkZ: -251, parkRadius: 10, anchorX: 1230, anchorZ: -258, facingYaw: 0, safeParking: true },
  { id: 'guard.liede_east', name: '猎德社区门岗', kind: 'guard', roadId: 'huacheng', parkX: 880, parkZ: -229, parkRadius: 10, anchorX: 880, anchorZ: -222, facingYaw: Math.PI, safeParking: true },
]

export function poiById(id: string): GzPoi {
  const found = GZ_POIS.find(p => p.id === id)
  if (!found) throw new Error(`未找到广州地标 POI: ${id}`)
  return found
}
