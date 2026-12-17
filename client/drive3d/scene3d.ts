import * as THREE from 'three'
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js'
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js'
import { AssetRegistry, findNodeByName } from './assetRegistry'
import { driveSettingsState } from '../driveSettings'
import { createDriverRig } from './driverRig'
import type { LoadedBuildingTemplate, LoadedSceneTemplate } from './assetRegistry'
import { BODY_DIMENSIONS, obbAxes } from './collision3d'
import type { OBB } from './collision3d'
import type { DriveEngine3D, PlayerVehicleKind, WeatherMode } from './physics3d'
import { TaxiVisuals } from './taxiVisuals'
import type { TaxiHotSwapSummary, TaxiProjectedMarkers, TaxiVisualInput } from './taxiVisuals'
import type { DynamicEntity } from './traffic3d'
import {
  BRIDGE_END_Z,
  BRIDGE_START_Z,
  bridgeDeckY,
  CHUNK_SIZE,
  chunkCoordAt,
  CITY_BLOCKS,
  getBikeLaneBarrierSegments,
  GUANGZHOU_BRIDGE_X,
  HAIZHU_BRIDGE_X,
  INTERSECTIONS,
  LIEDE_BRIDGE_X,
  POIS,
  RIVER_MAX_Z,
  RIVER_MIN_Z,
  roadHeightAt,
  ROADS,
  signalStateAt,
  WORLD_HALF_X,
  WORLD_HALF_Z,
} from './world'
import type { GzPoi, IntersectionDef } from './world'

export type CameraMode = 'third' | 'first' | 'top'

interface DynamicMeshEntry {
  group: THREE.Group
  bodyHolder?: THREE.Group
  entity: DynamicEntity
  hazardMats: THREE.MeshBasicMaterial[]
  leftLeg?: THREE.Object3D
  rightLeg?: THREE.Object3D
  leftArm?: THREE.Object3D
  rightArm?: THREE.Object3D
  wheelFront?: THREE.Object3D
  wheelRear?: THREE.Object3D
  hydrated?: boolean
}

type TreeSpecies = 'banyan' | 'kapok' | 'palm'
type NpcCarKind = 'sedan' | 'suv' | 'truck'
type FacilityKind = 'charger' | 'locker' | 'guard' | 'repair' | 'canton_awning' | 'home_stair'

interface TreePlacement {
  cx: number
  cz: number
  x: number
  z: number
  species: TreeSpecies
  scale: number
  yaw: number
}

interface ShopPoiHost {
  poi: GzPoi
  group: THREE.Group
  placeholder: THREE.Group
}

interface FacilityPoiHost {
  poi: GzPoi
  kind: FacilityKind
  group: THREE.Group
  placeholder: THREE.Group
  localZ: number
}

interface TrafficLightRig {
  inter: IntersectionDef
  xRed: THREE.MeshBasicMaterial
  xYellow: THREE.MeshBasicMaterial
  xGreen: THREE.MeshBasicMaterial
  zRed: THREE.MeshBasicMaterial
  zYellow: THREE.MeshBasicMaterial
  zGreen: THREE.MeshBasicMaterial
  xRedStd?: THREE.MeshStandardMaterial
  xYellowStd?: THREE.MeshStandardMaterial
  xGreenStd?: THREE.MeshStandardMaterial
  zRedStd?: THREE.MeshStandardMaterial
  zYellowStd?: THREE.MeshStandardMaterial
  zGreenStd?: THREE.MeshStandardMaterial
  glbGroup: THREE.Group
  procGroup: THREE.Group
}

type BuildingStyle = 'cbd' | 'oldtown' | 'village' | 'haizhu'

interface BuildingPlacement {
  cx: number
  cz: number
  style: BuildingStyle
  variant: 0 | 1
  x: number
  z: number
  yaw: number
  scaleXZ: number
  scaleY: number
  boxW: number
  boxH: number
  boxD: number
}

interface BuildingBatch {
  group: THREE.Group
  items: BuildingPlacement[]
  box: THREE.InstancedMesh
}

interface LoadedBuildingBatch extends BuildingBatch {
  near: Uint8Array
  detail: THREE.InstancedMesh[]
  template: LoadedBuildingTemplate
}

// 保留玩家身边的立面细节。驶离后再多保留一段，避免贴着边界行驶时来回切模。
const TAXI_DETAIL_IN = 80
const TAXI_DETAIL_OUT = 100
const TAXI_LOD_STEP = 10
const TAXI_RENDER_PIXELS = 1920 * 1080
// 主相机只看默认层，日光阴影相机额外看到轻量树影。
const TREE_SHADOW_LAYER = 1

// Three.js 默认仍会遍历隐藏组更新世界矩阵。街区无跨组骨架或物理依赖，
// 可以在再次显示的第一帧统一同步新挂入的模型。
class StreetChunk extends THREE.Group {
  override updateMatrixWorld(force?: boolean) {
    if (this.visible) super.updateMatrixWorld(force)
  }
}

// 距离较远时，护栏的圆管直径小于一个像素。沿用原模型横杆、立柱与 13 根竖条的位置，
// 用双面轮廓代替圆管和倒角，仍可透过间隙看到对向车辆。
function makeDistantFence() {
  const vertices: number[] = []
  const rect = (x: number, width: number, y: number, height: number) => {
    const l = x - width / 2, r = x + width / 2, b = y - height / 2, t = y + height / 2
    vertices.push(l, b, 0, r, b, 0, r, t, 0, l, b, 0, r, t, 0, l, t, 0)
  }
  for (const x of [-1.45, 1.45]) rect(x, 0.09, 0.56, 1.02)
  for (const y of [0.24, 0.94]) rect(0, 2.9, y, 0.045)
  for (let i = -6; i <= 6; i++) rect(i * 0.2, 0.028, 0.59, 0.68)
  const geo = new THREE.BufferGeometry()
  geo.setAttribute('position', new THREE.Float32BufferAttribute(vertices, 3))
  geo.computeVertexNormals()
  return geo
}

const BUILDING_ASSET_ID: Record<BuildingStyle, readonly [string, string]> = {
  village: ['gz-bldg-village', 'gz-bldg-village-b'],
  oldtown: ['gz-bldg-qilou', 'gz-bldg-qilou-b'],
  haizhu: ['gz-bldg-haizhu', 'gz-bldg-haizhu-b'],
  cbd: ['gz-bldg-cbd', 'gz-bldg-cbd-b'],
}

/** 对应 4 款正式 GLB 母版在 Three.js 中的原始包围盒尺寸 [宽X, 高Y, 深Z]（米） */
const BUILDING_BASE_DIM: Record<BuildingStyle, readonly [number, number, number]> = {
  village: [11.83, 18.37, 11.7],
  oldtown: [13.12, 15.86, 11.9],
  haizhu: [16.55, 19.97, 13.14],
  cbd: [24.4, 67.5, 24.6],
}

const TREE_ASSET_ID: Record<TreeSpecies, string> = {
  banyan: 'gz-tree-banyan',
  kapok: 'gz-tree-kapok',
  palm: 'gz-tree-palm',
}

const NPC_CAR_ASSET_ID: Record<NpcCarKind, string> = {
  sedan: 'gz-npc-sedan',
  suv: 'gz-npc-suv',
  truck: 'gz-npc-truck',
}

/** 广州街头多品牌 NPC 车辆资产池（对齐已入库精模，保持各车型 OBB 包络贴合） */
const NPC_BRAND_POOL_IDS = [
  'gz-npc-car-byd',
  'gz-npc-car-gztaxi',
  'gz-npc-car-tesla',
  'gz-npc-car-bba',
  'gz-npc-car-suv-luxury',
  'gz-npc-car-van',
  'gz-npc-bus-gz',
  'gz-npc-sedan',
  'gz-npc-suv',
  'gz-npc-truck',
] as const

const NPC_BRAND_KEEP_PAINT = new Set<string>(['gz-npc-car-gztaxi', 'gz-npc-car-bba', 'gz-npc-bus-gz'])

const FACILITY_ASSET_ID: Record<FacilityKind, string> = {
  charger: 'gz-charger-cabinet',
  locker: 'gz-delivery-locker',
  guard: 'gz-guard-booth',
  repair: 'gz-facility-repair-shop',
  canton_awning: 'gz-prop-canton-awning',
  home_stair: 'gz-home-201-stair',
}

/** 8 处商铺按真实广府业态匹配 3 套门面母版（传统街坊 / 现代茶饮轻食 / 广式明档烧腊糖水） */
const SHOP_MODEL_ID: Record<string, string> = {
  'shop.tianhe_tea': 'gz-shop-modern',
  'shop.liede_salad': 'gz-shop-modern',
  'shop.tiyuxi_roast': 'gz-shop-roast',
  'shop.tangshui': 'gz-shop-roast',
  'shop.niuzabao': 'gz-shop-roast',
}

interface ShopTheme {
  awningHex: number
  signBg: string
  signFg: string
  signBorder: string
  tickets: readonly [string, string]
}

const SHOP_THEMES: Record<string, ShopTheme> = {
  'shop.xiaoman': { awningHex: 0x235a4c, signBg: '#b83e2f', signFg: '#f8f2e0', signBorder: '#e5dfcf', tickets: ['#21', '#27'] },
  'shop.tangshui': { awningHex: 0x9c4e29, signBg: '#a8422b', signFg: '#fcf4df', signBorder: '#e8d8b5', tickets: ['#14', '#19'] },
  'shop.tianhe_tea': { awningHex: 0x266564, signBg: '#1e5059', signFg: '#f2faf7', signBorder: '#cce3dc', tickets: ['#31', '#36'] },
  'shop.tiyuxi_roast': { awningHex: 0x8a3028, signBg: '#a63326', signFg: '#fdf0d5', signBorder: '#e8c488', tickets: ['#08', '#12'] },
  'shop.zaocha': { awningHex: 0x2e5c44, signBg: '#8f3b28', signFg: '#f7eccd', signBorder: '#d9be82', tickets: ['#42', '#45'] },
  'shop.niuzabao': { awningHex: 0x8f3a25, signBg: '#9e3824', signFg: '#faf0dc', signBorder: '#e3c798', tickets: ['#53', '#58'] },
  'shop.kecun_beef': { awningHex: 0x275469, signBg: '#9c362c', signFg: '#f8f2e2', signBorder: '#e0d6be', tickets: ['#61', '#66'] },
  'shop.liede_salad': { awningHex: 0x38694f, signBg: '#275947', signFg: '#f5f8f0', signBorder: '#d2e0d4', tickets: ['#74', '#79'] },
}

const DEFAULT_SHOP_THEME: ShopTheme = {
  awningHex: 0x235a4c,
  signBg: '#b83e2f',
  signFg: '#f8f2e0',
  signBorder: '#e5dfcf',
  tickets: ['#21', '#27'],
}

function makeTicketTexture(ticketNo: string): THREE.CanvasTexture {
  const canvas = document.createElement('canvas')
  canvas.width = 128
  canvas.height = 160
  const ctx = canvas.getContext('2d')!
  ctx.fillStyle = '#f8f4ea'
  ctx.fillRect(0, 0, 128, 160)
  ctx.fillStyle = '#22262c'
  ctx.fillRect(12, 14, 104, 16)
  ctx.fillStyle = '#f8f4ea'
  ctx.font = '700 11px "Microsoft YaHei", sans-serif'
  ctx.textAlign = 'center'
  ctx.textBaseline = 'middle'
  ctx.fillText('外卖小票', 64, 22)
  ctx.fillStyle = '#181c22'
  ctx.font = '900 44px "Microsoft YaHei", sans-serif'
  ctx.fillText(ticketNo, 64, 78)
  ctx.fillStyle = '#70767e'
  for (const y of [114, 126, 138]) {
    ctx.fillRect(16, y, y === 138 ? 64 : 96, 4)
  }
  const tex = new THREE.CanvasTexture(canvas)
  tex.colorSpace = THREE.SRGBColorSpace
  tex.flipY = false
  return tex
}

function makeSignTexture(
  bg: string,
  fg: string,
  text: string,
  sub = '',
  w = 512,
  h = 160,
  border = '#ffffff',
  fontSize?: number,
): THREE.CanvasTexture {
  const canvas = document.createElement('canvas')
  canvas.width = w
  canvas.height = h
  const ctx = canvas.getContext('2d')!
  ctx.fillStyle = bg
  ctx.fillRect(0, 0, w, h)
  if (border) {
    ctx.strokeStyle = border
    ctx.lineWidth = Math.max(4, Math.round(h * 0.05))
    ctx.strokeRect(6, 6, w - 12, h - 12)
  }
  ctx.fillStyle = fg
  ctx.textAlign = 'center'
  ctx.textBaseline = 'middle'
  const size = fontSize ?? (sub ? Math.round(h * 0.31) : Math.round(h * 0.42))
  ctx.font = `800 ${size}px "Microsoft YaHei", "PingFang SC", sans-serif`
  ctx.fillText(text, w / 2, sub ? h * 0.4 : h * 0.53)
  if (sub) {
    ctx.font = `700 ${Math.round(h * 0.17)}px "Microsoft YaHei", sans-serif`
    ctx.fillStyle = '#ddeeff'
    ctx.fillText(sub, w / 2, h * 0.77)
  }
  const tex = new THREE.CanvasTexture(canvas)
  tex.colorSpace = THREE.SRGBColorSpace
  return tex
}

// 车内屏幕只复用一张小画布。支持现代新能源仪表盘与 CarPlay 风格中控屏两种精致版式，仅当读数改变才上传纹理。
function instrumentScreen(w: number, h: number, gltf: boolean, style: 'cluster' | 'nav' | 'scooter' = 'scooter') {
  const canvas = document.createElement('canvas')
  canvas.width = w
  canvas.height = h
  const ctx = canvas.getContext('2d')!
  const texture = new THREE.CanvasTexture(canvas)
  texture.flipY = !gltf
  texture.colorSpace = THREE.SRGBColorSpace
  texture.generateMipmaps = false
  texture.minFilter = THREE.LinearFilter
  let lastKey = ''
  return {
    texture,
    draw(main: string, sub: string, extra?: { speedKmh?: number; batteryPct?: number; gear?: string; distText?: string }) {
      const key = `${main}|${sub}|${extra?.speedKmh ?? ''}|${extra?.batteryPct ?? ''}|${extra?.gear ?? ''}|${extra?.distText ?? ''}`
      if (lastKey === key) return
      lastKey = key

      if (style === 'cluster') {
        const bg = ctx.createLinearGradient(0, 0, 0, h)
        bg.addColorStop(0, '#07131f')
        bg.addColorStop(1, '#040a12')
        ctx.fillStyle = bg
        ctx.fillRect(0, 0, w, h)

        const lineG = ctx.createLinearGradient(0, 0, w, 0)
        lineG.addColorStop(0, 'rgba(56,189,248,0)')
        lineG.addColorStop(0.5, '#38e8d4')
        lineG.addColorStop(1, 'rgba(56,189,248,0)')
        ctx.fillStyle = lineG
        ctx.fillRect(0, 0, w, 3)

        const speed = extra?.speedKmh ?? 0
        const bat = Math.max(0, Math.min(100, Math.round(extra?.batteryPct ?? 85)))
        const gear = extra?.gear ?? 'P'

        // 左侧弧形电驱能量表
        const ratio = Math.min(1, speed / 90)
        ctx.strokeStyle = 'rgba(148,163,184,0.18)'
        ctx.lineWidth = 7
        ctx.beginPath()
        ctx.arc(w * 0.20, h * 0.54, h * 0.34, Math.PI * 0.72, Math.PI * 2.28)
        ctx.stroke()
        ctx.strokeStyle = speed > 65 ? '#f59e0b' : '#38e8d4'
        ctx.beginPath()
        ctx.arc(w * 0.20, h * 0.54, h * 0.34, Math.PI * 0.72, Math.PI * (0.72 + 1.56 * ratio))
        ctx.stroke()
        ctx.fillStyle = '#94a3b8'
        ctx.font = `600 ${Math.round(h * 0.11)}px "Microsoft YaHei", sans-serif`
        ctx.textAlign = 'center'
        ctx.textBaseline = 'middle'
        ctx.fillText('电驱输出', w * 0.20, h * 0.54)

        // 中央清晰大号时速（居于方向盘上拱窗内，零遮挡）
        ctx.fillStyle = '#f8fafc'
        ctx.font = `800 ${Math.round(h * 0.44)}px system-ui, sans-serif`
        ctx.fillText(String(speed), w * 0.50, h * 0.44)
        ctx.fillStyle = '#7dd3fc'
        ctx.font = `600 ${Math.round(h * 0.12)}px system-ui, sans-serif`
        ctx.fillText('KM/H', w * 0.50, h * 0.78)

        // 右侧档位 + 电池电量条
        ctx.fillStyle = gear === 'D' ? '#22c55e' : gear === 'R' ? '#f97316' : '#38bdf8'
        ctx.font = `800 ${Math.round(h * 0.22)}px system-ui, sans-serif`
        ctx.fillText(gear, w * 0.82, h * 0.34)
        const bx = w * 0.70
        const by = h * 0.60
        const bw = w * 0.24
        const bh = 12
        ctx.fillStyle = 'rgba(148,163,184,0.22)'
        ctx.fillRect(bx, by, bw, bh)
        ctx.fillStyle = bat <= 20 ? '#ef4444' : '#34d399'
        ctx.fillRect(bx, by, (bw * bat) / 100, bh)
        ctx.fillStyle = '#cbd5e1'
        ctx.font = `600 ${Math.round(h * 0.11)}px system-ui, sans-serif`
        ctx.fillText(`${bat}%`, w * 0.82, h * 0.82)

        texture.needsUpdate = true
        return
      }

      if (style === 'nav') {
        const bg = ctx.createLinearGradient(0, 0, w, h)
        bg.addColorStop(0, '#0a1624')
        bg.addColorStop(1, '#060d18')
        ctx.fillStyle = bg
        ctx.fillRect(0, 0, w, h)

        // 顶部状态栏
        ctx.fillStyle = 'rgba(255,255,255,0.06)'
        ctx.fillRect(0, 0, w, 34)
        ctx.fillStyle = '#38e8d4'
        ctx.font = '700 15px "Microsoft YaHei", sans-serif'
        ctx.textAlign = 'left'
        ctx.textBaseline = 'middle'
        ctx.fillText('● 粤A 智能车机', 16, 17)
        ctx.fillStyle = '#94a3b8'
        ctx.textAlign = 'right'
        ctx.fillText('5G  ·  23°C 广州', w - 16, 17)

        // 左侧电子路网导引卡
        const mx = 16
        const my = 48
        const mw = Math.round(w * 0.36)
        const mh = h - 92
        ctx.fillStyle = '#0e2033'
        ctx.fillRect(mx, my, mw, mh)
        ctx.strokeStyle = 'rgba(148,163,184,0.22)'
        ctx.lineWidth = 2
        ctx.strokeRect(mx, my, mw, mh)
        ctx.strokeStyle = 'rgba(148,163,184,0.16)'
        ctx.lineWidth = 3
        ctx.beginPath()
        ctx.moveTo(mx + 14, my + mh * 0.35)
        ctx.lineTo(mx + mw - 14, my + mh * 0.35)
        ctx.moveTo(mx + 14, my + mh * 0.70)
        ctx.lineTo(mx + mw - 14, my + mh * 0.70)
        ctx.moveTo(mx + mw * 0.50, my + 12)
        ctx.lineTo(mx + mw * 0.50, my + mh - 12)
        ctx.stroke()
        ctx.strokeStyle = '#38e8d4'
        ctx.lineWidth = 5
        ctx.beginPath()
        ctx.moveTo(mx + mw * 0.50, my + mh - 20)
        ctx.lineTo(mx + mw * 0.50, my + mh * 0.35)
        ctx.lineTo(mx + mw - 20, my + mh * 0.35)
        ctx.stroke()
        ctx.fillStyle = '#38bdf8'
        ctx.beginPath()
        ctx.arc(mx + mw * 0.50, my + mh - 24, 7, 0, Math.PI * 2)
        ctx.fill()

        // 右侧行程信息卡
        const rx = mx + mw + 16
        const rw = w - rx - 16
        ctx.fillStyle = 'rgba(56,189,248,0.10)'
        ctx.fillRect(rx, my, rw, mh)
        ctx.strokeStyle = 'rgba(56,232,212,0.32)'
        ctx.lineWidth = 1.5
        ctx.strokeRect(rx, my, rw, mh)

        ctx.textAlign = 'left'
        ctx.fillStyle = '#7dd3fc'
        ctx.font = '700 15px "Microsoft YaHei", sans-serif'
        ctx.fillText(extra?.distText ? `目的地 · ${extra.distText}` : '当前行驶区域', rx + 14, my + 28)

        ctx.fillStyle = '#f8fafc'
        ctx.font = '700 24px "Microsoft YaHei", sans-serif'
        ctx.fillText(main, rx + 14, my + 68, rw - 24)

        ctx.fillStyle = '#cbd5e1'
        ctx.font = '600 17px "Microsoft YaHei", sans-serif'
        ctx.fillText(`道路：${sub}`, rx + 14, my + 112, rw - 24)

        ctx.fillStyle = '#34d399'
        ctx.font = '600 14px "Microsoft YaHei", sans-serif'
        ctx.fillText('安全礼让 · 规范行车', rx + 14, my + mh - 24, rw - 24)

        // 底部功能条
        ctx.fillStyle = 'rgba(255,255,255,0.05)'
        ctx.fillRect(0, h - 32, w, 32)
        ctx.fillStyle = '#94a3b8'
        ctx.font = '600 13px "Microsoft YaHei", sans-serif'
        ctx.textAlign = 'center'
        ctx.fillText('导航        音乐        空调 23°C        接单助手', w / 2, h - 16)

        texture.needsUpdate = true
        return
      }

      ctx.fillStyle = '#061623'
      ctx.fillRect(0, 0, w, h)
      ctx.fillStyle = '#42dfc3'
      ctx.fillRect(0, 0, w, 4)
      ctx.textBaseline = 'middle'
      ctx.textAlign = 'center'
      const mainSize = Math.min(h * 0.35, w * 0.89 / Math.max(1, main.length))
      ctx.font = `bold ${Math.round(mainSize)}px sans-serif`
      ctx.fillText(main, w / 2, h * 0.34, w * 0.89)
      ctx.fillStyle = '#e7f5ff'
      ctx.font = `bold ${Math.round(h * 0.21)}px sans-serif`
      ctx.fillText(sub, w / 2, h * 0.74, w * 0.9)
      texture.needsUpdate = true
    },
  }
}

/**
 * 半写实四类广州建筑立面 PBR 纹理（对齐 06-ai-semi-realistic-assets.md）：
 * - cbd：蓝灰自然玻璃幕墙
 * - oldtown：岭南淡赭/米黄骑楼外墙与窗格
 * - village：广州石牌东经典骨白小方砖握手楼（墙脚带浅雨水痕）
 * - haizhu：90年代马赛克与灰砖步梯楼
 */
function makeSemiRealisticFacade(
  style: 'cbd' | 'oldtown' | 'village' | 'haizhu',
  night: boolean,
): THREE.CanvasTexture {
  const canvas = document.createElement('canvas')
  canvas.width = 256
  canvas.height = 512
  const ctx = canvas.getContext('2d')!

  const wallColor = night
    ? (style === 'cbd' ? '#1e2c3d' : style === 'oldtown' ? '#3a342c' : style === 'village' ? '#3b3c3a' : '#353232')
    : (style === 'cbd' ? '#6d8ea3' : style === 'oldtown' ? '#d9c3a3' : style === 'village' ? '#e5dfcf' : '#b8ada0')
  ctx.fillStyle = wallColor
  ctx.fillRect(0, 0, 256, 512)

  // 骨白小方砖 / 灰砖微纹理线条
  if (style === 'village' || style === 'haizhu') {
    ctx.strokeStyle = night ? 'rgba(0,0,0,0.18)' : 'rgba(90,85,75,0.12)'
    ctx.lineWidth = 1
    for (let y = 0; y < 512; y += 16) {
      ctx.beginPath()
      ctx.moveTo(0, y)
      ctx.lineTo(256, y)
      ctx.stroke()
    }
    // 墙脚浅雨水痕（对齐 06 生活痕迹标准）
    const grad = ctx.createLinearGradient(0, 448, 0, 512)
    grad.addColorStop(0, 'rgba(48,54,50,0)')
    grad.addColorStop(1, 'rgba(48,54,50,0.28)')
    ctx.fillStyle = grad
    ctx.fillRect(0, 448, 256, 64)
  }

  // 窗户网格（晚班自然错落亮暖黄/白光，白天真实反光蓝灰窗）
  const rows = style === 'cbd' ? 18 : 14
  const cols = style === 'cbd' ? 6 : 5
  const padX = Math.floor(256 / cols)
  const padY = Math.floor(512 / rows)
  for (let r = 0; r < rows; r++) {
    for (let c = 0; c < cols; c++) {
      const hash = Math.abs(Math.sin((r + 1) * 19.3 + (c + 1) * 47.7))
      let win = '#4f6d7d'
      if (night) {
        win = hash > 0.45 ? (hash > 0.78 ? '#f7dfa8' : '#cfe5f7') : '#1c2633'
      } else if (style === 'cbd') {
        win = r % 2 === 0 ? '#9abbd0' : '#7ea2b8'
      } else if (style === 'oldtown') {
        win = '#4c626b'
      } else {
        win = hash > 0.65 ? '#556870' : '#3e5059'
      }
      ctx.fillStyle = win
      ctx.fillRect(c * padX + 8, r * padY + 6, padX - 16, padY - 12)
      // 握手楼/老楼窗台与浅色空调位细节
      if (!night && (style === 'village' || style === 'haizhu')) {
        ctx.fillStyle = '#d3cdc0'
        ctx.fillRect(c * padX + 6, r * padY + padY - 7, padX - 12, 3)
      }
    }
  }

  const tex = new THREE.CanvasTexture(canvas)
  tex.wrapS = THREE.RepeatWrapping
  tex.wrapT = THREE.RepeatWrapping
  tex.colorSpace = THREE.SRGBColorSpace
  return tex
}

/**
 * 半写实高清晰城市道路纹理（1024×1024 + 配合各向异性过滤，确保远近标线均锐利清晰）
 * 支持 A 级 6 车道+非机动车道、B 级 4 车道+非机动车道、C 级老街、D 级微巷石板
 */
function makeSemiRealisticRoadTexture(
  grade: 'A' | 'B' | 'C' | 'D',
  widthMeters: number,
  hasBikeLane: boolean,
  bikeLaneWidth: number,
): THREE.CanvasTexture {
  const S = 1024
  const canvas = document.createElement('canvas')
  canvas.width = S
  canvas.height = S
  const ctx = canvas.getContext('2d')!

  if (grade === 'D') {
    ctx.fillStyle = '#8b8980'
    ctx.fillRect(0, 0, S, S)
    // 城中村麻石/水泥微巷伸缩缝、细颗粒肌理与墙脚暗边排水沟
    for (let i = 0; i < 360; i++) {
      ctx.fillStyle = i % 2 === 0 ? 'rgba(255,255,255,0.03)' : 'rgba(30,28,24,0.04)'
      ctx.fillRect((i * 73) % S, (i * 197) % S, 6 + (i % 10), 6 + (i % 12))
    }
    ctx.strokeStyle = 'rgba(54,52,46,0.28)'
    ctx.lineWidth = 4
    for (let y = 0; y < S; y += 128) {
      ctx.beginPath()
      ctx.moveTo(0, y)
      ctx.lineTo(S, y)
      ctx.stroke()
    }
    ctx.fillStyle = 'rgba(38,40,42,0.26)'
    ctx.fillRect(0, 0, 62, S)
    ctx.fillRect(S - 62, 0, 62, S)
    const tex = new THREE.CanvasTexture(canvas)
    tex.wrapS = THREE.RepeatWrapping
    tex.wrapT = THREE.RepeatWrapping
    tex.colorSpace = THREE.SRGBColorSpace
    return tex
  }

  // 真实深灰哑光沥青底色 + 细密矿料颗粒 + 车道纵向轮胎磨耗带 + 路缘暗色排水槽与铸铁雨水篦子
  ctx.fillStyle = '#32373f'
  ctx.fillRect(0, 0, S, S)
  for (let i = 0; i < 620; i++) {
    const gx = (i * 173 + 29) % S
    const gy = (i * 317 + 11) % S
    ctx.fillStyle = i % 3 === 0 ? 'rgba(255,255,255,0.024)' : 'rgba(0,0,0,0.04)'
    ctx.fillRect(gx, gy, 4 + (i % 14), 8 + (i % 34))
  }
  // 沥青摊铺横向微接缝
  ctx.fillStyle = 'rgba(18,20,24,0.16)'
  ctx.fillRect(0, 510, S, 3)

  const bikePx = hasBikeLane ? Math.round((bikeLaneWidth / widthMeters) * S) : 0
  const motorSpan = S / 2 - bikePx
  const subLanes = grade === 'A' ? 3 : grade === 'B' ? 2 : 1

  // 每条机动车道内部绘制克制的双轮辙轻微泛亮磨耗带，增强真实公路纵深感
  for (let lane = 0; lane < subLanes; lane++) {
    const laneCenterL = bikePx + ((lane + 0.5) * motorSpan) / subLanes
    const laneCenterR = S - laneCenterL
    const trackSpread = Math.max(12, (motorSpan / subLanes) * 0.24)
    ctx.fillStyle = 'rgba(220,228,236,0.038)'
    for (const lc of [laneCenterL, laneCenterR]) {
      ctx.fillRect(lc - trackSpread - 7, 0, 14, S)
      ctx.fillRect(lc + trackSpread - 7, 0, 14, S)
    }
  }

  if (bikePx > 0) {
    // 广州青绿色防滑微颗粒非机动车道涂装（与 laneZoneAt 1:1 比例对齐）
    ctx.fillStyle = '#24665b'
    ctx.fillRect(0, 0, bikePx, S)
    ctx.fillRect(S - bikePx, 0, bikePx, S)
    for (let i = 0; i < 120; i++) {
      const gy = (i * 211) % S
      ctx.fillStyle = i % 2 === 0 ? 'rgba(255,255,255,0.025)' : 'rgba(0,0,0,0.04)'
      ctx.fillRect((i * 17) % bikePx, gy, 5, 16)
      ctx.fillRect(S - bikePx + ((i * 23) % bikePx), gy, 5, 16)
    }
    // 机非分隔清晰白色实线
    ctx.fillStyle = '#f5f8fa'
    ctx.fillRect(bikePx, 0, 12, S)
    ctx.fillRect(S - bikePx - 12, 0, 12, S)
    // 高清白色自行车道地标
    ctx.strokeStyle = '#f2faf7'
    ctx.lineWidth = 6
    for (const cx of [bikePx * 0.5, S - bikePx * 0.5]) {
      ctx.beginPath()
      ctx.arc(cx, 448, 17, 0, Math.PI * 2)
      ctx.moveTo(cx, 468)
      ctx.lineTo(cx, 536)
      ctx.moveTo(cx - 19, 496)
      ctx.lineTo(cx + 19, 496)
      ctx.stroke()
      ctx.beginPath()
      ctx.arc(cx, 556, 17, 0, Math.PI * 2)
      ctx.stroke()
    }
  }

  // 路缘石边混凝土明沟与每隔一段的铸铁雨水排水篦子
  ctx.fillStyle = 'rgba(20,24,28,0.28)'
  ctx.fillRect(0, 0, 18, S)
  ctx.fillRect(S - 18, 0, 18, S)
  for (const gy of [180, 692]) {
    for (const gx of [4, S - 18]) {
      ctx.fillStyle = '#24292f'
      ctx.fillRect(gx, gy, 14, 34)
      ctx.fillStyle = '#4e565e'
      for (let slotY = gy + 4; slotY < gy + 32; slotY += 6) {
        ctx.fillRect(gx + 2, slotY, 10, 2)
      }
    }
  }

  // 醒目中心双黄实线（带轻微反光外缘）
  ctx.fillStyle = '#f5c236'
  ctx.fillRect(S / 2 - 17, 0, 11, S)
  ctx.fillRect(S / 2 + 6, 0, 11, S)

  // 锐利白色机动车道分道虚线（A级单向3车道划2条虚线，B级单向2车道划1条虚线）
  ctx.fillStyle = '#f4f7fa'
  for (let lane = 1; lane < subLanes; lane++) {
    const xL = Math.round(bikePx + (motorSpan * lane) / subLanes)
    const xR = S - xL
    for (let y = 44; y < S; y += 256) {
      ctx.fillRect(xL - 5, y, 10, 132)
      ctx.fillRect(xR - 5, y, 10, 132)
    }
  }

  // 道路最外沿白色实线（靠沟内侧）
  ctx.fillRect(16, 0, 8, S)
  ctx.fillRect(S - 24, 0, 8, S)

  const tex = new THREE.CanvasTexture(canvas)
  tex.wrapS = THREE.RepeatWrapping
  tex.wrapT = THREE.RepeatWrapping
  tex.colorSpace = THREE.SRGBColorSpace
  return tex
}

/** 生成 512×512 沥青微颗粒凹凸贴图（bumpMap），消除大面积公路平面的塑料感 */
function makeRoadBumpTexture(): THREE.CanvasTexture {
  const S = 512
  const canvas = document.createElement('canvas')
  canvas.width = S
  canvas.height = S
  const ctx = canvas.getContext('2d')!
  ctx.fillStyle = '#808080'
  ctx.fillRect(0, 0, S, S)
  for (let i = 0; i < 3200; i++) {
    const x = (i * 197 + 13) % S
    const y = (i * 353 + 29) % S
    const v = 96 + ((i * 71) % 64)
    ctx.fillStyle = `rgb(${v},${v},${v})`
    ctx.fillRect(x, y, 2 + (i % 3), 2 + (i % 4))
  }
  const tex = new THREE.CanvasTexture(canvas)
  tex.wrapS = THREE.RepeatWrapping
  tex.wrapT = THREE.RepeatWrapping
  return tex
}

