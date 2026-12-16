import * as THREE from 'three'
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js'
import { AssetRegistry } from './assetRegistry'
import type { LoadedBuildingTemplate } from './assetRegistry'
import { BODY_DIMENSIONS, obbAxes } from './collision3d'
import type { OBB } from './collision3d'
import type { DriveEngine3D } from './physics3d'
import type { DynamicEntity } from './traffic3d'
import {
  BRIDGE_END_Z,
  BRIDGE_START_Z,
  bridgeDeckY,
  CHUNK_SIZE,
  chunkCoordAt,
  CITY_BLOCKS,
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
} from './world'
import type { IntersectionDef } from './world'

export type CameraMode = 'third' | 'first' | 'top'

interface DynamicMeshEntry {
  group: THREE.Group
  entity: DynamicEntity
  hazardMats: THREE.MeshBasicMaterial[]
  leftLeg?: THREE.Object3D
  rightLeg?: THREE.Object3D
}

interface TrafficLightRig {
  inter: IntersectionDef
  xRed: THREE.MeshBasicMaterial
  xYellow: THREE.MeshBasicMaterial
  xGreen: THREE.MeshBasicMaterial
  zRed: THREE.MeshBasicMaterial
  zYellow: THREE.MeshBasicMaterial
  zGreen: THREE.MeshBasicMaterial
}

type BuildingStyle = 'cbd' | 'oldtown' | 'village' | 'haizhu'

interface BuildingPlacement {
  cx: number
  cz: number
  style: BuildingStyle
  x: number
  z: number
  yaw: number
  scaleXZ: number
  scaleY: number
  boxW: number
  boxH: number
  boxD: number
}

const BUILDING_ASSET_ID: Record<BuildingStyle, string> = {
  village: 'gz-bldg-village',
  oldtown: 'gz-bldg-qilou',
  haizhu: 'gz-bldg-haizhu',
  cbd: 'gz-bldg-cbd',
}

