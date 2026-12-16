import { RIVER_MAX_Z, RIVER_MIN_Z } from './roads'

export type DistrictStyle = 'cbd' | 'oldtown' | 'village' | 'haizhu' | 'park'

export interface GzBlock {
  id: string
  name: string
  region: string
  district: DistrictStyle
  minX: number
  maxX: number
  minZ: number
  maxZ: number
}

/**
 * 广州 3.2km × 2.4km 八大片区全部街区地块（共 33 个封闭街区）：
 * 退线规则严格按道路等级：A级(28m)退18m、B级(24m)退16m、C级(16m)退12m、C级(14m)退11m、D级微巷(7m)退5.5m。
 */
export const GZ_BLOCKS: readonly GzBlock[] = [
  // === 第一排：黄埔大道(-1020) ~ 天河路(-620)，Z ∈ [-1002, -638] ===
  { id: 'n1', name: '西关老城北', region: '老西关 · 骑楼老城', district: 'oldtown', minX: -1428, maxX: -1161, minZ: -1002, maxZ: -638 },
  { id: 'n2', name: '上下九北街坊', region: '老西关 · 骑楼老城', district: 'oldtown', minX: -1139, maxX: -876, minZ: -1002, maxZ: -638 },
  { id: 'n3', name: '越秀老城北', region: '老西关 · 越秀', district: 'oldtown', minX: -844, maxX: -512, minZ: -1002, maxZ: -638 },
  { id: 'n4', name: '体育西商圈西', region: '天河体育西商圈', district: 'cbd', minX: -488, maxX: -136, minZ: -1002, maxZ: -638 },
  { id: 'n5', name: '天河城广场', region: '天河体育西商圈', district: 'cbd', minX: -104, maxX: 244, minZ: -1002, maxZ: -638 },
  { id: 'n6', name: '正佳 · 体育东', region: '天河体育西商圈', district: 'cbd', minX: 276, maxX: 604, minZ: -1002, maxZ: -638 },
  { id: 'n7', name: '岗顶数码街', region: '石牌东 · 岗顶城中村', district: 'village', minX: 636, maxX: 1028, minZ: -1002, maxZ: -638 },
  { id: 'n8', name: '石牌东握手楼北', region: '石牌东 · 岗顶城中村', district: 'village', minX: 1052, maxX: 1428, minZ: -1002, maxZ: -638 },

  // === 第二排：天河路(-620) ~ 花城大道(-240)，东西两侧被 D 级微巷(-430)上下切分 ===
  // 西侧两列（被西关麻石里弄 z=-430 切为上下两半，留出 7m 微巷 + 1.5m 退线 -> [-602,-435.5] 与 [-424.5,-258]）
  { id: 'm1a', name: '西关骑楼写字楼', region: '老西关 · 骑楼老城', district: 'oldtown', minX: -1428, maxX: -1161, minZ: -602, maxZ: -436 },
  { id: 'm1b', name: '西关麻石巷南', region: '老西关 · 骑楼老城', district: 'oldtown', minX: -1428, maxX: -1161, minZ: -424, maxZ: -258 },
  { id: 'm2a', name: '老西关茶楼街', region: '老西关 · 骑楼老城', district: 'oldtown', minX: -1139, maxX: -876, minZ: -602, maxZ: -436 },
  { id: 'm2b', name: '人民南老骑楼', region: '老西关 · 骑楼老城', district: 'oldtown', minX: -1139, maxX: -876, minZ: -424, maxZ: -258 },
  // 中央四列（Z ∈ [-602, -258]）
  { id: 'm3', name: '越秀五羊社区', region: '老西关 · 越秀', district: 'oldtown', minX: -844, maxX: -512, minZ: -602, maxZ: -258 },
  { id: 'm4', name: '五羊新城商住', region: '珠江新城 CBD', district: 'cbd', minX: -488, maxX: -136, minZ: -602, maxZ: -258 },
  { id: 'm5', name: '珠江新城西塔北', region: '珠江新城 CBD', district: 'cbd', minX: -104, maxX: 244, minZ: -602, maxZ: -258 },
  { id: 'm6', name: '珠江新城东塔北', region: '珠江新城 CBD', district: 'cbd', minX: 276, maxX: 604, minZ: -602, maxZ: -258 },
  // 东侧两列（被石牌东穿村微巷 z=-430 切分为上下两半）
  { id: 'm7a', name: '石牌东老街 · 201', region: '石牌东 · 岗顶城中村', district: 'village', minX: 636, maxX: 1028, minZ: -602, maxZ: -436 },
  { id: 'm7b', name: '石牌东汤面食街', region: '石牌东 · 岗顶城中村', district: 'village', minX: 636, maxX: 1028, minZ: -424, maxZ: -258 },
  { id: 'm8a', name: '员村握手楼北', region: '石牌东 · 岗顶城中村', district: 'village', minX: 1052, maxX: 1428, minZ: -602, maxZ: -436 },
  { id: 'm8b', name: '员村街坊商住', region: '石牌东 · 岗顶城中村', district: 'village', minX: 1052, maxX: 1428, minZ: -424, maxZ: -258 },

  // === 第三排（滨江排）：花城大道(-240) ~ 临江大道(+120)，Z ∈ [-222, +102] ===
  { id: 'r1', name: '沿江西骑楼群', region: '老西关 · 骑楼老城', district: 'oldtown', minX: -1428, maxX: -1161, minZ: -222, maxZ: 102 },
  { id: 'r2', name: '海珠桥北老街', region: '老西关 · 骑楼老城', district: 'oldtown', minX: -1139, maxX: -876, minZ: -222, maxZ: 102 },
  { id: 'r3', name: '二沙岛北岸社区', region: '老西关 · 越秀', district: 'oldtown', minX: -844, maxX: -512, minZ: -222, maxZ: 102 },
  { id: 'r4', name: '珠城西滨江楼群', region: '珠江新城 CBD', district: 'cbd', minX: -488, maxX: -136, minZ: -222, maxZ: 102 },
  { id: 'r5', name: '花城广场 · 西塔', region: '珠江新城 CBD', district: 'park', minX: -104, maxX: 244, minZ: -222, maxZ: 102 },
  { id: 'r6', name: '花城广场 · 东塔', region: '珠江新城 CBD', district: 'park', minX: 276, maxX: 604, minZ: -222, maxZ: 102 },
  { id: 'r7', name: '猎德水乡高层社区', region: '猎德 · 临江社区', district: 'cbd', minX: 636, maxX: 1028, minZ: -222, maxZ: 102 },
  { id: 'r8', name: '临江东滨江社区', region: '猎德 · 临江社区', district: 'village', minX: 1052, maxX: 1428, minZ: -222, maxZ: 102 },

  // === 第四排（南岸海珠区）：阅江西路(+440) ~ 新港中路(+1020) ===
  { id: 's1', name: '海珠赤岗老街', region: '海珠 · 客村赤岗', district: 'haizhu', minX: -1428, maxX: -876, minZ: 458, maxZ: 1004 },
  // 客村片区被客村捷径微巷 z=730 切分为南北两块（6-8楼楼梯房主力区）
  { id: 's2a', name: '海珠客村步梯北', region: '海珠 · 客村赤岗', district: 'haizhu', minX: -844, maxX: -512, minZ: 458, maxZ: 724 },
  { id: 's2b', name: '海珠客村步梯南', region: '海珠 · 客村赤岗', district: 'haizhu', minX: -844, maxX: -512, minZ: 736, maxZ: 1004 },
  { id: 's3a', name: '客村城中村北', region: '海珠 · 客村赤岗', district: 'haizhu', minX: -488, maxX: -136, minZ: 458, maxZ: 724 },
  { id: 's3b', name: '客村城中村南', region: '海珠 · 客村赤岗', district: 'haizhu', minX: -488, maxX: -136, minZ: 736, maxZ: 1004 },
  // 广州塔广场（中央 708m × 546m 开阔滨江广场）
  { id: 's4', name: '广州塔广场', region: '海珠 · 广州塔', district: 'park', minX: -104, maxX: 604, minZ: 458, maxZ: 1004 },
  { id: 's5', name: '琶洲西总部商区', region: '海珠 · 琶洲西岸', district: 'cbd', minX: 636, maxX: 1024, minZ: 458, maxZ: 1004 },
  { id: 's6', name: '琶洲东会展中心', region: '海珠 · 琶洲西岸', district: 'cbd', minX: 1056, maxX: 1424, minZ: 458, maxZ: 1004 },
]

export function districtNameAt(x: number, z: number): string {
  if (z > RIVER_MIN_Z - 18 && z < RIVER_MAX_Z + 18) return '珠江江面'
  if (z >= RIVER_MAX_Z + 18) {
    if (x < -130) return '海珠 · 客村赤岗'
    if (x > 625) return '海珠 · 琶洲西岸'
    return '海珠 · 广州塔'
  }
  if (x < -860) return '老西关 · 骑楼老城'
  if (x < -495) return '老西关 · 越秀'
  if (x > 625) {
    return z < -240 ? '石牌东 · 岗顶城中村' : '猎德 · 临江社区'
  }
  if (z < -620) return '天河体育西商圈'
  return '珠江新城 CBD'
}