/** 生成十字路口专用沥青肌理与中央黄色网状禁停区贴图，消除纯色方片割裂感 */
function makeIntersectionAsphaltTexture(): THREE.CanvasTexture {
  const S = 512
  const canvas = document.createElement('canvas')
  canvas.width = S
  canvas.height = S
  const ctx = canvas.getContext('2d')!
  ctx.fillStyle = '#32373f'
  ctx.fillRect(0, 0, S, S)
  for (let i = 0; i < 1600; i++) {
    const x = (i * 151 + 17) % S
    const y = (i * 283 + 31) % S
    ctx.fillStyle = i % 2 === 0 ? 'rgba(255,255,255,0.032)' : 'rgba(0,0,0,0.055)'
    ctx.fillRect(x, y, 3 + (i % 6), 3 + (i % 6))
  }
  // 路口中心克制柔和的黄色网格线禁停提示框（中国城市核心路口标志）
  ctx.strokeStyle = 'rgba(242, 192, 56, 0.34)'
  ctx.lineWidth = 4
  const pad = 166
  const box = S - pad * 2
  ctx.strokeRect(pad, pad, box, box)
  ctx.lineWidth = 2.5
  for (let d = 30; d < box; d += 30) {
    ctx.beginPath()
    ctx.moveTo(pad + d, pad)
    ctx.lineTo(pad, pad + d)
    ctx.moveTo(pad + box, pad + d)
    ctx.lineTo(pad + d, pad + box)
    ctx.stroke()
  }
  const tex = new THREE.CanvasTexture(canvas)
  tex.colorSpace = THREE.SRGBColorSpace
  return tex
}

/** 生成不规则软边反光积水贴图，替代生硬蓝圆片 */
function makePuddleTexture(): THREE.CanvasTexture {
  const S = 256
  const canvas = document.createElement('canvas')
  canvas.width = S
  canvas.height = S
  const ctx = canvas.getContext('2d')!
  ctx.clearRect(0, 0, S, S)
  const blobs: readonly [number, number, number, number][] = [
    [128, 128, 98, 72],
    [90, 114, 58, 46],
    [164, 142, 60, 44],
    [136, 94, 48, 36],
  ]
  for (const [cx, cy, rx, ry] of blobs) {
    ctx.save()
    ctx.translate(cx, cy)
    ctx.scale(1, ry / rx)
    const g = ctx.createRadialGradient(0, 0, rx * 0.15, 0, 0, rx)
    g.addColorStop(0, 'rgba(64, 118, 140, 0.86)')
    g.addColorStop(0.68, 'rgba(54, 102, 124, 0.65)')
    g.addColorStop(1, 'rgba(42, 76, 96, 0.0)')
    ctx.fillStyle = g
    ctx.beginPath()
    ctx.arc(0, 0, rx, 0, Math.PI * 2)
    ctx.fill()
    ctx.restore()
  }
  const tex = new THREE.CanvasTexture(canvas)
  tex.colorSpace = THREE.SRGBColorSpace
  return tex
}

/** 程序化珠江江面流动微波纹理（供江面缓慢漂移营造真实珠江水光） */
function makeRiverRippleTexture(night: boolean): THREE.CanvasTexture {
  const canvas = document.createElement('canvas')
  canvas.width = 256
  canvas.height = 256
  const ctx = canvas.getContext('2d')!
  ctx.fillStyle = night ? '#12253a' : '#357485'
  ctx.fillRect(0, 0, 256, 256)
  for (let i = 0; i < 140; i++) {
    const x = (i * 53) % 256
    const y = (i * 97) % 256
    const w = 18 + (i % 34)
    ctx.fillStyle = i % 2 === 0
      ? (night ? 'rgba(130,175,215,0.12)' : 'rgba(215,242,248,0.16)')
      : (night ? 'rgba(8,16,28,0.22)' : 'rgba(22,58,72,0.14)')
    ctx.fillRect(x, y, w, 2)
  }
  const tex = new THREE.CanvasTexture(canvas)
  tex.wrapS = THREE.RepeatWrapping
  tex.wrapT = THREE.RepeatWrapping
  tex.repeat.set(36, 5)
  tex.colorSpace = THREE.SRGBColorSpace
  return tex
}

/** 绘制中国国标白色地面车道导向箭头纹理（透明底，指向画布上方 -Y，映射世界车头正前方） */
function makeLaneArrowTexture(kind: 'left' | 'straight' | 'straight_right' | 'left_straight'): THREE.CanvasTexture {
  const canvas = document.createElement('canvas')
  canvas.width = 256
  canvas.height = 512
  const ctx = canvas.getContext('2d')!
  ctx.clearRect(0, 0, 256, 512)
  ctx.fillStyle = '#f7fafd'
  ctx.strokeStyle = '#f7fafd'
  ctx.lineCap = 'square'
  ctx.lineJoin = 'miter'

  const drawStraightHead = (cx: number, topY: number) => {
    ctx.beginPath()
    ctx.moveTo(cx, topY)
    ctx.lineTo(cx - 46, topY + 96)
    ctx.lineTo(cx - 18, topY + 96)
    ctx.lineTo(cx - 18, topY + 126)
    ctx.lineTo(cx + 18, topY + 126)
    ctx.lineTo(cx + 18, topY + 96)
    ctx.lineTo(cx + 46, topY + 96)
    ctx.closePath()
    ctx.fill()
  }

  const drawSideBranch = (fromX: number, y: number, dir: -1 | 1) => {
    // 水平分叉杆 + 侧向大箭头
    ctx.fillRect(dir === -1 ? fromX - 78 : fromX, y - 16, 78, 32)
    const tipX = fromX + dir * 108
    ctx.beginPath()
    ctx.moveTo(tipX, y)
    ctx.lineTo(tipX - dir * 56, y - 42)
    ctx.lineTo(tipX - dir * 56, y + 42)
    ctx.closePath()
    ctx.fill()
  }

  if (kind === 'straight') {
    ctx.fillRect(110, 120, 36, 355)
    drawStraightHead(128, 32)
  } else if (kind === 'left') {
    // 右偏主干向上弯曲向左转
    ctx.fillRect(142, 160, 34, 315)
    drawSideBranch(160, 170, -1)
  } else if (kind === 'left_straight') {
    ctx.fillRect(130, 120, 34, 355)
    drawStraightHead(147, 32)
    drawSideBranch(145, 250, -1)
  } else {
    // straight_right：直行 + 右转复合箭头
    ctx.fillRect(92, 120, 34, 355)
    drawStraightHead(109, 32)
    drawSideBranch(112, 250, 1)
  }

  const tex = new THREE.CanvasTexture(canvas)
  tex.colorSpace = THREE.SRGBColorSpace
  return tex
}

/** 广州自然半写实三时段天空穹顶着色器（早班清爽暖阳 / 午班岭南晴空 / 晚班克制深青夜空） */
function createSemiRealisticSky(slot: number): THREE.Mesh {
  const palette = slot === 2
    ? { top: 0x0b1526, mid: 0x1a2b44, horizon: 0x2f415c }
    : slot === 0
      ? { top: 0x5c96cc, mid: 0xb9d6ea, horizon: 0xf4d8ba } // 清爽柔和广州晨光
      : { top: 0x3b82c4, mid: 0x8ec3ea, horizon: 0xe3eff7 } // 午班基准晴空

  const mat = new THREE.ShaderMaterial({
    side: THREE.BackSide,
    depthWrite: false,
    uniforms: {
      topColor: { value: new THREE.Color(palette.top) },
      midColor: { value: new THREE.Color(palette.mid) },
      horizonColor: { value: new THREE.Color(palette.horizon) },
    },
    vertexShader: `
      varying vec3 vWorldPos;
      void main() {
        vec4 wp = modelMatrix * vec4(position, 1.0);
        vWorldPos = wp.xyz;
        gl_Position = projectionMatrix * viewMatrix * wp;
      }
    `,
    fragmentShader: `
      uniform vec3 topColor;
      uniform vec3 midColor;
      uniform vec3 horizonColor;
      varying vec3 vWorldPos;
      void main() {
        float h = normalize(vWorldPos).y;
        float t1 = smoothstep(-0.04, 0.22, h);
        float t2 = smoothstep(0.18, 0.72, h);
        vec3 col = mix(horizonColor, midColor, t1);
        col = mix(col, topColor, t2);
        gl_FragColor = vec4(col, 1.0);
      }
    `,
  })
  return new THREE.Mesh(new THREE.SphereGeometry(2200, 28, 20), mat)
}

function pushOBBLines(out: number[], box: OBB) {
  const { fx, fz, rx, rz } = obbAxes(box.yaw)
  const hl = box.halfLength
  const hw = box.halfWidth
  const c0x = box.x + fx * hl + rx * hw
  const c0z = box.z + fz * hl + rz * hw
  const c1x = box.x + fx * hl - rx * hw
  const c1z = box.z + fz * hl - rz * hw
  const c2x = box.x - fx * hl - rx * hw
  const c2z = box.z - fz * hl - rz * hw
  const c3x = box.x - fx * hl + rx * hw
  const c3z = box.z - fz * hl + rz * hw
  const y0 = box.minY + 0.08
  const y1 = Math.min(box.maxY, box.minY + 5.5)
  const seg = (x1: number, yA: number, z1: number, x2: number, yB: number, z2: number) => {
    out.push(x1, yA, z1, x2, yB, z2)
  }
  seg(c0x, y0, c0z, c1x, y0, c1z)
  seg(c1x, y0, c1z, c2x, y0, c2z)
  seg(c2x, y0, c2z, c3x, y0, c3z)
  seg(c3x, y0, c3z, c0x, y0, c0z)
  seg(c0x, y1, c0z, c1x, y1, c1z)
  seg(c1x, y1, c1z, c2x, y1, c2z)
  seg(c2x, y1, c2z, c3x, y1, c3z)
  seg(c3x, y1, c3z, c0x, y1, c0z)
  seg(c0x, y0, c0z, c0x, y1, c0z)
  seg(c1x, y0, c1z, c1x, y1, c1z)
  seg(c2x, y0, c2z, c2x, y1, c2z)
  seg(c3x, y0, c3z, c3x, y1, c3z)
}

export class GuangzhouScene3D {
  private renderer: THREE.WebGLRenderer
  private scene: THREE.Scene
  private camera: THREE.PerspectiveCamera
  private skyDome: THREE.Mesh
  private slot: number
  private night: boolean
  private vehicleKind: PlayerVehicleKind
  private playerGroup: THREE.Group
  private exteriorGroup: THREE.Group
  private cockpitGroup: THREE.Group
  private steeringWheel: THREE.Object3D
  private driver: ReturnType<typeof createDriverRig> | null = null
  private driverExteriorOffset = 0
  // 不改方向盘自身的挂点高度，避免角色异步加载时把车外高度修正重复计入握姿。
  private driverSeat = new THREE.Group()
  private speedScreen: ReturnType<typeof instrumentScreen> | null = null
  private navScreen: ReturnType<typeof instrumentScreen> | null = null
  private scooterDisplay: THREE.Mesh | null = null
  private screenAge = 0
  private lastMode: CameraMode | null = null
  private frontWheels: THREE.Object3D[] = []
  private allWheels: THREE.Object3D[] = []
  private brakeLightMat: THREE.MeshBasicMaterial
  private playerBrakeStdMat: THREE.MeshStandardMaterial | null = null
  private playerPlaceholderGroup: THREE.Group | null = null
  private scooterStandNode: THREE.Object3D | null = null
  private riderAvatarGroup: THREE.Group | null = null
  private riderHelmetMesh: THREE.Object3D | null = null
  private riderHelmetOn = false
  private towerRings: THREE.MeshBasicMaterial[] = []
  private trafficLights: TrafficLightRig[] = []
  private boats: { mesh: THREE.Group; speed: number; dir: 1 | -1 }[] = []
  private beaconRing: THREE.Mesh
  private beaconBeam: THREE.Mesh
  private taxiVisuals: TaxiVisuals
  private usingTaxiVisuals = false
  /** 每块 400m，驾驶与骑行只启用相邻九宫格的街景，远景楼群独立保留。 */
  private chunks = new Map<string, { cx: number; cz: number; group: THREE.Group }>()
  private lastChunkKey = ''
  private dynamicGroup = new THREE.Group()
  private dynamicMeshes: DynamicMeshEntry[] = []
  private debugGroup = new THREE.Group()
  private staticDebugLines: THREE.LineSegments
  private dynamicDebugLines: THREE.LineSegments
  private playerDebugLines: THREE.LineSegments
  private probeDebugLines: THREE.LineSegments
  private camPos = new THREE.Vector3()
  private camLook = new THREE.Vector3()
  private camReady = false
  private desiredPos = new THREE.Vector3()
  private desiredLook = new THREE.Vector3()
  private textures: THREE.Texture[] = []
  private envTex: THREE.Texture | null = null
  private sunLight: THREE.DirectionalLight
  private shadowAge = 0
  private reducedLoad = false
  private frameWindow = 0
  private frameCount = 0
  private smoothWindows = 0
  private viewportWidth = 0
  private viewportHeight = 0
  private sunOffset = new THREE.Vector3()
  private assets: AssetRegistry
  private disposed = false
  private taxiBuildings: LoadedBuildingBatch[] = []
  private fenceBatches: {
    group: THREE.Group
    items: { x: number; z: number; yaw: number }[]
    near: Uint8Array
    detail: THREE.InstancedMesh[]
    far: THREE.InstancedMesh
    template: LoadedBuildingTemplate
  }[] = []
  private waitingPedestrians: THREE.Group[] = []
  private lastLodX = Infinity
  private lastLodZ = Infinity
  private treePlaceholders = new Map<TreeSpecies, { group: THREE.Group; mesh: THREE.InstancedMesh }[]>()
  private lampPlaceholders: { group: THREE.Group; mesh: THREE.InstancedMesh }[] = []
  private shopPoiHosts: ShopPoiHost[] = []
  private facilityPoiHosts: FacilityPoiHost[] = []
  private cantonTowerGroup: THREE.Group | null = null
  private liedeTowerGroup: THREE.Group | null = null
  private haizhuTrussGroup: THREE.Group | null = null
  private westTowerPlaceholder: THREE.Object3D | null = null
  private eastTowerPlaceholders: THREE.Object3D[] = []
  private overheadGantryHosts: { x: number; z: number; rotY: number; title: string; sub: string; placeholder: THREE.Group }[] = []
  private alleyGateHosts: { x: number; z: number; rotY: number; parent: THREE.Group; placeholder: THREE.Group }[] = []
  private policeArmNodes: THREE.Object3D[] = []
  private roadBumpTex: THREE.Texture | null = null
  private puddleTex: THREE.Texture | null = null
  private villageGatewayHosts: { x: number; z: number; rotY: number; title: string; parent: THREE.Group; placeholder: THREE.Group }[] = []
  private npcCarTemplates = new Map<NpcCarKind, LoadedSceneTemplate>()
  private npcBrandTemplates = new Map<string, LoadedSceneTemplate>()
  private npcPedTemplates: LoadedSceneTemplate[] = []
  private npcRainPedTemplate: LoadedSceneTemplate | null = null
  private ebikeTemplate: LoadedSceneTemplate | null = null
  private riderDeliveryTemplate: LoadedSceneTemplate | null = null
  private roadworkBarrierTemplate: LoadedSceneTemplate | null = null
  private roadworkConeTemplate: LoadedSceneTemplate | null = null
  private roadSurfaceMats: THREE.MeshStandardMaterial[] = []
  private riverTex: THREE.Texture | null = null
  private weather: WeatherMode = 'clear'
  private clearFogColor = 0xd6e7f2
  private clearEnvIntensity = 0.58
  private rainLines: THREE.LineSegments | null = null
  private rainOffsets: Float32Array | null = null
  private placeholderGeos: THREE.BufferGeometry[] = []
  private placeholderMats: THREE.Material[] = []
  private derivedMaterials = new Set<THREE.Material>()
  private playerCarAssetId: string