/** 对应 4 款正式 GLB 母版在 Three.js 中的原始包围盒尺寸 [宽X, 高Y, 深Z]（米） */
const BUILDING_BASE_DIM: Record<BuildingStyle, readonly [number, number, number]> = {
  village: [11.83, 18.37, 11.7],
  oldtown: [13.12, 15.86, 11.9],
  haizhu: [16.55, 19.97, 13.14],
  cbd: [24.4, 67.5, 24.6],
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
    ctx.fillStyle = '#8b8a82'
    ctx.fillRect(0, 0, S, S)
    ctx.strokeStyle = 'rgba(60,58,52,0.24)'
    ctx.lineWidth = 4
    for (let y = 0; y < S; y += 128) {
      ctx.beginPath()
      ctx.moveTo(0, y)
      ctx.lineTo(S, y)
      ctx.stroke()
    }
    ctx.fillStyle = 'rgba(42,44,46,0.18)'
    ctx.fillRect(0, 0, 56, S)
    ctx.fillRect(S - 56, 0, 56, S)
    const tex = new THREE.CanvasTexture(canvas)
    tex.wrapS = THREE.RepeatWrapping
    tex.wrapT = THREE.RepeatWrapping
    tex.colorSpace = THREE.SRGBColorSpace
    return tex
  }

  // 真实深灰哑光沥青底色（与白/黄标线拉开足够对比度，远看极其清晰）
  ctx.fillStyle = '#333840'
  ctx.fillRect(0, 0, S, S)
  for (let i = 0; i < 160; i++) {
    ctx.fillStyle = i % 2 === 0 ? 'rgba(255,255,255,0.02)' : 'rgba(0,0,0,0.032)'
    ctx.fillRect(Math.random() * S, Math.random() * S, 10 + Math.random() * 24, 30 + Math.random() * 76)
  }

  const bikePx = hasBikeLane ? Math.round((bikeLaneWidth / widthMeters) * S) : 0
  if (bikePx > 0) {
    // 广州青绿色防滑非机动车道涂装（与 laneZoneAt 1:1 比例对齐）
    ctx.fillStyle = '#266b5f'
    ctx.fillRect(0, 0, bikePx, S)
    ctx.fillRect(S - bikePx, 0, bikePx, S)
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

  // 醒目中心双黄实线
  ctx.fillStyle = '#f5c236'
  ctx.fillRect(S / 2 - 17, 0, 11, S)
  ctx.fillRect(S / 2 + 6, 0, 11, S)

  // 锐利白色机动车道分道虚线（A级单向3车道划2条虚线，B级单向2车道划1条虚线）
  ctx.fillStyle = '#f4f7fa'
  const motorSpan = S / 2 - bikePx
  const subLanes = grade === 'A' ? 3 : grade === 'B' ? 2 : 1
  for (let lane = 1; lane < subLanes; lane++) {
    const xL = Math.round(bikePx + (motorSpan * lane) / subLanes)
    const xR = S - xL
    for (let y = 44; y < S; y += 256) {
      ctx.fillRect(xL - 5, y, 10, 132)
      ctx.fillRect(xR - 5, y, 10, 132)
    }
  }

  // 道路最外沿白色实线
  ctx.fillRect(4, 0, 10, S)
  ctx.fillRect(S - 14, 0, 10, S)

  const tex = new THREE.CanvasTexture(canvas)
  tex.wrapS = THREE.RepeatWrapping
  tex.wrapT = THREE.RepeatWrapping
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
  private playerGroup: THREE.Group
  private exteriorGroup: THREE.Group
  private cockpitGroup: THREE.Group
  private steeringWheel: THREE.Group
  private frontWheels: THREE.Object3D[] = []
  private allWheels: THREE.Object3D[] = []
  private brakeLightMat: THREE.MeshBasicMaterial
  private towerRings: THREE.MeshBasicMaterial[] = []
  private trafficLights: TrafficLightRig[] = []
  private boats: { mesh: THREE.Group; speed: number; dir: 1 | -1 }[] = []
  private beaconRing: THREE.Mesh
  private beaconBeam: THREE.Mesh
  /** 400m × 400m 空间流式分块（共 48 块），仅激活玩家周边 5×5 区块，稳守电脑端 60fps */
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
  private textures: THREE.Texture[] = []
  private envTex: THREE.Texture | null = null
  private sunLight: THREE.DirectionalLight
  private sunOffset = new THREE.Vector3()
  private assets: AssetRegistry
  private disposed = false
  private buildingPlaceholders = new Map<BuildingStyle, { group: THREE.Group; mesh: THREE.InstancedMesh }[]>()
  private placeholderGeos: THREE.BufferGeometry[] = []
  private placeholderMats: THREE.Material[] = []

  constructor(canvas: HTMLCanvasElement, engine: DriveEngine3D, slot: number) {
    this.slot = slot
    this.night = slot === 2
    this.assets = new AssetRegistry(this.night)

    this.renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: 'high-performance' })
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2))
    this.renderer.outputColorSpace = THREE.SRGBColorSpace
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping
    this.renderer.toneMappingExposure = this.night ? 1.08 : 1.02
    this.renderer.shadowMap.enabled = true
    this.renderer.shadowMap.type = THREE.PCFSoftShadowMap

    this.scene = new THREE.Scene()
    const fogColor = this.night ? 0x1a273c : slot === 0 ? 0xe7dfd5 : 0xd6e7f2
    this.scene.background = new THREE.Color(fogColor)
    this.scene.fog = new THREE.FogExp2(fogColor, this.night ? 0.0009 : 0.00062)
    this.skyDome = createSemiRealisticSky(slot)
    this.scene.add(this.skyDome)

    // 轻量 PMREM 环境反射探针，让玻璃幕墙、车身金属漆与珠江水面在纯半写实 PBR 下呈现自然高光。
    const pmrem = new THREE.PMREMGenerator(this.renderer)
    const roomEnv = new RoomEnvironment()
    this.envTex = pmrem.fromScene(roomEnv, 0.04).texture
    this.scene.environment = this.envTex
    this.scene.environmentIntensity = this.night ? 0.24 : slot === 0 ? 0.50 : 0.58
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
    sun.shadow.mapSize.set(2048, 2048)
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

    // 2. 按 400m Chunk 流式分组构建：红绿灯斑马线、八大片区半写实建筑群（InstancedMesh）、植被路灯与 28 处 POI 槽位
    this.buildChunkedTrafficLights()
    this.buildChunkedCityDistricts()
    this.buildChunkedPoiLandmarks()
    this.buildChunkedTreesAndLamps()

    const { ring, beam } = this.buildTargetBeacon(engine.order.targetX, engine.order.targetZ, engine.order.targetRadius)
    this.beaconRing = ring
    this.beaconBeam = beam

    const player = this.buildPlayerAionY()
    this.playerGroup = player.root
    this.exteriorGroup = player.exterior
    this.cockpitGroup = player.cockpit
    this.steeringWheel = player.wheel
    this.brakeLightMat = player.brakeMat
    this.scene.add(this.playerGroup)

    this.scene.add(this.dynamicGroup)
    this.syncDynamicEntities(engine.entities)

    this.staticDebugLines = this.makeDebugLines(0xe5b842)
    this.dynamicDebugLines = this.makeDebugLines(0xff5e3a)
    this.playerDebugLines = this.makeDebugLines(0x3ce08c)
    this.probeDebugLines = this.makeDebugLines(0x3ad6eb)
    this.debugGroup.add(this.staticDebugLines, this.dynamicDebugLines, this.playerDebugLines, this.probeDebugLines)
    this.debugGroup.visible = false
    this.scene.add(this.debugGroup)

    this.updateActiveChunks(engine.state.x, engine.state.z)
  }

  private getChunkGroup(x: number, z: number): THREE.Group {
    const { cx, cz } = chunkCoordAt(x, z)
    const key = `${cx},${cz}`
    let entry = this.chunks.get(key)
    if (!entry) {
      const group = new THREE.Group()
      this.scene.add(group)
      entry = { cx, cz, group }
      this.chunks.set(key, entry)
    }
    return entry.group
  }

  private updateActiveChunks(playerX: number, playerZ: number) {
    const { cx, cz } = chunkCoordAt(playerX, playerZ)
    const key = `${cx},${cz}`
    if (key === this.lastChunkKey) return
    this.lastChunkKey = key
    // 激活玩家所在 Chunk 及周围 2 圈（5×5 区块，覆盖半径 ~1000m），保证城市视线连贯同时剔除极远端细节
    for (const chunk of this.chunks.values()) {
      chunk.group.visible = Math.abs(chunk.cx - cx) <= 2 && Math.abs(chunk.cz - cz) <= 2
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

    // 珠江江面（宽 200m，真实青碧江水克制反射）
    const riverMat = new THREE.MeshStandardMaterial({
      color: this.night ? 0x13273b : 0x3b7d8c,
      roughness: 0.24,
      metalness: 0.35,
    })
    const river = new THREE.Mesh(new THREE.PlaneGeometry(3900, RIVER_MAX_Z - RIVER_MIN_Z + 20), riverMat)
    river.rotation.x = -Math.PI / 2
    river.position.set(0, -3.2, (RIVER_MIN_Z + RIVER_MAX_Z) / 2)
    this.scene.add(river)

    // 两岸亲水石堤（三座 24m 宽大桥处精确留口）
    const wallMat = new THREE.MeshStandardMaterial({ color: this.night ? 0x3c4552 : 0xd6d2c7, roughness: 0.82 })
    const railTopMat = new THREE.MeshBasicMaterial({ color: this.night ? 0xf2d394 : 0x8f9499 })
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
        const strip = new THREE.Mesh(new THREE.BoxGeometry(len, 0.25, 0.35), railTopMat)
        strip.position.set(cx, 1.45, z + (z < 280 ? 2.4 : -2.4))
        this.scene.add(strip)
      }
    }
  }

  private buildRoadsAndBridges() {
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

      // D 级微巷路口汽车禁入黄黑石墩与醒目指路牌
      if (r.grade === 'D') {
        const bollardMat = new THREE.MeshLambertMaterial({ color: 0xf0b830 })
        const signTex = this.trackTex(makeSignTexture('#145ea8', '#ffffff', '仅限非机动车通行', '汽车禁入 · 城中村微巷', 256, 96, '#ffffff', 24))
        const signMat = new THREE.MeshBasicMaterial({ map: signTex, side: THREE.DoubleSide })
        const pts = r.axis === 'x'
          ? [{ x: r.start + 14, z: r.coord }, { x: r.end - 14, z: r.coord }]
          : [{ x: r.coord, z: r.start + 14 }, { x: r.coord, z: r.end - 14 }]
        for (const p of pts) {
          const grp = this.getChunkGroup(p.x, p.z)
          for (const off of [-1.2, 1.2]) {
            const bollard = new THREE.Mesh(new THREE.CylinderGeometry(0.18, 0.2, 0.85, 8), bollardMat)
            bollard.position.set(p.x, 0.42, p.z + off)
            grp.add(bollard)
          }
          const board = new THREE.Mesh(new THREE.PlaneGeometry(2.6, 1.0), signMat)
          board.position.set(p.x, 2.7, p.z + 3.2)
          board.rotation.y = Math.PI / 2
          grp.add(board)
        }
      }
    }

    // 十字路口哑光沥青补块
    const crossMat = new THREE.MeshStandardMaterial({ color: 0x383d45, roughness: 0.84 })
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
    const mat = new THREE.MeshStandardMaterial({ map: tex, roughness: isAlley ? 0.92 : 0.84, metalness: 0.06 })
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
    const deck = new THREE.Mesh(geo, new THREE.MeshStandardMaterial({ map: tex, roughness: 0.82, metalness: 0.06 }))
    deck.position.set(xCenter, 0, midZ)
    deck.receiveShadow = true
    this.scene.add(deck)

    const railMat = new THREE.MeshStandardMaterial({ color: this.night ? 0x677280 : 0xd6dce0, roughness: 0.65 })
    const pierMat = new THREE.MeshStandardMaterial({ color: 0x8f969c, roughness: 0.85 })
    const poleMat = new THREE.MeshLambertMaterial({ color: 0x525c68 })
    const lampMat = new THREE.MeshBasicMaterial({ color: this.night ? 0xffe4a8 : 0xeef3f7 })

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
        this.scene.add(rail)
      }
      if (i % 6 === 3) {
        const pierH = Math.max(2, ym + 3.6)
        const pier = new THREE.Mesh(new THREE.BoxGeometry(width * 0.72, pierH, 3.4), pierMat)
        pier.position.set(xCenter, ym - 0.75 - pierH / 2, zm)
        this.scene.add(pier)
        for (const side of [-1, 1]) {
          const sx = xCenter + side * (width / 2 + 0.45)
          const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.11, 0.14, 5.4, 6), poleMat)
          pole.position.set(sx, ym + 3.1, zm)
          const arm = new THREE.Mesh(new THREE.BoxGeometry(1.1, 0.12, 0.12), poleMat)
          arm.position.set(sx - side * 0.55, ym + 5.75, zm)
          const bulb = new THREE.Mesh(new THREE.BoxGeometry(0.72, 0.18, 0.4), lampMat)
          bulb.position.set(sx - side * 0.95, ym + 5.65, zm)
          this.scene.add(pole, arm, bulb)
        }
      }
    }
  }

  /** 东桥英雄地标：猎德大桥“珠江之贝”对称双弧独塔斜拉桥 */
  private buildLiedeBridgeTower() {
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
      this.scene.add(new THREE.Mesh(new THREE.TubeGeometry(curve, 24, 2.0, 10, false), towerMat))
    }
    const beam = new THREE.Mesh(new THREE.BoxGeometry(28, 2.6, 3.0), towerMat)
    beam.position.set(LIEDE_BRIDGE_X, deckY + 46, midZ)
    this.scene.add(beam)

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
    this.scene.add(new THREE.LineSegments(cableGeo, new THREE.LineBasicMaterial({ color: this.night ? 0xf5dfb0 : 0xdbe3eb })))
  }

  /** 西桥英雄地标：海珠桥意向（老广经典灰蓝钢铁桁架拱桥） */
  private buildHaizhuSteelArchBridge() {
    const midZ = (BRIDGE_START_Z + BRIDGE_END_Z) / 2
    const steelMat = new THREE.MeshStandardMaterial({ color: this.night ? 0x45586b : 0x5c7285, roughness: 0.55, metalness: 0.45 })
    const trussVerts: number[] = []
    for (const side of [-1, 1]) {
      const sx = HAIZHU_BRIDGE_X + side * 12.5
      // 三跨连续钢桁架拱轮廓
      const curve = new THREE.CatmullRomCurve3([
        new THREE.Vector3(sx, bridgeDeckY(midZ - 85, 8.6), midZ - 85),
        new THREE.Vector3(sx, bridgeDeckY(midZ - 42, 8.6) + 18, midZ - 42),
        new THREE.Vector3(sx, bridgeDeckY(midZ, 8.6) + 25, midZ),
        new THREE.Vector3(sx, bridgeDeckY(midZ + 42, 8.6) + 18, midZ + 42),
        new THREE.Vector3(sx, bridgeDeckY(midZ + 85, 8.6), midZ + 85),
      ])
      this.scene.add(new THREE.Mesh(new THREE.TubeGeometry(curve, 24, 0.85, 6, false), steelMat))
      for (let z = midZ - 76; z <= midZ + 76; z += 12) {
        const t = (z - (midZ - 85)) / 170
        const archY = bridgeDeckY(z, 8.6) + Math.sin(t * Math.PI) * 24
        const deckY = bridgeDeckY(z, 8.6) + 1.2
        trussVerts.push(sx, deckY, z, sx, archY, z)
        if (side === -1) trussVerts.push(HAIZHU_BRIDGE_X - 12.5, archY, z, HAIZHU_BRIDGE_X + 12.5, archY, z)
      }
    }
    const geo = new THREE.BufferGeometry()
    geo.setAttribute('position', new THREE.Float32BufferAttribute(trussVerts, 3))
    this.scene.add(new THREE.LineSegments(geo, new THREE.LineBasicMaterial({ color: this.night ? 0x8ea9c4 : 0x4d6275 })))
  }

  /** 广州塔（小蛮腰，坐落于南岸广州塔广场 s4 中央，全城可见天际线地标） */
  private buildCantonTower() {
    const group = new THREE.Group()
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

  /** 珠江新城常驻英雄双子塔（西塔 IFC + 东塔 CTF）与花城广场 */
  private buildTwinTowers() {
    const cbdTex = this.trackTex(makeSemiRealisticFacade('cbd', this.night))
    const cbdMat = new THREE.MeshStandardMaterial({ map: cbdTex, roughness: 0.34, metalness: 0.25 })

    // 西塔（IFC 流线弧面塔，落于 r5）
    const westTower = new THREE.Mesh(new THREE.CylinderGeometry(15, 22, 185, 14), cbdMat)
    westTower.position.set(70, 92.5, -60)
    this.scene.add(westTower)

    // 东塔（周大福金融中心阶梯收分塔，落于 r6）
    for (const st of [{ w: 38, h: 105, y: 52.5 }, { w: 30, h: 56, y: 133 }, { w: 22, h: 42, y: 182 }]) {
      const m = new THREE.Mesh(new THREE.BoxGeometry(st.w, st.h, st.w), cbdMat)
      m.position.set(440, st.y, -60)
      this.scene.add(m)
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
      const rig: TrafficLightRig = {
        inter,
        xRed: new THREE.MeshBasicMaterial({ color: 0x3a1212 }),
        xYellow: new THREE.MeshBasicMaterial({ color: 0x3a2f12 }),
        xGreen: new THREE.MeshBasicMaterial({ color: 0x123a24 }),
        zRed: new THREE.MeshBasicMaterial({ color: 0x3a1212 }),
        zYellow: new THREE.MeshBasicMaterial({ color: 0x3a2f12 }),
        zGreen: new THREE.MeshBasicMaterial({ color: 0x123a24 }),
      }
      this.trafficLights.push(rig)

      // 斑马线 + 来车半幅白色粗停止线 + 清晰左转 / 直行 / 直行右转地面导向箭头（双排：距路口 26m & 46m）
      for (const side of [-1, 1]) {
        for (let s = -10.5; s <= 10.5; s += 2.8) {
          const zBar = new THREE.Mesh(new THREE.PlaneGeometry(3.2, 1.2), stripeMat)
          zBar.rotation.x = -Math.PI / 2
          zBar.position.set(inter.x + side * 16.5, 0.045, inter.z + s)
          grp.add(zBar)
          const xBar = new THREE.Mesh(new THREE.PlaneGeometry(1.2, 3.2), stripeMat)
          xBar.rotation.x = -Math.PI / 2
          xBar.position.set(inter.x + s, 0.045, inter.z + side * 16.5)
          grp.add(xBar)
        }

        // 1) 东西向 A 级 28m 主干道来车停止线 & 三条机动车道（内左转 / 中直行 / 外直行+右转）
        // side = -1：自西向东来车（走南侧右半幅 z > inter.z，面向 +X，rotation.y = -PI/2）
        // side = +1：自东向西来车（走北侧右半幅 z < inter.z，面向 -X，rotation.y = +PI/2）
        const ewRightSign = side === -1 ? 1 : -1
        const ewStop = new THREE.Mesh(new THREE.PlaneGeometry(0.68, 12.6), stripeMat)
        ewStop.rotation.x = -Math.PI / 2
        ewStop.position.set(inter.x + side * 19.6, 0.048, inter.z + ewRightSign * 6.5)
        grp.add(ewStop)

        const ewArrowRotY = side === -1 ? -Math.PI / 2 : Math.PI / 2
        const ewLanes: readonly [number, keyof typeof arrowMats][] = [
          [2.1, 'left'],
          [5.6, 'straight'],
          [9.2, 'straight_right'],
        ]
        for (const distFromCenter of [26, 46]) {
          for (const [laneOff, kind] of ewLanes) {
            const m = new THREE.Mesh(arrowGeo, arrowMats[kind])
            m.rotation.y = ewArrowRotY
            m.position.set(inter.x + side * distFromCenter, 0.05, inter.z + ewRightSign * laneOff)
            grp.add(m)
          }
        }
        // 路口导向区白色实线分道线（距路口 20m ~ 54m）
        for (const sep of [3.85, 7.4]) {
          const solidSep = new THREE.Mesh(new THREE.PlaneGeometry(34, 0.24), stripeMat)
          solidSep.rotation.x = -Math.PI / 2
          solidSep.position.set(inter.x + side * 37, 0.046, inter.z + ewRightSign * sep)
          grp.add(solidSep)
        }

        // 2) 南北向 B 级 24m 主干道来车停止线 & 两条机动车道（内左转+直行 / 外直行+右转）
        // side = -1：自北向南来车（走西侧右半幅 x < inter.x，面向 +Z，rotation.y = PI）
        // side = +1：自南向北来车（走东侧右半幅 x > inter.x，面向 -Z，rotation.y = 0）
        const nsRightSign = side === -1 ? -1 : 1
        const nsStop = new THREE.Mesh(new THREE.PlaneGeometry(11.0, 0.68), stripeMat)
        nsStop.rotation.x = -Math.PI / 2
        nsStop.position.set(inter.x + nsRightSign * 5.7, 0.048, inter.z + side * 19.6)
        grp.add(nsStop)

        const nsArrowRotY = side === -1 ? Math.PI : 0
        const nsLanes: readonly [number, keyof typeof arrowMats][] = [
          [2.6, 'left_straight'],
          [7.0, 'straight_right'],
        ]
        for (const distFromCenter of [26, 46]) {
          for (const [laneOff, kind] of nsLanes) {
            const m = new THREE.Mesh(arrowGeo, arrowMats[kind])
            m.rotation.y = nsArrowRotY
            m.position.set(inter.x + nsRightSign * laneOff, 0.05, inter.z + side * distFromCenter)
            grp.add(m)
          }
        }
        const nsSolidSep = new THREE.Mesh(new THREE.PlaneGeometry(0.24, 34), stripeMat)
        nsSolidSep.rotation.x = -Math.PI / 2
        nsSolidSep.position.set(inter.x + nsRightSign * 4.8, 0.046, inter.z + side * 37)
        grp.add(nsSolidSep)
      }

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
        grp.add(g)
      }

      mountHead(inter.x + 15.2, inter.z - 15.2, 0, 1, 'x')
      mountHead(inter.x - 15.2, inter.z + 15.2, 0, -1, 'x')
      mountHead(inter.x - 15.2, inter.z - 15.2, 1, 0, 'z')
      mountHead(inter.x + 15.2, inter.z + 15.2, -1, 0, 'z')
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
    const isNearPoi = (x: number, z: number, minDist: number) => {
      for (const poi of POIS) {
        if (Math.hypot(x - poi.anchorX, z - poi.anchorZ) < minDist) return true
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
        ? { step: 15.8, edgePad: 8.8, sXZ: 1.12, sXZVar: 0.08, sY: 0.96, sYVar: 0.20, innerStep: 36, poiGap: 14, minClear: 14.5 }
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
        placedInBlock.push({ x, z })
        placements.push({
          cx,
          cz,
          style,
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

    // 按 (chunkKey, style) 分桶生成首帧程序化占位 InstancedMesh
    const buckets = new Map<string, { cx: number; cz: number; style: BuildingStyle; items: BuildingPlacement[] }>()
    for (const p of placements) {
      const key = `${p.cx},${p.cz}:${p.style}`
      let bkt = buckets.get(key)
      if (!bkt) {
        bkt = { cx: p.cx, cz: p.cz, style: p.style, items: [] }
        buckets.set(key, bkt)
      }
      bkt.items.push(p)
    }

    const dummy = new THREE.Object3D()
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
      const group = this.getChunkGroup(bkt.cx * CHUNK_SIZE - WORLD_HALF_X + 10, bkt.cz * CHUNK_SIZE - 1200 + 10)
      group.add(inst)

      const list = this.buildingPlaceholders.get(bkt.style) ?? []
      list.push({ group, mesh: inst })
      this.buildingPlaceholders.set(bkt.style, list)
    }

    // 异步拉取 4 款正式 GLB 建筑母版，加载完成后逐类无缝热替换占位盒。
    void this.hydrateDistrictBuildings(buckets)
  }

  private async hydrateDistrictBuildings(
    buckets: Map<string, { cx: number; cz: number; style: BuildingStyle; items: BuildingPlacement[] }>,
  ) {
    const styles: readonly BuildingStyle[] = ['village', 'oldtown', 'haizhu', 'cbd']
    await Promise.all(styles.map(async style => {
      const tpl = await this.assets.loadBuildingTemplate(BUILDING_ASSET_ID[style])
      if (!tpl || this.disposed) return
      this.mountBuildingTemplate(style, tpl, buckets)
    }))
  }

  private mountBuildingTemplate(
    style: BuildingStyle,
    tpl: LoadedBuildingTemplate,
    buckets: Map<string, { cx: number; cz: number; style: BuildingStyle; items: BuildingPlacement[] }>,
  ) {
    const dummy = new THREE.Object3D()
    const finalMat = new THREE.Matrix4()

    for (const bkt of buckets.values()) {
      if (bkt.style !== style || bkt.items.length === 0) continue
      const group = this.getChunkGroup(bkt.cx * CHUNK_SIZE - WORLD_HALF_X + 10, bkt.cz * CHUNK_SIZE - 1200 + 10)

      // 同一 Chunk 内按 GLB 材质图元建立 InstancedMesh，极大压低 Draw Call。
      for (const prim of tpl.primitives) {
        const inst = new THREE.InstancedMesh(prim.geometry, prim.material, bkt.items.length)
        bkt.items.forEach((it, idx) => {
          dummy.position.set(it.x, 0.17, it.z)
          dummy.rotation.set(0, it.yaw, 0)
          dummy.scale.set(it.scaleXZ, it.scaleY, it.scaleXZ)
          dummy.updateMatrix()
          finalMat.multiplyMatrices(dummy.matrix, prim.localMatrix)
          inst.setMatrixAt(idx, finalMat)
        })
        inst.instanceMatrix.needsUpdate = true
        inst.computeBoundingSphere()
        inst.castShadow = !this.night
        inst.receiveShadow = true
        group.add(inst)
      }
    }

    // 移除并清理该片区的程序化占位盒（释放其内部 instanceMatrix 显存），避免与真实 3D 建筑重叠。
    const oldList = this.buildingPlaceholders.get(style)
    if (oldList) {
      for (const entry of oldList) {
        entry.group.remove(entry.mesh)
        entry.mesh.dispose()
      }
      this.buildingPlaceholders.delete(style)
    }
  }

  /** 28 处核心语义 POI 街边半写实占位建筑（对齐 06 小满面馆 4m 门面规范，按 Chunk 分组） */
  private buildChunkedPoiLandmarks() {
    const steelMat = new THREE.MeshStandardMaterial({ color: 0xbac4cb, roughness: 0.35, metalness: 0.65 })
    for (const poi of POIS) {
      const g = new THREE.Group()
      g.position.set(poi.anchorX, 0.16, poi.anchorZ)
      g.rotation.y = poi.facingYaw

      if (poi.kind === 'charger') {
        const cabinet = new THREE.Mesh(
          new THREE.BoxGeometry(2.8, 2.2, 0.9),
          new THREE.MeshStandardMaterial({ color: 0x269e68, roughness: 0.42 }),
        )
        cabinet.position.set(0, 1.1, 0.5)
        const panel = new THREE.Mesh(
          new THREE.BoxGeometry(2.3, 1.3, 0.08),
          new THREE.MeshBasicMaterial({ color: this.night ? 0x6ef0b4 : 0x45c78b }),
        )
        panel.position.set(0, 1.25, 0.96)
        g.add(cabinet, panel)
      } else if (poi.kind === 'home' || poi.kind === 'shop') {
        // 对齐 06 规范：4.0m 开间、墨绿/米白雨棚、朱红招牌灯箱、双层不锈钢取餐架
        const awningColor = poi.kind === 'home' ? 0x286354 : poi.id === 'shop.xiaoman' ? 0x286354 : 0xa84232
        const awning = new THREE.Mesh(
          new THREE.BoxGeometry(4.2, 0.22, 1.8),
          new THREE.MeshStandardMaterial({ color: awningColor, roughness: 0.85 }),
        )
        awning.position.set(0, 3.05, 0.9)
        awning.rotation.x = 0.16
        const signBg = poi.id === 'shop.xiaoman' ? '#b83e2f' : poi.kind === 'home' ? '#24594c' : '#a64d29'
        const tex = this.trackTex(makeSignTexture(signBg, '#f7f1de', poi.name, '', 384, 96, '#e5dfcf', 32))
        const lightbox = new THREE.Mesh(new THREE.BoxGeometry(4.0, 0.85, 0.22), new THREE.MeshBasicMaterial({ map: tex }))
        lightbox.position.set(0, 3.68, 0.25)
        const rack = new THREE.Mesh(new THREE.BoxGeometry(1.2, 0.95, 0.45), steelMat)
        rack.position.set(1.25, 0.48, 0.5)
        g.add(awning, lightbox, rack)
      } else if (poi.kind === 'guard') {
        const booth = new THREE.Mesh(new THREE.BoxGeometry(3.2, 2.7, 2.0), new THREE.MeshStandardMaterial({ color: 0x356982, roughness: 0.72 }))
        booth.position.set(0, 1.35, 1.0)
        const stool = new THREE.Mesh(new THREE.BoxGeometry(0.55, 0.5, 0.55), new THREE.MeshStandardMaterial({ color: 0xc9382b, roughness: 0.65 }))
        stool.position.set(2.2, 0.25, 1.2)
        g.add(booth, stool)
      } else {
        const color = poi.kind === 'repair' ? 0x356a96 : poi.buildingMeta?.hasLocker ? 0xd9a432 : 0x35708a
        const shelter = new THREE.Mesh(new THREE.BoxGeometry(3.4, 2.5, 1.4), new THREE.MeshStandardMaterial({ color, roughness: 0.7 }))
        shelter.position.set(0, 1.25, 0.7)
        const tex = this.trackTex(makeSignTexture('#25424c', '#f7f1de', poi.name, '', 384, 96, '#d9c390', 28))
        const board = new THREE.Mesh(new THREE.PlaneGeometry(3.8, 0.9), new THREE.MeshBasicMaterial({ map: tex, side: THREE.DoubleSide }))
        board.position.set(0, 3.15, 0.7)
        g.add(shelter, board)
      }

      this.getChunkGroup(poi.anchorX, poi.anchorZ).add(g)
    }
  }

  /** 按 400m Chunk + InstancedMesh 批量布置岭南细叶榕、大王椰与高杆路灯 */
  private buildChunkedTreesAndLamps() {
    const trunkGeo = new THREE.CylinderGeometry(0.28, 0.46, 5.4, 6)
    const canopyGeo = new THREE.DodecahedronGeometry(3.4, 0)
    const poleGeo = new THREE.CylinderGeometry(0.11, 0.15, 8.6, 6)

    const trunkMat = new THREE.MeshStandardMaterial({ color: this.night ? 0x2f2824 : 0x5c4c3c, roughness: 0.92 })
    const banyanMat = new THREE.MeshStandardMaterial({ color: this.night ? 0x1a3627 : 0x2e5d45, roughness: 0.88 })
    const kapokMat = new THREE.MeshStandardMaterial({ color: this.night ? 0x522826 : 0xb84638, roughness: 0.86 })
    const poleMat = new THREE.MeshLambertMaterial({ color: 0x4e5761 })

    const treeBuckets = new Map<string, { x: number; z: number; kapok: boolean; scale: number }[]>()
    const lampBuckets = new Map<string, { x: number; z: number }[]>()

    const treeRows = [-1004, -636, -604, -256, -224, 104, 136, 424, 456, 1004]
    for (const tz of treeRows) {
      for (let tx = -1420; tx <= 1420; tx += 44) {
        if (
          Math.abs(tx - HAIZHU_BRIDGE_X) < 26 ||
          Math.abs(tx - GUANGZHOU_BRIDGE_X) < 26 ||
          Math.abs(tx - LIEDE_BRIDGE_X) < 26 ||
          Math.abs(tx - 260) < 22 ||
          Math.abs(tx - 1040) < 20 ||
          Math.abs(tx + 500) < 20
        ) continue
        const { cx, cz } = chunkCoordAt(tx, tz)
        const key = `${cx},${cz}`
        let tb = treeBuckets.get(key)
        if (!tb) { tb = []; treeBuckets.set(key, tb) }
        tb.push({ x: tx, z: tz, kapok: Math.abs(tx) % 176 === 0, scale: 0.85 + Math.abs(Math.sin(tx * 0.09 + tz)) * 0.35 })

        if (Math.abs(tx) % 88 === 0) {
          let lb = lampBuckets.get(key)
          if (!lb) { lb = []; lampBuckets.set(key, lb) }
          lb.push({ x: tx + 16, z: tz })
        }
      }
    }

    const dummy = new THREE.Object3D()
    for (const [key, list] of treeBuckets.entries()) {
      const [cx, cz] = key.split(',').map(Number)
      const grp = this.getChunkGroup(cx * CHUNK_SIZE - WORLD_HALF_X + 10, cz * CHUNK_SIZE - 1200 + 10)
      const trunks = new THREE.InstancedMesh(trunkGeo, trunkMat, list.length)
      const greens = list.filter(t => !t.kapok)
      const reds = list.filter(t => t.kapok)
      const gMesh = new THREE.InstancedMesh(canopyGeo, banyanMat, Math.max(1, greens.length))
      const rMesh = new THREE.InstancedMesh(canopyGeo, kapokMat, Math.max(1, reds.length))

      list.forEach((t, i) => {
        dummy.position.set(t.x, 2.7 * t.scale, t.z)
        dummy.scale.set(t.scale, t.scale, t.scale)
        dummy.updateMatrix()
        trunks.setMatrixAt(i, dummy.matrix)
      })
      trunks.instanceMatrix.needsUpdate = true
      grp.add(trunks)

      if (greens.length) {
        greens.forEach((t, i) => {
          dummy.position.set(t.x, 6.2 * t.scale, t.z)
          dummy.scale.set(t.scale * 1.15, t.scale * 0.85, t.scale * 1.15)
          dummy.updateMatrix()
          gMesh.setMatrixAt(i, dummy.matrix)
        })
        gMesh.instanceMatrix.needsUpdate = true
        grp.add(gMesh)
      }
      if (reds.length) {
        reds.forEach((t, i) => {
          dummy.position.set(t.x, 6.4 * t.scale, t.z)
          dummy.scale.set(t.scale, t.scale * 0.9, t.scale)
          dummy.updateMatrix()
          rMesh.setMatrixAt(i, dummy.matrix)
        })
        rMesh.instanceMatrix.needsUpdate = true
        grp.add(rMesh)
      }
    }

    for (const [key, list] of lampBuckets.entries()) {
      const [cx, cz] = key.split(',').map(Number)
      const grp = this.getChunkGroup(cx * CHUNK_SIZE - WORLD_HALF_X + 10, cz * CHUNK_SIZE - 1200 + 10)
      const poles = new THREE.InstancedMesh(poleGeo, poleMat, list.length)
      list.forEach((l, i) => {
        dummy.position.set(l.x, 4.3, l.z)
        dummy.scale.set(1, 1, 1)
        dummy.updateMatrix()
        poles.setMatrixAt(i, dummy.matrix)
      })
      poles.instanceMatrix.needsUpdate = true
      grp.add(poles)
    }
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

  /** 广汽埃安 Aion Y 半写实 3D 车模与第一人称高坐姿驾驶舱 */
  private buildPlayerAionY() {
    const root = new THREE.Group()
    const exterior = new THREE.Group()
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
      exterior.add(sideTrim)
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
      exterior.add(mirror)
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
      exterior.add(mainEye, wing1, wing2)
    }

    const brakeMat = new THREE.MeshBasicMaterial({ color: 0xd93025 })
    const tailStrip = new THREE.Mesh(new THREE.BoxGeometry(dim.halfWidth * 1.84, 0.1, 0.07), brakeMat)
    tailStrip.position.set(0, 1.06, -dim.halfLength + 0.01)
    for (const sx of [-0.74, 0.74]) {
      const tailBlock = new THREE.Mesh(new THREE.BoxGeometry(0.36, 0.16, 0.08), brakeMat)
      tailBlock.position.set(sx, 1.06, -dim.halfLength + 0.02)
      exterior.add(tailBlock)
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
    exterior.add(lowerBumper, mainBody, cabinGlass, roof, spoiler, tailStrip, highBrake, badge, plateBack)
    exterior.traverse(obj => {
      if (obj instanceof THREE.Mesh) {
        obj.castShadow = !this.night
        obj.receiveShadow = true
      }
    })

    if (this.night) {
      const cone = new THREE.Mesh(
        new THREE.ConeGeometry(4.4, 24, 16, 1, true),
        new THREE.MeshBasicMaterial({ color: 0xfff0c2, transparent: true, opacity: 0.09, side: THREE.DoubleSide, depthWrite: false }),
      )
      cone.rotation.x = -Math.PI / 2
      cone.position.set(0, 0.65, dim.halfLength + 12)
      exterior.add(cone)
    }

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
      exterior.add(pivot)
      if (isFront) this.frontWheels.push(pivot)
      this.allWheels.push(wheel)
    }

    const cockpit = new THREE.Group()
    cockpit.visible = false
    const dashMat = new THREE.MeshStandardMaterial({ color: 0x222832, roughness: 0.7 })
    const hood = new THREE.Mesh(new THREE.BoxGeometry(1.78, 0.1, 1.3), bodyMat)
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
    return { root, exterior, cockpit, wheel, brakeMat }
  }

  syncDynamicEntities(entities: readonly DynamicEntity[]) {
    while (this.dynamicGroup.children.length) {
      this.dynamicGroup.remove(this.dynamicGroup.children[0])
    }
    this.dynamicMeshes = []
    for (const entity of entities) {
      const built = this.buildDynamicMesh(entity)
      this.dynamicGroup.add(built.group)
      this.dynamicMeshes.push({
        group: built.group,
        entity,
        hazardMats: built.hazardMats,
        leftLeg: built.leftLeg,
        rightLeg: built.rightLeg,
      })
    }
  }

  private buildDynamicMesh(entity: DynamicEntity): {
    group: THREE.Group
    hazardMats: THREE.MeshBasicMaterial[]
    leftLeg?: THREE.Object3D
    rightLeg?: THREE.Object3D
  } {
    const g = new THREE.Group()
    const hazardMats: THREE.MeshBasicMaterial[] = []

    if (entity.visual === 'pedestrian') {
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
      g.add(head, hair, torso, leftLeg, rightLeg)
      return { group: g, hazardMats, leftLeg, rightLeg }
    }

    if (entity.visual === 'puddle') {
      const water = new THREE.Mesh(
        new THREE.CylinderGeometry(entity.halfWidth, entity.halfWidth * 1.06, 0.06, 18),
        new THREE.MeshStandardMaterial({ color: 0x457c8f, roughness: 0.1, metalness: 0.55, transparent: true, opacity: 0.72 }),
      )
      water.scale.z = entity.halfLength / entity.halfWidth
      water.position.y = 0.04
      g.add(water)
      return { group: g, hazardMats }
    }

    if (entity.visual === 'roadwork') {
      const bar = new THREE.Mesh(new THREE.BoxGeometry(entity.halfWidth * 1.88, 0.96, 0.72), new THREE.MeshLambertMaterial({ color: 0xebad28 }))
      bar.position.y = 0.48
      const stripe = new THREE.Mesh(new THREE.BoxGeometry(entity.halfWidth * 1.9, 0.24, 0.76), new THREE.MeshBasicMaterial({ color: 0x222a32 }))
      stripe.position.y = 0.62
      g.add(bar, stripe)
      const coneGeo = new THREE.ConeGeometry(0.3, 0.86, 8)
      const coneMat = new THREE.MeshLambertMaterial({ color: 0xe3562d })
      for (const cx of [-entity.halfWidth * 0.72, entity.halfWidth * 0.72]) {
        for (const cz of [-1.2, 1.2]) {
          const cone = new THREE.Mesh(coneGeo, coneMat)
          cone.position.set(cx, 0.43, cz)
          g.add(cone)
        }
      }
      return { group: g, hazardMats }
    }

    if (entity.visual === 'ebike') {
      const bike = new THREE.Mesh(new THREE.BoxGeometry(0.7, 0.7, 1.9), new THREE.MeshStandardMaterial({ color: entity.color, roughness: 0.42 }))
      bike.position.y = 0.44
      const rider = new THREE.Mesh(new THREE.BoxGeometry(0.54, 0.68, 0.46), new THREE.MeshLambertMaterial({ color: 0x2f495e }))
      rider.position.set(0, 1.04, -0.1)
      const helmet = new THREE.Mesh(new THREE.SphereGeometry(0.23, 10, 10), new THREE.MeshBasicMaterial({ color: 0xf2b632 }))
      helmet.position.set(0, 1.52, -0.05)
      g.add(bike, rider, helmet)
      return { group: g, hazardMats }
    }

    const bodyMat = new THREE.MeshStandardMaterial({ color: entity.color, roughness: 0.34, metalness: 0.35 })
    const glassMat = new THREE.MeshStandardMaterial({ color: 0x263847, roughness: 0.18, metalness: 0.5 })
    const tireMat = new THREE.MeshLambertMaterial({ color: 0x1b2026 })
    const tireGeo = new THREE.CylinderGeometry(0.34, 0.34, 0.26, 10)
    tireGeo.rotateZ(Math.PI / 2)

    if (entity.visual === 'truck') {
      const cargo = new THREE.Mesh(new THREE.BoxGeometry(entity.halfWidth * 1.92, 1.82, entity.halfLength * 1.32), new THREE.MeshStandardMaterial({ color: 0xe5e0d4, roughness: 0.65 }))
      cargo.position.set(0, 1.34, -0.82)
      const cab = new THREE.Mesh(new THREE.BoxGeometry(entity.halfWidth * 1.82, 1.48, entity.halfLength * 0.56), bodyMat)
      cab.position.set(0, 1.08, entity.halfLength * 0.62)
      g.add(cargo, cab)
    } else {
      const bodyH = entity.visual === 'coupe' ? 0.54 : 0.66
      const body = new THREE.Mesh(new THREE.BoxGeometry(entity.halfWidth * 1.94, bodyH, entity.halfLength * 1.96), bodyMat)
      body.position.y = 0.32 + bodyH / 2
      const topH = entity.visual === 'suv' ? 0.68 : entity.visual === 'coupe' ? 0.44 : 0.52
      const top = new THREE.Mesh(new THREE.BoxGeometry(entity.halfWidth * 1.62, topH, entity.halfLength * 1.06), glassMat)
      top.position.set(0, 0.32 + bodyH + topH / 2 - 0.04, -0.1)
      g.add(body, top)
    }

    for (const [wx, wz] of [
      [-entity.halfWidth * 0.92, entity.halfLength * 0.62],
      [entity.halfWidth * 0.92, entity.halfLength * 0.62],
      [-entity.halfWidth * 0.92, -entity.halfLength * 0.62],
      [entity.halfWidth * 0.92, -entity.halfLength * 0.62],
    ]) {
      const w = new THREE.Mesh(tireGeo, tireMat)
      w.position.set(wx, 0.34, wz)
      g.add(w)
    }

    if (entity.category === 'traffic') {
      const tail = new THREE.Mesh(new THREE.BoxGeometry(entity.halfWidth * 1.65, 0.12, 0.08), new THREE.MeshBasicMaterial({ color: 0xe33b2e }))
      tail.position.set(0, 0.72, -entity.halfLength - 0.02)
      const head = new THREE.Mesh(new THREE.BoxGeometry(entity.halfWidth * 1.55, 0.12, 0.08), new THREE.MeshBasicMaterial({ color: 0xfff5d8 }))
      head.position.set(0, 0.7, entity.halfLength + 0.02)
      g.add(tail, head)
    } else if (entity.hazardLights) {
      const hMat = new THREE.MeshBasicMaterial({ color: 0xffa62b })
      hazardMats.push(hMat)
      for (const sx of [-entity.halfWidth * 0.75, entity.halfWidth * 0.75]) {
        for (const sz of [-entity.halfLength - 0.02, entity.halfLength + 0.02]) {
          const blink = new THREE.Mesh(new THREE.BoxGeometry(0.24, 0.14, 0.08), hMat)
          blink.position.set(sx, 0.7, sz)
          g.add(blink)
        }
      }
    }

    if (!this.night) {
      g.traverse(obj => {
        if (obj instanceof THREE.Mesh) {
          obj.castShadow = true
          obj.receiveShadow = true
        }
      })
    }

    return { group: g, hazardMats }
  }

  resize(width: number, height: number) {
    if (!width || !height) return
    this.renderer.setSize(width, height, false)
    this.camera.aspect = width / height
    this.camera.updateProjectionMatrix()
  }

  render(engine: DriveEngine3D, mode: CameraMode, braking: boolean, showHitbox: boolean, dt: number) {
    const s = engine.state
    this.updateActiveChunks(s.x, s.z)

    // 阴影锥跟随玩家按 4m 网格量化移动，避免行驶时建筑与车身阴影边缘高频抖动。
    if (this.sunLight.castShadow) {
      const qx = Math.round(s.x / 4) * 4
      const qz = Math.round(s.z / 4) * 4
      this.sunLight.target.position.set(qx, 0, qz)
      this.sunLight.position.set(qx + this.sunOffset.x, this.sunOffset.y, qz + this.sunOffset.z)
    }

    this.playerGroup.position.set(s.x, s.y, s.z)
    this.playerGroup.rotation.set(-s.pitch, s.yaw, 0, 'YXZ')
    this.exteriorGroup.visible = mode !== 'first'
    this.cockpitGroup.visible = mode === 'first'
    this.brakeLightMat.color.setHex(braking ? 0xff2a1c : 0xc92820)
    for (const fw of this.frontWheels) fw.rotation.y = s.steerAngle
    for (const w of this.allWheels) w.rotation.x = s.wheelSpin
    this.steeringWheel.rotation.z = -s.steerAngle * 2.6

    const hazardOn = Math.floor(s.elapsed * 2.4) % 2 === 0
    for (const item of this.dynamicMeshes) {
      const e = item.entity
      // 距离玩家 > 650m 的动态实体跳过渲染细节
      const visible = Math.hypot(e.x - s.x, e.z - s.z) <= 680
      item.group.visible = visible
      if (!visible) continue
      item.group.position.set(e.x, e.y, e.z)
      item.group.rotation.set(-e.pitch, e.yaw, 0, 'YXZ')
      for (const hm of item.hazardMats) hm.color.setHex(hazardOn ? 0xffae2b : 0x452b10)
      if (item.leftLeg && item.rightLeg) {
        const swing = e.speed > 0.2 ? Math.sin(e.walkPhase ?? 0) * 0.52 : 0
        item.leftLeg.rotation.x = swing
        item.rightLeg.rotation.x = -swing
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
    }

    for (const b of this.boats) {
      b.mesh.position.x += b.dir * b.speed * dt
      if (b.mesh.position.x > 1450) b.mesh.position.x = -1450
      if (b.mesh.position.x < -1450) b.mesh.position.x = 1450
    }
    const pulse = 1 + Math.sin(s.elapsed * 3.5) * 0.08
    const ty = roadHeightAt(engine.order.targetX, engine.order.targetZ)
    this.beaconRing.position.set(engine.order.targetX, ty + 0.14, engine.order.targetZ)
    this.beaconBeam.position.set(engine.order.targetX, ty + 47.5, engine.order.targetZ)
    this.beaconRing.scale.set(pulse, pulse, 1)
    this.beaconRing.visible = engine.hasActiveTarget
    this.beaconBeam.visible = engine.hasActiveTarget && !engine.insideTarget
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
    const { fx, fz, rx, rz } = obbAxes(s.yaw)
    const desiredPos = new THREE.Vector3()
    const desiredLook = new THREE.Vector3()

    if (mode === 'first') {
      desiredPos.set(s.x + rx * 0.38 + fx * 0.14, s.y + 1.42, s.z + rz * 0.38 + fz * 0.14)
      desiredLook.set(s.x + rx * 0.28 + fx * 36, s.y + 1.32 + Math.sin(s.pitch) * 24, s.z + rz * 0.28 + fz * 36)
      this.camera.position.copy(desiredPos)
      this.camera.lookAt(desiredLook)
      this.camPos.copy(desiredPos)
      this.camLook.copy(desiredLook)
      this.camReady = true
      return
    }

    if (mode === 'top') {
      desiredPos.set(s.x - fx * 22, s.y + 110, s.z - fz * 22)
      desiredLook.set(s.x + fx * 18, s.y, s.z + fz * 18)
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

  dispose() {
    this.disposed = true
    for (const tex of this.textures) tex.dispose()
    this.envTex?.dispose()
    this.envTex = null
    this.placeholderGeos.forEach(g => g.dispose())
    this.placeholderMats.forEach(m => m.dispose())
    this.placeholderGeos = []
    this.placeholderMats = []
    this.buildingPlaceholders.clear()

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