  constructor(
    canvas: HTMLCanvasElement,
    engine: DriveEngine3D,
    slot: number,
    vehicleKind: PlayerVehicleKind = 'car',
    playerCarAssetId = vehicleKind === 'scooter' ? 'gz-scooter-02' : 'gz-car-aion-y',
  ) {
    this.slot = slot
    this.night = slot === 2
    this.vehicleKind = vehicleKind
    this.playerCarAssetId = playerCarAssetId
    this.assets = new AssetRegistry(this.night)

    this.renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: 'high-performance' })
    this.renderer.outputColorSpace = THREE.SRGBColorSpace
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping
    this.renderer.toneMappingExposure = this.night ? 1.08 : 1.02
    this.renderer.shadowMap.enabled = true
    this.renderer.shadowMap.type = THREE.PCFShadowMap

    this.scene = new THREE.Scene()
    const fogColor = this.night ? 0x1a273c : slot === 0 ? 0xe7dfd5 : 0xd6e7f2
    this.clearFogColor = fogColor
    this.scene.background = new THREE.Color(fogColor)
    this.scene.fog = new THREE.FogExp2(fogColor, this.night ? 0.0009 : 0.00062)
    this.skyDome = createSemiRealisticSky(slot)
    this.scene.add(this.skyDome)

    // 轻量 PMREM 环境反射探针，让玻璃幕墙、车身金属漆与珠江水面在纯半写实 PBR 下呈现自然高光。
    const pmrem = new THREE.PMREMGenerator(this.renderer)
    const roomEnv = new RoomEnvironment()
    this.envTex = pmrem.fromScene(roomEnv, 0.04).texture
    this.scene.environment = this.envTex
    this.clearEnvIntensity = this.night ? 0.24 : slot === 0 ? 0.50 : 0.58
    this.scene.environmentIntensity = this.clearEnvIntensity
    roomEnv.dispose()
    pmrem.dispose()

    this.camera = new THREE.PerspectiveCamera(60, 16 / 9, 0.25, 2400)

    // 广州自然半写实三时段主光 + 天地半球补光（午班校准、早班暖斜阳、晚班克制夜色）
    const hemi = new THREE.HemisphereLight(
      this.night ? 0x4c6b94 : slot === 0 ? 0xf7e7d4 : 0xeaf4fc,
      this.night ? 0x1b242e : 0x747b70,
      this.night ? 0.72 : 1.12,
    )
    this.scene.add(hemi)

    const sun = new THREE.DirectionalLight(
      this.night ? 0x99b8e6 : slot === 0 ? 0xffe0b5 : 0xfff8ec,
      this.night ? 0.55 : 1.48,
    )
    this.sunOffset.set(slot === 0 ? 185 : 120, slot === 0 ? 92 : 175, -110)
    sun.position.copy(this.sunOffset)
    sun.castShadow = !this.night
    sun.shadow.mapSize.set(1024, 1024)
    sun.shadow.autoUpdate = false
    sun.shadow.camera.layers.enable(TREE_SHADOW_LAYER)
    sun.shadow.bias = -0.0005
    sun.shadow.normalBias = 0.045
    sun.shadow.camera.near = 20
    sun.shadow.camera.far = 560
    const shadowSpan = 115
    sun.shadow.camera.left = -shadowSpan
    sun.shadow.camera.right = shadowSpan
    sun.shadow.camera.top = shadowSpan
    sun.shadow.camera.bottom = -shadowSpan
    this.sunLight = sun
    this.scene.add(sun)
    this.scene.add(sun.target)

    // 柔和背向天光补光，保证半写实建筑背光面与车尾保持立体细节不死黑
    const fill = new THREE.DirectionalLight(this.night ? 0x5d7ca3 : 0xcfe2f2, this.night ? 0.28 : 0.45)
    fill.position.set(-360, 190, 280)
    this.scene.add(fill)

    // 1. 常驻天际线层：地形、珠江、道路网、三座跨江大桥、广州塔、珠城东西双塔
    this.buildTerrainAndRiver()
    this.buildRoadsAndBridges()
    this.buildCantonTower()
    this.buildLiedeBridgeTower()
    this.buildHaizhuSteelArchBridge()
    this.buildTwinTowers()
    this.buildGuangzhouGantries()
    this.buildRiverBoats()

    // 2. 按 400m Chunk 流式分组构建：红绿灯斑马线、A 级机非隔离护栏、八大片区半写实建筑群（InstancedMesh）、植被路灯、城中村牌坊与 28 处 POI 槽位
    this.buildChunkedTrafficLights()
    this.buildChunkedBikeLaneBarriers()
    this.buildChunkedCityDistricts()
    this.buildVillageGatewaysAndQilouAccents()
    this.buildChunkedPoiLandmarks()
    this.buildChunkedTreesAndLamps()
    this.buildRainSystem()
    void this.hydrateTrafficSignals()
    void this.hydrateHeroLandmarksAndCivicBuildings()

    const { ring, beam } = this.buildTargetBeacon(engine.order.targetX, engine.order.targetZ, engine.order.targetRadius)
    this.beaconRing = ring
    this.beaconBeam = beam
    this.taxiVisuals = new TaxiVisuals(this.scene, this.assets, this.night)

    const player = this.vehicleKind === 'scooter' ? this.buildPlayerScooter() : this.buildPlayerAionY()
    this.playerGroup = player.root
    this.exteriorGroup = player.exterior
    this.cockpitGroup = player.cockpit
    this.steeringWheel = player.wheel
    this.brakeLightMat = player.brakeMat
    this.playerPlaceholderGroup = player.placeholder
    this.playerGroup.add(this.driverSeat)
    this.scene.add(this.playerGroup)
    if (this.vehicleKind === 'scooter') {
      void this.hydratePlayerScooter()
    } else {
      void this.hydratePlayerAionY()
    }

    this.scene.add(this.dynamicGroup)
    this.syncDynamicEntities(engine.entities)
    void this.hydrateNpcCars()

    this.staticDebugLines = this.makeDebugLines(0xe5b842)
    this.dynamicDebugLines = this.makeDebugLines(0xff5e3a)
    this.playerDebugLines = this.makeDebugLines(0x3ce08c)
    this.probeDebugLines = this.makeDebugLines(0x3ad6eb)
    this.debugGroup.add(this.staticDebugLines, this.dynamicDebugLines, this.playerDebugLines, this.probeDebugLines)
    this.debugGroup.visible = false
    this.scene.add(this.debugGroup)

    this.updateActiveChunks(engine.state.x, engine.state.z)
  }

  private trackDerivedMat<T extends THREE.Material>(mat: T): T {
    this.derivedMaterials.add(mat)
    return mat
  }

  /** 安全释放被 GLB 热替换掉的本地程序化占位子树，避免误释放注册表托管或共享占位资源 */
  private disposeLocalSubtree(root: THREE.Object3D) {
    const geos = new Set<THREE.BufferGeometry>()
    const mats = new Set<THREE.Material>()
    root.traverse(obj => {
      if (obj instanceof THREE.Mesh) {
        if (obj.geometry && !this.assets.ownsResource(obj.geometry) && !this.placeholderGeos.includes(obj.geometry)) {
          geos.add(obj.geometry)
        }
        const list = Array.isArray(obj.material) ? obj.material : obj.material ? [obj.material] : []
        for (const m of list) {
          if (!this.assets.ownsResource(m) && !this.placeholderMats.includes(m)) {
            mats.add(m)
          }
        }
      }
    })
    geos.forEach(g => g.dispose())
    mats.forEach(m => {
      this.derivedMaterials.delete(m)
      m.dispose()
    })
  }

  private getChunkGroup(x: number, z: number): THREE.Group {
    const { cx, cz } = chunkCoordAt(x, z)
    const key = `${cx},${cz}`
    let entry = this.chunks.get(key)
    if (!entry) {
      const group = new StreetChunk()
      this.scene.add(group)
      entry = { cx, cz, group }
      this.chunks.set(key, entry)
      this.lastChunkKey = ''
    }
    return entry.group
  }

  private updateActiveChunks(playerX: number, playerZ: number) {
    const { cx, cz } = chunkCoordAt(playerX, playerZ)
    const key = `${cx},${cz}`
    if (key === this.lastChunkKey && (!this.reducedLoad || Math.hypot(playerX - this.lastLodX, playerZ - this.lastLodZ) < TAXI_LOD_STEP)) return
    this.lastChunkKey = key
    const radius = 1
    for (const chunk of this.chunks.values()) {
      if (this.reducedLoad) {
        // 到矩形最近边的距离，跨越区块边界前提前展开街景，保留远处楼群和地标。
        const dx = Math.max(0, Math.abs(playerX + WORLD_HALF_X - (chunk.cx + 0.5) * CHUNK_SIZE) - CHUNK_SIZE / 2)
        const dz = Math.max(0, Math.abs(playerZ + WORLD_HALF_Z - (chunk.cz + 0.5) * CHUNK_SIZE) - CHUNK_SIZE / 2)
        chunk.group.visible = dx * dx + dz * dz < (chunk.group.visible ? 205 : 175) ** 2
      } else {
        chunk.group.visible = Math.abs(chunk.cx - cx) <= radius && Math.abs(chunk.cz - cz) <= radius
      }
    }
  }

  private trackTex(tex: THREE.Texture): THREE.Texture {
    this.textures.push(tex)
    return tex
  }

  private makeDebugLines(color: number): THREE.LineSegments {
    const geo = new THREE.BufferGeometry()
    const mat = new THREE.LineBasicMaterial({ color, transparent: true, opacity: 0.92 })
    const lines = new THREE.LineSegments(geo, mat)
    lines.frustumCulled = false
    return lines
  }

  private buildTerrainAndRiver() {
    // 写实人行道/城市基底（浅暖混凝土灰，午班清爽耐看）
    const groundMat = new THREE.MeshStandardMaterial({
      color: this.night ? 0x222933 : 0xbab7ae,
      roughness: 0.9,
    })
    const northLand = new THREE.Mesh(new THREE.PlaneGeometry(3800, 1650), groundMat)
    northLand.rotation.x = -Math.PI / 2
    northLand.position.set(0, -0.06, -645)
    northLand.receiveShadow = true
    this.scene.add(northLand)

    const southLand = new THREE.Mesh(new THREE.PlaneGeometry(3800, 1200), groundMat)
    southLand.rotation.x = -Math.PI / 2
    southLand.position.set(0, -0.06, 980)
    southLand.receiveShadow = true
    this.scene.add(southLand)

    // 珠江江面（宽 200m，真实青碧江水动态微波反光）
    const riverTex = this.trackTex(makeRiverRippleTexture(this.night))
    this.riverTex = riverTex
    const riverMat = new THREE.MeshStandardMaterial({
      color: this.night ? 0x264362 : 0x5c9eab,
      map: riverTex,
      roughness: 0.22,
      metalness: 0.38,
    })
    const river = new THREE.Mesh(new THREE.PlaneGeometry(3900, RIVER_MAX_Z - RIVER_MIN_Z + 20), riverMat)
    river.rotation.x = -Math.PI / 2
    river.position.set(0, -3.2, (RIVER_MIN_Z + RIVER_MAX_Z) / 2)
    this.scene.add(river)

    // 两岸花岗岩亲水石堤 + 沿江亲水栏杆立柱（三座 24m 宽大桥处精确留口）
    const wallMat = new THREE.MeshStandardMaterial({ color: this.night ? 0x3c4552 : 0xd6d2c7, roughness: 0.82 })
    const railTopMat = new THREE.MeshStandardMaterial({
      color: this.night ? 0xd8c492 : 0xb2b7bc,
      emissive: this.night ? 0x614c22 : 0x000000,
      roughness: 0.45,
      metalness: 0.35,
    })
    const postGeo = new THREE.BoxGeometry(0.32, 1.05, 0.32)
    const postCoords: { x: number; z: number }[] = []
    const spans: readonly [number, number][] = [
      [-WORLD_HALF_X, HAIZHU_BRIDGE_X - 12.8],
      [HAIZHU_BRIDGE_X + 12.8, GUANGZHOU_BRIDGE_X - 12.8],
      [GUANGZHOU_BRIDGE_X + 12.8, LIEDE_BRIDGE_X - 12.8],
      [LIEDE_BRIDGE_X + 12.8, WORLD_HALF_X],
    ]
    for (const [a, b] of spans) {
      const len = b - a
      const cx = (a + b) / 2
      for (const z of [RIVER_MIN_Z - 7, RIVER_MAX_Z + 7]) {
        const wall = new THREE.Mesh(new THREE.BoxGeometry(len, 4.6, 5.2), wallMat)
        wall.position.set(cx, -0.9, z)
        this.scene.add(wall)
        const railZ = z + (z < 280 ? 2.4 : -2.4)
        const strip = new THREE.Mesh(new THREE.BoxGeometry(len, 0.2, 0.28), railTopMat)
        strip.position.set(cx, 2.02, railZ)
        this.scene.add(strip)
        const midStrip = new THREE.Mesh(new THREE.BoxGeometry(len, 0.1, 0.16), wallMat)
        midStrip.position.set(cx, 1.56, railZ)
        this.scene.add(midStrip)
        for (let px = a + 6; px <= b - 6; px += 12) {
          postCoords.push({ x: px, z: railZ })
        }
      }
    }
    if (postCoords.length) {
      const posts = new THREE.InstancedMesh(postGeo, wallMat, postCoords.length)
      const dummy = new THREE.Object3D()
      postCoords.forEach((p, idx) => {
        dummy.position.set(p.x, 1.58, p.z)
        dummy.updateMatrix()
        posts.setMatrixAt(idx, dummy.matrix)
      })
      posts.instanceMatrix.needsUpdate = true
      this.scene.add(posts)
    }
  }

  private buildRoadsAndBridges() {
    this.roadBumpTex = this.trackTex(makeRoadBumpTexture())
    this.puddleTex = this.trackTex(makePuddleTexture())
    const texA = this.trackTex(makeSemiRealisticRoadTexture('A', 28, true, 2.8))
    const texB = this.trackTex(makeSemiRealisticRoadTexture('B', 24, true, 2.6))
    const texC = this.trackTex(makeSemiRealisticRoadTexture('C', 16, false, 0))
    const texD = this.trackTex(makeSemiRealisticRoadTexture('D', 7, false, 0))

    for (const r of ROADS) {
      const baseTex = r.grade === 'A' ? texA : r.grade === 'B' ? texB : r.grade === 'C' ? texC : texD
      if (r.bridge) {
        const peak = r.bridge === 'liede' ? 11.4 : r.bridge === 'guangzhou' ? 9.2 : 8.6
        this.addFlatRoad(r.axis, r.coord, r.start, BRIDGE_START_Z, r.width, baseTex, r.grade === 'D')
        this.addFlatRoad(r.axis, r.coord, BRIDGE_END_Z, r.end, r.width, baseTex, r.grade === 'D')
        this.addArchedBridgeDeck(r.coord, r.width, peak, baseTex)
      } else {
        this.addFlatRoad(r.axis, r.coord, r.start, r.end, r.width, baseTex, r.grade === 'D')
      }

      // D 级微巷路口汽车禁入黄黑石墩与醒目指路牌（保留 placeholder，异步热替换为 gz-prop-alley-gate 精模）
      if (r.grade === 'D') {
        const bollardMat = new THREE.MeshLambertMaterial({ color: 0xf0b830 })
        const signTex = this.trackTex(makeSignTexture('#145ea8', '#ffffff', '仅限非机动车通行', '汽车禁入 · 城中村微巷', 256, 96, '#ffffff', 24))
        const signMat = new THREE.MeshBasicMaterial({ map: signTex, side: THREE.DoubleSide })
        const pts = r.axis === 'x'
          ? [{ x: r.start + 14, z: r.coord, rotY: Math.PI / 2 }, { x: r.end - 14, z: r.coord, rotY: -Math.PI / 2 }]
          : [{ x: r.coord, z: r.start + 14, rotY: 0 }, { x: r.coord, z: r.end - 14, rotY: Math.PI }]
        for (const p of pts) {
          const grp = this.getChunkGroup(p.x, p.z)
          const holder = new THREE.Group()
          for (const off of [-1.2, 1.2]) {
            const bollard = new THREE.Mesh(new THREE.CylinderGeometry(0.18, 0.2, 0.85, 8), bollardMat)
            bollard.position.set(p.x, 0.42, p.z + off)
            holder.add(bollard)
          }
          const board = new THREE.Mesh(new THREE.PlaneGeometry(2.6, 1.0), signMat)
          board.position.set(p.x, 2.7, p.z + 3.2)
          board.rotation.y = Math.PI / 2
          holder.add(board)
          grp.add(holder)
          this.alleyGateHosts.push({ x: p.x, z: p.z, rotY: p.rotY, parent: grp, placeholder: holder })
        }
      }
    }

    // 十字路口专用沥青颗粒 + 中心黄色网格禁停区贴图（带凹凸质感与雨天湿滑反光联动）
    const crossTex = this.trackTex(makeIntersectionAsphaltTexture())
    crossTex.anisotropy = Math.min(16, this.renderer.capabilities.getMaxAnisotropy())
    const crossMat = new THREE.MeshStandardMaterial({
      map: crossTex,
      bumpMap: this.roadBumpTex,
      bumpScale: 0.03,
      roughness: 0.83,
      metalness: 0.06,
    })
    this.roadSurfaceMats.push(crossMat)
    const xRoads = ROADS.filter(r => r.axis === 'x' && r.grade !== 'D')
    const zRoads = ROADS.filter(r => r.axis === 'z')
    for (const xr of xRoads) {
      for (const zr of zRoads) {
        if (zr.coord < xr.start || zr.coord > xr.end || xr.coord < zr.start || xr.coord > zr.end) continue
        const patch = new THREE.Mesh(new THREE.PlaneGeometry(zr.width + 1, xr.width + 1), crossMat)
        patch.rotation.x = -Math.PI / 2
        patch.position.set(zr.coord, 0.03, xr.coord)
        patch.receiveShadow = true
        this.scene.add(patch)
      }
    }
  }

  private addFlatRoad(axis: 'x' | 'z', coord: number, start: number, end: number, width: number, baseTex: THREE.Texture, isAlley: boolean) {
    const len = end - start
    if (len <= 0) return
    const tex = this.trackTex(baseTex.clone())
    tex.needsUpdate = true
    tex.anisotropy = Math.min(16, this.renderer.capabilities.getMaxAnisotropy())
    tex.repeat.set(1, Math.max(1, len / 22))
    let bumpTex: THREE.Texture | null = null
    if (!isAlley && this.roadBumpTex) {
      bumpTex = this.trackTex(this.roadBumpTex.clone())
      bumpTex.needsUpdate = true
      bumpTex.repeat.set(Math.max(1, width / 10), Math.max(1, len / 12))
    }
    const mat = new THREE.MeshStandardMaterial({
      map: tex,
      bumpMap: bumpTex,
      bumpScale: 0.035,
      roughness: isAlley ? 0.92 : 0.83,
      metalness: 0.06,
    })
    if (!isAlley) this.roadSurfaceMats.push(mat)
    const mesh = new THREE.Mesh(new THREE.PlaneGeometry(width, len), mat)
    mesh.rotation.x = -Math.PI / 2
    mesh.receiveShadow = true
    if (axis === 'x') {
      mesh.rotation.z = Math.PI / 2
      mesh.position.set((start + end) / 2, 0.015, coord)
    } else {
      mesh.position.set(coord, 0.015, (start + end) / 2)
    }
    this.scene.add(mesh)
  }

  /** 每座桥、每个路口分别合批（汽车与外卖共用），保留区块剔除。只收一次性静态网格，不传入共享模型或动态灯头。 */
  private addStaticDetails(parent: THREE.Object3D, meshes: THREE.Mesh[]) {
    const batches = new Map<THREE.Material, THREE.BufferGeometry[]>()
    for (const mesh of meshes) {
      if (Array.isArray(mesh.material)) {
        parent.add(mesh)
        continue
      }
      mesh.updateMatrix()
      const list = batches.get(mesh.material) ?? []
      list.push(mesh.geometry.applyMatrix4(mesh.matrix))
      batches.set(mesh.material, list)
    }
    for (const [material, geometries] of batches) {
      const merged = mergeGeometries(geometries)
      if (merged) {
        parent.add(new THREE.Mesh(merged, material))
        geometries.forEach(geo => geo.dispose())
      } else {
        for (const geo of geometries) parent.add(new THREE.Mesh(geo, material))
      }
    }
  }

  private addArchedBridgeDeck(xCenter: number, width: number, peak: number, baseTex: THREE.Texture) {
    const segments = 40
    const length = BRIDGE_END_Z - BRIDGE_START_Z
    const geo = new THREE.PlaneGeometry(width, length, 2, segments)
    geo.rotateX(-Math.PI / 2)
    const pos = geo.attributes.position
    const midZ = (BRIDGE_START_Z + BRIDGE_END_Z) / 2
    for (let i = 0; i < pos.count; i++) {
      const worldZ = pos.getZ(i) + midZ
      pos.setY(i, bridgeDeckY(worldZ, peak) + 0.02)
    }
    geo.computeVertexNormals()
    const tex = this.trackTex(baseTex.clone())
    tex.needsUpdate = true
    tex.anisotropy = Math.min(16, this.renderer.capabilities.getMaxAnisotropy())
    tex.repeat.set(1, length / 22)
    const deckMat = new THREE.MeshStandardMaterial({ map: tex, roughness: 0.82, metalness: 0.06 })
    this.roadSurfaceMats.push(deckMat)
    const deck = new THREE.Mesh(geo, deckMat)
    deck.position.set(xCenter, 0, midZ)
    deck.receiveShadow = true
    this.scene.add(deck)

    const railMat = new THREE.MeshStandardMaterial({ color: this.night ? 0x677280 : 0xd6dce0, roughness: 0.65 })
    const pierMat = new THREE.MeshStandardMaterial({ color: 0x8f969c, roughness: 0.85 })
    const poleMat = new THREE.MeshLambertMaterial({ color: 0x525c68 })
    const lampMat = new THREE.MeshBasicMaterial({ color: this.night ? 0xffe4a8 : 0xeef3f7 })
    const details: THREE.Mesh[] = []

    for (let i = 0; i < segments; i++) {
      const z0 = BRIDGE_START_Z + (i / segments) * length
      const z1 = BRIDGE_START_Z + ((i + 1) / segments) * length
      const zm = (z0 + z1) / 2
      const ym = bridgeDeckY(zm, peak)
      const segLen = z1 - z0 + 0.3
      const slope = Math.atan2(bridgeDeckY(z1, peak) - bridgeDeckY(z0, peak), z1 - z0)
      for (const side of [-1, 1]) {
        const rail = new THREE.Mesh(new THREE.BoxGeometry(0.65, 1.3, segLen), railMat)
        rail.position.set(xCenter + side * (width / 2 + 0.35), ym + 0.65, zm)
        rail.rotation.x = -slope
        details.push(rail)
      }
      if (i % 6 === 3) {
        const pierH = Math.max(2, ym + 3.6)
        const pier = new THREE.Mesh(new THREE.BoxGeometry(width * 0.72, pierH, 3.4), pierMat)
        pier.position.set(xCenter, ym - 0.75 - pierH / 2, zm)
        details.push(pier)
        for (const side of [-1, 1]) {
          const sx = xCenter + side * (width / 2 + 0.45)
          const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.11, 0.14, 5.4, 6), poleMat)
          pole.position.set(sx, ym + 3.1, zm)
          const arm = new THREE.Mesh(new THREE.BoxGeometry(1.1, 0.12, 0.12), poleMat)
          arm.position.set(sx - side * 0.55, ym + 5.75, zm)
          const bulb = new THREE.Mesh(new THREE.BoxGeometry(0.72, 0.18, 0.4), lampMat)
          bulb.position.set(sx - side * 0.95, ym + 5.65, zm)
          details.push(pole, arm, bulb)
        }
      }
    }
    this.addStaticDetails(this.scene, details)
  }

  /** 东桥英雄地标：猎德大桥“珠江之贝”对称双弧独塔斜拉桥（首帧占位 + 异步热替换 gz-landmark-bridge-liede） */
  private buildLiedeBridgeTower() {
    const grp = new THREE.Group()
    this.liedeTowerGroup = grp
    const midZ = (BRIDGE_START_Z + BRIDGE_END_Z) / 2
    const deckY = bridgeDeckY(midZ, 11.4)
    const towerMat = new THREE.MeshStandardMaterial({
      color: 0xeef1f5,
      emissive: this.night ? 0x3b3526 : 0x000000,
      roughness: 0.48,
    })
    for (const side of [-1, 1]) {
      const curve = new THREE.CatmullRomCurve3([
        new THREE.Vector3(LIEDE_BRIDGE_X + side * 14.8, -2, midZ),
        new THREE.Vector3(LIEDE_BRIDGE_X + side * 18.2, deckY + 24, midZ),
        new THREE.Vector3(LIEDE_BRIDGE_X + side * 11.0, deckY + 52, midZ),
        new THREE.Vector3(LIEDE_BRIDGE_X, deckY + 74, midZ),
      ])
      grp.add(new THREE.Mesh(new THREE.TubeGeometry(curve, 24, 2.0, 10, false), towerMat))
    }
    const beam = new THREE.Mesh(new THREE.BoxGeometry(28, 2.6, 3.0), towerMat)
    beam.position.set(LIEDE_BRIDGE_X, deckY + 46, midZ)
    grp.add(beam)

    const cableVerts: number[] = []
    for (let i = 1; i <= 9; i++) {
      const anchorY = deckY + 32 + i * 4.4
      const span = 14 + i * 11.4
      for (const dir of [-1, 1]) {
        const zTarget = midZ + dir * span
        const yTarget = bridgeDeckY(zTarget, 11.4) + 1.2
        cableVerts.push(LIEDE_BRIDGE_X - 1.2, anchorY, midZ, LIEDE_BRIDGE_X - 12.2, yTarget, zTarget)
        cableVerts.push(LIEDE_BRIDGE_X + 1.2, anchorY, midZ, LIEDE_BRIDGE_X + 12.2, yTarget, zTarget)
      }
    }
    const cableGeo = new THREE.BufferGeometry()
    cableGeo.setAttribute('position', new THREE.Float32BufferAttribute(cableVerts, 3))
    grp.add(new THREE.LineSegments(cableGeo, new THREE.LineBasicMaterial({ color: this.night ? 0xf5dfb0 : 0xdbe3eb })))
    this.scene.add(grp)
  }

  /** 西桥英雄地标：海珠桥 3D 实体钢铁桁架拱桥（首帧占位 + 异步热替换 gz-landmark-bridge-haizhu） */
  private buildHaizhuSteelArchBridge() {
    const grp = new THREE.Group()
    this.haizhuTrussGroup = grp
    const midZ = (BRIDGE_START_Z + BRIDGE_END_Z) / 2
    const steelMat = new THREE.MeshStandardMaterial({
      color: this.night ? 0x52677c : 0x6c8091,
      roughness: 0.48,
      metalness: 0.56,
    })
    const rivetDarkMat = new THREE.MeshStandardMaterial({
      color: this.night ? 0x354352 : 0x4b5c6b,
      roughness: 0.58,
      metalness: 0.45,
    })

    const addBeamBetween = (a: THREE.Vector3, b: THREE.Vector3, radius: number, mat: THREE.Material) => {
      const diff = new THREE.Vector3().subVectors(b, a)
      const len = diff.length()
      if (len < 0.2) return
      const mesh = new THREE.Mesh(new THREE.BoxGeometry(radius * 2, len, radius * 2), mat)
      mesh.position.addVectors(a, b).multiplyScalar(0.5)
      mesh.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), diff.normalize())
      grp.add(mesh)
    }

    const zNodes: number[] = []
    for (let z = midZ - 84; z <= midZ + 84; z += 14) zNodes.push(z)
    const archYAt = (z: number) => {
      const t = (z - (midZ - 84)) / 168
      return bridgeDeckY(z, 8.6) + Math.sin(Math.max(0, Math.min(1, t)) * Math.PI) * 24.5
    }

    for (const side of [-1, 1]) {
      const sx = HAIZHU_BRIDGE_X + side * 12.6
      const curve = new THREE.CatmullRomCurve3([
        new THREE.Vector3(sx, bridgeDeckY(midZ - 84, 8.6) + 1.0, midZ - 84),
        new THREE.Vector3(sx, bridgeDeckY(midZ - 42, 8.6) + 18.5, midZ - 42),
        new THREE.Vector3(sx, bridgeDeckY(midZ, 8.6) + 25.0, midZ),
        new THREE.Vector3(sx, bridgeDeckY(midZ + 42, 8.6) + 18.5, midZ + 42),
        new THREE.Vector3(sx, bridgeDeckY(midZ + 84, 8.6) + 1.0, midZ + 84),
      ])
      grp.add(new THREE.Mesh(new THREE.TubeGeometry(curve, 28, 0.72, 8, false), steelMat))

      for (let i = 0; i < zNodes.length; i++) {
        const z = zNodes[i]
        const deckY = bridgeDeckY(z, 8.6) + 1.1
        const topY = archYAt(z)
        const pBot = new THREE.Vector3(sx, deckY, z)
        const pTop = new THREE.Vector3(sx, topY, z)
        if (topY - deckY > 2.0) {
          addBeamBetween(pBot, pTop, 0.34, steelMat)
        }
        if (i < zNodes.length - 1) {
          const nz = zNodes[i + 1]
          const nDeckY = bridgeDeckY(nz, 8.6) + 1.1
          const nTopY = archYAt(nz)
          if (i % 2 === 0) {
            addBeamBetween(pBot, new THREE.Vector3(sx, nTopY, nz), 0.24, rivetDarkMat)
          } else {
            addBeamBetween(pTop, new THREE.Vector3(sx, nDeckY, nz), 0.24, rivetDarkMat)
          }
        }
        if (side === -1 && topY - deckY >= 7.8) {
          const leftTop = new THREE.Vector3(HAIZHU_BRIDGE_X - 12.6, topY, z)
          const rightTop = new THREE.Vector3(HAIZHU_BRIDGE_X + 12.6, topY, z)
          addBeamBetween(leftTop, rightTop, 0.34, steelMat)
          if (i < zNodes.length - 1 && archYAt(zNodes[i + 1]) - bridgeDeckY(zNodes[i + 1], 8.6) >= 7.8) {
            const nz = zNodes[i + 1]
            addBeamBetween(leftTop, new THREE.Vector3(HAIZHU_BRIDGE_X + 12.6, archYAt(nz), nz), 0.18, rivetDarkMat)
          }
        }
      }
    }
    this.scene.add(grp)
  }

  /** 广州塔（小蛮腰，首帧占位 + 异步热替换 gz-landmark-canton-tower） */
  private buildCantonTower() {
    const group = new THREE.Group()
    this.cantonTowerGroup = group
    group.position.set(250, 0, 720)

    const base = new THREE.Mesh(
      new THREE.CylinderGeometry(28, 32, 5, 24),
      new THREE.MeshStandardMaterial({ color: this.night ? 0x353c48 : 0xdcd8ce, roughness: 0.75 }),
    )
    base.position.y = 2.5
    group.add(base)

    const core = new THREE.Mesh(
      new THREE.CylinderGeometry(7.5, 9.8, 220, 16),
      new THREE.MeshStandardMaterial({ color: this.night ? 0x263245 : 0xcbd2d8, roughness: 0.55 }),
    )
    core.position.y = 112
    group.add(core)

    const radiusAt = (t: number) => {
      const d = (t - 0.62) * 2.1
      return 10.2 + 13.5 * d * d * 0.58
    }
    const steelMat = new THREE.MeshStandardMaterial({ color: 0xe9eef2, roughness: 0.42 })
    for (let i = 0; i < 18; i++) {
      const a0 = (i / 18) * Math.PI * 2
      const pts: THREE.Vector3[] = []
      for (let s = 0; s <= 12; s++) {
        const t = s / 12
        const r = radiusAt(t)
        const angle = a0 + t * 1.15
        pts.push(new THREE.Vector3(Math.cos(angle) * r, 5 + t * 218, Math.sin(angle) * r * 0.84))
      }
      group.add(new THREE.Mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts), 18, 0.5, 6, false), steelMat))
    }

    const ringPalette = [0xe85a8f, 0xf09348, 0xf2d06b, 0x4cc99b, 0x52a8e8, 0x9b72d6]
    for (let k = 0; k < 10; k++) {
      const t = (k + 0.6) / 10.5
      const r = radiusAt(t)
      const mat = new THREE.MeshBasicMaterial({
        color: this.night ? ringPalette[k % ringPalette.length] : 0xdbe3e8,
      })
      this.towerRings.push(mat)
      const ring = new THREE.Mesh(new THREE.TorusGeometry(r, 0.72, 8, 28), mat)
      ring.rotation.x = Math.PI / 2
      ring.scale.y = 0.84
      ring.position.y = 5 + t * 218
      group.add(ring)
    }

    const topDeck = new THREE.Mesh(
      new THREE.CylinderGeometry(18, 16, 5.5, 24),
      new THREE.MeshStandardMaterial({ color: 0xe6ebf0, roughness: 0.45 }),
    )
    topDeck.position.y = 225
    group.add(topDeck)

    const mast = new THREE.Mesh(
      new THREE.CylinderGeometry(0.6, 2.8, 76, 10),
      new THREE.MeshBasicMaterial({ color: this.night ? 0xf582b8 : 0xedf1f5 }),
    )
    mast.position.y = 264
    group.add(mast)
    this.scene.add(group)
  }

  /** 珠江新城常驻英雄双子塔（西塔 IFC + 东塔 CTF，首帧占位 + 异步热替换 GLB 精模）与花城广场 */
  private buildTwinTowers() {
    const cbdTex = this.trackTex(makeSemiRealisticFacade('cbd', this.night))
    const cbdMat = new THREE.MeshStandardMaterial({ map: cbdTex, roughness: 0.34, metalness: 0.25 })

    // 西塔（IFC 流线弧面塔，落于 r5）
    const westTower = new THREE.Mesh(new THREE.CylinderGeometry(15, 22, 185, 14), cbdMat)
    westTower.position.set(70, 92.5, -60)
    this.scene.add(westTower)
    this.westTowerPlaceholder = westTower

    // 东塔（周大福金融中心阶梯收分塔，落于 r6）
    for (const st of [{ w: 38, h: 105, y: 52.5 }, { w: 30, h: 56, y: 133 }, { w: 22, h: 42, y: 182 }]) {
      const m = new THREE.Mesh(new THREE.BoxGeometry(st.w, st.h, st.w), cbdMat)
      m.position.set(440, st.y, -60)
      this.scene.add(m)
      this.eastTowerPlaceholders.push(m)
    }

    // 花城广场草坪绿地 + 广州塔广场石材地坪
    const lawnMat = new THREE.MeshStandardMaterial({ color: this.night ? 0x243b2e : 0x5c8c57, roughness: 0.92 })
    for (const px of [70, 440]) {
      const lawn = new THREE.Mesh(new THREE.BoxGeometry(330, 0.32, 310), lawnMat)
      lawn.position.set(px, 0.14, -60)
      this.scene.add(lawn)
    }
    const towerPlaza = new THREE.Mesh(
      new THREE.BoxGeometry(690, 0.32, 530),
      new THREE.MeshStandardMaterial({ color: this.night ? 0x2a313c : 0xd4cfc4, roughness: 0.86 }),
    )
    towerPlaza.position.set(250, 0.14, 731)
    this.scene.add(towerPlaza)
  }

  /** 按 400m Chunk 分组构建 14 个核心红绿灯路口与斑马线 */
  private buildChunkedTrafficLights() {
    const poleMat = new THREE.MeshLambertMaterial({ color: 0x4b5563 })
    const boxMat = new THREE.MeshLambertMaterial({ color: 0x1e242d })
    const stripeMat = new THREE.MeshBasicMaterial({ color: 0xf4f8fc, transparent: true, opacity: 0.94 })
    const maxAniso = Math.min(16, this.renderer.capabilities.getMaxAnisotropy())

    const makeArrowMat = (kind: 'left' | 'straight' | 'straight_right' | 'left_straight') => {
      const tex = this.trackTex(makeLaneArrowTexture(kind))
      tex.anisotropy = maxAniso
      return new THREE.MeshBasicMaterial({ map: tex, transparent: true, opacity: 0.94, depthWrite: false })
    }
    const arrowMats = {
      left: makeArrowMat('left'),
      straight: makeArrowMat('straight'),
      straight_right: makeArrowMat('straight_right'),
      left_straight: makeArrowMat('left_straight'),
    }
    const arrowGeo = new THREE.PlaneGeometry(2.3, 4.8)
    arrowGeo.rotateX(-Math.PI / 2)

    for (const inter of INTERSECTIONS) {
      const grp = this.getChunkGroup(inter.x, inter.z)
      const procGroup = new THREE.Group()
      const glbGroup = new THREE.Group()
      grp.add(procGroup, glbGroup)
      const rig: TrafficLightRig = {
        inter,
        xRed: new THREE.MeshBasicMaterial({ color: 0x3a1212 }),
        xYellow: new THREE.MeshBasicMaterial({ color: 0x3a2f12 }),
        xGreen: new THREE.MeshBasicMaterial({ color: 0x123a24 }),
        zRed: new THREE.MeshBasicMaterial({ color: 0x3a1212 }),
        zYellow: new THREE.MeshBasicMaterial({ color: 0x3a2f12 }),
        zGreen: new THREE.MeshBasicMaterial({ color: 0x123a24 }),
        procGroup,
        glbGroup,
      }
      this.trafficLights.push(rig)
      const markings: THREE.Mesh[] = []

      // 路口中心白色左转弯导流虚线与网状警示框，强化中国标准十字路口辨识度
      for (const sx of [-1, 1]) {
        for (const sz of [-1, 1]) {
          for (let step = 0; step < 3; step++) {
            const t = (step + 0.5) / 3
            const ang = t * (Math.PI / 2)
            const rGuide = 9.2
            const gx = inter.x + sx * (13.2 - Math.cos(ang) * rGuide)
            const gz = inter.z + sz * (13.2 - Math.sin(ang) * rGuide)
            const dash = new THREE.Mesh(new THREE.PlaneGeometry(1.5, 0.22), stripeMat)
            dash.rotation.x = -Math.PI / 2
            dash.rotation.z = sx * sz > 0 ? ang : -ang
            dash.position.set(gx, 0.044, gz)
            markings.push(dash)
          }
        }
      }

      // 斑马线 + 来车半幅白色粗停止线 + 清晰左转 / 直行 / 直行右转地面导向箭头（双排：距路口 26m & 46m）
      for (const side of [-1, 1]) {
        for (let s = -10.5; s <= 10.5; s += 2.8) {
          const zBar = new THREE.Mesh(new THREE.PlaneGeometry(3.2, 1.2), stripeMat)
          zBar.rotation.x = -Math.PI / 2
          zBar.position.set(inter.x + side * 16.5, 0.045, inter.z + s)
          markings.push(zBar)
          const xBar = new THREE.Mesh(new THREE.PlaneGeometry(1.2, 3.2), stripeMat)
          xBar.rotation.x = -Math.PI / 2
          xBar.position.set(inter.x + s, 0.045, inter.z + side * 16.5)
          markings.push(xBar)
        }

        // 1) 东西向 A 级 28m 主干道来车停止线 & 三条机动车道（内左转 / 中直行 / 外直行+右转）
        // side = -1：自西向东来车（走南侧右半幅 z > inter.z，面向 +X，rotation.y = -PI/2）
        // side = +1：自东向西来车（走北侧右半幅 z < inter.z，面向 -X，rotation.y = +PI/2）
        const ewRightSign = side === -1 ? 1 : -1
        const ewStop = new THREE.Mesh(new THREE.PlaneGeometry(0.68, 12.6), stripeMat)
        ewStop.rotation.x = -Math.PI / 2
        ewStop.position.set(inter.x + side * 19.6, 0.048, inter.z + ewRightSign * 6.5)
        markings.push(ewStop)

        const ewArrowRotY = side === -1 ? -Math.PI / 2 : Math.PI / 2
        const ewLanes: readonly [number, keyof typeof arrowMats][] = [
          [2.1, 'left'],
          [5.6, 'straight'],
          [9.2, 'straight_right'],
        ]
        for (const distFromCenter of [26, 46]) {
          for (const [laneOff, kind] of ewLanes) {
            const m = new THREE.Mesh(arrowGeo.clone(), arrowMats[kind])
            m.rotation.y = ewArrowRotY
            m.position.set(inter.x + side * distFromCenter, 0.05, inter.z + ewRightSign * laneOff)
            markings.push(m)
          }
        }
        // 路口导向区白色实线分道线（距路口 20m ~ 54m）
        for (const sep of [3.85, 7.4]) {
          const solidSep = new THREE.Mesh(new THREE.PlaneGeometry(34, 0.24), stripeMat)
          solidSep.rotation.x = -Math.PI / 2
          solidSep.position.set(inter.x + side * 37, 0.046, inter.z + ewRightSign * sep)
          markings.push(solidSep)
        }

        // 2) 南北向 B 级 24m 主干道来车停止线 & 两条机动车道（内左转+直行 / 外直行+右转）
        // side = -1：自北向南来车（走西侧右半幅 x < inter.x，面向 +Z，rotation.y = PI）
        // side = +1：自南向北来车（走东侧右半幅 x > inter.x，面向 -Z，rotation.y = 0）
        const nsRightSign = side === -1 ? -1 : 1
        const nsStop = new THREE.Mesh(new THREE.PlaneGeometry(11.0, 0.68), stripeMat)
        nsStop.rotation.x = -Math.PI / 2
        nsStop.position.set(inter.x + nsRightSign * 5.7, 0.048, inter.z + side * 19.6)
        markings.push(nsStop)

        const nsArrowRotY = side === -1 ? Math.PI : 0
        const nsLanes: readonly [number, keyof typeof arrowMats][] = [
          [2.6, 'left_straight'],
          [7.0, 'straight_right'],
        ]
        for (const distFromCenter of [26, 46]) {
          for (const [laneOff, kind] of nsLanes) {
            const m = new THREE.Mesh(arrowGeo.clone(), arrowMats[kind])
            m.rotation.y = nsArrowRotY
            m.position.set(inter.x + nsRightSign * laneOff, 0.05, inter.z + side * distFromCenter)
            markings.push(m)
          }
        }
        const nsSolidSep = new THREE.Mesh(new THREE.PlaneGeometry(0.24, 34), stripeMat)
        nsSolidSep.rotation.x = -Math.PI / 2
        nsSolidSep.position.set(inter.x + nsRightSign * 4.8, 0.046, inter.z + side * 37)
        markings.push(nsSolidSep)
      }
      this.addStaticDetails(grp, markings)

      const mountHead = (px: number, pz: number, armX: number, armZ: number, axis: 'x' | 'z') => {
        const g = new THREE.Group()
        g.position.set(px, 0, pz)
        const post = new THREE.Mesh(new THREE.CylinderGeometry(0.16, 0.2, 7.0, 8), poleMat)
        post.position.y = 3.5
        const arm = new THREE.Mesh(new THREE.BoxGeometry(armX ? 8.2 : 0.22, 0.22, armZ ? 8.2 : 0.22), poleMat)
        arm.position.set(armX * 4.1, 6.7, armZ * 4.1)
        const hx = armX * 5.8
        const hz = armZ * 5.8
        const housing = new THREE.Mesh(
          new THREE.BoxGeometry(axis === 'x' ? 0.56 : 2.4, 0.84, axis === 'x' ? 2.4 : 0.56),
          boxMat,
        )
        housing.position.set(hx, 6.45, hz)
        g.add(post, arm, housing)

        const mats = axis === 'x'
          ? [rig.xRed, rig.xYellow, rig.xGreen]
          : [rig.zRed, rig.zYellow, rig.zGreen]
        const offsets = [-0.74, 0, 0.74]
        const bulbGeo = new THREE.CircleGeometry(0.27, 12)
        for (let k = 0; k < 3; k++) {
          for (const face of [-1, 1]) {
            const bulb = new THREE.Mesh(bulbGeo, mats[k])
            if (axis === 'x') {
              bulb.rotation.y = face === 1 ? Math.PI / 2 : -Math.PI / 2
              bulb.position.set(hx + face * 0.3, 6.45, hz + offsets[k])
            } else {
              bulb.rotation.y = face === 1 ? 0 : Math.PI
              bulb.position.set(hx + offsets[k], 6.45, hz + face * 0.3)
            }
            g.add(bulb)
          }
        }
        procGroup.add(g)
      }

      mountHead(inter.x + 15.2, inter.z - 15.2, 0, 1, 'x')
      mountHead(inter.x - 15.2, inter.z + 15.2, 0, -1, 'x')
      mountHead(inter.x - 15.2, inter.z - 15.2, 1, 0, 'z')
      mountHead(inter.x + 15.2, inter.z + 15.2, -1, 0, 'z')
    }
  }

  /** 将全部 14 个十字路口程序化灯杆异步热替换为真实 3D gz-prop-traffic-signal 悬臂信号灯精模 */
  private async hydrateTrafficSignals() {
    const tpl = await this.assets.loadSceneTemplate('gz-prop-traffic-signal')
    if (this.disposed || !tpl) return

    for (const rig of this.trafficLights) {
      const xRedStd = this.trackDerivedMat(new THREE.MeshStandardMaterial({ color: 0x381214, emissive: 0xff2b22, emissiveIntensity: 0.05, roughness: 0.22 }))
      const xYellowStd = this.trackDerivedMat(new THREE.MeshStandardMaterial({ color: 0x382d12, emissive: 0xffc820, emissiveIntensity: 0.05, roughness: 0.22 }))
      const xGreenStd = this.trackDerivedMat(new THREE.MeshStandardMaterial({ color: 0x103320, emissive: 0x26f080, emissiveIntensity: 0.05, roughness: 0.22 }))
      const zRedStd = this.trackDerivedMat(new THREE.MeshStandardMaterial({ color: 0x381214, emissive: 0xff2b22, emissiveIntensity: 0.05, roughness: 0.22 }))
      const zYellowStd = this.trackDerivedMat(new THREE.MeshStandardMaterial({ color: 0x382d12, emissive: 0xffc820, emissiveIntensity: 0.05, roughness: 0.22 }))
      const zGreenStd = this.trackDerivedMat(new THREE.MeshStandardMaterial({ color: 0x103320, emissive: 0x26f080, emissiveIntensity: 0.05, roughness: 0.22 }))
      rig.xRedStd = xRedStd
      rig.xYellowStd = xYellowStd
      rig.xGreenStd = xGreenStd
      rig.zRedStd = zRedStd
      rig.zYellowStd = zYellowStd
      rig.zGreenStd = zGreenStd

      const ix = rig.inter.x
      const iz = rig.inter.z
      // 4 根单臂悬臂灯杆精准对准来车方向：灯面（局部 +Z）面向来车，悬臂（局部 -X）伸向机动车道上方
      const poles: readonly { x: number; z: number; rotY: number; axis: 'x' | 'z' }[] = [
        { x: ix + 15.2, z: iz + 15.2, rotY: -Math.PI / 2, axis: 'x' }, // 面对自西向东来车
        { x: ix - 15.2, z: iz - 15.2, rotY: Math.PI / 2, axis: 'x' },  // 面对自东向西来车
        { x: ix - 15.2, z: iz + 15.2, rotY: Math.PI, axis: 'z' },      // 面对自北向南来车
        { x: ix + 15.2, z: iz - 15.2, rotY: 0, axis: 'z' },            // 面对自南向北来车
      ]

      for (const p of poles) {
        const model = tpl.scene.clone(true)
        model.position.set(p.x, 0.14, p.z)
        model.rotation.y = p.rotY
        model.scale.setScalar(1.12)
        const rMat = p.axis === 'x' ? xRedStd : zRedStd
        const yMat = p.axis === 'x' ? xYellowStd : zYellowStd
        const gMat = p.axis === 'x' ? xGreenStd : zGreenStd

        model.traverse(obj => {
          if (!(obj instanceof THREE.Mesh)) return
          obj.castShadow = !this.night
          obj.receiveShadow = true
          const mat = Array.isArray(obj.material) ? obj.material[0] : obj.material
          if (!mat) return
          if (mat.name === 'SignalRed') obj.material = rMat
          else if (mat.name === 'SignalAmber') obj.material = yMat
          else if (mat.name === 'SignalGreen') obj.material = gMat
        })
        rig.glbGroup.add(model)
      }
      rig.procGroup.visible = false
    }
  }

  /**
   * 按 400m Chunk + InstancedMesh 渲染 A 级主干道机非隔离护栏：
   * 与 shared/map/roads.ts 的 getBikeLaneBarrierSegments() 及 world.ts 静态碰撞体 1:1 严格对齐。
   */
  private buildChunkedBikeLaneBarriers() {
    const segments = getBikeLaneBarrierSegments()
    if (segments.length === 0) return

    const unitRailGeo = new THREE.BoxGeometry(1, 0.08, 0.06)
    const picketGeo = new THREE.BoxGeometry(0.05, 0.72, 0.05)
    const baseGeo = new THREE.BoxGeometry(0.26, 0.14, 0.24)

    const railMat = new THREE.MeshStandardMaterial({
      color: this.night ? 0xaab4be : 0xeef2f5,
      roughness: 0.45,
      metalness: 0.25,
    })
    const baseMat = new THREE.MeshStandardMaterial({
      color: this.night ? 0x222830 : 0x3a4149,
      roughness: 0.82,
    })

    const railBuckets = new Map<string, { cx: number; cz: number; items: { x: number; y: number; z: number; sx: number; sz: number }[] }>()
    const picketBuckets = new Map<string, { cx: number; cz: number; items: { x: number; z: number }[] }>()
    const baseBuckets = new Map<string, { cx: number; cz: number; items: { x: number; z: number }[] }>()

    const pushTo = <T,>(
      map: Map<string, { cx: number; cz: number; items: T[] }>,
      x: number,
      z: number,
      item: T,
    ) => {
      const { cx, cz } = chunkCoordAt(x, z)
      const key = `${cx},${cz}`
      let bkt = map.get(key)
      if (!bkt) {
        bkt = { cx, cz, items: [] }
        map.set(key, bkt)
      }
      bkt.items.push(item)
    }

    for (const seg of segments) {
      // 按每 32m 切段进对应 Chunk，保证跨越 Chunk 边界的护栏始终连续无缺口
      for (let p0 = seg.start; p0 < seg.end; p0 += 32) {
        const p1 = Math.min(seg.end, p0 + 32)
        const len = p1 - p0
        if (len < 1.2) continue
        const mid = (p0 + p1) / 2
        const mx = seg.axis === 'x' ? mid : seg.coord
        const mz = seg.axis === 'x' ? seg.coord : mid
        const sx = seg.axis === 'x' ? len : 0.07
        const sz = seg.axis === 'x' ? 0.07 : len
        pushTo(railBuckets, mx, mz, { x: mx, y: 0.86, z: mz, sx, sz })
        pushTo(railBuckets, mx, mz, { x: mx, y: 0.24, z: mz, sx, sz })

        for (let p = p0 + 0.6; p <= p1 - 0.3; p += 1.6) {
          const px = seg.axis === 'x' ? p : seg.coord
          const pz = seg.axis === 'x' ? seg.coord : p
          pushTo(picketBuckets, px, pz, { x: px, z: pz })
        }
        for (let p = p0 + 0.4; p <= p1 - 0.2; p += 3.2) {
          const bx = seg.axis === 'x' ? p : seg.coord
          const bz = seg.axis === 'x' ? seg.coord : p
          pushTo(baseBuckets, bx, bz, { x: bx, z: bz })
        }
      }
    }

    const dummy = new THREE.Object3D()
    for (const bkt of railBuckets.values()) {
      const grp = this.getChunkGroup(bkt.cx * CHUNK_SIZE - WORLD_HALF_X + 10, bkt.cz * CHUNK_SIZE - WORLD_HALF_Z + 10)
      const inst = new THREE.InstancedMesh(unitRailGeo, railMat, bkt.items.length)
      bkt.items.forEach((it, i) => {
        dummy.position.set(it.x, it.y, it.z)
        dummy.rotation.set(0, 0, 0)
        dummy.scale.set(it.sx, 1, it.sz)
        dummy.updateMatrix()
        inst.setMatrixAt(i, dummy.matrix)
      })
      inst.instanceMatrix.needsUpdate = true
      inst.computeBoundingSphere()
      inst.castShadow = !this.night
      inst.receiveShadow = true
      grp.add(inst)
    }

    for (const bkt of picketBuckets.values()) {
      const grp = this.getChunkGroup(bkt.cx * CHUNK_SIZE - WORLD_HALF_X + 10, bkt.cz * CHUNK_SIZE - WORLD_HALF_Z + 10)
      const inst = new THREE.InstancedMesh(picketGeo, railMat, bkt.items.length)
      bkt.items.forEach((it, i) => {
        dummy.position.set(it.x, 0.54, it.z)
        dummy.rotation.set(0, 0, 0)
        dummy.scale.set(1, 1, 1)
        dummy.updateMatrix()
        inst.setMatrixAt(i, dummy.matrix)
      })
      inst.instanceMatrix.needsUpdate = true
      inst.computeBoundingSphere()
      grp.add(inst)
    }

    for (const bkt of baseBuckets.values()) {
      const grp = this.getChunkGroup(bkt.cx * CHUNK_SIZE - WORLD_HALF_X + 10, bkt.cz * CHUNK_SIZE - WORLD_HALF_Z + 10)
      const inst = new THREE.InstancedMesh(baseGeo, baseMat, bkt.items.length)
      bkt.items.forEach((it, i) => {
        dummy.position.set(it.x, 0.08, it.z)
        dummy.rotation.set(0, 0, 0)
        dummy.scale.set(1, 1, 1)
        dummy.updateMatrix()
        inst.setMatrixAt(i, dummy.matrix)
      })
      inst.instanceMatrix.needsUpdate = true
      inst.computeBoundingSphere()
      grp.add(inst)
    }
  }

  /**
   * 按 400m Chunk + 多图元 InstancedMesh 构建 33 个街区的纯半写实 3D 建筑群：
   * - 沿街四向立面朝向道路，内部院落错落排布，并自动避让 28 处语义 POI 锚点；
   * - 首帧先挂程序化占位盒保证零白屏，异步加载 4 款正式 GLB 母版后平滑热替换为真实 3D 建筑。
   */
  private buildChunkedCityDistricts() {
    const mats: Record<BuildingStyle, THREE.MeshStandardMaterial> = {
      cbd: new THREE.MeshStandardMaterial({ map: this.trackTex(makeSemiRealisticFacade('cbd', this.night)), roughness: 0.36, metalness: 0.22 }),
      oldtown: new THREE.MeshStandardMaterial({ map: this.trackTex(makeSemiRealisticFacade('oldtown', this.night)), roughness: 0.82 }),
      village: new THREE.MeshStandardMaterial({ map: this.trackTex(makeSemiRealisticFacade('village', this.night)), roughness: 0.86 }),
      haizhu: new THREE.MeshStandardMaterial({ map: this.trackTex(makeSemiRealisticFacade('haizhu', this.night)), roughness: 0.84 }),
    }
    this.placeholderMats.push(...Object.values(mats))
    const sidewalkMat = new THREE.MeshStandardMaterial({ color: this.night ? 0x353b45 : 0xd3cec4, roughness: 0.88 })
    const unitBox = new THREE.BoxGeometry(1, 1, 1)
    this.placeholderGeos.push(unitBox)

    const placements: BuildingPlacement[] = []
    const heroBuildingFootprints: readonly { x: number; z: number; r: number }[] = [
      // 天河城广场 & 正佳广场标志性商业裙楼（gz-bldg-mall-tianhe）避让区，防通用塔楼穿模
      { x: 160, z: -660, r: 34 },
      { x: 365, z: -660, r: 34 },
      // 琶洲东会展中心波浪钢构展馆（gz-bldg-pazhou-expo）避让区
      { x: 1240, z: 730, r: 64 },
      // 地铁站玻璃钢构出入口避让区
      { x: 18, z: -646, r: 12 },
      { x: -430, z: 466, r: 12 },
    ]
    const isNearPoi = (x: number, z: number, minDist: number) => {
      for (const poi of POIS) {
        if (Math.hypot(x - poi.anchorX, z - poi.anchorZ) < minDist) return true
      }
      for (const h of heroBuildingFootprints) {
        if (Math.hypot(x - h.x, z - h.z) < h.r) return true
      }
      return false
    }

    for (const block of CITY_BLOCKS) {
      // 给每个街区外缘铺设抬高 0.16m 的真实人行道与路缘台阶并接收阴影
      const bcx = (block.minX + block.maxX) / 2
      const bcz = (block.minZ + block.maxZ) / 2
      const sidewalk = new THREE.Mesh(
        new THREE.BoxGeometry(block.maxX - block.minX + 4, 0.18, block.maxZ - block.minZ + 4),
        sidewalkMat,
      )
      sidewalk.position.set(bcx, 0.09, bcz)
      sidewalk.receiveShadow = true
      this.getChunkGroup(bcx, bcz).add(sidewalk)

      if (block.district === 'park') continue
      const style: BuildingStyle = block.district
      const [baseW, baseH, baseD] = BUILDING_BASE_DIM[style]
      const cfg = style === 'oldtown'
        // 收紧老西关骑楼沿街步距，让 13.12m 宽骑楼并排形成连续贯通岭南拱廊商业街
        ? { step: 13.9, edgePad: 7.4, sXZ: 1.07, sXZVar: 0.03, sY: 0.96, sYVar: 0.16, innerStep: 34, poiGap: 14, minClear: 12.6 }
        : style === 'village'
          ? { step: 22.0, edgePad: 9.8, sXZ: 1.18, sXZVar: 0.16, sY: 0.92, sYVar: 0.40, innerStep: 40, poiGap: 14, minClear: 17 }
          : style === 'haizhu'
            ? { step: 28.0, edgePad: 11.4, sXZ: 1.12, sXZVar: 0.14, sY: 0.94, sYVar: 0.28, innerStep: 46, poiGap: 15, minClear: 21 }
            : { step: 48.0, edgePad: 18.0, sXZ: 1.12, sXZVar: 0.28, sY: 0.88, sYVar: 0.72, innerStep: 68, poiGap: 22, minClear: 34 }

      const placedInBlock: { x: number; z: number }[] = []
      const tryPlace = (x: number, z: number, yaw: number, idxSeed: number, yBoost = 1.0) => {
        if (x < block.minX + cfg.edgePad * 0.7 || x > block.maxX - cfg.edgePad * 0.7) return
        if (z < block.minZ + cfg.edgePad * 0.7 || z > block.maxZ - cfg.edgePad * 0.7) return
        if (isNearPoi(x, z, cfg.poiGap)) return
        for (const p of placedInBlock) {
          if (Math.hypot(x - p.x, z - p.z) < cfg.minClear) return
        }
        const seed = Math.abs(Math.sin(x * 0.073 + z * 0.119 + idxSeed * 19.7))
        const seed2 = Math.abs(Math.cos(x * 0.051 - z * 0.083 + idxSeed * 7.3))
        const scaleXZ = cfg.sXZ + seed2 * cfg.sXZVar
        const scaleY = (cfg.sY + seed * cfg.sYVar) * yBoost
        const { cx, cz } = chunkCoordAt(x, z)
        const variant: 0 | 1 = ((Math.abs(Math.round(x * 0.37) + Math.round(z * 0.61) + idxSeed) % 2) as 0 | 1)
        placedInBlock.push({ x, z })
        placements.push({
          cx,
          cz,
          style,
          variant,
          x,
          z,
          yaw,
          scaleXZ,
          scaleY,
          boxW: baseW * scaleXZ,
          boxH: baseH * scaleY,
          boxD: baseD * scaleXZ,
        })
      }

      // 1) 沿街四向第一排：正面（+Z）一律朝向紧邻道路，形成真实连续临街立面
      let seq = 1
      const southZ = block.maxZ - cfg.edgePad
      const northZ = block.minZ + cfg.edgePad
      const eastX = block.maxX - cfg.edgePad
      const westX = block.minX + cfg.edgePad

      for (let x = block.minX + cfg.edgePad + 2; x <= block.maxX - cfg.edgePad - 2; x += cfg.step) {
        tryPlace(x, southZ, 0, seq++)
        tryPlace(x, northZ, Math.PI, seq++)
      }
      for (let z = block.minZ + cfg.edgePad + cfg.step * 0.7; z <= block.maxZ - cfg.edgePad - cfg.step * 0.7; z += cfg.step) {
        tryPlace(eastX, z, Math.PI / 2, seq++)
        tryPlace(westX, z, -Math.PI / 2, seq++)
      }

      // 2) 街区内部院落/天际线填充：比沿街略高，增强片区纵深与层次
      const innerMinX = block.minX + cfg.edgePad * 2.5
      const innerMaxX = block.maxX - cfg.edgePad * 2.5
      const innerMinZ = block.minZ + cfg.edgePad * 2.5
      const innerMaxZ = block.maxZ - cfg.edgePad * 2.5
      if (innerMaxX > innerMinX && innerMaxZ > innerMinZ) {
        for (let iz = innerMinZ; iz <= innerMaxZ; iz += cfg.innerStep) {
          for (let ix = innerMinX; ix <= innerMaxX; ix += cfg.innerStep) {
            const yaw = ((seq % 4) * Math.PI) / 2
            tryPlace(ix, iz, yaw, seq++, style === 'cbd' ? 1.15 : 1.05)
          }
        }
      }
    }

    // 按 (chunkKey, style, variant) 分桶生成首帧程序化占位 InstancedMesh，支持 A/B 双母版混排
    const buckets = new Map<string, { cx: number; cz: number; style: BuildingStyle; variant: 0 | 1; items: BuildingPlacement[] }>()
    for (const p of placements) {
      const key = `${p.cx},${p.cz}:${p.style}:${p.variant}`
      let bkt = buckets.get(key)
      if (!bkt) {
        bkt = { cx: p.cx, cz: p.cz, style: p.style, variant: p.variant, items: [] }
        buckets.set(key, bkt)
      }
      bkt.items.push(p)
    }

    const dummy = new THREE.Object3D()
    const batches: BuildingBatch[] = []
    for (const bkt of buckets.values()) {
      const inst = new THREE.InstancedMesh(unitBox, mats[bkt.style], bkt.items.length)
      bkt.items.forEach((it, idx) => {
        dummy.position.set(it.x, it.boxH * 0.5 + 0.16, it.z)
        dummy.rotation.set(0, it.yaw, 0)
        dummy.scale.set(it.boxW, it.boxH, it.boxD)
        dummy.updateMatrix()
        inst.setMatrixAt(idx, dummy.matrix)
      })
      inst.instanceMatrix.needsUpdate = true
      inst.computeBoundingSphere()
      inst.castShadow = !this.night
      inst.receiveShadow = true
      const group = this.getChunkGroup(bkt.cx * CHUNK_SIZE - WORLD_HALF_X + 10, bkt.cz * CHUNK_SIZE - WORLD_HALF_Z + 10)
      // 车速较高，保留各区块轻量外墙，区块切换时不会整片楼群凭空出现。
      this.scene.add(inst)
      batches.push({ group, items: bkt.items, box: inst })
    }

    void this.hydrateDistrictBuildings(batches)
  }

  private async hydrateDistrictBuildings(batches: BuildingBatch[]) {
    const styles: readonly BuildingStyle[] = ['village', 'oldtown', 'haizhu', 'cbd']
    await Promise.all(styles.map(async style => {
      const [idA, idB] = BUILDING_ASSET_ID[style]
      const [tplA, tplB] = await Promise.all([
        this.assets.loadBuildingTemplate(idA),
        this.assets.loadBuildingTemplate(idB),
      ])
      if (this.disposed || (!tplA && !tplB)) return
      for (const batch of batches) {
        const first = batch.items[0]
        if (first.style !== style) continue
        const tpl = (first.variant === 1 ? tplB : tplA) ?? tplA ?? tplB
        if (!tpl) continue
        this.taxiBuildings.push({ ...batch, near: new Uint8Array(batch.items.length), detail: [], template: tpl })
        // 异步模型到齐时，即使车辆原地等待也要重新判定一次。
        this.lastLodX = Infinity
      }
    }))
  }

  private updateTaxiBuildings(x: number, z: number) {
    if (Math.hypot(x - this.lastLodX, z - this.lastLodZ) < TAXI_LOD_STEP) return
    this.lastLodX = x
    this.lastLodZ = z
    this.updateFenceDetail(x, z)
    for (const ped of this.waitingPedestrians) {
      ped.visible = (ped.position.x - x) ** 2 + (ped.position.z - z) ** 2 < 200 ** 2
    }
    for (const batch of this.taxiBuildings) {
      // 跨区或复位时，旧区域仍需把此前的近景恢复为远景，否则会留下缺口。
      if (!batch.group.visible && batch.box.count === batch.items.length) continue
      const style = batch.items[0]?.style
      // 城中村与海珠老社区单栋握手楼面数高达 1 万面且街巷窄密，收紧精模半径至 52/66m，既保临街贴脸精致感又砍半 GPU 负载
      const denseBlock = style === 'village' || style === 'haizhu'
      const detailIn = denseBlock ? 52 : TAXI_DETAIL_IN
      const detailOut = denseBlock ? 66 : TAXI_DETAIL_OUT
      let changed = false
      for (let i = 0; i < batch.items.length; i++) {
        const it = batch.items[i]
        const radius = batch.near[i] ? detailOut : detailIn
        const near = (it.x - x) ** 2 + (it.z - z) ** 2 <= radius ** 2 ? 1 : 0
        if (batch.near[i] === near) continue
        batch.near[i] = near
        changed = true
      }
      if (changed) this.mountBuildingTemplate(batch)
    }
  }

  private updateFenceDetail(x: number, z: number) {
    const matrix = new THREE.Matrix4(), local = new THREE.Matrix4()
    for (const { group, items, near, detail, far, template } of this.fenceBatches) {
      if (!group.visible) continue
      let changed = false
      for (let i = 0; i < items.length; i++) {
        const f = items[i]
        const radius = near[i] ? 115 : 95
        const close = (f.x - x) ** 2 + (f.z - z) ** 2 <= radius ** 2 ? 1 : 0
        if (close === near[i]) continue
        near[i] = close
        changed = true
      }
      if (!changed) continue
      let n = 0, m = 0
      for (let i = 0; i < items.length; i++) {
        const f = items[i]
        matrix.makeRotationY(f.yaw).setPosition(f.x, 0.04, f.z)
        if (!near[i]) {
          far.setMatrixAt(m++, matrix)
          continue
        }
        for (let j = 0; j < detail.length; j++) {
          detail[j].setMatrixAt(n, local.multiplyMatrices(matrix, template.primitives[j].localMatrix))
        }
        n++
      }
      // 两档共享初次计算的整桶包围球，数量变化不再扫描全桶求包围球。
      far.count = m
      far.visible = m > 0
      far.instanceMatrix.needsUpdate = true
      for (const mesh of detail) {
        mesh.count = n
        mesh.visible = n > 0
        mesh.instanceMatrix.needsUpdate = true
      }
    }
  }

  private mountBuildingTemplate(batch: LoadedBuildingBatch) {
    const { detail, template: tpl, near } = batch
    // 骑手和汽车都只为驶近的区块分配精模实例缓冲，后续沿用同一批次。
    if (!detail.length) {
      for (const prim of tpl.primitives) {
        const inst = new THREE.InstancedMesh(prim.geometry, prim.material, batch.items.length)
        inst.castShadow = !this.night
        inst.receiveShadow = true
        batch.group.add(inst)
        detail.push(inst)
      }
    }
    const dummy = new THREE.Object3D()
    const finalMat = new THREE.Matrix4()
    let nearCount = 0
    let farCount = 0
    for (let i = 0; i < batch.items.length; i++) {
      const it = batch.items[i]
      dummy.rotation.set(0, it.yaw, 0)
      if (!near[i]) {
        dummy.position.set(it.x, it.boxH * 0.5 + 0.16, it.z)
        dummy.scale.set(it.boxW, it.boxH, it.boxD)
        dummy.updateMatrix()
        batch.box.setMatrixAt(farCount++, dummy.matrix)
      } else {
        dummy.position.set(it.x, 0.17, it.z)
        dummy.scale.set(it.scaleXZ, it.scaleY, it.scaleXZ)
        dummy.updateMatrix()
        for (let j = 0; j < detail.length; j++) {
          detail[j].setMatrixAt(nearCount, finalMat.multiplyMatrices(dummy.matrix, tpl.primitives[j].localMatrix))
        }
        nearCount++
      }
    }
    for (const inst of detail) {
      inst.count = nearCount
      inst.visible = nearCount > 0
      if (!inst.visible) continue
      inst.instanceMatrix.needsUpdate = true
      inst.computeBoundingSphere()
    }
    // 远景沿用初次覆盖整个分桶的包围球，任何子集都不会被错误剔除。
    batch.box.count = farCount
    batch.box.visible = farCount > 0
    batch.box.instanceMatrix.needsUpdate = true
  }

  /**
   * M2-D 特色片区细化：
   * 1) 石牌东 & 客村岭南四柱三间城中村村口牌坊（翠绿琉璃瓦飞檐 + 村名匾额，主门净宽 10.8m、净高 6.2m 绝不挡车）；
   * 2) 老西关骑楼街沿街广府红灯笼点缀（InstancedMesh 批量渲染）。
   */
  private buildVillageGatewaysAndQilouAccents() {
    const stoneMat = new THREE.MeshStandardMaterial({ color: this.night ? 0x5c5850 : 0xddd4c2, roughness: 0.82 })
    const plinthMat = new THREE.MeshStandardMaterial({ color: this.night ? 0x3b4046 : 0x7f858a, roughness: 0.86 })
    const tileMat = new THREE.MeshStandardMaterial({ color: this.night ? 0x1b5244 : 0x22735c, roughness: 0.42, metalness: 0.12 })
    const goldMat = new THREE.MeshStandardMaterial({ color: 0xdba438, roughness: 0.4, metalness: 0.45 })

    const gateways: readonly { x: number; z: number; rotY: number; title: string }[] = [
      { x: 1040, z: -260, rotY: 0, title: '石 牌 东 村' },
      { x: -500, z: 460, rotY: 0, title: '海 珠 客 村' },
    ]
    for (const gw of gateways) {
      const g = new THREE.Group()
      g.position.set(gw.x, 0, gw.z)
      g.rotation.y = gw.rotY

      // 四根立柱位于 16m C 级老街外侧人行道（主通道 ±5.7m，完全留出机动与非机动通行净空）
      for (const [px, h, r] of [[-5.9, 7.6, 0.36], [5.9, 7.6, 0.36], [-8.6, 5.8, 0.30], [8.6, 5.8, 0.30]] as const) {
        const base = new THREE.Mesh(new THREE.BoxGeometry(r * 2.7, 0.85, r * 2.7), plinthMat)
        base.position.set(px, 0.42, 0)
        const col = new THREE.Mesh(new THREE.CylinderGeometry(r * 0.9, r, h, 10), stoneMat)
        col.position.set(px, h * 0.5, 0)
        g.add(base, col)
      }
      // 主跨双层横梁与翠绿琉璃瓦飞檐（净高 6.2m 以上）
      const beamLow = new THREE.Mesh(new THREE.BoxGeometry(12.2, 0.56, 0.72), stoneMat)
      beamLow.position.set(0, 6.45, 0)
      const beamTop = new THREE.Mesh(new THREE.BoxGeometry(12.6, 0.48, 0.68), stoneMat)
      beamTop.position.set(0, 7.75, 0)
      const mainRoof = new THREE.Mesh(new THREE.BoxGeometry(13.8, 0.45, 1.9), tileMat)
      mainRoof.position.set(0, 8.22, 0)
      const roofRidge = new THREE.Mesh(new THREE.BoxGeometry(12.8, 0.24, 0.34), goldMat)
      roofRidge.position.set(0, 8.55, 0)
      g.add(beamLow, beamTop, mainRoof, roofRidge)

      for (const side of [-1, 1]) {
        const sideBeam = new THREE.Mesh(new THREE.BoxGeometry(3.1, 0.42, 0.56), stoneMat)
        sideBeam.position.set(side * 7.25, 5.35, 0)
        const sideRoof = new THREE.Mesh(new THREE.BoxGeometry(3.8, 0.36, 1.45), tileMat)
        sideRoof.position.set(side * 7.25, 5.95, 0)
        g.add(sideBeam, sideRoof)
      }

      // 蓝底金字岭南村名牌匾
      const plaqueTex = this.trackTex(makeSignTexture('#133961', '#f7d674', gw.title, '', 384, 96, '#d9aa43', 44))
      const plaqueMat = new THREE.MeshStandardMaterial({
        map: plaqueTex,
        roughness: 0.45,
        emissive: new THREE.Color(0xfff0c0),
        emissiveMap: plaqueTex,
        emissiveIntensity: this.night ? 0.55 : 0.08,
      })
      const plaque = new THREE.Mesh(new THREE.BoxGeometry(4.6, 1.05, 0.24), plaqueMat)
      plaque.position.set(0, 7.12, 0)
      g.add(plaque)

      const chunkGrp = this.getChunkGroup(gw.x, gw.z)
      chunkGrp.add(g)
      this.villageGatewayHosts.push({ x: gw.x, z: gw.z, rotY: gw.rotY, title: gw.title, parent: chunkGrp, placeholder: g })
    }

    // 老西关骑楼街沿街岭南灯笼点缀（InstancedMesh 合批）
    const lanternGeo = new THREE.SphereGeometry(0.24, 8, 8)
    const lanternMat = new THREE.MeshStandardMaterial({
      color: 0xc93424,
      emissive: 0xff5a2b,
      emissiveIntensity: this.night ? 1.85 : 0.22,
      roughness: 0.55,
    })
    const lanternBuckets = new Map<string, { cx: number; cz: number; pts: { x: number; z: number }[] }>()
    for (const lx of [-1429, -1160, -1140, -875]) {
      for (let lz = -960; lz <= 70; lz += 28) {
        if (Math.abs(lz + 620) < 24 || Math.abs(lz + 240) < 24 || Math.abs(lz + 430) < 12) continue
        const { cx, cz } = chunkCoordAt(lx, lz)
        const key = `${cx},${cz}`
        let bkt = lanternBuckets.get(key)
        if (!bkt) {
          bkt = { cx, cz, pts: [] }
          lanternBuckets.set(key, bkt)
        }
        bkt.pts.push({ x: lx, z: lz })
      }
    }
    const dummy = new THREE.Object3D()
    for (const bkt of lanternBuckets.values()) {
      const grp = this.getChunkGroup(bkt.cx * CHUNK_SIZE - WORLD_HALF_X + 10, bkt.cz * CHUNK_SIZE - WORLD_HALF_Z + 10)
      const inst = new THREE.InstancedMesh(lanternGeo, lanternMat, bkt.pts.length)
      bkt.pts.forEach((p, idx) => {
        dummy.position.set(p.x, 3.65, p.z)
        dummy.rotation.set(0, 0, 0)
        dummy.scale.set(1, 1.18, 1)
        dummy.updateMatrix()
        inst.setMatrixAt(idx, dummy.matrix)
      })
      inst.instanceMatrix.needsUpdate = true
      grp.add(inst)
    }
  }

  /**
   * 异步接入第二批 6 座广州英雄地标与公共建筑 GLB（零阻塞首帧，加载完成后平滑替换程序化地标）：
   * - gz-landmark-canton-tower：广州塔小蛮腰（南岸广州塔广场）
   * - gz-landmark-bridge-liede：猎德大桥倒置贝壳拱塔+40斜拉索（隐藏内置平桥面防与可行驶拱桥穿模）
   * - gz-landmark-bridge-haizhu：海珠桥铆接下承式钢桁架（隐藏内置平桥面保留可行驶双桥面与非机动车道）
   * - gz-bldg-village-gate：石牌东村 & 海珠客村四柱三间岭南牌坊（动态 SignFace 村名匾额）
   * - gz-bldg-mall-tianhe：天河城 & 正佳广场商业裙楼（动态 SignLeftFace/SignRightFace 商场灯箱）
   * - gz-bldg-metro-exit：体育西路 / 珠江新城 / 广州塔 / 客村 4 座广州地铁玻璃钢构出入口
   */
  private async hydrateHeroLandmarksAndCivicBuildings() {
    const [towerTpl, liedeTpl, haizhuTpl, gateTpl, mallTpl, metroTpl, busStopTpl, superchargerTpl, roadSignTpl] = await Promise.all([
      this.assets.loadSceneTemplate('gz-landmark-canton-tower'),
      this.assets.loadSceneTemplate('gz-landmark-bridge-liede'),
      this.assets.loadSceneTemplate('gz-landmark-bridge-haizhu'),
      this.assets.loadSceneTemplate('gz-bldg-village-gate'),
      this.assets.loadSceneTemplate('gz-bldg-mall-tianhe'),
      this.assets.loadSceneTemplate('gz-bldg-metro-exit'),
      this.assets.loadSceneTemplate('gz-prop-bus-stop'),
      this.assets.loadSceneTemplate('gz-prop-ev-supercharger'),
      this.assets.loadSceneTemplate('gz-prop-road-sign-gz'),
    ])
    if (this.disposed) return

    const midZ = (BRIDGE_START_Z + BRIDGE_END_Z) / 2

    // 1. 广州塔小蛮腰（52×224×52m，坐落于南岸广州塔广场 s4 中央）
    if (towerTpl) {
      const tower = towerTpl.scene.clone(true)
      tower.position.set(250, 0.16, 720)
      tower.traverse(obj => {
        if (!(obj instanceof THREE.Mesh)) return
        const mat = Array.isArray(obj.material) ? obj.material[0] : obj.material
        if (mat instanceof THREE.MeshStandardMaterial && (mat.name === 'TowerRingAccent' || mat.name === 'TowerBeaconRed')) {
          const cloned = this.trackDerivedMat(mat.clone())
          cloned.emissiveIntensity = this.night ? 2.6 : 0.4
          obj.material = cloned
        }
      })
      this.scene.add(tower)
      if (this.cantonTowerGroup) {
        this.scene.remove(this.cantonTowerGroup)
        this.disposeLocalSubtree(this.cantonTowerGroup)
        this.cantonTowerGroup = null
        this.towerRings = []
      }
    }

    // 2. 猎德大桥倒置贝壳拱塔 + 40 根放射状斜拉索（隐藏内置平直桥面与护栏，避免与可行驶拱形桥面及青绿非机动车道穿模）
    if (liedeTpl) {
      const liede = liedeTpl.scene.clone(true)
      liede.position.set(LIEDE_BRIDGE_X, 0, midZ)
      liede.traverse(obj => {
        if (!(obj instanceof THREE.Mesh)) return
        const mat = Array.isArray(obj.material) ? obj.material[0] : obj.material
        if (!mat) return
        if (mat.name === 'BridgeAsphalt' || mat.name === 'BridgePierConcrete' || mat.name === 'BridgeRailSilver') {
          obj.visible = false
        } else if (mat.name === 'BridgeShellWhite' && mat instanceof THREE.MeshStandardMaterial && this.night) {
          const cloned = this.trackDerivedMat(mat.clone())
          cloned.emissive.setHex(0x3a3224)
          cloned.emissiveIntensity = 0.65
          obj.material = cloned
        }
      })
      this.scene.add(liede)
      if (this.liedeTowerGroup) {
        this.scene.remove(this.liedeTowerGroup)
        this.disposeLocalSubtree(this.liedeTowerGroup)
        this.liedeTowerGroup = null
      }
    }

    // 3. 海珠桥近代钢铁铆接华伦桁架跨（隐藏内置平桥面，精准架于可行驶海珠桥拱峰之上）
    if (haizhuTpl) {
      const haizhu = haizhuTpl.scene.clone(true)
      haizhu.position.set(HAIZHU_BRIDGE_X, 7.65, midZ)
      haizhu.scale.set(1.01, 1.08, 1.42)
      haizhu.traverse(obj => {
        if (!(obj instanceof THREE.Mesh)) return
        const mat = Array.isArray(obj.material) ? obj.material[0] : obj.material
        if (!mat) return
        if (mat.name === 'HaizhuAsphalt' || mat.name === 'HaizhuBridgeStone') {
          obj.visible = false
        }
      })
      this.scene.add(haizhu)
      if (this.haizhuTrussGroup) {
        this.scene.remove(this.haizhuTrussGroup)
        this.disposeLocalSubtree(this.haizhuTrussGroup)
        this.haizhuTrussGroup = null
      }
    }

    // 4. 石牌东村 & 海珠客村四柱三间岭南村口牌坊（放大 1.18 倍使外柱稳落 16m 老街双侧人行道，主跨净宽 7.3m 畅通无阻）
    if (gateTpl && this.villageGatewayHosts.length) {
      for (const host of this.villageGatewayHosts) {
        const gate = gateTpl.scene.clone(true)
        gate.position.set(host.x, 0, host.z)
        gate.rotation.y = host.rotY
        gate.scale.setScalar(1.18)
        gate.traverse(obj => {
          if (obj instanceof THREE.Mesh) {
            obj.castShadow = !this.night
            obj.receiveShadow = true
          }
        })
        const signFace = findNodeByName(gate, 'SignFace')
        if (signFace instanceof THREE.Mesh) {
          const tex = this.trackTex(makeSignTexture('#133961', '#f7d674', host.title, '', 512, 128, '#d9aa43', 56))
          tex.flipY = false
          signFace.material = this.trackDerivedMat(new THREE.MeshStandardMaterial({
            map: tex,
            roughness: 0.42,
            emissive: new THREE.Color(0xfff0c0),
            emissiveMap: tex,
            emissiveIntensity: this.night ? 0.65 : 0.08,
          }))
        }
        host.parent.add(gate)
        host.parent.remove(host.placeholder)
        this.disposeLocalSubtree(host.placeholder)
      }
      this.villageGatewayHosts = []
    }

    // 5. 天河城广场 & 正佳广场标志性商业裙楼（挂载于天河路北侧 n5 / n6 黄金临街位，避开茶饮站与换电站 POI）
    if (mallTpl) {
      const malls: readonly { x: number; z: number; rotY: number; leftText: string; rightText: string }[] = [
        { x: 160, z: -660, rotY: 0, leftText: '天 河 城', rightText: '体育西商圈' },
        { x: 365, z: -660, rotY: 0, leftText: '正 佳 广 场', rightText: '天河路步行' },
      ]
      for (const m of malls) {
        const mall = mallTpl.scene.clone(true)
        mall.position.set(m.x, 0.16, m.z)
        mall.rotation.y = m.rotY
        mall.scale.setScalar(1.12)
        mall.traverse(obj => {
          if (obj instanceof THREE.Mesh) {
            obj.castShadow = !this.night
            obj.receiveShadow = true
          }
        })
        for (const [nodeName, text, bg] of [
          ['SignLeftFace', m.leftText, '#164570'],
          ['SignRightFace', m.rightText, '#8f2d28'],
        ] as const) {
          const face = findNodeByName(mall, nodeName)
          if (face instanceof THREE.Mesh) {
            const tex = this.trackTex(makeSignTexture(bg, '#f7f3e8', text, '', 512, 340, '#e5dfcf', 72))
            tex.flipY = false
            face.material = this.trackDerivedMat(new THREE.MeshStandardMaterial({
              map: tex,
              roughness: 0.38,
              emissive: new THREE.Color(0xffffff),
              emissiveMap: tex,
              emissiveIntensity: this.night ? 0.78 : 0.12,
            }))
          }
        }
        this.getChunkGroup(m.x, m.z).add(mall)
      }
    }

    // 6. 广州地铁现代玻璃钢构出入口（布局于体育西 / 珠江新城 / 广州塔 / 客村四大高客流热点）
    if (metroTpl) {
      const exits: readonly { x: number; z: number; rotY: number; label: string }[] = [
        { x: 18, z: -646, rotY: 0, label: '广州地铁 · 体育西路站 A口' },
        { x: 125, z: -214, rotY: Math.PI, label: '广州地铁 · 珠江新城站 B1口' },
        { x: 165, z: 466, rotY: Math.PI, label: '广州地铁 · 广州塔站 A口' },
        { x: -430, z: 466, rotY: Math.PI, label: '广州地铁 · 客村站 C口' },
      ]
      for (const ex of exits) {
        const exitModel = metroTpl.scene.clone(true)
        exitModel.position.set(ex.x, 0.16, ex.z)
        exitModel.rotation.y = ex.rotY
        exitModel.traverse(obj => {
          if (obj instanceof THREE.Mesh) {
            obj.castShadow = !this.night
            obj.receiveShadow = true
          }
        })
        const signFace = findNodeByName(exitModel, 'SignFace')
        if (signFace instanceof THREE.Mesh) {
          const tex = this.trackTex(makeSignTexture('#9e1b22', '#ffffff', ex.label, '', 512, 96, '', 32))
          tex.flipY = false
          signFace.material = this.trackDerivedMat(new THREE.MeshStandardMaterial({
            map: tex,
            roughness: 0.36,
            emissive: new THREE.Color(0xffffff),
            emissiveMap: tex,
            emissiveIntensity: this.night ? 0.8 : 0.15,
          }))
        }
        this.getChunkGroup(ex.x, ex.z).add(exitModel)
      }
    }

    // 7. 广州主干道现代公交候车亭 + 四色分类垃圾箱（错开全部路口与 POI，贴人行道临街朝向道路）
    if (busStopTpl) {
      const busStops: readonly { x: number; z: number; rotY: number; title: string; routes: string }[] = [
        { x: -195, z: -637, rotY: 0, title: '体育西路站', routes: 'B1 · B2 · 78 · 夜17' },
        { x: 185, z: -223, rotY: Math.PI, title: '珠江新城站', routes: '40 · 90 · 194 · 777' },
        { x: 350, z: 103, rotY: 0, title: '临江大道 · 猎德站', routes: '499 · 观光2路 · 901A' },
        { x: 110, z: 457, rotY: Math.PI, title: '广州塔西站', routes: '121A · 204 · 262 · 旅游2' },
        { x: 760, z: -1003, rotY: 0, title: '黄埔大道 · 岗顶站', routes: 'B1 · B3 · B4 · B25' },
        { x: -640, z: 1005, rotY: 0, title: '新港中路 · 客村站', routes: '14 · 37 · 229 · 264' },
      ]
      for (const bs of busStops) {
        const stopModel = busStopTpl.scene.clone(true)
        stopModel.position.set(bs.x, 0.16, bs.z)
        stopModel.rotation.y = bs.rotY
        stopModel.traverse(obj => {
          if (obj instanceof THREE.Mesh) {
            obj.castShadow = !this.night
            obj.receiveShadow = true
          }
        })
        const signFace = findNodeByName(stopModel, 'SignFace')
        if (signFace instanceof THREE.Mesh) {
          const tex = this.trackTex(makeSignTexture('#1b4965', '#f7fafc', bs.title, bs.routes, 512, 160, '#a8d5e5', 42))
          tex.flipY = false
          signFace.material = this.trackDerivedMat(new THREE.MeshStandardMaterial({
            map: tex,
            roughness: 0.36,
            emissive: new THREE.Color(0xffffff),
            emissiveMap: tex,
            emissiveIntensity: this.night ? 0.72 : 0.12,
          }))
        }
        this.getChunkGroup(bs.x, bs.z).add(stopModel)
      }
    }

    // 8. 新能源网约车直流超充站（紧邻全城 4 处主干道充换电站，电动车换电柜与网约车超充雨棚并肩服务）
    if (superchargerTpl) {
      const evStations: readonly { x: number; z: number; rotY: number }[] = [
        { x: 827, z: -259, rotY: 0 },       // 石牌东换电站旁
        { x: 437, z: -639, rotY: 0 },       // 天河城换电站旁
        { x: 747, z: 101, rotY: 0 },        // 猎德桥北换电站旁
        { x: 457, z: 459, rotY: Math.PI },  // 阅江西路换电站旁
      ]
      for (const ev of evStations) {
        const station = superchargerTpl.scene.clone(true)
        station.position.set(ev.x, 0.16, ev.z)
        station.rotation.y = ev.rotY
        station.traverse(obj => {
          if (obj instanceof THREE.Mesh) {
            obj.castShadow = !this.night
            obj.receiveShadow = true
          }
        })
        this.getChunkGroup(ev.x, ev.z).add(station)
      }
    }

    // 9. 广州主干道蓝底 F 型悬臂道路指路牌（覆盖花城大道/天河路/临江大道/阅江西路与三座跨江桥入口）
    // 模型规范：底座在 (0,0,0)，悬臂向 +X 伸展 4.8m，牌面朝 +Z。
    // 因此沿 +X 行驶（往东，车辆在 +Z 侧人行道外）立柱放 z+15.5、rotY=-PI/2 时：悬臂指向 -Z（马路中央）、牌面朝 -X（迎向东行车流）；
    // 沿 -X 行驶（往西）立柱放 z-15.5、rotY=+PI/2：悬臂指向 +Z（马路中央）、牌面朝 +X（迎向西行车流）；
    // 沿 +Z 行驶（往南过桥）立柱放 x-14.5、rotY=PI：悬臂指向 +X（迎桥面）不对，rotY=PI 时 +X 变 -X，故立柱放 x+14.5、rotY=PI 时悬臂指 -X、牌面朝 -Z（迎向南行车流）。
    if (roadSignTpl) {
      const roadSigns: readonly { x: number; z: number; rotY: number; title: string; sub: string }[] = [
        // 花城大道东行（立柱放于路口东侧 55m 处，悬臂干净跨过东行车道，不与信号灯重叠）
        { x: -165, z: -224.5, rotY: -Math.PI / 2, title: '↑ 猎德大桥 · 石牌东', sub: '← 天河城   花城大道东   珠江新城 →' },
        { x: 460, z: -224.5, rotY: -Math.PI / 2, title: '↑ 石牌东 · 岗顶', sub: '猎德大道 → 猎德大桥 · 琶洲' },
        // 花城大道西行
        { x: 120, z: -255.5, rotY: Math.PI / 2, title: '↑ 体育西 · 老西关', sub: '广州大道 → 广州大桥 · 客村' },
        // 天河路东/西行
        { x: -240, z: -604.5, rotY: -Math.PI / 2, title: '↑ 天河城 · 体育中心', sub: '天河路东 · 前方商圈请控速' },
        { x: 520, z: -635.5, rotY: Math.PI / 2, title: '↑ 体育西 · 环市东', sub: '天河路西 · 限速 60 km/h' },
        // 临江大道与三桥北引桥
        { x: 180, z: 135.5, rotY: -Math.PI / 2, title: '↑ 猎德大桥 · 临江东', sub: '← 珠江新城 CBD   珠江北岸' },
        { x: LIEDE_BRIDGE_X + 13.8, z: 68, rotY: Math.PI, title: '↑ 猎德大桥 · 琶洲', sub: '双向六车道 · 非机动车靠右侧' },
        { x: GUANGZHOU_BRIDGE_X + 13.8, z: 68, rotY: Math.PI, title: '↑ 广州大桥 · 广州塔', sub: '早晚高峰易缓行 · 可绕行猎德桥' },
        { x: HAIZHU_BRIDGE_X + 13.8, z: 68, rotY: Math.PI, title: '↑ 海珠桥 · 海珠广场', sub: '老城区历史钢桥 · 礼让行人' },
        // 阅江西路（珠江南岸）
        { x: 120, z: 455.5, rotY: -Math.PI / 2, title: '↑ 广州塔 · 琶洲会展', sub: '阅江西路东 · 滨江景观带' },
      ]
      for (const rs of roadSigns) {
        const signModel = roadSignTpl.scene.clone(true)
        signModel.position.set(rs.x, 0.16, rs.z)
        signModel.rotation.y = rs.rotY
        signModel.traverse(obj => {
          if (obj instanceof THREE.Mesh) {
            obj.castShadow = !this.night
            obj.receiveShadow = true
          }
        })
        const face = findNodeByName(signModel, 'SignFace')
        if (face instanceof THREE.Mesh) {
          const tex = this.trackTex(makeSignTexture('#0c54a8', '#ffffff', rs.title, rs.sub, 768, 400, '#eef4ff', 58))
          tex.flipY = false
          face.material = this.trackDerivedMat(new THREE.MeshStandardMaterial({
            map: tex,
            roughness: 0.32,
            metalness: 0.06,
            emissive: new THREE.Color(0xffffff),
            emissiveMap: tex,
            emissiveIntensity: this.night ? 0.52 : 0.08,
          }))
        }
        this.getChunkGroup(rs.x, rs.z).add(signModel)
      }
    }

    // 9. 并行挂载第二/三批全部英雄地标、广场景观、游轮、大龙门架、微巷门与执勤交警/人群
    void this.hydrateBatch23WorldAssets()
  }

  /**
   * 异步接入执行单 23 第二/三批全城资产：
   * - 西塔 IFC / 东塔 CTF / 广州大桥主桥 / 琶洲会展中心 / 珠江双层游轮
   * - 30m 跨路桁架指路龙门架 / D 级微巷限宽门
   * - 花城与广州塔广场喷泉、木条长椅矮灯、地铁口共享单车阵列、街角市政配电箱
   * - 执勤路口交警 + 广州交警巡逻车 + 地铁口/商圈/广场静态市民人群
   */
  private async hydrateBatch23WorldAssets() {
    const [
      westTpl, eastTpl, gzBridgeTpl, pazhouTpl, boatTpl, gantryTpl, alleyTpl,
      fountainTpl, benchInstTpl, bikesInstTpl, utilInstTpl,
      policeTpl, policeCarTpl,
      ped1, ped2, ped3, ped4, ped6,
    ] = await Promise.all([
      this.assets.loadSceneTemplate('gz-landmark-west-tower'),
      this.assets.loadSceneTemplate('gz-landmark-east-tower'),
      this.assets.loadSceneTemplate('gz-landmark-bridge-guangzhou'),
      this.assets.loadSceneTemplate('gz-bldg-pazhou-expo'),
      this.assets.loadSceneTemplate('gz-prop-pearl-boat'),
      this.assets.loadSceneTemplate('gz-prop-overhead-gantry'),
      this.assets.loadSceneTemplate('gz-prop-alley-gate'),
      this.assets.loadSceneTemplate('gz-prop-plaza-fountain'),
      this.assets.loadInstancedTemplate('gz-prop-plaza-bench'),
      this.assets.loadInstancedTemplate('gz-prop-shared-bikes'),
      this.assets.loadInstancedTemplate('gz-prop-utility-box'),
      this.assets.loadSceneTemplate('gz-npc-traffic-police'),
      this.assets.loadSceneTemplate('gz-npc-car-police'),
      this.assets.loadSceneTemplate('gz-npc-ped-01'),
      this.assets.loadSceneTemplate('gz-npc-ped-02'),
      this.assets.loadSceneTemplate('gz-npc-ped-03'),
      this.assets.loadSceneTemplate('gz-npc-ped-04'),
      this.assets.loadSceneTemplate('gz-npc-ped-06'),
    ])
    if (this.disposed) return

    const enableShadow = (root: THREE.Object3D) => {
      root.traverse(obj => {
        if (obj instanceof THREE.Mesh) {
          obj.castShadow = !this.night
          obj.receiveShadow = true
        }
      })
    }

    // 1. 珠江新城西塔 IFC（替换 14 边圆柱占位）
    if (westTpl) {
      const west = westTpl.scene.clone(true)
      west.position.set(70, 0.25, -60)
      enableShadow(west)
      this.scene.add(west)
      if (this.westTowerPlaceholder) {
        this.scene.remove(this.westTowerPlaceholder)
        this.disposeLocalSubtree(this.westTowerPlaceholder)
        this.westTowerPlaceholder = null
      }
    }

    // 2. 珠江新城东塔 CTF（替换三段叠盒占位）
    if (eastTpl) {
      const east = eastTpl.scene.clone(true)
      east.position.set(440, 0.25, -60)
      enableShadow(east)
      this.scene.add(east)
      for (const old of this.eastTowerPlaceholders) {
        this.scene.remove(old)
        this.disposeLocalSubtree(old)
      }
      this.eastTowerPlaceholders = []
    }

    // 3. 广州大桥主桥连续梁、V 型墩与中分带双臂花瓣灯
    if (gzBridgeTpl) {
      const midZ = (BRIDGE_START_Z + BRIDGE_END_Z) / 2
      const bridge = gzBridgeTpl.scene.clone(true)
      bridge.position.set(GUANGZHOU_BRIDGE_X, -3.7, midZ)
      enableShadow(bridge)
      this.scene.add(bridge)
    }

    // 4. 琶洲国际会展中心波浪钢构展馆（坐落于 s6 琶洲东会展中心）
    if (pazhouTpl) {
      const expo = pazhouTpl.scene.clone(true)
      expo.position.set(1240, 0.16, 730)
      enableShadow(expo)
      this.getChunkGroup(1240, 730).add(expo)
    }

    // 5. 珠江夜游双层观光游轮（替换 3 艘叠盒游船，保留动态巡航）
    if (boatTpl && this.boats.length) {
      for (const b of this.boats) {
        const cruise = boatTpl.scene.clone(true)
        // GLB 船艏朝 +Z，沿东西江面航行旋转至 ±X
        cruise.rotation.y = b.dir === 1 ? Math.PI / 2 : -Math.PI / 2
        cruise.position.y = -1.25
        while (b.mesh.children.length) {
          const old = b.mesh.children[0]
          b.mesh.remove(old)
          this.disposeLocalSubtree(old)
        }
        b.mesh.add(cruise)
      }
    }

    // 6. 5 处 30m 跨路空间三角桁架大型指路龙门架
    if (gantryTpl && this.overheadGantryHosts.length) {
      for (const host of this.overheadGantryHosts) {
        const gantry = gantryTpl.scene.clone(true)
        gantry.position.set(host.x, 0, host.z)
        gantry.rotation.y = host.rotY
        enableShadow(gantry)
        const tex = this.trackTex(makeSignTexture('#0e58a3', '#ffffff', host.title, host.sub, 768, 200, '#eef4ff', 44))
        tex.flipY = false
        const signMat = this.trackDerivedMat(new THREE.MeshStandardMaterial({
          map: tex,
          roughness: 0.34,
          emissive: new THREE.Color(0xffffff),
          emissiveMap: tex,
          emissiveIntensity: this.night ? 0.6 : 0.08,
        }))
        for (const nm of ['SignFace', 'SignFaceBack']) {
          const face = findNodeByName(gantry, nm)
          if (face instanceof THREE.Mesh) face.material = signMat
        }
        this.scene.add(gantry)
        this.scene.remove(host.placeholder)
        this.disposeLocalSubtree(host.placeholder)
      }
      this.overheadGantryHosts = []
    }

    // 7. 6 处 D 级城中村微巷限宽石墩与禁行立牌
    if (alleyTpl && this.alleyGateHosts.length) {
      for (const host of this.alleyGateHosts) {
        const gate = alleyTpl.scene.clone(true)
        gate.position.set(host.x, 0.02, host.z)
        gate.rotation.y = host.rotY
        enableShadow(gate)
        host.parent.add(gate)
        host.parent.remove(host.placeholder)
        this.disposeLocalSubtree(host.placeholder)
      }
      this.alleyGateHosts = []
    }

    // 8. 花城广场 & 广州塔广场多层石材喷泉水景（3 座）
    if (fountainTpl) {
      const fountainPts: readonly [number, number][] = [
        [155, -60],
        [355, -60],
        [250, 560],
      ]
      for (const [fx, fz] of fountainPts) {
        const f = fountainTpl.scene.clone(true)
        f.position.set(fx, 0.28, fz)
        enableShadow(f)
        this.getChunkGroup(fx, fz).add(f)
      }
    }

    const dummy = new THREE.Object3D()
    const finalMat = new THREE.Matrix4()
    const mountInstancedList = (
      tpl: LoadedBuildingTemplate | null,
      items: readonly { x: number; y: number; z: number; yaw: number }[],
    ) => {
      if (!tpl || items.length === 0) return
      const buckets = new Map<string, { cx: number; cz: number; list: typeof items[number][] }>()
      for (const it of items) {
        const { cx, cz } = chunkCoordAt(it.x, it.z)
        const key = `${cx},${cz}`
        let bkt = buckets.get(key)
        if (!bkt) { bkt = { cx, cz, list: [] }; buckets.set(key, bkt) }
        bkt.list.push(it)
      }
      for (const bkt of buckets.values()) {
        const grp = this.getChunkGroup(bkt.cx * CHUNK_SIZE - WORLD_HALF_X + 10, bkt.cz * CHUNK_SIZE - WORLD_HALF_Z + 10)
        for (const prim of tpl.primitives) {
          const inst = new THREE.InstancedMesh(prim.geometry, prim.material, bkt.list.length)
          bkt.list.forEach((it, idx) => {
            dummy.position.set(it.x, it.y, it.z)
            dummy.rotation.set(0, it.yaw, 0)
            dummy.scale.set(1, 1, 1)
            dummy.updateMatrix()
            finalMat.multiplyMatrices(dummy.matrix, prim.localMatrix)
            inst.setMatrixAt(idx, finalMat)
          })
          inst.instanceMatrix.needsUpdate = true
          inst.computeBoundingSphere()
          inst.castShadow = !this.night
          inst.receiveShadow = true
          grp.add(inst)
        }
      }
    }

    // 9. 花城广场 & 广州塔广场 & 滨江休闲长椅与庭院矮灯（InstancedMesh 批量合批）
    const benches: { x: number; y: number; z: number; yaw: number }[] = []
    for (const bx of [-40, 12, 128, 182, 315, 370, 505, 555]) {
      benches.push({ x: bx, y: 0.28, z: -188, yaw: 0 })
      benches.push({ x: bx, y: 0.28, z: 68, yaw: Math.PI })
    }
    for (const bx of [60, 130, 200, 300, 370, 440]) {
      benches.push({ x: bx, y: 0.28, z: 486, yaw: 0 })
      benches.push({ x: bx, y: 0.28, z: 630, yaw: Math.PI })
    }
    mountInstancedList(benchInstTpl, benches)

    // 10. 地铁出入口、天河城商圈与城中村口成排共享单车停放阵列
    const bikeRows: { x: number; y: number; z: number; yaw: number }[] = [
      { x: 26, y: 0.16, z: -640, yaw: 0 },
      { x: 135, y: 0.16, z: -219, yaw: Math.PI },
      { x: 176, y: 0.16, z: 461, yaw: Math.PI },
      { x: -418, y: 0.16, z: 461, yaw: Math.PI },
      { x: 195, y: 0.16, z: -640, yaw: 0 },
      { x: 395, y: 0.16, z: -640, yaw: 0 },
      { x: 1025, y: 0.16, z: -259, yaw: 0 },
      { x: -508, y: 0.16, z: 461, yaw: Math.PI },
    ]
    mountInstancedList(bikesInstTpl, bikeRows)

    // 11. 广州街角市政配电变电箱与室外消防栓
    const utilBoxes: { x: number; y: number; z: number; yaw: number }[] = [
      { x: -255, y: 0.16, z: -222, yaw: Math.PI },
      { x: 525, y: 0.16, z: -258, yaw: 0 },
      { x: 960, y: 0.16, z: -258, yaw: 0 },
      { x: -640, y: 0.16, z: -602, yaw: Math.PI },
      { x: 20, y: 0.16, z: 102, yaw: 0 },
      { x: 760, y: 0.16, z: 458, yaw: Math.PI },
      { x: -720, y: 0.16, z: 458, yaw: Math.PI },
      { x: -1260, y: 0.16, z: -222, yaw: Math.PI },
    ]
    mountInstancedList(utilInstTpl, utilBoxes)

    // 12. 全部 enforcement 执勤路口部署「广州路口执勤交警」与重点路口停靠「广州交警巡逻车」
    if (policeTpl) {
      let idx = 0
      for (const inter of INTERSECTIONS) {
        if (!inter.enforcement) continue
        const officer = policeTpl.scene.clone(true)
        const ox = inter.x + 15.8
        const oz = inter.z + 15.8
        officer.position.set(ox, 0.16, oz)
        officer.rotation.y = -Math.PI * 0.75
        enableShadow(officer)
        const armR = findNodeByName(officer, 'Arm.R')
        if (armR) this.policeArmNodes.push(armR)
        this.getChunkGroup(ox, oz).add(officer)

        if (policeCarTpl && idx % 2 === 0) {
          const pCar = policeCarTpl.scene.clone(true)
          const cx = inter.x + 25.5
          const cz = inter.z + 10.6
          pCar.position.set(cx, roadHeightAt(cx, cz), cz)
          pCar.rotation.y = -Math.PI / 2
          enableShadow(pCar)
          this.getChunkGroup(cx, cz).add(pCar)
        }
        idx++
      }
    }

    // 13. 地铁口、公交站、花城广场与广州塔广场静态候车/休闲市民人群（增强街头活人气）
    const idlePeds = [ped1, ped2, ped3, ped4, ped6].filter((t): t is LoadedSceneTemplate => !!t)
    if (idlePeds.length) {
      const crowdSpots: readonly { x: number; z: number; yaw: number; color: number }[] = [
        // 地铁口与商圈候车人群
        { x: 14, z: -641, yaw: 0.2, color: 0x3b6e94 },
        { x: 21, z: -640, yaw: -0.3, color: 0xc75c48 },
        { x: 121, z: -220, yaw: Math.PI - 0.2, color: 0xe2b857 },
        { x: 129, z: -220, yaw: Math.PI + 0.3, color: 0x458a66 },
        { x: 162, z: 461, yaw: Math.PI, color: 0x6c6582 },
        { x: 169, z: 462, yaw: Math.PI - 0.4, color: 0xd8dce3 },
        { x: -426, z: 461, yaw: Math.PI + 0.2, color: 0x3b6e94 },
        // 公交站候车人群
        { x: -194, z: -635.8, yaw: 0, color: 0xc75c48 },
        { x: 186, z: -224.2, yaw: Math.PI, color: 0x458a66 },
        { x: 351, z: 104.2, yaw: 0, color: 0x8ea4b8 },
        { x: 111, z: 455.8, yaw: Math.PI, color: 0xd4a948 },
        // 花城广场 & 广州塔广场漫步赏景市民
        { x: 148, z: -52, yaw: 0.6, color: 0xe8e4d8 },
        { x: 162, z: -55, yaw: -0.8, color: 0x3b6e94 },
        { x: 350, z: -52, yaw: 1.1, color: 0xc75c48 },
        { x: 242, z: 552, yaw: 0.4, color: 0x458a66 },
        { x: 258, z: 554, yaw: -0.5, color: 0xd4a948 },
      ]
      crowdSpots.forEach((pt, idx) => {
        const tpl = idlePeds[idx % idlePeds.length]
        const ped = tpl.scene.clone(true)
        let topMat: THREE.MeshStandardMaterial | null = null
        ped.traverse(obj => {
          if (!(obj instanceof THREE.Mesh)) return
          obj.castShadow = !this.night
          obj.receiveShadow = true
          const mat = Array.isArray(obj.material) ? obj.material[0] : obj.material
          if (mat instanceof THREE.MeshStandardMaterial && mat.name === 'TopCloth') {
            if (!topMat) {
              topMat = this.trackDerivedMat(mat.clone())
              topMat.color.setHex(pt.color)
            }
            obj.material = topMat
          }
        })
        ped.position.set(pt.x, 0.18, pt.z)
        ped.rotation.y = pt.yaw
        this.getChunkGroup(pt.x, pt.z).add(ped)
        this.waitingPedestrians.push(ped)
        this.lastLodX = Infinity
      })
    }
  }

  /** 单 Draw Call 相机循环 3D 岭南阵雨粒子系统（640 根斜雨丝，晴天隐藏零开销） */
  private buildRainSystem() {
    const count = 640
    const offsets = new Float32Array(count * 3)
    const positions = new Float32Array(count * 6)
    for (let i = 0; i < count; i++) {
      offsets[i * 3] = (Math.random() - 0.5) * 64
      offsets[i * 3 + 1] = Math.random() * 26
      offsets[i * 3 + 2] = (Math.random() - 0.5) * 64
    }
    this.rainOffsets = offsets
    const geo = new THREE.BufferGeometry()
    geo.setAttribute('position', new THREE.BufferAttribute(positions, 3))
    const mat = new THREE.LineBasicMaterial({
      color: this.night ? 0x9fc2e6 : 0xdcebf7,
      transparent: true,
      opacity: this.night ? 0.36 : 0.44,
      depthWrite: false,
    })
    const lines = new THREE.LineSegments(geo, mat)
    lines.frustumCulled = false
    lines.visible = false
    this.rainLines = lines
    this.scene.add(lines)
  }

  /** 实时切换晴朗 / 岭南阵雨视觉（湿滑 PBR 路面反光 + 阴雨雾效 + 3D 雨丝） */
  setWeather(mode: WeatherMode) {
    if (this.weather === mode) return
    this.weather = mode
    const raining = mode === 'rain'

    // 1. 全城沥青路面、路口与三座跨江桥面动态切换湿滑反光材质
    for (const mat of this.roadSurfaceMats) {
      mat.roughness = raining ? 0.24 : 0.84
      mat.metalness = raining ? 0.30 : 0.06
      mat.needsUpdate = true
    }

    // 2. 切换阴雨天穹、雾气与环境反射强度
    const fogHex = raining
      ? (this.night ? 0x131d2c : 0x9aa9b8)
      : this.clearFogColor
    this.scene.background = new THREE.Color(fogHex)
    this.scene.fog = new THREE.FogExp2(fogHex, raining ? (this.night ? 0.00145 : 0.00115) : (this.night ? 0.0009 : 0.00062))
    this.scene.environmentIntensity = raining ? (this.night ? 0.34 : 0.72) : this.clearEnvIntensity

    const skyMat = this.skyDome.material as THREE.ShaderMaterial
    if (skyMat?.uniforms?.topColor) {
      const pal = raining
        ? (this.night
          ? { top: 0x09111f, mid: 0x142133, horizon: 0x203044 }
          : { top: 0x5c6f82, mid: 0x8497a8, horizon: 0xaab8c4 })
        : (this.slot === 2
          ? { top: 0x0b1526, mid: 0x1a2b44, horizon: 0x2f415c }
          : this.slot === 0
            ? { top: 0x5c96cc, mid: 0xb9d6ea, horizon: 0xf4d8ba }
            : { top: 0x3b82c4, mid: 0x8ec3ea, horizon: 0xe3eff7 })
      skyMat.uniforms.topColor.value.setHex(pal.top)
      skyMat.uniforms.midColor.value.setHex(pal.mid)
      skyMat.uniforms.horizonColor.value.setHex(pal.horizon)
    }

    if (this.rainLines) {
      this.rainLines.visible = raining
    }
  }

  /** 28 处核心语义 POI 街边地标（8 处商铺 + 6 处换电柜 + 4 处智能取餐柜 + 8 处保安岗亭均异步热替换正式 GLB） */
  private buildChunkedPoiLandmarks() {
    const steelMat = new THREE.MeshStandardMaterial({ color: 0xbac4cb, roughness: 0.35, metalness: 0.65 })
    this.placeholderMats.push(steelMat)
    for (const poi of POIS) {
      const g = new THREE.Group()
      g.position.set(poi.anchorX, 0.16, poi.anchorZ)
      g.rotation.y = poi.facingYaw

      if (poi.kind === 'charger') {
        const holder = new THREE.Group()
        const cabinet = new THREE.Mesh(
          new THREE.BoxGeometry(2.8, 2.2, 0.9),
          new THREE.MeshStandardMaterial({ color: 0x269e68, roughness: 0.42 }),
        )
        cabinet.position.set(0, 1.1, 0.55)
        const panel = new THREE.Mesh(
          new THREE.BoxGeometry(2.3, 1.3, 0.08),
          new THREE.MeshBasicMaterial({ color: this.night ? 0x6ef0b4 : 0x45c78b }),
        )
        panel.position.set(0, 1.25, 1.01)
        holder.add(cabinet, panel)
        g.add(holder)
        this.facilityPoiHosts.push({ poi, kind: 'charger', group: g, placeholder: holder, localZ: 0.55 })
      } else if (poi.kind === 'home' || poi.kind === 'shop') {
        // 首帧先挂程序化占位保证零白屏；8 处 shop POI 随后异步热替换为真实 3D 商铺套件。
        const holder = new THREE.Group()
        const awningColor = poi.kind === 'home' ? 0x286354 : (SHOP_THEMES[poi.id]?.awningHex ?? 0xa84232)
        const awning = new THREE.Mesh(
          new THREE.BoxGeometry(4.2, 0.22, 1.8),
          new THREE.MeshStandardMaterial({ color: awningColor, roughness: 0.85 }),
        )
        awning.position.set(0, 3.05, 0.9)
        awning.rotation.x = 0.16
        const signBg = poi.kind === 'home' ? '#24594c' : (SHOP_THEMES[poi.id]?.signBg ?? '#b83e2f')
        const tex = this.trackTex(makeSignTexture(signBg, '#f7f1de', poi.name, '', 384, 96, '#e5dfcf', 32))
        const lightbox = new THREE.Mesh(new THREE.BoxGeometry(4.0, 0.85, 0.22), new THREE.MeshBasicMaterial({ map: tex }))
        lightbox.position.set(0, 3.68, 0.25)
        const rack = new THREE.Mesh(new THREE.BoxGeometry(1.2, 0.95, 0.45), steelMat)
        rack.position.set(1.25, 0.48, 0.5)
        holder.add(awning, lightbox, rack)
        g.add(holder)
        if (poi.kind === 'shop') {
          this.shopPoiHosts.push({ poi, group: g, placeholder: holder })
        } else if (poi.kind === 'home') {
          this.facilityPoiHosts.push({ poi, kind: 'home_stair', group: g, placeholder: holder, localZ: 0.4 })
        }
      } else if (poi.kind === 'guard') {
        const holder = new THREE.Group()
        const booth = new THREE.Mesh(new THREE.BoxGeometry(3.2, 2.7, 2.0), new THREE.MeshStandardMaterial({ color: 0x356982, roughness: 0.72 }))
        booth.position.set(0, 1.35, 1.15)
        const stool = new THREE.Mesh(new THREE.BoxGeometry(0.55, 0.5, 0.55), new THREE.MeshStandardMaterial({ color: 0xc9382b, roughness: 0.65 }))
        stool.position.set(2.04, 0.25, 1.45)
        holder.add(booth, stool)
        g.add(holder)
        this.facilityPoiHosts.push({ poi, kind: 'guard', group: g, placeholder: holder, localZ: 1.15 })
      } else {
        const facilityKind: FacilityKind | null = poi.kind === 'repair'
          ? 'repair'
          : poi.id === 'drop.canton_awning'
            ? 'canton_awning'
            : poi.kind === 'dropoff'
              ? (poi.buildingMeta?.hasLocker ? 'locker' : poi.buildingMeta?.hasGuardPost ? 'guard' : null)
              : null
        const holder = new THREE.Group()
        const color = poi.kind === 'repair' ? 0x356a96 : poi.buildingMeta?.hasLocker ? 0xd9a432 : 0x35708a
        const shelter = new THREE.Mesh(new THREE.BoxGeometry(3.4, 2.5, 1.4), new THREE.MeshStandardMaterial({ color, roughness: 0.7 }))
        shelter.position.set(0, 1.25, 0.7)
        holder.add(shelter)
        const tex = this.trackTex(makeSignTexture('#25424c', '#f7f1de', poi.name, '', 384, 96, '#d9c390', 28))
        const board = new THREE.Mesh(new THREE.PlaneGeometry(3.8, 0.9), new THREE.MeshBasicMaterial({ map: tex, side: THREE.DoubleSide }))
        board.position.set(0, facilityKind === 'guard' ? 3.35 : 3.05, facilityKind === 'guard' ? 1.15 : 0.65)
        // 含自带 SignFace 的精模（修车档/蓝棚）把字牌归入 placeholder，加载后由精模原生灯箱替代
        if (facilityKind === 'repair' || facilityKind === 'canton_awning') {
          holder.add(board)
          g.add(holder)
        } else {
          g.add(holder, board)
        }
        if (facilityKind) {
          this.facilityPoiHosts.push({
            poi,
            kind: facilityKind,
            group: g,
            placeholder: holder,
            localZ: facilityKind === 'guard' ? 1.15 : facilityKind === 'canton_awning' ? 1.2 : 0.55,
          })
        }
      }

      this.getChunkGroup(poi.anchorX, poi.anchorZ).add(g)
    }

    void this.hydrateShopPois()
    void this.hydrateFacilityPois()
  }

  private async hydrateFacilityPois() {
    if (this.facilityPoiHosts.length === 0) return
    const [chargerTpl, lockerTpl, guardTpl, repairTpl, awningTpl, stairTpl, guardNpcTpl] = await Promise.all([
      this.assets.loadSceneTemplate(FACILITY_ASSET_ID.charger),
      this.assets.loadSceneTemplate(FACILITY_ASSET_ID.locker),
      this.assets.loadSceneTemplate(FACILITY_ASSET_ID.guard),
      this.assets.loadSceneTemplate(FACILITY_ASSET_ID.repair),
      this.assets.loadSceneTemplate(FACILITY_ASSET_ID.canton_awning),
      this.assets.loadSceneTemplate(FACILITY_ASSET_ID.home_stair),
      this.assets.loadSceneTemplate('gz-npc-guard'),
    ])
    if (this.disposed) return

    const templates: Record<FacilityKind, LoadedSceneTemplate | null> = {
      charger: chargerTpl,
      locker: lockerTpl,
      guard: guardTpl,
      repair: repairTpl,
      canton_awning: awningTpl,
      home_stair: stairTpl,
    }

    for (const host of this.facilityPoiHosts) {
      const tpl = templates[host.kind]
      if (!tpl) continue
      const model = tpl.scene.clone(true)
      model.position.set(0, 0, host.localZ)
      if (host.kind === 'home_stair') {
        model.scale.setScalar(0.82)
        // 住所锚点在临街一侧，楼梯模型原点却位于室内。让院墙前缘退到锚点，
        // 给停车点和车后追随相机留出完整空间，保持原有出车位置和朝向。
        model.position.z += host.localZ - new THREE.Box3().setFromObject(model).max.z
      }
      model.traverse(obj => {
        if (!(obj instanceof THREE.Mesh)) return
        obj.castShadow = !this.night
        obj.receiveShadow = true
        const mat = Array.isArray(obj.material) ? obj.material[0] : obj.material
        if (mat instanceof THREE.MeshStandardMaterial && mat.emissiveIntensity > 0) {
          const cloned = this.trackDerivedMat(mat.clone())
          cloned.emissiveIntensity *= this.night ? 1.45 : 0.85
          obj.material = cloned
        }
      })

      // 修车补胎档 & 广州塔蓝棚原生 SignFace 动态挂牌
      if (host.kind === 'repair' || host.kind === 'canton_awning') {
        const signFace = findNodeByName(model, 'SignFace')
        if (signFace instanceof THREE.Mesh) {
          const bg = host.kind === 'repair' ? '#16477a' : '#16528e'
          const tex = this.trackTex(makeSignTexture(bg, '#f7f3e6', host.poi.name, '', 512, 128, '#e5dfcf', 40))
          tex.flipY = false
          signFace.material = this.trackDerivedMat(new THREE.MeshStandardMaterial({
            map: tex,
            roughness: 0.4,
            emissive: new THREE.Color(0xffffff),
            emissiveMap: tex,
            emissiveIntensity: this.night ? 0.65 : 0.08,
          }))
        }
      }

      // 社区保安岗亭旁自动站岗一位社区保安（老何/门岗值班人员）
      if (host.kind === 'guard' && guardNpcTpl) {
        const guardNpc = guardNpcTpl.scene.clone(true)
        guardNpc.position.set(2.35, 0, host.localZ + 0.55)
        guardNpc.rotation.y = -0.25
        guardNpc.traverse(obj => {
          if (obj instanceof THREE.Mesh) {
            obj.castShadow = !this.night
            obj.receiveShadow = true
          }
        })
        host.group.add(guardNpc)
      }

      host.group.add(model)
      host.group.remove(host.placeholder)
      this.disposeLocalSubtree(host.placeholder)
    }
    this.facilityPoiHosts = []
  }

  private async hydrateShopPois() {
    if (this.shopPoiHosts.length === 0) return
    const [shopTpl, modernTpl, roastTpl, rackTpl, bagTpl, clerkTpl] = await Promise.all([
      this.assets.loadSceneTemplate('gz-shop-front'),
      this.assets.loadSceneTemplate('gz-shop-modern'),
      this.assets.loadSceneTemplate('gz-shop-roast'),
      this.assets.loadSceneTemplate('gz-pickup-rack'),
      this.assets.loadSceneTemplate('gz-soup-bag'),
      this.assets.loadSceneTemplate('gz-npc-shop-clerk'),
    ])
    if (this.disposed || !shopTpl) return

    const shopTplById: Record<string, LoadedSceneTemplate | null> = {
      'gz-shop-front': shopTpl,
      'gz-shop-modern': modernTpl,
      'gz-shop-roast': roastTpl,
    }

    for (const host of this.shopPoiHosts) {
      const theme = SHOP_THEMES[host.poi.id] ?? DEFAULT_SHOP_THEME
      const wantId = SHOP_MODEL_ID[host.poi.id] ?? 'gz-shop-front'
      const chosenTpl = shopTplById[wantId] ?? shopTpl
      const shopModel = chosenTpl.scene.clone(true)

      // 差异化各商铺雨棚配色并按时段柔和调校店内灯光与阴影
      shopModel.traverse(obj => {
        if (!(obj instanceof THREE.Mesh)) return
        obj.castShadow = !this.night
        obj.receiveShadow = true
        const mat = Array.isArray(obj.material) ? obj.material[0] : obj.material
        if (!mat) return
        if ((mat.name === 'Awning deep green' || mat.name === 'AwningFabric') && mat instanceof THREE.MeshStandardMaterial && theme.awningHex !== 0x235a4c) {
          const cloned = this.trackDerivedMat(mat.clone())
          cloned.color.setHex(theme.awningHex)
          obj.material = cloned
        } else if (mat.name === 'Kitchen warm tube' && mat instanceof THREE.MeshStandardMaterial) {
          const cloned = this.trackDerivedMat(mat.clone())
          cloned.emissiveIntensity = this.night ? 2.2 : 0.85
          obj.material = cloned
        }
      })

      // 在店铺出餐口/门前安排一位广式街坊餐饮店员
      if (clerkTpl) {
        const clerk = clerkTpl.scene.clone(true)
        clerk.position.set(-0.95, 0, 0.45)
        clerk.rotation.y = 0.15
        clerk.traverse(obj => {
          if (obj instanceof THREE.Mesh) {
            obj.castShadow = !this.night
            obj.receiveShadow = true
          }
        })
        host.group.add(clerk)
      }

      // 在 SignFace 上动态贴当前店铺中文招牌（glTF 标准 UV 须 flipY = false）
      const signFace = findNodeByName(shopModel, 'SignFace')
      if (signFace instanceof THREE.Mesh) {
        const displayName = host.poi.name.includes('·') ? host.poi.name.split('·')[1].trim() : host.poi.name
        const signTex = this.trackTex(
          makeSignTexture(theme.signBg, theme.signFg, displayName, '', 512, 128, theme.signBorder, 48),
        )
        signTex.flipY = false
        const signMat = this.trackDerivedMat(new THREE.MeshStandardMaterial({
          map: signTex,
          roughness: 0.42,
          metalness: 0.04,
          emissive: new THREE.Color(0xffffff),
          emissiveMap: signTex,
          emissiveIntensity: this.night ? 0.75 : 0.1,
        }))
        signFace.material = signMat
      }

      // 在 RackAnchor 挂接双层不锈钢取餐架，并在 BagLeft / BagRight 独立摆两份带票号餐袋
      if (rackTpl) {
        const rackAnchor = findNodeByName(shopModel, 'RackAnchor')
        const rackModel = rackTpl.scene.clone(true)
        rackModel.traverse(obj => {
          if (obj instanceof THREE.Mesh) {
            obj.castShadow = !this.night
            obj.receiveShadow = true
          }
        })
        if (bagTpl) {
          const slots: readonly [string, string][] = [
            ['BagLeft', theme.tickets[0]],
            ['BagRight', theme.tickets[1]],
          ]
          for (const [slotName, ticketNo] of slots) {
            const bagAnchor = findNodeByName(rackModel, slotName)
            if (!bagAnchor) continue
            const bagModel = bagTpl.scene.clone(true)
            bagModel.traverse(obj => {
              if (obj instanceof THREE.Mesh) {
                obj.castShadow = !this.night
                obj.receiveShadow = true
              }
            })
            const ticketFace = findNodeByName(bagModel, 'TicketFace')
            if (ticketFace instanceof THREE.Mesh) {
              const ticketTex = this.trackTex(makeTicketTexture(ticketNo))
              const ticketMat = this.trackDerivedMat(new THREE.MeshStandardMaterial({
                map: ticketTex,
                roughness: 0.84,
                metalness: 0.0,
              }))
              ticketFace.material = ticketMat
            }
            bagAnchor.add(bagModel)
          }
        }
        if (rackAnchor) {
          rackAnchor.add(rackModel)
        } else {
          rackModel.position.set(1.22, 0, 0.26)
          shopModel.add(rackModel)
        }
      }

      host.group.add(shopModel)
      host.group.remove(host.placeholder)
      this.disposeLocalSubtree(host.placeholder)
    }
    this.shopPoiHosts = []
  }

  /** 按 400m Chunk + InstancedMesh 批量布置岭南三款行道树（细叶榕 / 红花木棉 / 大王椰）与高杆路灯 */
  private buildChunkedTreesAndLamps() {
    const trunkGeo = new THREE.CylinderGeometry(0.26, 0.42, 5.2, 6)
    const canopyGeo = new THREE.DodecahedronGeometry(3.0, 0)
    const poleGeo = new THREE.CylinderGeometry(0.11, 0.15, 8.6, 6)
    this.placeholderGeos.push(trunkGeo, canopyGeo)

    const trunkMat = new THREE.MeshStandardMaterial({ color: this.night ? 0x2f2824 : 0x5c4c3c, roughness: 0.92 })
    const banyanMat = new THREE.MeshStandardMaterial({ color: this.night ? 0x1a3627 : 0x2e5d45, roughness: 0.88 })
    const kapokMat = new THREE.MeshStandardMaterial({ color: this.night ? 0x522826 : 0xb84638, roughness: 0.86 })
    const palmMat = new THREE.MeshStandardMaterial({ color: this.night ? 0x1d3f2b : 0x356b43, roughness: 0.82 })
    const poleMat = new THREE.MeshLambertMaterial({ color: 0x4e5761 })
    this.placeholderMats.push(trunkMat, banyanMat, kapokMat, palmMat)

    const ewMainCoords = [-1020, -620, -240, 120, 440, 1020]
    const nsRoadCoords = [-1440, -1150, HAIZHU_BRIDGE_X, -500, GUANGZHOU_BRIDGE_X, 260, LIEDE_BRIDGE_X, 1040, 1440]

    const isNearAnyPoi = (x: number, z: number) =>
      POIS.some(p => Math.hypot(x - p.anchorX, z - p.anchorZ) < 13.5)

    const pickTreeSpecies = (x: number, z: number, seq: number): TreeSpecies => {
      // 珠江两岸滨江（临江大道 / 阅江西路）与花城广场/珠江新城核心配高挑大王椰
      const isWaterfront = (z >= 96 && z <= 146) || (z >= 416 && z <= 466)
      const isCbdAxis = x >= -130 && x <= 635 && z >= -265 && z <= 470
      const isPazhou = x >= 625 && z >= 416
      if (isWaterfront || isCbdAxis || isPazhou) {
        return seq % 5 === 0 ? 'kapok' : 'palm'
      }
      // 主干道按节奏点缀广州市花红花木棉，老西关 / 石牌东 / 客村以浓荫细叶榕为主力
      if (seq % 4 === 0 && (z <= -600 || (z >= -265 && z <= -215))) {
        return 'kapok'
      }
      return 'banyan'
    }

    const placements: TreePlacement[] = []
    const lampBuckets = new Map<string, { x: number; z: number }[]>()
    let treeSeq = 0

    const pushTree = (tx: number, tz: number) => {
      if (tz > RIVER_MIN_Z - 35 && tz < RIVER_MAX_Z + 35) return
      if (isNearAnyPoi(tx, tz)) return
      const { cx, cz } = chunkCoordAt(tx, tz)
      const species = pickTreeSpecies(tx, tz, treeSeq++)
      const hash = Math.abs(Math.sin(tx * 0.091 + tz * 0.137))
      const scale = species === 'palm' ? 0.86 + hash * 0.24 : 0.78 + hash * 0.26
      const yaw = (hash * Math.PI * 2) % (Math.PI * 2)
      placements.push({ cx, cz, x: tx, z: tz, species, scale, yaw })
    }

    // 1) 东西向主干道双侧人行道绿化 + 路灯
    const treeRows = [-1004, -636, -604, -256, -224, 104, 136, 424, 456, 1006]
    for (const tz of treeRows) {
      for (let tx = -1420; tx <= 1420; tx += 44) {
        if (nsRoadCoords.some(rx => Math.abs(tx - rx) < 25)) continue
        pushTree(tx, tz)

        if (Math.abs(tx) % 88 === 0) {
          const { cx, cz } = chunkCoordAt(tx + 16, tz)
          const key = `${cx},${cz}`
          let lb = lampBuckets.get(key)
          if (!lb) { lb = []; lampBuckets.set(key, lb) }
          lb.push({ x: tx + 16, z: tz })
        }
      }
    }

    // 2) 南北向主干道与老街双侧补齐行道树（避让所有东西干道、D 级微巷口、珠江与 POI）
    const nsColumns: readonly { x: number; zMin: number; zMax: number }[] = [
      { x: HAIZHU_BRIDGE_X - 14.5, zMin: -985, zMax: 990 },
      { x: HAIZHU_BRIDGE_X + 14.5, zMin: -985, zMax: 990 },
      { x: GUANGZHOU_BRIDGE_X - 14.5, zMin: -985, zMax: 990 },
      { x: GUANGZHOU_BRIDGE_X + 14.5, zMin: -985, zMax: 990 },
      { x: 260 - 14.5, zMin: -985, zMax: 90 },
      { x: 260 + 14.5, zMin: -985, zMax: 90 },
      { x: LIEDE_BRIDGE_X - 14.5, zMin: -985, zMax: 990 },
      { x: LIEDE_BRIDGE_X + 14.5, zMin: -985, zMax: 990 },
      { x: 1040 - 10.5, zMin: -985, zMax: 90 },
      { x: 1040 + 10.5, zMin: -985, zMax: 90 },
      { x: -500 - 10.5, zMin: -985, zMax: 990 },
      { x: -500 + 10.5, zMin: -985, zMax: 990 },
      { x: 1040 - 14.5, zMin: 470, zMax: 990 },
      { x: 1040 + 14.5, zMin: 470, zMax: 990 },
    ]
    for (const col of nsColumns) {
      for (let tz = col.zMin; tz <= col.zMax; tz += 48) {
        if (ewMainCoords.some(rz => Math.abs(tz - rz) < 26)) continue
        // 避开 D 级城中村穿村微巷入口
        if (Math.abs(tz + 430) < 12 || Math.abs(tz - 730) < 12) continue
        pushTree(col.x, tz)
      }
    }

    // 按 (cx, cz, species) 分桶，首帧先渲染轻量程序化占位，随后异步热替换为真实岭南 GLB 行道树
    const treeBuckets = new Map<string, { cx: number; cz: number; species: TreeSpecies; items: TreePlacement[] }>()
    for (const p of placements) {
      const key = `${p.cx},${p.cz}:${p.species}`
      let bkt = treeBuckets.get(key)
      if (!bkt) {
        bkt = { cx: p.cx, cz: p.cz, species: p.species, items: [] }
        treeBuckets.set(key, bkt)
      }
      bkt.items.push(p)
    }

    const dummy = new THREE.Object3D()
    for (const bkt of treeBuckets.values()) {
      const grp = this.getChunkGroup(bkt.cx * CHUNK_SIZE - WORLD_HALF_X + 10, bkt.cz * CHUNK_SIZE - WORLD_HALF_Z + 10)
      const trunks = new THREE.InstancedMesh(trunkGeo, trunkMat, bkt.items.length)
      const canopyMat = bkt.species === 'kapok' ? kapokMat : bkt.species === 'palm' ? palmMat : banyanMat
      const canopies = new THREE.InstancedMesh(canopyGeo, canopyMat, bkt.items.length)

      // 树冠中心和半径按对应 GLB 包围盒取值，避免高挑的椰树投出低矮的球形影子。
      const palm = bkt.species === 'palm'
      const crownY = palm ? 9.55 : bkt.species === 'kapok' ? 7.95 : 6.6
      const crownH = palm ? 1.05 : bkt.species === 'kapok' ? 2.45 : 2.0
      const crownR = palm ? 2.65 : 3.55
      const trunkH = crownY - crownH + 0.35
      bkt.items.forEach((t, i) => {
        dummy.position.set(t.x, 0.16 + trunkH * 0.5 * t.scale, t.z)
        dummy.rotation.set(0, t.yaw, 0)
        dummy.scale.set(t.scale, t.scale * trunkH / 5.2, t.scale)
        dummy.updateMatrix()
        trunks.setMatrixAt(i, dummy.matrix)

        dummy.position.set(t.x, 0.16 + crownY * t.scale, t.z)
        dummy.scale.set(crownR, crownH, crownR).multiplyScalar(t.scale / 3)
        dummy.updateMatrix()
        canopies.setMatrixAt(i, dummy.matrix)
      })
      trunks.instanceMatrix.needsUpdate = true
      canopies.instanceMatrix.needsUpdate = true
      grp.add(trunks, canopies)

      const ph = this.treePlaceholders.get(bkt.species) ?? []
      ph.push({ group: grp, mesh: trunks }, { group: grp, mesh: canopies })
      this.treePlaceholders.set(bkt.species, ph)
    }

    for (const [key, list] of lampBuckets.entries()) {
      const [cx, cz] = key.split(',').map(Number)
      const grp = this.getChunkGroup(cx * CHUNK_SIZE - WORLD_HALF_X + 10, cz * CHUNK_SIZE - WORLD_HALF_Z + 10)
      const poles = new THREE.InstancedMesh(poleGeo, poleMat, list.length)
      list.forEach((l, i) => {
        dummy.position.set(l.x, 4.3, l.z)
        dummy.rotation.set(0, 0, 0)
        dummy.scale.set(1, 1, 1)
        dummy.updateMatrix()
        poles.setMatrixAt(i, dummy.matrix)
      })
      poles.instanceMatrix.needsUpdate = true
      grp.add(poles)
      this.lampPlaceholders.push({ group: grp, mesh: poles })
    }

    void this.hydrateLingnanTrees(treeBuckets)
    void this.hydrateStreetFurniture(lampBuckets)
  }

  /**
   * 异步接入第三批全城道路零原点家具精模（InstancedMesh 按 Chunk 批量合批）：
   * - gz-prop-street-lamp：替换全城双臂高杆 LED 路灯
   * - gz-prop-flower-planter：沿花城大道 / 临江大道 / 阅江西路 / 天河路铺设岭南花箱
   * - gz-prop-stone-bollard：沿主干道与广场人行道边缘铺设花岗岩防撞石球
   * - gz-prop-road-fence：沿 A 级主干道中央双黄线中分带铺设广州京式银白隔离护栏（避让路口）
   * - gz-prop-qilou-arch：沿老西关示范街区人行道铺设岭南骑楼拱廊模块
   * - gz-prop-ac-unit：沿石牌东城中村与海珠老社区临街立面二至三层挂载空调外机
   */
  private async hydrateStreetFurniture(lampBuckets: Map<string, { x: number; z: number }[]>) {
    const [lampTpl, planterTpl, bollardTpl, fenceTpl, qilouArchTpl, acUnitTpl] = await Promise.all([
      this.assets.loadInstancedTemplate('gz-prop-street-lamp'),
      this.assets.loadInstancedTemplate('gz-prop-flower-planter'),
      this.assets.loadInstancedTemplate('gz-prop-stone-bollard'),
      this.assets.loadInstancedTemplate('gz-prop-road-fence'),
      this.assets.loadInstancedTemplate('gz-prop-qilou-arch'),
      this.assets.loadInstancedTemplate('gz-prop-ac-unit'),
    ])
    if (this.disposed) return

    const dummy = new THREE.Object3D()
    const finalMat = new THREE.Matrix4()

    // 1. 全城高杆双臂 LED 路灯替换
    if (lampTpl) {
      for (const [key, list] of lampBuckets.entries()) {
        if (list.length === 0) continue
        const [cx, cz] = key.split(',').map(Number)
        const grp = this.getChunkGroup(cx * CHUNK_SIZE - WORLD_HALF_X + 10, cz * CHUNK_SIZE - WORLD_HALF_Z + 10)
        for (const prim of lampTpl.primitives) {
          const inst = new THREE.InstancedMesh(prim.geometry, prim.material, list.length)
          list.forEach((l, idx) => {
            dummy.position.set(l.x, 0.16, l.z)
            dummy.rotation.set(0, Math.PI / 2, 0)
            dummy.scale.set(1.1, 1.1, 1.1)
            dummy.updateMatrix()
            finalMat.multiplyMatrices(dummy.matrix, prim.localMatrix)
            inst.setMatrixAt(idx, finalMat)
          })
          inst.instanceMatrix.needsUpdate = true
          inst.computeBoundingSphere()
          grp.add(inst)
        }
      }
      for (const entry of this.lampPlaceholders) {
        entry.group.remove(entry.mesh)
        entry.mesh.dispose()
      }
      this.lampPlaceholders = []
    }

    // 2. 沿珠城核心与滨江大道人行道批量布置花箱与花岗岩防撞石球（避让所有路口与 POI）
    const nsRoads = [-1440, -1150, HAIZHU_BRIDGE_X, -500, GUANGZHOU_BRIDGE_X, 260, LIEDE_BRIDGE_X, 1040, 1440]
    const planterBuckets = new Map<string, { x: number; z: number }[]>()
    const bollardBuckets = new Map<string, { x: number; z: number }[]>()
    for (const fz of [-636, -604, -256, -224, 104, 456]) {
      for (let fx = -1360; fx <= 1360; fx += 44) {
        const px = fx + 22
        if (nsRoads.some(rx => Math.abs(px - rx) < 26)) continue
        if (POIS.some(p => Math.hypot(px - p.anchorX, fz - p.anchorZ) < 16)) continue
        const { cx, cz } = chunkCoordAt(px, fz)
        const key = `${cx},${cz}`
        let pb = planterBuckets.get(key)
        if (!pb) { pb = []; planterBuckets.set(key, pb) }
        pb.push({ x: px, z: fz })

        for (const bOff of [-2.4, 2.4]) {
          let bb = bollardBuckets.get(key)
          if (!bb) { bb = []; bollardBuckets.set(key, bb) }
          bb.push({ x: px + bOff, z: fz })
        }
      }
    }

    if (planterTpl) {
      for (const [key, list] of planterBuckets.entries()) {
        const [cx, cz] = key.split(',').map(Number)
        const grp = this.getChunkGroup(cx * CHUNK_SIZE - WORLD_HALF_X + 10, cz * CHUNK_SIZE - WORLD_HALF_Z + 10)
        for (const prim of planterTpl.primitives) {
          const inst = new THREE.InstancedMesh(prim.geometry, prim.material, list.length)
          list.forEach((p, idx) => {
            dummy.position.set(p.x, 0.16, p.z)
            dummy.rotation.set(0, 0, 0)
            dummy.scale.set(1, 1, 1)
            dummy.updateMatrix()
            finalMat.multiplyMatrices(dummy.matrix, prim.localMatrix)
            inst.setMatrixAt(idx, finalMat)
          })
          inst.instanceMatrix.needsUpdate = true
          inst.computeBoundingSphere()
          grp.add(inst)
        }
      }
    }

    if (bollardTpl) {
      for (const [key, list] of bollardBuckets.entries()) {
        const [cx, cz] = key.split(',').map(Number)
        const grp = this.getChunkGroup(cx * CHUNK_SIZE - WORLD_HALF_X + 10, cz * CHUNK_SIZE - WORLD_HALF_Z + 10)
        for (const prim of bollardTpl.primitives) {
          const inst = new THREE.InstancedMesh(prim.geometry, prim.material, list.length)
          list.forEach((b, idx) => {
            dummy.position.set(b.x, 0.16, b.z)
            dummy.rotation.set(0, 0, 0)
            dummy.scale.set(1, 1, 1)
            dummy.updateMatrix()
            finalMat.multiplyMatrices(dummy.matrix, prim.localMatrix)
            inst.setMatrixAt(idx, finalMat)
          })
          inst.instanceMatrix.needsUpdate = true
          inst.computeBoundingSphere()
          grp.add(inst)
        }
      }
    }

    // 3. 沿全城 A 级东西主干道与南北主干道中分带双黄线铺设连续广州京式银白道路隔离护栏（每段 3.18m 按 3.22m 严密衔接，避让所有路口 30m 与跨江桥面）
    if (fenceTpl) {
      const fenceBuckets = new Map<string, { x: number; z: number; yaw: number }[]>()
      const pushFence = (x: number, z: number, yaw: number) => {
        const { cx, cz } = chunkCoordAt(x, z)
        const key = `${cx},${cz}`
        let fb = fenceBuckets.get(key)
        if (!fb) { fb = []; fenceBuckets.set(key, fb) }
        fb.push({ x, z, yaw })
      }
      // 东西向 5 条 A 级主干道（修正阅江西路 440 并补齐黄埔大道 -1020 与临江大道 120）
      for (const rz of [-1020, -620, -240, 120, 440]) {
        for (let fx = -1390; fx <= 1390; fx += 3.22) {
          if (nsRoads.some(rx => Math.abs(fx - rx) < 30)) continue
          pushFence(fx, rz, 0)
        }
      }
      // 南北向主干道中分带（避让东西路口 30m 与珠江桥面 z ∈ [130, 420]）
      const ewRoads = [-1020, -620, -240, 120, 440, 1020]
      for (const rx of [HAIZHU_BRIDGE_X, GUANGZHOU_BRIDGE_X, LIEDE_BRIDGE_X]) {
        for (let fz = -980; fz <= 980; fz += 3.22) {
          if (fz > 132 && fz < 424) continue
          if (ewRoads.some(rz => Math.abs(fz - rz) < 30)) continue
          pushFence(rx, fz, Math.PI / 2)
        }
      }
      const distantFence = makeDistantFence()
      const distantMaterial = new THREE.MeshLambertMaterial({ color: 0xeaeeef, side: THREE.DoubleSide })
      for (const [key, list] of fenceBuckets.entries()) {
        const [cx, cz] = key.split(',').map(Number)
        const grp = this.getChunkGroup(cx * CHUNK_SIZE - WORLD_HALF_X + 10, cz * CHUNK_SIZE - WORLD_HALF_Z + 10)
        const far = new THREE.InstancedMesh(distantFence, distantMaterial, list.length)
        list.forEach((f, i) => far.setMatrixAt(i, finalMat.makeRotationY(f.yaw).setPosition(f.x, 0.04, f.z)))
        far.computeBoundingSphere()
        far.boundingSphere!.radius += 1
        grp.add(far)
        const detail = fenceTpl.primitives.map(prim => {
          const inst = new THREE.InstancedMesh(prim.geometry, prim.material, list.length)
          inst.count = 0
          inst.visible = false
          inst.boundingSphere = far.boundingSphere
          grp.add(inst)
          return inst
        })
        this.fenceBatches.push({ group: grp, items: list, near: new Uint8Array(list.length), detail, far, template: fenceTpl })
      }
      this.lastLodX = Infinity
    }

    // 4. 老西关示范街区人行道骑楼拱券廊柱合批（仅老西关区块临街边，避让路口与 POI）
    if (qilouArchTpl) {
      const archBuckets = new Map<string, { x: number; z: number; yaw: number }[]>()
      for (const block of CITY_BLOCKS) {
        if (block.district !== 'oldtown') continue
        for (const [zEdge, yaw] of [[block.minZ + 1.8, Math.PI], [block.maxZ - 1.8, 0]] as const) {
          for (let ax = block.minX + 12; ax <= block.maxX - 12; ax += 12) {
            if (POIS.some(p => Math.hypot(ax - p.anchorX, zEdge - p.anchorZ) < 16)) continue
            const { cx, cz } = chunkCoordAt(ax, zEdge)
            const key = `${cx},${cz}`
            let ab = archBuckets.get(key)
            if (!ab) { ab = []; archBuckets.set(key, ab) }
            ab.push({ x: ax, z: zEdge, yaw })
          }
        }
      }
      for (const [key, list] of archBuckets.entries()) {
        const [cx, cz] = key.split(',').map(Number)
        const grp = this.getChunkGroup(cx * CHUNK_SIZE - WORLD_HALF_X + 10, cz * CHUNK_SIZE - WORLD_HALF_Z + 10)
        for (const prim of qilouArchTpl.primitives) {
          const inst = new THREE.InstancedMesh(prim.geometry, prim.material, list.length)
          list.forEach((a, idx) => {
            dummy.position.set(a.x, 0.16, a.z)
            dummy.rotation.set(0, a.yaw, 0)
            dummy.scale.set(1, 1, 1)
            dummy.updateMatrix()
            finalMat.multiplyMatrices(dummy.matrix, prim.localMatrix)
            inst.setMatrixAt(idx, finalMat)
          })
          inst.instanceMatrix.needsUpdate = true
          inst.computeBoundingSphere()
          grp.add(inst)
        }
      }
    }

    // 5. 石牌东城中村与海珠老社区临街建筑外墙二至三层空调外机合批（增强广州生活烟火气）
    if (acUnitTpl) {
      const acBuckets = new Map<string, { x: number; y: number; z: number; yaw: number }[]>()
      for (const block of CITY_BLOCKS) {
        if (block.district !== 'village' && block.district !== 'haizhu') continue
        for (const [zEdge, yaw] of [[block.minZ + 2.4, Math.PI], [block.maxZ - 2.4, 0]] as const) {
          for (let ax = block.minX + 18; ax <= block.maxX - 18; ax += 26) {
            if (POIS.some(p => Math.hypot(ax - p.anchorX, zEdge - p.anchorZ) < 16)) continue
            const { cx, cz } = chunkCoordAt(ax, zEdge)
            const key = `${cx},${cz}`
            let acb = acBuckets.get(key)
            if (!acb) { acb = []; acBuckets.set(key, acb) }
            // 二层与三层外墙错落挂机
            acb.push({ x: ax, y: 4.4, z: zEdge, yaw })
            if (((Math.abs(Math.round(ax)) + Math.abs(Math.round(zEdge))) % 2) === 0) {
              acb.push({ x: ax + 3.2, y: 7.5, z: zEdge, yaw })
            }
          }
        }
      }
      for (const [key, list] of acBuckets.entries()) {
        const [cx, cz] = key.split(',').map(Number)
        const grp = this.getChunkGroup(cx * CHUNK_SIZE - WORLD_HALF_X + 10, cz * CHUNK_SIZE - WORLD_HALF_Z + 10)
        for (const prim of acUnitTpl.primitives) {
          const inst = new THREE.InstancedMesh(prim.geometry, prim.material, list.length)
          list.forEach((u, idx) => {
            dummy.position.set(u.x, u.y, u.z)
            dummy.rotation.set(0, u.yaw, 0)
            dummy.scale.set(1.15, 1.15, 1.15)
            dummy.updateMatrix()
            finalMat.multiplyMatrices(dummy.matrix, prim.localMatrix)
            inst.setMatrixAt(idx, finalMat)
          })
          inst.instanceMatrix.needsUpdate = true
          inst.computeBoundingSphere()
          grp.add(inst)
        }
      }
    }
  }

  private async hydrateLingnanTrees(
    buckets: Map<string, { cx: number; cz: number; species: TreeSpecies; items: TreePlacement[] }>,
  ) {
    const speciesList: readonly TreeSpecies[] = ['banyan', 'kapok', 'palm']
    await Promise.all(speciesList.map(async species => {
      const tpl = await this.assets.loadInstancedTemplate(TREE_ASSET_ID[species])
      if (!tpl || this.disposed) return
      const dummy = new THREE.Object3D()
      const finalMat = new THREE.Matrix4()
      const yBase = species === 'banyan' ? 0.18 : 0.16

      for (const bkt of buckets.values()) {
        if (bkt.species !== species || bkt.items.length === 0) continue
        const grp = this.getChunkGroup(bkt.cx * CHUNK_SIZE - WORLD_HALF_X + 10, bkt.cz * CHUNK_SIZE - WORLD_HALF_Z + 10)
        for (const prim of tpl.primitives) {
          const inst = new THREE.InstancedMesh(prim.geometry, prim.material, bkt.items.length)
          bkt.items.forEach((t, idx) => {
            dummy.position.set(t.x, yBase, t.z)
            dummy.rotation.set(0, t.yaw, 0)
            dummy.scale.set(t.scale, t.scale, t.scale)
            dummy.updateMatrix()
            finalMat.multiplyMatrices(dummy.matrix, prim.localMatrix)
            inst.setMatrixAt(idx, finalMat)
          })
          inst.instanceMatrix.needsUpdate = true
          inst.computeBoundingSphere()
          inst.receiveShadow = true
          grp.add(inst)
        }
      }

      const oldList = this.treePlaceholders.get(species)
      if (oldList) {
        for (const entry of oldList) {
          if (this.night) {
            entry.group.remove(entry.mesh)
            entry.mesh.dispose()
          } else {
            // 白天复用首帧实例投影。主视口仍显示原树模，阴影不再重复绘制每层枝叶。
            entry.mesh.layers.set(TREE_SHADOW_LAYER)
            entry.mesh.castShadow = true
          }
        }
        this.treePlaceholders.delete(species)
      }
    }))
  }

  private buildGuangzhouGantries() {
    const poleMat = new THREE.MeshLambertMaterial({ color: 0x626c76 })
    const gantries: readonly { x: number; z: number; rotY: number; title: string; sub: string }[] = [
      { x: 140, z: -240, rotY: Math.PI / 2, title: '猎德大桥 ↗  石牌东 ↑', sub: '花城大道 HUACHENG AVE' },
      { x: LIEDE_BRIDGE_X, z: 60, rotY: 0, title: '猎德大桥 ↑  广州塔 · 琶洲', sub: 'LIEDE BRIDGE · 含非机动车道' },
      { x: GUANGZHOU_BRIDGE_X, z: 60, rotY: 0, title: '广州大桥 ↑  客村 · 海珠', sub: 'GUANGZHOU BRIDGE · 含非机动车道' },
      { x: HAIZHU_BRIDGE_X, z: 60, rotY: 0, title: '海珠桥 ↑  海珠赤岗', sub: 'HAIZHU BRIDGE · 含非机动车道' },
      { x: 420, z: 440, rotY: -Math.PI / 2, title: '广州塔 ↑  阅江西路', sub: 'CANTON TOWER · YUEJIANG RD' },
    ]
    for (const g of gantries) {
      const group = new THREE.Group()
      group.position.set(g.x, 0, g.z)
      group.rotation.y = g.rotY
      for (const sx of [-15.2, 15.2]) {
        const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.28, 0.32, 10.0, 8), poleMat)
        pole.position.set(sx, 5.0, 0)
        group.add(pole)
      }
      const bar = new THREE.Mesh(new THREE.BoxGeometry(30.8, 0.44, 0.44), poleMat)
      bar.position.set(0, 9.3, 0)
      const tex = this.trackTex(makeSignTexture('#0e58a3', '#ffffff', g.title, g.sub))
      const board = new THREE.Mesh(new THREE.BoxGeometry(13.2, 3.4, 0.28), new THREE.MeshBasicMaterial({ map: tex }))
      board.position.set(0, 9.1, 0)
      group.add(bar, board)
      this.scene.add(group)
      this.overheadGantryHosts.push({ ...g, placeholder: group })
    }
  }

  private buildRiverBoats() {
    const hullMat = new THREE.MeshStandardMaterial({ color: 0xe8e4da, roughness: 0.65 })
    const cabinMat = new THREE.MeshStandardMaterial({ color: this.night ? 0xf2cf8a : 0x356975, roughness: 0.5 })
    const configs: readonly { x: number; z: number; dir: 1 | -1; speed: number }[] = [
      { x: -520, z: 245, dir: 1, speed: 6.2 },
      { x: 180, z: 318, dir: -1, speed: 5.4 },
      { x: 960, z: 265, dir: -1, speed: 6.8 },
    ]
    for (const c of configs) {
      const g = new THREE.Group()
      const hull = new THREE.Mesh(new THREE.BoxGeometry(22, 2.4, 6.2), hullMat)
      const cabin = new THREE.Mesh(new THREE.BoxGeometry(13, 2.6, 4.8), cabinMat)
      cabin.position.y = 2.2
      g.add(hull, cabin)
      g.position.set(c.x, -2.0, c.z)
      this.scene.add(g)
      this.boats.push({ mesh: g, speed: c.speed, dir: c.dir })
    }
  }

  private buildTargetBeacon(x: number, z: number, radius: number) {
    const ring = new THREE.Mesh(
      new THREE.RingGeometry(radius * 0.76, radius, 40),
      new THREE.MeshBasicMaterial({ color: 0xf2b632, side: THREE.DoubleSide, transparent: true, opacity: 0.9 }),
    )
    ring.rotation.x = -Math.PI / 2
    ring.position.set(x, roadHeightAt(x, z) + 0.14, z)
    this.scene.add(ring)

    const beam = new THREE.Mesh(
      new THREE.CylinderGeometry(radius * 0.32, radius * 0.52, 95, 18, 1, true),
      new THREE.MeshBasicMaterial({ color: 0xf2b632, transparent: true, opacity: 0.16, side: THREE.DoubleSide, depthWrite: false }),
    )
    beam.position.set(x, roadHeightAt(x, z) + 47.5, z)
    this.scene.add(beam)
    return { ring, beam }
  }

  /** 广汽埃安 Aion Y 半写实 3D 车模（首帧占位 + 异步热替换正式 GLB）与第一人称高坐姿驾驶舱 */
  private buildPlayerAionY() {
    const root = new THREE.Group()
    const exterior = new THREE.Group()
    const placeholder = new THREE.Group()
    const dim = BODY_DIMENSIONS.taxi

    const bodyMat = new THREE.MeshStandardMaterial({ color: 0xe6edf2, roughness: 0.3, metalness: 0.22 })
    const blackRoofMat = new THREE.MeshStandardMaterial({ color: 0x20252e, roughness: 0.38, metalness: 0.25 })
    const claddingMat = new THREE.MeshStandardMaterial({ color: 0x282d36, roughness: 0.78 })
    const accentOrangeMat = new THREE.MeshStandardMaterial({ color: 0xe87330, roughness: 0.45 })
    const glassMat = new THREE.MeshStandardMaterial({ color: 0x273a4a, roughness: 0.14, metalness: 0.55 })

    const lowerBumper = new THREE.Mesh(new THREE.BoxGeometry(dim.halfWidth * 1.98, 0.34, dim.halfLength * 1.98), claddingMat)
    lowerBumper.position.y = 0.4
    for (const sx of [-dim.halfWidth - 0.01, dim.halfWidth + 0.01]) {
      const sideTrim = new THREE.Mesh(new THREE.BoxGeometry(0.04, 0.09, 2.35), accentOrangeMat)
      sideTrim.position.set(sx, 0.44, 0)
      placeholder.add(sideTrim)
    }

    const mainBody = new THREE.Mesh(new THREE.BoxGeometry(dim.halfWidth * 2.0, 0.58, dim.halfLength * 1.94), bodyMat)
    mainBody.position.y = 0.84
    const cabinGlass = new THREE.Mesh(new THREE.BoxGeometry(dim.halfWidth * 1.82, 0.52, dim.halfLength * 1.38), glassMat)
    cabinGlass.position.set(0, 1.36, -0.22)
    const roof = new THREE.Mesh(new THREE.BoxGeometry(dim.halfWidth * 1.86, 0.1, dim.halfLength * 1.44), blackRoofMat)
    roof.position.set(0, 1.64, -0.22)
    const spoiler = new THREE.Mesh(new THREE.BoxGeometry(dim.halfWidth * 1.78, 0.09, 0.24), blackRoofMat)
    spoiler.position.set(0, 1.62, -dim.halfLength + 0.18)
    for (const sx of [-1.06, 1.06]) {
      const mirror = new THREE.Mesh(new THREE.BoxGeometry(0.22, 0.12, 0.16), blackRoofMat)
      mirror.position.set(sx, 1.15, 0.65)
      placeholder.add(mirror)
    }

    const drlMat = new THREE.MeshBasicMaterial({ color: 0xf4fcff })
    for (const sx of [-1, 1]) {
      const mainEye = new THREE.Mesh(new THREE.BoxGeometry(0.42, 0.14, 0.08), drlMat)
      mainEye.position.set(sx * 0.68, 0.96, dim.halfLength - 0.02)
      const wing1 = new THREE.Mesh(new THREE.BoxGeometry(0.1, 0.28, 0.08), drlMat)
      wing1.position.set(sx * 0.84, 0.78, dim.halfLength - 0.01)
      wing1.rotation.z = sx * 0.28
      const wing2 = new THREE.Mesh(new THREE.BoxGeometry(0.08, 0.2, 0.08), drlMat)
      wing2.position.set(sx * 0.72, 0.76, dim.halfLength - 0.01)
      wing2.rotation.z = sx * 0.28
      placeholder.add(mainEye, wing1, wing2)
    }

    const brakeMat = new THREE.MeshBasicMaterial({ color: 0xd93025 })
    const tailStrip = new THREE.Mesh(new THREE.BoxGeometry(dim.halfWidth * 1.84, 0.1, 0.07), brakeMat)
    tailStrip.position.set(0, 1.06, -dim.halfLength + 0.01)
    for (const sx of [-0.74, 0.74]) {
      const tailBlock = new THREE.Mesh(new THREE.BoxGeometry(0.36, 0.16, 0.08), brakeMat)
      tailBlock.position.set(sx, 1.06, -dim.halfLength + 0.02)
      placeholder.add(tailBlock)
    }
    const highBrake = new THREE.Mesh(new THREE.BoxGeometry(0.48, 0.05, 0.06), brakeMat)
    highBrake.position.set(0, 1.62, -dim.halfLength + 0.06)

    const badgeTex = this.trackTex(makeSignTexture('#e6edf2', '#1c2a36', 'AION Y', '', 256, 64, '', 34))
    const badge = new THREE.Mesh(new THREE.PlaneGeometry(0.56, 0.14), new THREE.MeshBasicMaterial({ map: badgeTex }))
    badge.position.set(0, 0.9, -dim.halfLength - 0.01)
    badge.rotation.y = Math.PI

    const plateTex = this.trackTex(makeSignTexture('#4de08a', '#0c241b', '粤A·D8688', '', 320, 96, '#0c241b', 42))
    const plateBack = new THREE.Mesh(new THREE.PlaneGeometry(0.74, 0.22), new THREE.MeshBasicMaterial({ map: plateTex }))
    plateBack.position.set(0, 0.56, -dim.halfLength - 0.02)
    plateBack.rotation.y = Math.PI
    placeholder.add(lowerBumper, mainBody, cabinGlass, roof, spoiler, tailStrip, highBrake, badge, plateBack)

    const tireGeo = new THREE.CylinderGeometry(0.37, 0.37, 0.28, 16)
    tireGeo.rotateZ(Math.PI / 2)
    const tireMat = new THREE.MeshLambertMaterial({ color: 0x1c2026 })
    const rimGeo = new THREE.CylinderGeometry(0.23, 0.23, 0.3, 12)
    rimGeo.rotateZ(Math.PI / 2)
    const rimMat = new THREE.MeshStandardMaterial({ color: 0xd0d8e0, metalness: 0.72, roughness: 0.25 })
    for (const [wx, wz, isFront] of [
      [-0.93, 1.48, true],
      [0.93, 1.48, true],
      [-0.93, -1.46, false],
      [0.93, -1.46, false],
    ] as const) {
      const pivot = new THREE.Group()
      pivot.position.set(wx, 0.37, wz)
      const wheel = new THREE.Group()
      wheel.add(new THREE.Mesh(tireGeo, tireMat), new THREE.Mesh(rimGeo, rimMat))
      pivot.add(wheel)
      placeholder.add(pivot)
      if (isFront) this.frontWheels.push(pivot)
      this.allWheels.push(wheel)
    }

    placeholder.traverse(obj => {
      if (obj instanceof THREE.Mesh) {
        obj.castShadow = !this.night
        obj.receiveShadow = true
      }
    })
    exterior.add(placeholder)

    if (this.night) {
      const cone = new THREE.Mesh(
        new THREE.ConeGeometry(4.4, 24, 16, 1, true),
        new THREE.MeshBasicMaterial({ color: 0xfff0c2, transparent: true, opacity: 0.09, side: THREE.DoubleSide, depthWrite: false }),
      )
      cone.rotation.x = -Math.PI / 2
      cone.position.set(0, 0.65, dim.halfLength + 12)
      exterior.add(cone)
    }

    const cockpit = new THREE.Group()
    cockpit.visible = false
    const hoodMat = new THREE.MeshStandardMaterial({ color: 0xe6edf2, roughness: 0.3, metalness: 0.22 })
    const dashMat = new THREE.MeshStandardMaterial({ color: 0x222832, roughness: 0.7 })
    const hood = new THREE.Mesh(new THREE.BoxGeometry(1.78, 0.1, 1.3), hoodMat)
    hood.position.set(0, 0.96, 1.56)
    const dash = new THREE.Mesh(new THREE.BoxGeometry(1.76, 0.24, 0.56), dashMat)
    dash.position.set(0, 0.96, 0.86)
    const clusterGlow = new THREE.Mesh(new THREE.BoxGeometry(0.32, 0.08, 0.03), new THREE.MeshBasicMaterial({ color: 0x45d6b8 }))
    clusterGlow.position.set(0.38, 1.1, 0.78)
    const navScreen = new THREE.Mesh(new THREE.BoxGeometry(0.28, 0.16, 0.03), new THREE.MeshBasicMaterial({ color: 0x223b4d }))
    navScreen.position.set(-0.02, 1.11, 0.78)
    for (const ax of [-0.84, 0.84]) {
      const pillar = new THREE.Mesh(new THREE.BoxGeometry(0.055, 0.74, 0.07), dashMat)
      pillar.position.set(ax, 1.48, 0.78)
      pillar.rotation.x = -0.38
      cockpit.add(pillar)
    }

    const wheel = new THREE.Group()
    wheel.position.set(0.38, 1.1, 0.64)
    wheel.rotation.x = 0.26
    const wheelMat = new THREE.MeshStandardMaterial({ color: 0x242a34, roughness: 0.5 })
    const rim = new THREE.Mesh(new THREE.TorusGeometry(0.165, 0.019, 10, 28), wheelMat)
    const spokeH = new THREE.Mesh(new THREE.BoxGeometry(0.3, 0.028, 0.02), wheelMat)
    const spokeV = new THREE.Mesh(new THREE.BoxGeometry(0.032, 0.15, 0.02), wheelMat)
    spokeV.position.y = -0.08
    const topMark = new THREE.Mesh(new THREE.BoxGeometry(0.026, 0.032, 0.026), new THREE.MeshBasicMaterial({ color: 0xe87330 }))
    topMark.position.y = 0.165
    const hub = new THREE.Mesh(new THREE.CylinderGeometry(0.045, 0.045, 0.028, 12), new THREE.MeshStandardMaterial({ color: 0x333c48, metalness: 0.5 }))
    hub.rotation.x = Math.PI / 2
    wheel.add(rim, spokeH, spokeV, topMark, hub)
    cockpit.add(hood, dash, clusterGlow, navScreen, wheel)

    root.add(exterior, cockpit)
    return { root, exterior, cockpit, wheel, brakeMat, placeholder }
  }

  private async mountDriver(controls: THREE.Object3D) {
    const tpl = await this.assets.loadSceneTemplate(`gz-char-${driveSettingsState.character}`)
    if (!tpl || this.disposed) return
    const scooter = this.vehicleKind === 'scooter'
    try {
      // 先让 GPU 准备蒙皮材质，等待期间场景仍可驾驶。卸载后不再创建角色副本。
      await this.renderer.compileAsync(tpl.scene, this.camera, this.scene)
      if (this.disposed) return
      const driver = createDriverRig(tpl, controls, scooter)
      if (scooter && this.riderAvatarGroup) {
        // 先移走头盔再回收占位骑手。异步加载期间的装备切换也要保留。
        if (this.riderHelmetMesh) {
          const helmet = this.riderHelmetMesh
          driver.socket.add(helmet)
          helmet.position.set(0, -0.003, 0.002)
          helmet.scale.setScalar(0.88)
          helmet.visible = this.riderHelmetOn
        }
        this.riderAvatarGroup.removeFromParent()
        this.disposeLocalSubtree(this.riderAvatarGroup)
        this.riderAvatarGroup = null
      }
      this.driver = driver
      this.driverSeat.add(driver.root)
    } catch (error) {
      console.warn('驾驶角色挂点无效，保留原有场景', error)
    }
  }

  private async hydratePlayerAionY() {
    let [tpl, cockpitTpl] = await Promise.all([
      this.assets.loadSceneTemplate(this.playerCarAssetId),
      this.assets.loadSceneTemplate('gz-car-cockpit'),
    ])
    if (!tpl && this.playerCarAssetId !== 'gz-car-aion-y') {
      tpl = await this.assets.loadSceneTemplate('gz-car-aion-y')
    }
    if (this.disposed) return

    // 热替换第一人称精模驾驶舱（保留 SteeringWheel 随转向角平滑转动 + 仪表/车机双屏动态亮显）
    if (cockpitTpl) {
      const cockpitModel = cockpitTpl.scene.clone(true)
      this.speedScreen = instrumentScreen(512, 192, true, 'cluster')
      this.navScreen = instrumentScreen(512, 300, true, 'nav')
      const clusterTex = this.trackTex(this.speedScreen.texture)
      const navTex = this.trackTex(this.navScreen.texture)
      const clusterFace = findNodeByName(cockpitModel, 'ClusterFace')
      if (clusterFace instanceof THREE.Mesh) {
        clusterFace.material = this.trackDerivedMat(new THREE.MeshStandardMaterial({
          map: clusterTex,
          roughness: 0.22,
          emissive: new THREE.Color(0xffffff),
          emissiveMap: clusterTex,
          emissiveIntensity: this.night ? 0.92 : 0.58,
        }))
      }
      const navFace = findNodeByName(cockpitModel, 'NavScreenFace')
      if (navFace instanceof THREE.Mesh) {
        navFace.material = this.trackDerivedMat(new THREE.MeshStandardMaterial({
          map: navTex,
          roughness: 0.24,
          emissive: new THREE.Color(0xffffff),
          emissiveMap: navTex,
          emissiveIntensity: this.night ? 0.88 : 0.52,
        }))
      }
      const wheelNode = findNodeByName(cockpitModel, 'SteeringWheel')
      while (this.cockpitGroup.children.length) {
        const old = this.cockpitGroup.children[0]
        this.cockpitGroup.remove(old)
        this.disposeLocalSubtree(old)
      }
      this.cockpitGroup.add(cockpitModel)
      void this.renderer.compileAsync(cockpitModel, this.camera, this.scene)
      if (wheelNode) {
        this.steeringWheel = wheelNode
        // 方向盘底座是驾驶舱根下的独立节点，车外透过玻璃也需要它。
        const mount = findNodeByName(cockpitModel, 'SteeringMount')
        if (mount && wheelNode.parent === mount) {
          this.driverSeat.add(mount)
        }
        void this.mountDriver(wheelNode)
      }
    }

    if (!tpl) return

    const carModel = tpl.scene.clone(true)
    // 不同车顶高度仅影响车外看到的坐姿，内景共用同一副方向盘和主驾眼点。
    this.driverExteriorOffset = Math.min(0, tpl.dimensions[1] - 1.63)
    const plateTex = this.trackTex(makeSignTexture('#4de08a', '#0c241b', '粤A·D8688', '', 320, 96, '#0c241b', 42))
    plateTex.flipY = false
    const plateMat = this.trackDerivedMat(new THREE.MeshStandardMaterial({
      map: plateTex,
      roughness: 0.42,
      metalness: 0.05,
      emissive: new THREE.Color(0xffffff),
      emissiveMap: plateTex,
      emissiveIntensity: this.night ? 0.32 : 0.04,
    }))

    let sharedBrakeMat: THREE.MeshStandardMaterial | null = null
    carModel.traverse(obj => {
      if (!(obj instanceof THREE.Mesh)) return
      obj.castShadow = !this.night
      obj.receiveShadow = true
      const mat = Array.isArray(obj.material) ? obj.material[0] : obj.material
      if (!(mat instanceof THREE.MeshStandardMaterial)) return
      if (mat.name === 'Tinted car glass' || mat.name === 'TintedCarGlass') {
        const glass = this.trackDerivedMat(mat.clone())
        glass.transparent = true
        glass.opacity = 0.62
        glass.depthWrite = false
        // 三款自有车的窗壳绕序和新版平台车相反，单面绘制避免前后窗叠色。
        glass.side = mat.name === 'Tinted car glass' ? THREE.FrontSide : THREE.BackSide
        obj.material = glass
        obj.castShadow = false
      }
      if (mat.name === 'Tail bar LED' || mat.name === 'TaillightLED') {
        if (!sharedBrakeMat) {
          sharedBrakeMat = this.trackDerivedMat(mat.clone())
        }
        obj.material = sharedBrakeMat
      }
    })
    this.playerBrakeStdMat = sharedBrakeMat

    for (const faceName of ['PlateFrontFace', 'PlateRearFace']) {
      const plateNode = findNodeByName(carModel, faceName)
      if (plateNode instanceof THREE.Mesh) {
        plateNode.material = plateMat
      }
    }

    const nextFrontWheels: THREE.Object3D[] = []
    for (const name of ['Steer.FL', 'Steer.FR']) {
      const node = findNodeByName(carModel, name)
      if (node) nextFrontWheels.push(node)
    }
    const nextAllWheels: THREE.Object3D[] = []
    for (const name of ['Wheel.FL', 'Wheel.FR', 'Wheel.RL', 'Wheel.RR']) {
      const node = findNodeByName(carModel, name)
      if (node) nextAllWheels.push(node)
    }
    if (nextFrontWheels.length) this.frontWheels = nextFrontWheels
    if (nextAllWheels.length) this.allWheels = nextAllWheels

    this.exteriorGroup.add(carModel)
    if (this.playerPlaceholderGroup) {
      this.exteriorGroup.remove(this.playerPlaceholderGroup)
      this.disposeLocalSubtree(this.playerPlaceholderGroup)
      this.playerPlaceholderGroup = null
    }
  }

  /** 构建半写实骑手身形（含可实时显隐切换的亮黄外卖安全头盔，对接方案 B「佩戴头盔」按钮） */
  private buildRiderFigure() {
    const rider = new THREE.Group()
    const jacketMat = new THREE.MeshStandardMaterial({ color: 0x3b434d, roughness: 0.78 })
    const pantsMat = new THREE.MeshStandardMaterial({ color: 0x262d36, roughness: 0.85 })
    const shoeMat = new THREE.MeshStandardMaterial({ color: 0x1d2024, roughness: 0.8 })
    const skinMat = new THREE.MeshStandardMaterial({ color: 0xe6bfa0, roughness: 0.65 })
    const hairMat = new THREE.MeshStandardMaterial({ color: 0x1e1d20, roughness: 0.82 })
    const helmetMat = new THREE.MeshStandardMaterial({ color: 0xf2b632, roughness: 0.34, metalness: 0.08 })
    const visorMat = new THREE.MeshStandardMaterial({ color: 0x1a2630, roughness: 0.12, metalness: 0.45, transparent: true, opacity: 0.72 })

    // 坐姿躯干（座垫中心约 (0, 0.75, -0.17)，略微前倾扶车把）
    const torso = new THREE.Mesh(new THREE.BoxGeometry(0.36, 0.48, 0.22), jacketMat)
    torso.position.set(0, 1.03, -0.14)
    torso.rotation.x = 0.22

    // 双臂前伸握向车把 Grip.L/R (±0.28, 1.02, +0.42)
    for (const sx of [-1, 1]) {
      const arm = new THREE.Mesh(new THREE.BoxGeometry(0.1, 0.11, 0.56), jacketMat)
      arm.position.set(sx * 0.23, 1.07, 0.14)
      arm.rotation.x = 0.22
      arm.rotation.y = -sx * 0.12
      rider.add(arm)

      const thigh = new THREE.Mesh(new THREE.BoxGeometry(0.13, 0.13, 0.36), pantsMat)
      thigh.position.set(sx * 0.12, 0.74, -0.02)
      thigh.rotation.x = 0.25
      const shin = new THREE.Mesh(new THREE.BoxGeometry(0.11, 0.42, 0.12), pantsMat)
      shin.position.set(sx * 0.12, 0.46, 0.13)
      shin.rotation.x = -0.08
      const shoe = new THREE.Mesh(new THREE.BoxGeometry(0.11, 0.08, 0.22), shoeMat)
      shoe.position.set(sx * 0.12, 0.27, 0.17)
      rider.add(thigh, shin, shoe)
    }

    // 头部 + 短发 + 独立亮黄色外卖头盔（随 setRiderHelmet 实时显隐）
    const head = new THREE.Mesh(new THREE.SphereGeometry(0.135, 12, 12), skinMat)
    head.position.set(0, 1.40, -0.06)
    const hair = new THREE.Mesh(new THREE.SphereGeometry(0.14, 12, 10, 0, Math.PI * 2, 0, Math.PI * 0.58), hairMat)
    hair.position.set(0, 1.41, -0.07)

    const helmetGroup = new THREE.Group()
    helmetGroup.position.set(0, 1.41, -0.06)
    const shell = new THREE.Mesh(new THREE.SphereGeometry(0.168, 14, 12, 0, Math.PI * 2, 0, Math.PI * 0.68), helmetMat)
    const rim = new THREE.Mesh(new THREE.TorusGeometry(0.158, 0.014, 8, 20), hairMat)
    rim.rotation.x = Math.PI / 2
    rim.position.y = -0.04
    const visor = new THREE.Mesh(new THREE.CylinderGeometry(0.172, 0.172, 0.085, 14, 1, true, -Math.PI * 0.32, Math.PI * 0.64), visorMat)
    visor.position.set(0, -0.015, 0.006)
    helmetGroup.add(shell, rim, visor)
    helmetGroup.visible = this.riderHelmetOn

    rider.add(torso, head, hair, helmetGroup)
    rider.traverse(obj => {
      if (obj instanceof THREE.Mesh) {
        obj.castShadow = !this.night
        obj.receiveShadow = true
      }
    })
    return { rider, helmetGroup }
  }

  /** 外卖九号基础款电动车（首帧轻量占位 + 异步热替换轻量化 gz-scooter-02 GLB） */
  private buildPlayerScooter() {
    const root = new THREE.Group()
    const exterior = new THREE.Group()
    const placeholder = new THREE.Group()

    const bodyMat = new THREE.MeshStandardMaterial({ color: 0x35373c, roughness: 0.42, metalness: 0.32 })
    const boxMat = new THREE.MeshStandardMaterial({ color: 0xf2b632, roughness: 0.72 })
    const tireMat = new THREE.MeshLambertMaterial({ color: 0x1a1c20 })
    const brakeMat = new THREE.MeshBasicMaterial({ color: 0xd93025 })

    const deck = new THREE.Mesh(new THREE.BoxGeometry(0.44, 0.24, 1.32), bodyMat)
    deck.position.set(0, 0.34, 0.0)
    const frontShield = new THREE.Mesh(new THREE.BoxGeometry(0.46, 0.74, 0.26), bodyMat)
    frontShield.position.set(0, 0.72, 0.48)
    frontShield.rotation.x = -0.18
    const seat = new THREE.Mesh(new THREE.BoxGeometry(0.36, 0.16, 0.62), new THREE.MeshStandardMaterial({ color: 0x242326, roughness: 0.6 }))
    seat.position.set(0, 0.72, -0.18)
    const cargo = new THREE.Mesh(new THREE.BoxGeometry(0.50, 0.38, 0.46), boxMat)
    cargo.position.set(0, 0.92, -0.74)
    const tail = new THREE.Mesh(new THREE.BoxGeometry(0.18, 0.06, 0.05), brakeMat)
    tail.position.set(0, 0.64, -0.88)

    const steerGroup = new THREE.Group()
    steerGroup.position.set(0, 0.92, 0.44)
    const bar = new THREE.Mesh(new THREE.BoxGeometry(0.68, 0.04, 0.04), bodyMat)
    bar.position.set(0, 0.12, -0.02)
    steerGroup.add(bar)
    this.frontWheels.push(steerGroup)

    const wheelGeo = new THREE.CylinderGeometry(0.23, 0.23, 0.11, 14)
    wheelGeo.rotateZ(Math.PI / 2)
    for (const wz of [0.63, -0.63]) {
      const w = new THREE.Mesh(wheelGeo, tireMat)
      w.position.set(0, 0.23, wz)
      placeholder.add(w)
      this.allWheels.push(w)
    }

    placeholder.add(deck, frontShield, seat, cargo, tail, steerGroup)
    placeholder.traverse(obj => {
      if (obj instanceof THREE.Mesh) {
        obj.castShadow = !this.night
        obj.receiveShadow = true
      }
    })
    exterior.add(placeholder)

    const { rider, helmetGroup } = this.buildRiderFigure()
    this.riderAvatarGroup = rider
    this.riderHelmetMesh = helmetGroup
    exterior.add(rider)

    if (this.night) {
      const cone = new THREE.Mesh(
        new THREE.ConeGeometry(2.8, 16, 14, 1, true),
        new THREE.MeshBasicMaterial({ color: 0xfff3cf, transparent: true, opacity: 0.1, side: THREE.DoubleSide, depthWrite: false }),
      )
      cone.rotation.x = -Math.PI / 2
      cone.position.set(0, 0.75, 8.6)
      exterior.add(cone)
    }

    const cockpit = new THREE.Group()
    cockpit.visible = false
    const wheel = new THREE.Group()
    root.add(exterior, cockpit)
    return { root, exterior, cockpit, wheel, brakeMat, placeholder }
  }

  private async hydratePlayerScooter() {
    const targetScooterId = this.playerCarAssetId.startsWith('gz-scooter-') ? this.playerCarAssetId : 'gz-scooter-02'
    let [tpl, helmetTpl] = await Promise.all([
      this.assets.loadSceneTemplate(targetScooterId),
      this.assets.loadSceneTemplate('gz-helmet-rider'),
    ])
    if (!tpl && targetScooterId !== 'gz-scooter-02') {
      tpl = await this.assets.loadSceneTemplate('gz-scooter-02')
    }
    if (this.disposed) return

    if (helmetTpl && this.riderHelmetMesh) {
      const helmetModel = helmetTpl.scene.clone(true)
      helmetModel.scale.setScalar(1.16)
      // HeadFitAnchor 在 Blender Z=0.156m，将头盔内腔中心对齐骑手头心
      helmetModel.position.set(0, -0.152, 0.008)
      helmetModel.traverse(obj => {
        if (obj instanceof THREE.Mesh) {
          // 27cm 头盔高面数（16k 面），关闭单独阴影投射以节省 12 次 Shadow Pass Draw Call（骑手躯干与车体保留阴影）
          obj.castShadow = false
          obj.receiveShadow = true
        }
      })
      while (this.riderHelmetMesh.children.length) {
        const old = this.riderHelmetMesh.children[0]
        this.riderHelmetMesh.remove(old)
        this.disposeLocalSubtree(old)
      }
      this.riderHelmetMesh.add(helmetModel)
      this.riderHelmetMesh.visible = this.riderHelmetOn
    }

    if (!tpl) return
    const scooterModel = tpl.scene.clone(true)
    let sharedBrakeMat: THREE.MeshStandardMaterial | null = null
    scooterModel.traverse(obj => {
      if (!(obj instanceof THREE.Mesh)) return
      obj.castShadow = !this.night
      obj.receiveShadow = true
      const mat = Array.isArray(obj.material) ? obj.material[0] : obj.material
      if (mat instanceof THREE.MeshStandardMaterial && mat.name === 'Stop lens') {
        if (!sharedBrakeMat) {
          sharedBrakeMat = this.trackDerivedMat(mat.clone())
        }
        obj.material = sharedBrakeMat
      }
    })
    this.playerBrakeStdMat = sharedBrakeMat

    const steerNode = findNodeByName(scooterModel, 'Steering')
    const frontWheel = findNodeByName(scooterModel, 'FrontWheel')
    const rearWheel = findNodeByName(scooterModel, 'RearWheel')
    const standNode = findNodeByName(scooterModel, 'Stand')

    if (steerNode) {
      this.frontWheels = [steerNode]
      // 三款仪表面已合批到车把网格，按对应 Blender 脚本的 LCD 中心、尺寸和倾角贴屏。
      const lcd = {
        'gz-scooter-02': [0.127, 0.072, 1.039, 0.426, 0.66],
        'gz-scooter-03': [0.180, 0.090, 1.055, 0.430, 0.62],
        'gz-scooter-04': [0.144, 0.076, 1.052, 0.426, 0.62],
      }[tpl.id]
      if (lcd) {
        const [width, height, y, z, tilt] = lcd
        this.speedScreen = instrumentScreen(192, 96, false)
        const material = new THREE.MeshBasicMaterial({ map: this.trackTex(this.speedScreen.texture), toneMapped: false })
        this.scooterDisplay = new THREE.Mesh(new THREE.PlaneGeometry(width, height), material)
        this.scooterDisplay.rotation.set(tilt, Math.PI, 0)
        this.scooterDisplay.position.set(0, y + 0.008, z - 0.011).sub(steerNode.position)
        steerNode.add(this.scooterDisplay)
      }
    }
    const nextWheels: THREE.Object3D[] = []
    if (frontWheel) nextWheels.push(frontWheel)
    if (rearWheel) nextWheels.push(rearWheel)
    if (nextWheels.length) this.allWheels = nextWheels
    this.scooterStandNode = standNode

    this.exteriorGroup.add(scooterModel)
    void this.mountDriver(scooterModel)
    if (this.playerPlaceholderGroup) {
      this.exteriorGroup.remove(this.playerPlaceholderGroup)
      this.disposeLocalSubtree(this.playerPlaceholderGroup)
      this.playerPlaceholderGroup = null
    }
  }

  /** 实时切换外卖骑手 3D 安全头盔显隐（联动方案 B「佩戴头盔」按钮） */
  setRiderHelmet(helmetOn: boolean) {
    this.riderHelmetOn = helmetOn
    if (this.riderHelmetMesh) {
      this.riderHelmetMesh.visible = helmetOn
    }
  }

  private npcCarKindFor(visual: DynamicEntity['visual']): NpcCarKind | null {
    if (visual === 'sedan' || visual === 'coupe') return 'sedan'
    if (visual === 'suv') return 'suv'
    if (visual === 'truck') return 'truck'
    return null
  }

  private hashEntityId(id: string): number {
    let h = 0
    for (let i = 0; i < id.length; i++) {
      h = ((h << 5) - h + id.charCodeAt(i)) | 0
    }
    return Math.abs(h)
  }

  /** 按实体类型与确定性哈希挑选广州街头多品牌车模（覆盖广州纯电公交车/巡游出租车/比亚迪/特斯拉/BBA/豪华SUV/微面与通用款） */
  private resolveNpcCarTemplate(entity: DynamicEntity): LoadedSceneTemplate | undefined {
    const candidates: readonly string[] = entity.visual === 'bus'
      ? ['gz-npc-bus-gz', 'gz-npc-truck']
      : entity.visual === 'truck'
        ? ['gz-npc-car-van', 'gz-npc-truck']
        : entity.visual === 'suv'
          ? ['gz-npc-car-suv-luxury', 'gz-npc-suv']
          : entity.visual === 'coupe'
            ? ['gz-npc-car-tesla', 'gz-npc-car-bba', 'gz-npc-sedan']
            : ['gz-npc-car-byd', 'gz-npc-car-gztaxi', 'gz-npc-car-tesla', 'gz-npc-car-bba', 'gz-npc-sedan']
    const available = candidates
      .map(id => this.npcBrandTemplates.get(id))
      .filter((t): t is LoadedSceneTemplate => !!t)
    if (available.length > 0) {
      return available[this.hashEntityId(entity.id) % available.length]
    }
    const kind = this.npcCarKindFor(entity.visual)
    return kind ? this.npcCarTemplates.get(kind) : undefined
  }

  private buildNpcCarGlb(entity: DynamicEntity, tpl: LoadedSceneTemplate): THREE.Group {
    const model = tpl.scene.clone(true)
    if (entity.visual === 'coupe' && tpl.id === 'gz-npc-sedan') {
      model.scale.set(1.02, 0.92, 1.01)
    }
    const keepSignaturePaint = NPC_BRAND_KEEP_PAINT.has(tpl.id)
    let paintMat: THREE.MeshStandardMaterial | null = null
    model.traverse(obj => {
      if (!(obj instanceof THREE.Mesh)) return
      obj.castShadow = !this.night
      obj.receiveShadow = true
      const mat = Array.isArray(obj.material) ? obj.material[0] : obj.material
      if (!keepSignaturePaint && mat instanceof THREE.MeshStandardMaterial && mat.name === 'BodyPaint') {
        if (!paintMat) {
          paintMat = this.trackDerivedMat(mat.clone())
          paintMat.color.setHex(entity.color)
        }
        obj.material = paintMat
      }
    })
    return model
  }

  private buildClonedPropGlb(tpl: LoadedSceneTemplate): THREE.Group {
    const model = tpl.scene.clone(true)
    model.traverse(obj => {
      if (obj instanceof THREE.Mesh) {
        obj.castShadow = !this.night
        obj.receiveShadow = true
      }
    })
    return model
  }

  private buildPedestrianGlb(entity: DynamicEntity, tpl: LoadedSceneTemplate): {
    model: THREE.Group
    leftLeg?: THREE.Object3D
    rightLeg?: THREE.Object3D
    leftArm?: THREE.Object3D
    rightArm?: THREE.Object3D
  } {
    const model = tpl.scene.clone(true)
    let topMat: THREE.MeshStandardMaterial | null = null
    model.traverse(obj => {
      if (!(obj instanceof THREE.Mesh)) return
      obj.castShadow = !this.night
      obj.receiveShadow = true
      const mat = Array.isArray(obj.material) ? obj.material[0] : obj.material
      if (mat instanceof THREE.MeshStandardMaterial && mat.name === 'TopCloth') {
        if (!topMat) {
          topMat = this.trackDerivedMat(mat.clone())
          topMat.color.setHex(entity.color)
        }
        obj.material = topMat
      }
    })
    return {
      model,
      leftLeg: findNodeByName(model, 'Leg.L') ?? undefined,
      rightLeg: findNodeByName(model, 'Leg.R') ?? undefined,
      leftArm: findNodeByName(model, 'Arm.L') ?? undefined,
      rightArm: findNodeByName(model, 'Arm.R') ?? undefined,
    }
  }

  /** 用零原点水马（gz-prop-water-barrier）与 4 只锥桶（gz-prop-traffic-cone）拼装真实尺寸施工路障 */
  private buildRoadworkGlb(entity: DynamicEntity): THREE.Group | null {
    if (!this.roadworkBarrierTemplate && !this.roadworkConeTemplate) return null
    const grp = new THREE.Group()
    if (this.roadworkBarrierTemplate) {
      for (const bx of [-0.78, 0.78]) {
        const barrier = this.buildClonedPropGlb(this.roadworkBarrierTemplate)
        barrier.position.set(bx, 0, 0)
        grp.add(barrier)
      }
    }
    if (this.roadworkConeTemplate) {
      for (const cx of [-entity.halfWidth * 0.72, entity.halfWidth * 0.72]) {
        for (const cz of [-1.2, 1.2]) {
          const cone = this.buildClonedPropGlb(this.roadworkConeTemplate)
          cone.position.set(cx, 0, cz)
          grp.add(cone)
        }
      }
    }
    return grp
  }

  private buildEbikeGlb(entity: DynamicEntity, tpl: LoadedSceneTemplate): {
    model: THREE.Group
    wheelFront?: THREE.Object3D
    wheelRear?: THREE.Object3D
  } {
    const model = tpl.scene.clone(true)
    let topMat: THREE.MeshStandardMaterial | null = null
    model.traverse(obj => {
      if (!(obj instanceof THREE.Mesh)) return
      obj.castShadow = !this.night
      obj.receiveShadow = true
      const mat = Array.isArray(obj.material) ? obj.material[0] : obj.material
      if (mat instanceof THREE.MeshStandardMaterial && mat.name === 'TopCloth') {
        if (!topMat) {
          topMat = this.trackDerivedMat(mat.clone())
          topMat.color.setHex(entity.color)
        }
        obj.material = topMat
      }
    })
    return {
      model,
      wheelFront: findNodeByName(model, 'Wheel.F') ?? undefined,
      wheelRear: findNodeByName(model, 'Wheel.R') ?? undefined,
    }
  }

  private async hydrateNpcCars() {
    const [ebikeTpl, riderTpl, barrierTpl, coneTpl, ped1, ped2, ped3, ped4, ped5, ped6] = await Promise.all([
      this.assets.loadSceneTemplate('gz-npc-ebike-rider'),
      this.assets.loadSceneTemplate('gz-npc-rider-delivery'),
      this.assets.loadSceneTemplate('gz-prop-water-barrier'),
      this.assets.loadSceneTemplate('gz-prop-traffic-cone'),
      this.assets.loadSceneTemplate('gz-npc-ped-01'),
      this.assets.loadSceneTemplate('gz-npc-ped-02'),
      this.assets.loadSceneTemplate('gz-npc-ped-03'),
      this.assets.loadSceneTemplate('gz-npc-ped-04'),
      this.assets.loadSceneTemplate('gz-npc-ped-05'),
      this.assets.loadSceneTemplate('gz-npc-ped-06'),
      ...NPC_BRAND_POOL_IDS.map(async id => {
        const tpl = await this.assets.loadSceneTemplate(id)
        if (this.disposed || !tpl) return
        this.npcBrandTemplates.set(id, tpl)
        if (id === NPC_CAR_ASSET_ID.sedan) this.npcCarTemplates.set('sedan', tpl)
        else if (id === NPC_CAR_ASSET_ID.suv) this.npcCarTemplates.set('suv', tpl)
        else if (id === NPC_CAR_ASSET_ID.truck) this.npcCarTemplates.set('truck', tpl)
      }),
    ])
    if (this.disposed) return
    if (ebikeTpl) this.ebikeTemplate = ebikeTpl
    if (riderTpl) this.riderDeliveryTemplate = riderTpl
    if (barrierTpl) this.roadworkBarrierTemplate = barrierTpl
    if (coneTpl) this.roadworkConeTemplate = coneTpl
    if (ped5) this.npcRainPedTemplate = ped5
    this.npcPedTemplates = [ped1, ped2, ped3, ped4, ped6].filter((t): t is LoadedSceneTemplate => !!t)

    for (const entry of this.dynamicMeshes) {
      if (entry.hydrated || !entry.bodyHolder) continue
      if (entry.entity.visual === 'pedestrian') {
        if (this.npcPedTemplates.length === 0) continue
        const hash = this.hashEntityId(entry.entity.id)
        const pedTpl = (this.weather === 'rain' && this.npcRainPedTemplate && hash % 2 === 0)
          ? this.npcRainPedTemplate
          : this.npcPedTemplates[hash % this.npcPedTemplates.length]
        const built = this.buildPedestrianGlb(entry.entity, pedTpl)
        while (entry.bodyHolder.children.length) {
          const old = entry.bodyHolder.children[0]
          entry.bodyHolder.remove(old)
          this.disposeLocalSubtree(old)
        }
        entry.bodyHolder.add(built.model)
        entry.leftLeg = built.leftLeg
        entry.rightLeg = built.rightLeg
        entry.leftArm = built.leftArm
        entry.rightArm = built.rightArm
        entry.hydrated = true
        continue
      }
      if (entry.entity.visual === 'ebike') {
        const useTpl = (entry.entity.label === '外卖骑手' && this.riderDeliveryTemplate)
          ? this.riderDeliveryTemplate
          : this.ebikeTemplate
        if (!useTpl) continue
        const built = this.buildEbikeGlb(entry.entity, useTpl)
        while (entry.bodyHolder.children.length) {
          const old = entry.bodyHolder.children[0]
          entry.bodyHolder.remove(old)
          this.disposeLocalSubtree(old)
        }
        entry.bodyHolder.add(built.model)
        entry.wheelFront = built.wheelFront
        entry.wheelRear = built.wheelRear
        entry.hydrated = true
        continue
      }
      let replacement: THREE.Group | null = null
      if (entry.entity.visual === 'roadwork') {
        replacement = this.buildRoadworkGlb(entry.entity)
      } else {
        const carTpl = this.resolveNpcCarTemplate(entry.entity)
        if (carTpl) replacement = this.buildNpcCarGlb(entry.entity, carTpl)
      }
      if (!replacement) continue
      while (entry.bodyHolder.children.length) {
        const old = entry.bodyHolder.children[0]
        entry.bodyHolder.remove(old)
        this.disposeLocalSubtree(old)
      }
      entry.bodyHolder.add(replacement)
      entry.hydrated = true
    }
  }

  syncDynamicEntities(entities: readonly DynamicEntity[]) {
    // 路况事件只增删少量实体。按对象身份复用其余车流，重新生成的同名实体仍会换成新模型。
    const remaining = new Map(this.dynamicMeshes.map(entry => [entry.entity, entry]))
    this.dynamicMeshes = entities.map(entity => {
      const entry = remaining.get(entity)
      if (entry) {
        remaining.delete(entity)
        return entry
      }
      const built = this.buildDynamicMesh(entity)
      this.dynamicGroup.add(built.group)
      return { entity, ...built }
    })
    for (const entry of remaining.values()) {
      this.dynamicGroup.remove(entry.group)
      this.disposeLocalSubtree(entry.group)
    }
  }

  private buildDynamicMesh(entity: DynamicEntity): {
    group: THREE.Group
    bodyHolder?: THREE.Group
    hazardMats: THREE.MeshBasicMaterial[]
    leftLeg?: THREE.Object3D
    rightLeg?: THREE.Object3D
    leftArm?: THREE.Object3D
    rightArm?: THREE.Object3D
    wheelFront?: THREE.Object3D
    wheelRear?: THREE.Object3D
    hydrated?: boolean
  } {
    const g = new THREE.Group()
    const hazardMats: THREE.MeshBasicMaterial[] = []

    if (entity.visual === 'pedestrian') {
      const bodyHolder = new THREE.Group()
      g.add(bodyHolder)
      if (this.npcPedTemplates.length > 0) {
        const hash = this.hashEntityId(entity.id)
        const pedTpl = (this.weather === 'rain' && this.npcRainPedTemplate && hash % 2 === 0)
          ? this.npcRainPedTemplate
          : this.npcPedTemplates[hash % this.npcPedTemplates.length]
        const built = this.buildPedestrianGlb(entity, pedTpl)
        bodyHolder.add(built.model)
        return {
          group: g,
          bodyHolder,
          hazardMats,
          leftLeg: built.leftLeg,
          rightLeg: built.rightLeg,
          leftArm: built.leftArm,
          rightArm: built.rightArm,
          hydrated: true,
        }
      }
      const head = new THREE.Mesh(new THREE.SphereGeometry(0.18, 10, 10), new THREE.MeshLambertMaterial({ color: 0xf2c5a0 }))
      head.position.y = 1.54
      const hair = new THREE.Mesh(new THREE.SphereGeometry(0.185, 10, 8, 0, Math.PI * 2, 0, Math.PI * 0.55), new THREE.MeshLambertMaterial({ color: 0x222026 }))
      hair.position.y = 1.56
      const torso = new THREE.Mesh(new THREE.BoxGeometry(0.42, 0.58, 0.24), new THREE.MeshLambertMaterial({ color: entity.color }))
      torso.position.y = 1.06
      const legMat = new THREE.MeshLambertMaterial({ color: 0x2b3440 })
      const legGeo = new THREE.BoxGeometry(0.14, 0.72, 0.16)
      legGeo.translate(0, -0.36, 0)
      const leftLeg = new THREE.Mesh(legGeo, legMat)
      leftLeg.position.set(0.11, 0.76, 0)
      const rightLeg = new THREE.Mesh(legGeo, legMat)
      rightLeg.position.set(-0.11, 0.76, 0)
      bodyHolder.add(head, hair, torso, leftLeg, rightLeg)
      return { group: g, bodyHolder, hazardMats, leftLeg, rightLeg, hydrated: false }
    }

    if (entity.visual === 'puddle') {
      const water = new THREE.Mesh(
        new THREE.PlaneGeometry(entity.halfWidth * 2.25, entity.halfLength * 2.25),
        new THREE.MeshStandardMaterial({
          map: this.puddleTex,
          color: 0x5c96ab,
          roughness: 0.08,
          metalness: 0.62,
          transparent: true,
          opacity: 0.86,
          depthWrite: false,
        }),
      )
      water.rotation.x = -Math.PI / 2
      water.position.y = 0.045
      g.add(water)
      return { group: g, hazardMats }
    }

    if (entity.visual === 'roadwork') {
      const bodyHolder = new THREE.Group()
      g.add(bodyHolder)
      const builtRoadwork = this.buildRoadworkGlb(entity)
      if (builtRoadwork) {
        bodyHolder.add(builtRoadwork)
        return { group: g, bodyHolder, hazardMats, hydrated: true }
      }
      const bar = new THREE.Mesh(new THREE.BoxGeometry(entity.halfWidth * 1.88, 0.96, 0.72), new THREE.MeshLambertMaterial({ color: 0xebad28 }))
      bar.position.y = 0.48
      const stripe = new THREE.Mesh(new THREE.BoxGeometry(entity.halfWidth * 1.9, 0.24, 0.76), new THREE.MeshBasicMaterial({ color: 0x222a32 }))
      stripe.position.y = 0.62
      bodyHolder.add(bar, stripe)
      const coneGeo = new THREE.ConeGeometry(0.3, 0.86, 8)
      const coneMat = new THREE.MeshLambertMaterial({ color: 0xe3562d })
      for (const cx of [-entity.halfWidth * 0.72, entity.halfWidth * 0.72]) {
        for (const cz of [-1.2, 1.2]) {
          const cone = new THREE.Mesh(coneGeo, coneMat)
          cone.position.set(cx, 0.43, cz)
          bodyHolder.add(cone)
        }
      }
      return { group: g, bodyHolder, hazardMats, hydrated: false }
    }

    if (entity.visual === 'ebike') {
      const bodyHolder = new THREE.Group()
      g.add(bodyHolder)
      const useTpl = (entity.label === '外卖骑手' && this.riderDeliveryTemplate)
        ? this.riderDeliveryTemplate
        : this.ebikeTemplate
      if (useTpl) {
        const built = this.buildEbikeGlb(entity, useTpl)
        bodyHolder.add(built.model)
        return {
          group: g,
          bodyHolder,
          hazardMats,
          wheelFront: built.wheelFront,
          wheelRear: built.wheelRear,
          hydrated: true,
        }
      }
      const bike = new THREE.Mesh(new THREE.BoxGeometry(0.7, 0.7, 1.9), new THREE.MeshStandardMaterial({ color: entity.color, roughness: 0.42 }))
      bike.position.y = 0.44
      const rider = new THREE.Mesh(new THREE.BoxGeometry(0.54, 0.68, 0.46), new THREE.MeshLambertMaterial({ color: 0x2f495e }))
      rider.position.set(0, 1.04, -0.1)
      const helmet = new THREE.Mesh(new THREE.SphereGeometry(0.23, 10, 10), new THREE.MeshBasicMaterial({ color: 0xf2b632 }))
      helmet.position.set(0, 1.52, -0.05)
      bodyHolder.add(bike, rider, helmet)
      return { group: g, bodyHolder, hazardMats, hydrated: false }
    }

    const bodyHolder = new THREE.Group()
    g.add(bodyHolder)

    if (entity.hazardLights) {
      const hMat = new THREE.MeshBasicMaterial({ color: 0xffa62b })
      hazardMats.push(hMat)
      for (const sx of [-entity.halfWidth * 0.75, entity.halfWidth * 0.75]) {
        for (const sz of [-entity.halfLength - 0.03, entity.halfLength + 0.03]) {
          const blink = new THREE.Mesh(new THREE.BoxGeometry(0.22, 0.13, 0.08), hMat)
          blink.position.set(sx, 0.68, sz)
          g.add(blink)
        }
      }
    }

    const cachedTpl = this.resolveNpcCarTemplate(entity)
    if (cachedTpl) {
      bodyHolder.add(this.buildNpcCarGlb(entity, cachedTpl))
      return { group: g, bodyHolder, hazardMats, hydrated: true }
    }

    const bodyMat = new THREE.MeshStandardMaterial({ color: entity.color, roughness: 0.34, metalness: 0.35 })
    const glassMat = new THREE.MeshStandardMaterial({ color: 0x263847, roughness: 0.18, metalness: 0.5 })
    const tireMat = new THREE.MeshLambertMaterial({ color: 0x1b2026 })
    const tireGeo = new THREE.CylinderGeometry(0.34, 0.34, 0.26, 10)
    tireGeo.rotateZ(Math.PI / 2)

    if (entity.visual === 'bus') {
      const busBody = new THREE.Mesh(
        new THREE.BoxGeometry(entity.halfWidth * 1.9, 2.55, entity.halfLength * 1.96),
        new THREE.MeshStandardMaterial({ color: 0x7fd2bc, roughness: 0.4 }),
      )
      busBody.position.set(0, 1.56, 0)
      bodyHolder.add(busBody)
    } else if (entity.visual === 'truck') {
      const cargo = new THREE.Mesh(new THREE.BoxGeometry(entity.halfWidth * 1.92, 1.82, entity.halfLength * 1.32), new THREE.MeshStandardMaterial({ color: 0xe5e0d4, roughness: 0.65 }))
      cargo.position.set(0, 1.34, -0.82)
      const cab = new THREE.Mesh(new THREE.BoxGeometry(entity.halfWidth * 1.82, 1.48, entity.halfLength * 0.56), bodyMat)
      cab.position.set(0, 1.08, entity.halfLength * 0.62)
      bodyHolder.add(cargo, cab)
    } else {
      const bodyH = entity.visual === 'coupe' ? 0.54 : 0.66
      const body = new THREE.Mesh(new THREE.BoxGeometry(entity.halfWidth * 1.94, bodyH, entity.halfLength * 1.96), bodyMat)
      body.position.y = 0.32 + bodyH / 2
      const topH = entity.visual === 'suv' ? 0.68 : entity.visual === 'coupe' ? 0.44 : 0.52
      const top = new THREE.Mesh(new THREE.BoxGeometry(entity.halfWidth * 1.62, topH, entity.halfLength * 1.06), glassMat)
      top.position.set(0, 0.32 + bodyH + topH / 2 - 0.04, -0.1)
      bodyHolder.add(body, top)
    }

    for (const [wx, wz] of [
      [-entity.halfWidth * 0.92, entity.halfLength * 0.62],
      [entity.halfWidth * 0.92, entity.halfLength * 0.62],
      [-entity.halfWidth * 0.92, -entity.halfLength * 0.62],
      [entity.halfWidth * 0.92, -entity.halfLength * 0.62],
    ]) {
      const w = new THREE.Mesh(tireGeo, tireMat)
      w.position.set(wx, 0.34, wz)
      bodyHolder.add(w)
    }

    if (entity.category === 'traffic') {
      const tail = new THREE.Mesh(new THREE.BoxGeometry(entity.halfWidth * 1.65, 0.12, 0.08), new THREE.MeshBasicMaterial({ color: 0xe33b2e }))
      tail.position.set(0, 0.72, -entity.halfLength - 0.02)
      const head = new THREE.Mesh(new THREE.BoxGeometry(entity.halfWidth * 1.55, 0.12, 0.08), new THREE.MeshBasicMaterial({ color: 0xfff5d8 }))
      head.position.set(0, 0.7, entity.halfLength + 0.02)
      bodyHolder.add(tail, head)
    }

    if (!this.night) {
      bodyHolder.traverse(obj => {
        if (obj instanceof THREE.Mesh) {
          obj.castShadow = true
          obj.receiveShadow = true
        }
      })
    }

    return { group: g, bodyHolder, hazardMats, hydrated: false }
  }

  resize(width: number, height: number) {
    if (!width || !height) return
    this.viewportWidth = width
    this.viewportHeight = height
    // 仅限制大屏 3D 缓冲，HUD 和乘客标记继续使用原始 CSS 尺寸。
    const budget = this.reducedLoad ? 1600 * 900 : TAXI_RENDER_PIXELS
    const ratio = Math.min(window.devicePixelRatio || 1, 2, Math.sqrt(budget / (width * height)))
    this.renderer.setDrawingBufferSize(width, height, ratio)
    this.camera.aspect = width / height
    this.camera.updateProjectionMatrix()
  }

  private updateRenderBudget(dt: number) {
    // 按连续两秒的平均值判定，忽略暂停。升档需要更久，避免临界帧率时反复重建绘图缓冲。
    if (dt <= 0 || dt > 0.1) return
    this.frameWindow += dt
    this.frameCount++
    if (this.frameWindow < 2) return
    const fps = this.frameCount / this.frameWindow
    this.frameWindow = this.frameCount = 0
    this.smoothWindows = fps > 54 ? this.smoothWindows + 1 : 0
    if (this.reducedLoad ? this.smoothWindows < 4 : fps >= 34) return
    this.reducedLoad = !this.reducedLoad
    this.smoothWindows = 0
    this.lastChunkKey = ''
    this.lastLodX = Infinity
    this.resize(this.viewportWidth, this.viewportHeight)
  }

  render(engine: DriveEngine3D, mode: CameraMode, braking: boolean, showHitbox: boolean, dt: number) {
    const s = engine.state
    this.updateRenderBudget(dt)
    this.updateActiveChunks(s.x, s.z)
    this.updateTaxiBuildings(s.x, s.z)

    // 阴影锥跟随玩家按 4m 网格量化移动，避免行驶时建筑与车身阴影边缘高频抖动。
    if (this.sunLight.castShadow) {
      const qx = Math.round(s.x / 4) * 4
      const qz = Math.round(s.z / 4) * 4
      // 阴影贴图与光源一起刷新，避免贴图重用期间光源先移动而导致整片阴影错位。
      this.shadowAge += dt
      const shadowInterval = this.reducedLoad ? 1 / 10 : 1 / 30
      if (this.shadowAge >= shadowInterval || this.lastMode !== mode || this.sunLight.target.position.x !== qx || this.sunLight.target.position.z !== qz) {
        this.sunLight.target.position.set(qx, 0, qz)
        this.sunLight.position.set(qx + this.sunOffset.x, this.sunOffset.y, qz + this.sunOffset.z)
        this.sunLight.shadow.needsUpdate = true
        this.shadowAge = 0
      }
    }

    this.playerGroup.position.set(s.x, s.y, s.z)
    const leanRoll = this.vehicleKind === 'scooter'
      ? -s.steerAngle * Math.min(1, Math.abs(s.speed) / 10) * 0.26
      : 0
    this.playerGroup.rotation.set(-s.pitch, s.yaw, leanRoll, 'YXZ')
    if (this.vehicleKind === 'scooter') {
      this.exteriorGroup.visible = true
      this.cockpitGroup.visible = false
      if (this.riderAvatarGroup) {
        this.riderAvatarGroup.visible = mode !== 'first'
      }
      if (this.scooterStandNode) {
        const targetFold = Math.abs(s.speed) > 0.35 ? 1.32 : 0
        this.scooterStandNode.rotation.x += (targetFold - this.scooterStandNode.rotation.x) * Math.min(1, dt * 10)
      }
    } else {
      this.exteriorGroup.visible = mode !== 'first'
      this.cockpitGroup.visible = mode === 'first'
    }
    this.brakeLightMat.color.setHex(braking ? 0xff2a1c : 0xc92820)
    if (this.playerBrakeStdMat) {
      this.playerBrakeStdMat.emissive.setHex(braking ? 0xff2a1c : 0xd42220)
      this.playerBrakeStdMat.emissiveIntensity = braking ? 3.2 : (this.night ? 1.8 : 1.1)
    }
    for (const fw of this.frontWheels) fw.rotation.y = s.steerAngle
    for (const w of this.allWheels) w.rotation.x = s.wheelSpin
    const first = mode === 'first'
    this.driverSeat.visible = mode !== 'top'
    this.driverSeat.position.y = first ? 0 : this.driverExteriorOffset
    if (this.scooterDisplay) this.scooterDisplay.visible = first
    this.screenAge += dt
    if (first && this.speedScreen && (this.lastMode !== mode || this.screenAge >= 0.1)) {
      this.screenAge = 0
      if (this.navScreen) {
        const distM = engine.distanceToTarget
        const distText = !engine.hasActiveTarget ? '' : distM >= 1000 ? `${(distM / 1000).toFixed(1)}km` : `${distM}m`
        this.speedScreen.draw(`${engine.speedKmh}`, `${engine.gear}`, {
          speedKmh: engine.speedKmh,
          // 显示整百分比，细微耗电不应使缓存失效并反复上传整张仪表纹理。
          batteryPct: Math.round(s.batteryPct),
          gear: engine.gear,
        })
        this.navScreen.draw(
          engine.hasActiveTarget ? engine.order.destinationName : engine.districtName,
          engine.roadName,
          { distText },
        )
      } else {
        this.speedScreen.draw(String(engine.speedKmh), 'km/h')
      }
    }
    // 单次握持不换手，限制视觉转角，避免双臂交叉。前轮转向仍按物理值更新。
    this.steeringWheel.rotation.z = -s.steerAngle * 1.45
    if (this.driverSeat.visible) this.driver?.update(first, s.steerAngle)

    const hazardOn = Math.floor(s.elapsed * 2.4) % 2 === 0
    const scammerUpgraded = this.taxiVisuals.hasScammerGlb()
    for (const item of this.dynamicMeshes) {
      const e = item.entity
      if (scammerUpgraded && e.scripted === 'scam_ped') {
        item.group.visible = false
        continue
      }
      // 限制远处普通行人的材质提交，事件角色与车流保留原视距。碰撞和行人模拟独立运行。
      const range = e.scripted ? 680 : e.visual === 'pedestrian' ? (this.reducedLoad ? 125 : 220) : (this.reducedLoad ? 260 : 680)
      const visible = (e.x - s.x) ** 2 + (e.z - s.z) ** 2 <= range ** 2
      item.group.visible = visible
      if (!visible) continue
      item.group.position.set(e.x, e.y, e.z)
      item.group.rotation.set(-e.pitch, e.yaw, 0, 'YXZ')
      for (const hm of item.hazardMats) hm.color.setHex(hazardOn ? 0xffae2b : 0x452b10)
      if (item.leftLeg && item.rightLeg) {
        const swing = e.speed > 0.2 ? Math.sin(e.walkPhase ?? 0) * 0.52 : 0
        item.leftLeg.rotation.x = swing
        item.rightLeg.rotation.x = -swing
        if (item.leftArm && item.rightArm) {
          item.leftArm.rotation.x = -swing * 0.65
          item.rightArm.rotation.x = swing * 0.65
        }
      }
      if (item.wheelFront && item.wheelRear && e.speed > 0.1) {
        const spin = e.speed * dt * 3.8
        item.wheelFront.rotation.x += spin
        item.wheelRear.rotation.x += spin
      }
    }
    // 路口执勤交警有节奏轻挥荧光指挥棒
    if (this.policeArmNodes.length) {
      const wave = -0.65 + Math.sin(s.elapsed * 2.4) * 0.42
      for (const arm of this.policeArmNodes) {
        arm.rotation.x = wave
      }
    }

    for (const rig of this.trafficLights) {
      const xState = signalStateAt(rig.inter, s.elapsed, 'x')
      const zState = signalStateAt(rig.inter, s.elapsed, 'z')
      rig.xRed.color.setHex(xState === 'red' ? 0xff3b30 : 0x2e1214)
      rig.xYellow.color.setHex(xState === 'yellow' ? 0xffd026 : 0x2e2610)
      rig.xGreen.color.setHex(xState === 'green' ? 0x34f082 : 0x102e1d)
      rig.zRed.color.setHex(zState === 'red' ? 0xff3b30 : 0x2e1214)
      rig.zYellow.color.setHex(zState === 'yellow' ? 0xffd026 : 0x2e2610)
      rig.zGreen.color.setHex(zState === 'green' ? 0x34f082 : 0x102e1d)
      if (rig.xRedStd && rig.xYellowStd && rig.xGreenStd && rig.zRedStd && rig.zYellowStd && rig.zGreenStd) {
        const hi = this.night ? 3.2 : 2.1
        rig.xRedStd.emissiveIntensity = xState === 'red' ? hi : 0.04
        rig.xYellowStd.emissiveIntensity = xState === 'yellow' ? hi : 0.04
        rig.xGreenStd.emissiveIntensity = xState === 'green' ? hi : 0.04
        rig.zRedStd.emissiveIntensity = zState === 'red' ? hi : 0.04
        rig.zYellowStd.emissiveIntensity = zState === 'yellow' ? hi : 0.04
        rig.zGreenStd.emissiveIntensity = zState === 'green' ? hi : 0.04
      }
    }

    if (this.riverTex) {
      this.riverTex.offset.x = (s.elapsed * 0.018) % 1
    }

    for (const b of this.boats) {
      b.mesh.position.x += b.dir * b.speed * dt
      if (b.mesh.position.x > 1450) b.mesh.position.x = -1450
      if (b.mesh.position.x < -1450) b.mesh.position.x = 1450
    }
    if (this.weather === 'rain' && this.rainLines && this.rainOffsets) {
      const posAttr = this.rainLines.geometry.getAttribute('position') as THREE.BufferAttribute
      const arr = posAttr.array as Float32Array
      const count = this.rainOffsets.length / 3
      const fallSpeed = 24
      for (let i = 0; i < count; i++) {
        const ox = this.rainOffsets[i * 3]
        let oy = this.rainOffsets[i * 3 + 1] - fallSpeed * dt
        const oz = this.rainOffsets[i * 3 + 2]
        if (oy < 0) oy += 26
        this.rainOffsets[i * 3 + 1] = oy
        const wx = s.x + ox
        const wy = s.y + oy
        const wz = s.z + oz
        const k = i * 6
        arr[k] = wx
        arr[k + 1] = wy
        arr[k + 2] = wz
        arr[k + 3] = wx - 0.14
        arr[k + 4] = wy - 1.15
        arr[k + 5] = wz + 0.08
      }
      posAttr.needsUpdate = true
    }
    const pulse = 1 + Math.sin(s.elapsed * 3.5) * 0.08
    const ty = roadHeightAt(engine.order.targetX, engine.order.targetZ)
    this.beaconRing.position.set(engine.order.targetX, ty + 0.14, engine.order.targetZ)
    this.beaconBeam.position.set(engine.order.targetX, ty + 47.5, engine.order.targetZ)
    this.beaconRing.scale.set(pulse, pulse, 1)
    this.beaconRing.visible = engine.hasActiveTarget && !this.usingTaxiVisuals
    this.beaconBeam.visible = engine.hasActiveTarget && !engine.insideTarget && !this.usingTaxiVisuals
    if (this.night) {
      for (let i = 0; i < this.towerRings.length; i++) {
        this.towerRings[i].color.setHSL(((s.elapsed * 0.06 + i * 0.09) % 1), 0.78, 0.6)
      }
    }

    // 碰撞测试调试层仅绘制玩家周边 220m 内的静态和动态 OBB，保持清晰高速
    this.debugGroup.visible = showHitbox
    if (showHitbox) {
      const pVerts: number[] = []
      const pBox = engine.playerOBB()
      pushOBBLines(pVerts, pBox)
      this.playerDebugLines.geometry.setAttribute('position', new THREE.Float32BufferAttribute(pVerts, 3))
      ;(this.playerDebugLines.material as THREE.LineBasicMaterial).color.setHex(engine.impactFlash ? 0xff4438 : 0x3ce08c)

      const probeVerts: number[] = []
      pushOBBLines(probeVerts, engine.forwardProbeOBB())
      this.probeDebugLines.geometry.setAttribute('position', new THREE.Float32BufferAttribute(probeVerts, 3))

      const stVerts: number[] = []
      for (const c of engine.staticColliders) {
        if (Math.hypot(c.x - s.x, c.z - s.z) > 280) continue
        pushOBBLines(stVerts, c)
      }
      this.staticDebugLines.geometry.setAttribute('position', new THREE.Float32BufferAttribute(stVerts, 3))

      const dynVerts: number[] = []
      for (const e of engine.entities) {
        if (Math.hypot(e.x - s.x, e.z - s.z) > 260) continue
        pushOBBLines(dynVerts, {
          id: e.id, category: e.category, label: e.label, solid: e.solid,
          x: e.x, z: e.z, yaw: e.yaw, halfLength: e.halfLength, halfWidth: e.halfWidth,
          minY: e.y, maxY: e.y + e.height, vx: 0, vz: 0,
        })
      }
      this.dynamicDebugLines.geometry.setAttribute('position', new THREE.Float32BufferAttribute(dynVerts, 3))
    }

    this.updateCamera(engine, mode, dt)
    // 天空穹顶始终以相机为中心，避免 3.2km 大地图边缘触发远裁切黑洞。
    this.skyDome.position.copy(this.camera.position)
    this.renderer.render(this.scene, this.camera)
  }

  private updateCamera(engine: DriveEngine3D, mode: CameraMode, dt: number) {
    const s = engine.state
    const { fx, fz } = obbAxes(s.yaw)
    const desiredPos = this.desiredPos
    const desiredLook = this.desiredLook

    if (mode !== this.lastMode) {
      // 离开车内时不能让追尾相机穿过已经显示的头部与后窗。
      if (this.lastMode === 'first') this.camReady = false
      // 领口与袖子共用网格，把近裁面留在领口前、手腕后，避免衣服挡住仪表。
      this.camera.near = mode === 'first' && this.vehicleKind === 'car' ? 0.34 : 0.25
      this.camera.fov = mode === 'first' ? (this.vehicleKind === 'scooter' ? 76 : 68) : 60
      this.camera.updateProjectionMatrix()
      this.lastMode = mode
    }
    if (mode === 'first') {
      if (this.vehicleKind === 'scooter') {
        desiredPos.set(0, 1.465, -0.095)
        desiredLook.set(0, -2.65, 30)
      } else {
        // 从方向盘上半圈内读取 v005 仪表，避免回正标压住中央数字。
        desiredPos.set(0.38, 1.265, 0.015)
        desiredLook.set(0.28, -0.75, 36)
      }
      // 用同一个车体姿态变换眼点与注视点，坡道上握把、仪表和手不会相互漂移。
      desiredPos.applyQuaternion(this.playerGroup.quaternion).add(this.playerGroup.position)
      desiredLook.applyQuaternion(this.playerGroup.quaternion).add(this.playerGroup.position)
      this.camera.position.copy(desiredPos)
      this.camera.lookAt(desiredLook)
      this.camPos.copy(desiredPos)
      this.camLook.copy(desiredLook)
      this.camReady = true
      return
    }

    if (mode === 'top') {
      const topH = this.vehicleKind === 'scooter' ? 76 : 110
      const back = this.vehicleKind === 'scooter' ? 14 : 22
      desiredPos.set(s.x - fx * back, s.y + topH, s.z - fz * back)
      desiredLook.set(s.x + fx * 16, s.y, s.z + fz * 16)
    } else if (this.vehicleKind === 'scooter') {
      const speedPull = Math.min(1.6, Math.abs(s.speed) * 0.07)
      desiredPos.set(s.x - fx * (4.1 + speedPull), s.y + 2.02 + speedPull * 0.08, s.z - fz * (4.1 + speedPull))
      desiredLook.set(s.x + fx * 20, s.y + 1.34, s.z + fz * 20)
    } else {
      const speedPull = Math.min(2.4, Math.abs(s.speed) * 0.08)
      desiredPos.set(s.x - fx * (7.2 + speedPull), s.y + 2.55 + speedPull * 0.12, s.z - fz * (7.2 + speedPull))
      desiredLook.set(s.x + fx * 26, s.y + 1.95, s.z + fz * 26)
    }

    if (!this.camReady || engine.reduced) {
      this.camPos.copy(desiredPos)
      this.camLook.copy(desiredLook)
      this.camReady = true
    } else {
      const alpha = 1 - Math.exp(-9.0 * Math.max(dt, 0.016))
      this.camPos.lerp(desiredPos, alpha)
      this.camLook.lerp(desiredLook, alpha)
    }
    this.camera.position.copy(this.camPos)
    this.camera.lookAt(this.camLook)
  }

  /** 更新网约车乘客 3D 招手/上下车动画与路边发光停靠泊位框 */
  updateTaxiVisuals(input: TaxiVisualInput) {
    this.usingTaxiVisuals = true
    this.taxiVisuals.update(input)
  }

  /** 将当前 3D 乘客位置与停靠泊位投影至屏幕 2D 坐标，供 HUD 显示精准追踪标牌 */
  projectTaxiMarkers(width: number, height: number): TaxiProjectedMarkers {
    this.camera.updateMatrixWorld()
    return this.taxiVisuals.projectMarkers(this.camera, width, height)
  }

  /** 查询网约车专属 GLB 精模热替换状态 */
  getTaxiHotSwapSummary(): TaxiHotSwapSummary {
    return this.taxiVisuals.getHotSwapSummary()
  }

  dispose() {
    this.disposed = true
    this.taxiVisuals.dispose()
    for (const tex of this.textures) tex.dispose()
    this.envTex?.dispose()
    this.envTex = null
    this.placeholderGeos.forEach(g => g.dispose())
    this.placeholderMats.forEach(m => m.dispose())
    this.derivedMaterials.forEach(m => m.dispose())
    this.placeholderGeos = []
    this.placeholderMats = []
    this.derivedMaterials.clear()
    this.taxiBuildings.length = 0
    this.fenceBatches.length = 0
    this.waitingPedestrians.length = 0
    this.treePlaceholders.clear()
    this.lampPlaceholders = []
    this.shopPoiHosts = []
    this.facilityPoiHosts = []
    this.cantonTowerGroup = null
    this.liedeTowerGroup = null
    this.haizhuTrussGroup = null
    this.westTowerPlaceholder = null
    this.eastTowerPlaceholders = []
    this.overheadGantryHosts = []
    this.alleyGateHosts = []
    this.policeArmNodes = []
    this.roadBumpTex = null
    this.puddleTex = null
    this.villageGatewayHosts = []
    this.npcCarTemplates.clear()
    this.npcBrandTemplates.clear()
    this.npcPedTemplates = []
    this.npcRainPedTemplate = null
    this.ebikeTemplate = null
    this.riderDeliveryTemplate = null
    this.roadworkBarrierTemplate = null
    this.roadworkConeTemplate = null
    this.roadSurfaceMats = []
    this.riverTex = null
    this.rainLines = null
    this.rainOffsets = null
    this.playerBrakeStdMat = null
    this.playerPlaceholderGroup = null
    this.scooterStandNode = null
    this.driver?.dispose()
    this.driver = null
    this.speedScreen = null
    this.navScreen = null
    this.scooterDisplay = null
    this.sunLight.shadow.dispose()
    this.riderAvatarGroup = null
    this.riderHelmetMesh = null

    this.scene.traverse(obj => {
      if (obj instanceof THREE.Mesh || obj instanceof THREE.LineSegments || obj instanceof THREE.InstancedMesh) {
        if (obj.geometry && !this.assets.ownsResource(obj.geometry)) {
          obj.geometry.dispose()
        }
        if (Array.isArray(obj.material)) {
          obj.material.forEach(m => {
            if (!this.assets.ownsResource(m)) m.dispose()
          })
        } else if (obj.material && !this.assets.ownsResource(obj.material)) {
          obj.material.dispose()
        }
        if (obj instanceof THREE.InstancedMesh) {
          obj.dispose()
        }
      }
    })
    this.assets.dispose()
    this.renderer.dispose()
  }
}
