/**
 * 网约车专属 3D 场景演出、视觉指引与 GLB 精模热替换模块（与地图/建筑渲染完全解耦）：
 * 1. 路边发光停靠泊位框（对齐道路方向 + 四角 L 标 + 地面动态导引箭头 + 地面文字标识 + 远距光柱）
 * 2. 候车乘客 3D 人物（招手待乘 / 迈步上车 / 终点下车挥别）—— 支持按乘客 ID 自动热替换为 Blender GLB 精模
 * 3. 3D 电子监控测速龙门架 & 网约车港湾候车亭 & 碰瓷男子 —— 监听 manifest.json，入库即自动无感升级为精模
 * 4. 3D 世界坐标到 2D 屏幕坐标投影（供 HUD 精准悬浮「乘客位置」与「上车/下客停靠区」追踪标牌）
 */
import * as THREE from 'three'
import { clone as cloneSkinned } from 'three/addons/utils/SkeletonUtils.js'
import { GZ_TRAFFIC_CAMERAS, resolvePassengerAssetId } from '../../shared/taxi'
import type { TaxiOrderStage, TaxiPassengerLook, TaxiStopGeometry, TrafficCameraPoint } from '../../shared/taxi'
import { AssetRegistry, findNodeByName } from './assetRegistry'
import type { LoadedSceneTemplate } from './assetRegistry'
import { obbAxes } from './collision3d'
import { roadHeightAt } from './world'

/** 首批及后续支持自动从 manifest.json 热替换升级的网约车专属 GLB 资产清单 */
export const TAXI_HOTSWAP_SLOTS = [
  { id: 'gz-prop-camera-gantry', label: '电子眼龙门架' },
  { id: 'gz-prop-redlight-camera', label: '路口电子警察' },
  { id: 'gz-prop-taxi-bay-shelter', label: '港湾候车亭' },
  { id: 'gz-pax-aunt-fang', label: '方姨' },
  { id: 'gz-pax-office-chen', label: '陈先生' },
  { id: 'gz-pax-lady-lin', label: '林小姐' },
  { id: 'gz-pax-uncle-wang', label: '王伯' },
  { id: 'gz-pax-youth-qiang', label: '阿强' },
  { id: 'gz-pax-mom-su', label: '苏女士' },
  { id: 'gz-npc-scammer', label: '碰瓷男子' },
] as const

export interface TaxiHotSwapSummary {
  loadedIds: string[]
  totalSlots: number
  text: string
}

export interface ScammerPoseInput {
  x: number
  z: number
  yaw: number
  walking: boolean
}

export interface TaxiVisualInput {
  stage: TaxiOrderStage
  stop: TaxiStopGeometry | null
  passengerName?: string
  passengerLook: TaxiPassengerLook | null
  /** 上车 / 下车动画进度 0..1 */
  animProgress: number
  /** 玩家车是否已驶入停靠泊位 */
  insideStop: boolean
  /** 玩家车是否已在泊位内停稳 */
  parkedInStop: boolean
  carX: number
  carZ: number
  carYaw: number
  carPitch?: number
  turnSignal?: 'none' | 'left' | 'right'
  hazardOn?: boolean
  boosting?: boolean
  elapsed: number
  /** 当前 3D 道路上活跃的碰瓷行人位置（入库 gz-npc-scammer 后自动以精模贴合覆盖） */
  scammerPose?: ScammerPoseInput | null
}

export interface ScreenMarkerProjection {
  visible: boolean
  /** 是否在屏幕视野内部（false 表示已贴边指向视野外目标） */
  clamped: boolean
  x: number
  y: number
  edgeAngleDeg: number
  distanceM: number
}

export interface TaxiProjectedMarkers {
  passenger: ScreenMarkerProjection
  stopZone: ScreenMarkerProjection
}

interface CharacterAnimRig {
  assetId: string
  wrapper: THREE.Group
  leftLeg: THREE.Object3D | null
  rightLeg: THREE.Object3D | null
  leftArm: THREE.Object3D | null
  rightArm: THREE.Object3D | null
  rest: {
    llx: number
    rlx: number
    lax: number
    rax: number
    raz: number
  }
}

interface CameraRigEntry {
  cam: TrafficCameraPoint
  group: THREE.Group
  proceduralGroup: THREE.Group
  glbSlot: THREE.Group
  flashMat: THREE.MeshBasicMaterial
  signTex: THREE.CanvasTexture | null
  upgraded: boolean
}

const EMPTY_MARKER: ScreenMarkerProjection = {
  visible: false,
  clamped: false,
  x: 0,
  y: 0,
  edgeAngleDeg: 0,
  distanceM: 0,
}

function createStopBayTexture(label: string, accentHex: string): THREE.CanvasTexture {
  const canvas = document.createElement('canvas')
  canvas.width = 256
  canvas.height = 512
  const ctx = canvas.getContext('2d')!
  ctx.clearRect(0, 0, 256, 512)

  ctx.fillStyle = `${accentHex}24`
  ctx.fillRect(14, 14, 228, 484)

  ctx.strokeStyle = accentHex
  ctx.lineWidth = 10
  ctx.setLineDash([28, 16])
  ctx.strokeRect(16, 16, 224, 480)
  ctx.setLineDash([])

  ctx.beginPath()
  ctx.arc(128, 200, 62, 0, Math.PI * 2)
  ctx.fillStyle = `${accentHex}38`
  ctx.fill()
  ctx.lineWidth = 7
  ctx.strokeStyle = '#ffffff'
  ctx.stroke()

  ctx.fillStyle = '#ffffff'
  ctx.font = 'bold 78px "Microsoft YaHei", sans-serif'
  ctx.textAlign = 'center'
  ctx.textBaseline = 'middle'
  ctx.fillText('P', 128, 204)

  ctx.font = 'bold 34px "Microsoft YaHei", sans-serif'
  ctx.fillStyle = '#ffffff'
  ctx.fillText(label, 128, 326)

  ctx.fillStyle = accentHex
  for (let i = 0; i < 2; i++) {
    const baseY = 408 + i * 38
    ctx.beginPath()
    ctx.moveTo(128, baseY - 22)
    ctx.lineTo(176, baseY + 6)
    ctx.lineTo(156, baseY + 6)
    ctx.lineTo(128, baseY - 10)
    ctx.lineTo(100, baseY + 6)
    ctx.lineTo(80, baseY + 6)
    ctx.closePath()
    ctx.fill()
  }

  const tex = new THREE.CanvasTexture(canvas)
  tex.colorSpace = THREE.SRGBColorSpace
  tex.anisotropy = 4
  return tex
}

function createSpeedLimitSignTexture(limitKmh: number): THREE.CanvasTexture {
  const signCanvas = document.createElement('canvas')
  signCanvas.width = 256
  signCanvas.height = 128
  const sctx = signCanvas.getContext('2d')!
  sctx.fillStyle = '#0f4c81'
  sctx.fillRect(0, 0, 256, 128)
  sctx.strokeStyle = '#ffffff'
  sctx.lineWidth = 8
  sctx.strokeRect(6, 6, 244, 116)
  sctx.fillStyle = '#ffffff'
  sctx.font = 'bold 28px "Microsoft YaHei", sans-serif'
  sctx.textAlign = 'center'
  sctx.fillText('电子监控 限速', 128, 44)
  sctx.fillStyle = '#ffd54f'
  sctx.font = 'bold 54px "Microsoft YaHei", sans-serif'
  sctx.fillText(`${limitKmh}`, 128, 102)
  const signTex = new THREE.CanvasTexture(signCanvas)
  signTex.colorSpace = THREE.SRGBColorSpace
  return signTex
}

function createShelterSignTexture(title: string): THREE.CanvasTexture {
  const canvas = document.createElement('canvas')
  canvas.width = 256
  canvas.height = 512
  const ctx = canvas.getContext('2d')!
  ctx.fillStyle = '#0d8a68'
  ctx.fillRect(0, 0, 256, 512)
  ctx.strokeStyle = '#a7f3d0'
  ctx.lineWidth = 10
  ctx.strokeRect(10, 10, 236, 492)

  ctx.fillStyle = '#ffffff'
  ctx.font = 'bold 42px "Microsoft YaHei", sans-serif'
  ctx.textAlign = 'center'
  ctx.fillText('网约车', 128, 110)
  ctx.fillText('上车点', 128, 166)

  ctx.fillStyle = '#fef08a'
  ctx.font = 'bold 88px "Microsoft YaHei", sans-serif'
  ctx.fillText('P', 128, 290)

  ctx.fillStyle = '#ecfdf5'
  ctx.font = 'bold 26px "Microsoft YaHei", sans-serif'
  const clean = title.length > 8 ? `${title.slice(0, 8)}…` : title
  ctx.fillText(clean, 128, 405)

  const tex = new THREE.CanvasTexture(canvas)
  tex.colorSpace = THREE.SRGBColorSpace
  return tex
}

/** 查找角色模型中的常用四肢骨骼或枢轴节点（兼容 Rigify / 简模 Empty 命名） */
function findFirstNode(root: THREE.Object3D, names: readonly string[]): THREE.Object3D | null {
  for (const name of names) {
    const found = findNodeByName(root, name)
    if (found) return found
  }
  return null
}

/** 将克隆出的 GLB 包裹并贴合到地面 y=0，按目标身高/高度温和缩放（避免异常尺寸） */
function wrapAndGroundModel(
  cloned: THREE.Object3D,
  targetHeight?: number,
  targetSpanX?: number,
): THREE.Group {
  const wrapper = new THREE.Group()
  wrapper.add(cloned)
  wrapper.updateMatrixWorld(true)

  const box = new THREE.Box3().setFromObject(cloned)
  const size = new THREE.Vector3()
  const center = new THREE.Vector3()
  box.getSize(size)
  box.getCenter(center)

  let scaleY = 1
  let scaleX = 1
  let scaleZ = 1

  if (targetHeight && size.y > 0.05) {
    const uniform = targetHeight / size.y
    scaleX = uniform
    scaleY = uniform
    scaleZ = uniform
  }
  if (targetSpanX && size.x * scaleX > 0.2) {
    // 龙门架允许按实际车道跨度单独拉伸 X 轴，保证稳稳跨越双向车道两侧
    scaleX = targetSpanX / size.x
  }

  cloned.scale.multiply(new THREE.Vector3(scaleX, scaleY, scaleZ))
  cloned.updateMatrixWorld(true)

  const fittedBox = new THREE.Box3().setFromObject(cloned)
  const fittedCenter = new THREE.Vector3()
  fittedBox.getCenter(fittedCenter)
  cloned.position.x -= fittedCenter.x
  cloned.position.z -= fittedCenter.z
  cloned.position.y -= fittedBox.min.y

  cloned.traverse(obj => {
    if (obj instanceof THREE.Mesh) {
      obj.castShadow = true
      obj.receiveShadow = true
    }
  })

  return wrapper
}

/** 尝试将动态 CanvasTexture 贴入精模中的 SignFace / Sign 空白牌面节点 */
function applyCanvasToSignNode(
  root: THREE.Object3D,
  tex: THREE.CanvasTexture,
  ownMaterials: THREE.Material[],
): boolean {
  const target = findFirstNode(root, ['SignFace', 'Sign', 'BoardFace', 'ScreenFace'])
  if (!target) return false
  let applied = false
  target.traverse(obj => {
    if (obj instanceof THREE.Mesh) {
      const mat = new THREE.MeshBasicMaterial({ map: tex, side: THREE.DoubleSide })
      ownMaterials.push(mat)
      obj.material = mat
      applied = true
    }
  })
  return applied
}

export class TaxiVisuals {
  readonly root = new THREE.Group()

  private assets: AssetRegistry
  private ownsAssets: boolean
  private disposed = false

  // 自己创建的动态贴图与材质（dispose 时独立释放，不动 AssetRegistry 托管资源）
  private dynamicTextures: THREE.Texture[] = []
  private dynamicMaterials: THREE.Material[] = []

  // 已成功从 manifest.json 加载并激活热替换的资产集合
  private loadedAssetIds = new Set<string>()
  private requestedAssetIds = new Set<string>()

  // === 1. 停靠泊位组 ===
  private stopGroup = new THREE.Group()
  private bayPlane: THREE.Mesh
  private bayPickupTex: THREE.CanvasTexture
  private bayDropoffTex: THREE.CanvasTexture
  private bayMat: THREE.MeshBasicMaterial
  private borderMat: THREE.MeshBasicMaterial
  private chevronGroup = new THREE.Group()
  private chevronMat: THREE.MeshBasicMaterial
  private pillarMat: THREE.MeshBasicMaterial
  private outerRing: THREE.Mesh
  private outerRingMat: THREE.MeshBasicMaterial
  private tallBeam: THREE.Mesh
  private tallBeamMat: THREE.MeshBasicMaterial

  // === 1.5 网约车港湾候车亭（gz-prop-taxi-bay-shelter 入库后自动在激活泊位路边展开） ===
  private shelterGroup = new THREE.Group()
  private shelterTemplate: LoadedSceneTemplate | null = null
  private shelterInstance: THREE.Group | null = null
  private shelterLastPoiId = ''

  // === 2. 乘客 3D 实体与头顶定位标（程序化兜底 + 具名 GLB 精模热替换槽） ===
  private paxGroup = new THREE.Group()
  private paxProceduralGroup = new THREE.Group()
  private paxGlbSlot = new THREE.Group()
  private paxCoatMat: THREE.MeshLambertMaterial
  private paxPantsMat: THREE.MeshLambertMaterial
  private paxBagMat: THREE.MeshLambertMaterial
  private paxLeftLeg: THREE.Mesh
  private paxRightLeg: THREE.Mesh
  private paxLeftArm: THREE.Mesh
  private paxRightArm: THREE.Mesh
  private paxRing: THREE.Mesh
  private paxDiamond: THREE.Mesh
  private paxBeaconBeam: THREE.Mesh
  private paxRigs = new Map<string, CharacterAnimRig>()
  private activePaxRig: CharacterAnimRig | null = null

  // === 2.5 碰瓷男子 GLB 精模热替换槽（gz-npc-scammer 入库后自动激活） ===
  private scammerGroup = new THREE.Group()
  private scammerRig: CharacterAnimRig | null = null

  // === 3. 广州 3D 电子监控抓拍龙门架 / 路口悬臂电子眼（支持 gz-prop-camera-gantry 自动热替换） ===
  private cameraRigs: CameraRigEntry[] = []

  // === 4. 玩家车辆 3D 左右转向灯 / 双闪警示灯 / Shift 深踩电驱加速尾光 ===
  private carLightsGroup = new THREE.Group()
  private leftSignalGroup = new THREE.Group()
  private rightSignalGroup = new THREE.Group()
  private boostGlowMesh: THREE.Mesh

  // 当前帧缓存的世界坐标，用于 3D -> 2D 屏幕投影标牌
  private paxWorldPos = new THREE.Vector3()
  private stopWorldPos = new THREE.Vector3()
  private paxVisible = false
  private stopVisible = false
  private lastCarX = 0
  private lastCarZ = 0
  private projVec = new THREE.Vector3()

  constructor(scene: THREE.Scene, sharedAssets?: AssetRegistry, night = false) {
    this.root.name = 'TaxiGameplayVisuals'
    if (sharedAssets) {
      this.assets = sharedAssets
      this.ownsAssets = false
    } else {
      this.assets = new AssetRegistry(night)
      this.ownsAssets = true
    }

    // --- 停靠泊位（宽 4.4m × 长 7.6m，严格平行道路顺行方向） ---
    this.bayPickupTex = createStopBayTexture('上车停靠', '#22e3a8')
    this.bayDropoffTex = createStopBayTexture('下客停靠', '#f2b632')
    this.bayMat = new THREE.MeshBasicMaterial({
      map: this.bayPickupTex,
      transparent: true,
      opacity: 0.92,
      side: THREE.DoubleSide,
      depthWrite: false,
    })
    this.bayPlane = new THREE.Mesh(new THREE.PlaneGeometry(4.4, 7.6), this.bayMat)
    this.bayPlane.rotation.x = -Math.PI / 2
    this.bayPlane.rotation.z = Math.PI
    this.bayPlane.position.y = 0.12
    this.stopGroup.add(this.bayPlane)

    // 四角 L 型发光角标与低矮护角光柱
    this.borderMat = new THREE.MeshBasicMaterial({ color: 0x22e3a8, transparent: true, opacity: 0.95 })
    this.pillarMat = new THREE.MeshBasicMaterial({ color: 0x22e3a8, transparent: true, opacity: 0.35, depthWrite: false })
    const cornerGeoX = new THREE.BoxGeometry(1.15, 0.08, 0.22)
    const cornerGeoZ = new THREE.BoxGeometry(0.22, 0.08, 1.35)
    const pillarGeo = new THREE.CylinderGeometry(0.06, 0.09, 1.15, 8)
    for (const sx of [-1, 1]) {
      for (const sz of [-1, 1]) {
        const cx = sx * 2.2
        const cz = sz * 3.8
        const bx = new THREE.Mesh(cornerGeoX, this.borderMat)
        bx.position.set(cx - sx * 0.56, 0.14, cz)
        const bz = new THREE.Mesh(cornerGeoZ, this.borderMat)
        bz.position.set(cx, 0.14, cz - sz * 0.66)
        const pil = new THREE.Mesh(pillarGeo, this.pillarMat)
        pil.position.set(cx, 0.62, cz)
        this.stopGroup.add(bx, bz, pil)
      }
    }

    // 地面呼吸外框环（显示实际判定容差范围）
    this.outerRingMat = new THREE.MeshBasicMaterial({
      color: 0x22e3a8,
      transparent: true,
      opacity: 0.45,
      side: THREE.DoubleSide,
      depthWrite: false,
    })
    this.outerRing = new THREE.Mesh(new THREE.RingGeometry(4.6, 5.15, 42), this.outerRingMat)
    this.outerRing.rotation.x = -Math.PI / 2
    this.outerRing.position.y = 0.09
    this.stopGroup.add(this.outerRing)

    // 车位前方进位引导光带
    this.chevronMat = new THREE.MeshBasicMaterial({ color: 0x6bffce, transparent: true, opacity: 0.8, depthWrite: false })
    for (let i = 0; i < 3; i++) {
      const barL = new THREE.Mesh(new THREE.BoxGeometry(1.1, 0.05, 0.2), this.chevronMat)
      barL.position.set(-0.46, 0.15, -5.2 - i * 1.45)
      barL.rotation.y = 0.52
      const barR = new THREE.Mesh(new THREE.BoxGeometry(1.1, 0.05, 0.2), this.chevronMat)
      barR.position.set(0.46, 0.15, -5.2 - i * 1.45)
      barR.rotation.y = -0.52
      this.chevronGroup.add(barL, barR)
    }
    this.stopGroup.add(this.chevronGroup)

    // 远距高空半透明导航光柱
    this.tallBeamMat = new THREE.MeshBasicMaterial({
      color: 0x22e3a8,
      transparent: true,
      opacity: 0.16,
      side: THREE.DoubleSide,
      depthWrite: false,
    })
    this.tallBeam = new THREE.Mesh(new THREE.CylinderGeometry(1.6, 3.2, 85, 18, 1, true), this.tallBeamMat)
    this.tallBeam.position.y = 42.5
    this.stopGroup.add(this.tallBeam)

    this.stopGroup.visible = false
    this.root.add(this.stopGroup)

    // --- 网约车港湾候车亭容器（入库 gz-prop-taxi-bay-shelter 后自动显示） ---
    this.shelterGroup.visible = false
    this.root.add(this.shelterGroup)

    // --- 候车 / 上下车 3D 乘客人物（程序化简模 + 精模热替换槽） ---
    const skinMat = new THREE.MeshLambertMaterial({ color: 0xf4c8a4 })
    const hairMat = new THREE.MeshLambertMaterial({ color: 0x1e1d24 })
    this.paxCoatMat = new THREE.MeshLambertMaterial({ color: 0xe67e51 })
    this.paxPantsMat = new THREE.MeshLambertMaterial({ color: 0x2d3848 })
    this.paxBagMat = new THREE.MeshLambertMaterial({ color: 0xf4d35e })

    const head = new THREE.Mesh(new THREE.SphereGeometry(0.19, 12, 12), skinMat)
    head.position.y = 1.60
    const hair = new THREE.Mesh(new THREE.SphereGeometry(0.20, 12, 8, 0, Math.PI * 2, 0, Math.PI * 0.58), hairMat)
    hair.position.y = 1.62
    const torso = new THREE.Mesh(new THREE.BoxGeometry(0.44, 0.62, 0.26), this.paxCoatMat)
    torso.position.y = 1.10

    const legGeo = new THREE.BoxGeometry(0.15, 0.74, 0.17)
    legGeo.translate(0, -0.37, 0)
    this.paxLeftLeg = new THREE.Mesh(legGeo, this.paxPantsMat)
    this.paxLeftLeg.position.set(0.12, 0.78, 0)
    this.paxRightLeg = new THREE.Mesh(legGeo, this.paxPantsMat)
    this.paxRightLeg.position.set(-0.12, 0.78, 0)

    const armGeo = new THREE.BoxGeometry(0.13, 0.56, 0.14)
    armGeo.translate(0, -0.26, 0)
    this.paxLeftArm = new THREE.Mesh(armGeo, this.paxCoatMat)
    this.paxLeftArm.position.set(0.29, 1.36, 0)
    this.paxRightArm = new THREE.Mesh(armGeo, this.paxCoatMat)
    this.paxRightArm.position.set(-0.29, 1.36, 0)

    const bag = new THREE.Mesh(new THREE.BoxGeometry(0.24, 0.30, 0.16), this.paxBagMat)
    bag.position.set(0.04, -0.58, 0.04)
    this.paxLeftArm.add(bag)

    this.paxProceduralGroup.add(
      head, hair, torso,
      this.paxLeftLeg, this.paxRightLeg,
      this.paxLeftArm, this.paxRightArm,
    )

    // 脚下亮青人物定位环 + 头顶旋转发光菱形标 + 细光束（精模替换后依然保留，保证定位清晰）
    this.paxRing = new THREE.Mesh(
      new THREE.RingGeometry(0.55, 0.78, 28),
      new THREE.MeshBasicMaterial({ color: 0x38f2d4, side: THREE.DoubleSide, transparent: true, opacity: 0.9, depthWrite: false }),
    )
    this.paxRing.rotation.x = -Math.PI / 2
    this.paxRing.position.y = 0.08

    this.paxDiamond = new THREE.Mesh(
      new THREE.OctahedronGeometry(0.32, 0),
      new THREE.MeshBasicMaterial({ color: 0x38f2d4 }),
    )
    this.paxDiamond.position.y = 2.55

    this.paxBeaconBeam = new THREE.Mesh(
      new THREE.CylinderGeometry(0.16, 0.45, 22, 12, 1, true),
      new THREE.MeshBasicMaterial({ color: 0x38f2d4, transparent: true, opacity: 0.14, side: THREE.DoubleSide, depthWrite: false }),
    )
    this.paxBeaconBeam.position.y = 11.2

    this.paxGroup.add(
      this.paxProceduralGroup,
      this.paxGlbSlot,
      this.paxRing,
      this.paxDiamond,
      this.paxBeaconBeam,
    )
    this.paxGroup.visible = false
    this.root.add(this.paxGroup)

    // --- 碰瓷男子精模专属挂载容器 ---
    this.scammerGroup.visible = false
    this.root.add(this.scammerGroup)

    // --- 玩家网约车 3D 左右转向灯 / 双闪警示灯 + Shift 深踩电驱尾光（覆盖 Aion Y 前后四角与外后视镜） ---
    const amberMat = new THREE.MeshBasicMaterial({ color: 0xffa617 })
    const amberGlowMat = new THREE.MeshBasicMaterial({
      color: 0xffb72b,
      transparent: true,
      opacity: 0.42,
      depthWrite: false,
    })
    const lampGeo = new THREE.BoxGeometry(0.24, 0.11, 0.14)
    const mirrorLampGeo = new THREE.BoxGeometry(0.08, 0.05, 0.16)
    const haloGeo = new THREE.SphereGeometry(0.22, 10, 8)

    // Three.js 车头朝 +Z，局部 +X 为车左侧，-X 为车右侧
    const addCornerLamps = (target: THREE.Group, xSign: 1 | -1) => {
      for (const [lx, ly, lz] of [
        [xSign * 0.86, 0.88, 2.24],
        [xSign * 0.86, 0.98, -2.24],
      ] as const) {
        const lamp = new THREE.Mesh(lampGeo, amberMat)
        lamp.position.set(lx, ly, lz)
        const halo = new THREE.Mesh(haloGeo, amberGlowMat)
        halo.position.set(lx, ly, lz)
        target.add(lamp, halo)
      }
      const mirrorLamp = new THREE.Mesh(mirrorLampGeo, amberMat)
      mirrorLamp.position.set(xSign * 1.09, 1.15, 0.62)
      target.add(mirrorLamp)
    }
    addCornerLamps(this.leftSignalGroup, 1)
    addCornerLamps(this.rightSignalGroup, -1)
    this.leftSignalGroup.visible = false
    this.rightSignalGroup.visible = false

    this.boostGlowMesh = new THREE.Mesh(
      new THREE.PlaneGeometry(1.75, 2.4),
      new THREE.MeshBasicMaterial({
        color: 0x38f2ff,
        transparent: true,
        opacity: 0.28,
        side: THREE.DoubleSide,
        depthWrite: false,
      }),
    )
    this.boostGlowMesh.rotation.x = -Math.PI / 2
    this.boostGlowMesh.position.set(0, 0.14, -2.95)
    this.boostGlowMesh.visible = false

    this.carLightsGroup.add(this.leftSignalGroup, this.rightSignalGroup, this.boostGlowMesh)
    this.root.add(this.carLightsGroup)

    this.buildTrafficCameraRigs()
    scene.add(this.root)

    // 启动后台无感热替换探测（manifest.json 中已入库的自动升级为精模，未入库的静默保留简模）
    this.preloadCoreTaxiGlbs()
  }

  /** 碰瓷男子 GLB 精模是否已从 manifest.json 加载完成（用于隐藏 dynamicMeshes 中的简模替身） */
  hasScammerGlb(): boolean {
    return this.scammerRig !== null
  }

  /** 查看当前已从 manifest.json 成功热替换上线的精模状态 */
  getHotSwapSummary(): TaxiHotSwapSummary {
    const loadedIds = [...this.loadedAssetIds]
    const labels = TAXI_HOTSWAP_SLOTS
      .filter(s => this.loadedAssetIds.has(s.id))
      .map(s => s.label)
    return {
      loadedIds,
      totalSlots: TAXI_HOTSWAP_SLOTS.length,
      text: labels.length
        ? `精模已热替换 ${labels.length}/${TAXI_HOTSWAP_SLOTS.length}（${labels.join(' / ')}）`
        : `精模热替换就绪 0/${TAXI_HOTSWAP_SLOTS.length}（等待 Blender GLB 入库 manifest.json 自动升级）`,
    }
  }

  /** 启动时探测电子眼龙门架、港湾候车亭与碰瓷男子 GLB，已入库则立即无缝替换 */
  private preloadCoreTaxiGlbs() {
    void this.tryUpgradeCameraGantries()
    void this.tryLoadTaxiShelter()
    void this.tryLoadScammerModel()
  }

  /** 1) 热替换 13 处电子监控测速龙门架（gz-prop-camera-gantry）与路口电子警察杆（gz-prop-redlight-camera） */
  private async tryUpgradeCameraGantries() {
    const gantryId = 'gz-prop-camera-gantry'
    const redCamId = 'gz-prop-redlight-camera'
    if (this.requestedAssetIds.has(gantryId)) return
    this.requestedAssetIds.add(gantryId)
    this.requestedAssetIds.add(redCamId)

    const [tpl, redTpl] = await Promise.all([
      this.assets.loadSceneTemplate(gantryId),
      this.assets.loadSceneTemplate(redCamId),
    ])
    if (this.disposed) return

    if (tpl) {
      this.loadedAssetIds.add(gantryId)
      for (const rig of this.cameraRigs) {
        if (rig.cam.kind !== 'speed_line' || rig.upgraded) continue
        // 放宽跨度使立柱稳落道路两侧人行道缘石外侧，不再压在 A 级路 ±11.2m 机非护栏上
        const targetSpan = rig.cam.axis === 'z' ? 26.2 : 29.8
        const cloned = tpl.scene.clone(true)
        const wrapped = wrapAndGroundModel(cloned, 7.1, targetSpan)

        // 若精模内置了 SignFace/Sign 蓝牌节点，自动贴上该测速点的动态限速数字
        if (rig.signTex) {
          const applied = applyCanvasToSignNode(wrapped, rig.signTex, this.dynamicMaterials)
          if (!applied) {
            const signMat = new THREE.MeshBasicMaterial({ map: rig.signTex, side: THREE.DoubleSide })
            this.dynamicMaterials.push(signMat)
            const sign = new THREE.Mesh(new THREE.PlaneGeometry(3.6, 1.8), signMat)
            sign.position.set(0, 6.75, 0.24)
            const signBack = new THREE.Mesh(new THREE.PlaneGeometry(3.6, 1.8), signMat)
            signBack.position.set(0, 6.75, -0.24)
            signBack.rotation.y = Math.PI
            wrapped.add(sign, signBack)
          }
        }

        rig.glbSlot.add(wrapped)
        rig.proceduralGroup.visible = false
        rig.upgraded = true
      }
    }

    if (redTpl) {
      this.loadedAssetIds.add(redCamId)
      for (const rig of this.cameraRigs) {
        if (rig.cam.kind !== 'intersection' || rig.upgraded) continue
        const cloned = redTpl.scene.clone(true)
        const wrapped = wrapAndGroundModel(cloned, 6.65)
        wrapped.position.set(13.6, 0, 13.6)
        rig.glbSlot.add(wrapped)
        rig.proceduralGroup.visible = false
        rig.upgraded = true
      }
    }
  }

  /** 2) 加载网约车港湾候车亭精模（gz-prop-taxi-bay-shelter） */
  private async tryLoadTaxiShelter() {
    const assetId = 'gz-prop-taxi-bay-shelter'
    if (this.requestedAssetIds.has(assetId)) return
    this.requestedAssetIds.add(assetId)

    const tpl = await this.assets.loadSceneTemplate(assetId)
    if (this.disposed || !tpl) return

    this.loadedAssetIds.add(assetId)
    this.shelterTemplate = tpl
    this.shelterLastPoiId = ''
  }

  /** 3) 按需加载具名乘客角色 GLB（方姨 / 陈先生 / 林小姐 / 王伯 / 阿强 / 苏女士） */
  private ensurePassengerRig(assetId: string) {
    if (this.paxRigs.has(assetId) || this.requestedAssetIds.has(assetId)) return
    this.requestedAssetIds.add(assetId)

    void this.assets.loadSceneTemplate(assetId).then(tpl => {
      if (this.disposed || !tpl) return
      const rig = this.createCharacterRig(assetId, tpl, 1.70)
      rig.wrapper.visible = false
      this.paxGlbSlot.add(rig.wrapper)
      this.paxRigs.set(assetId, rig)
      this.loadedAssetIds.add(assetId)
    })
  }

  /** 4) 加载碰瓷男子精模（gz-npc-scammer） */
  private async tryLoadScammerModel() {
    const assetId = 'gz-npc-scammer'
    if (this.requestedAssetIds.has(assetId)) return
    this.requestedAssetIds.add(assetId)

    const tpl = await this.assets.loadSceneTemplate(assetId)
    if (this.disposed || !tpl) return

    const rig = this.createCharacterRig(assetId, tpl, 1.72)
    this.scammerGroup.add(rig.wrapper)
    this.scammerRig = rig
    this.loadedAssetIds.add(assetId)
  }

  /** 克隆带骨骼/枢轴的角色 GLB 并绑定四肢动画控制引用 */
  private createCharacterRig(
    assetId: string,
    tpl: LoadedSceneTemplate,
    targetHeightM: number,
  ): CharacterAnimRig {
    const cloned = cloneSkinned(tpl.scene)
    const wrapper = wrapAndGroundModel(cloned, targetHeightM)

    const leftLeg = findFirstNode(cloned, ['Thigh.L', 'UpperLeg.L', 'Leg.L', 'LeftUpLeg', 'LeftLeg', 'LegL'])
    const rightLeg = findFirstNode(cloned, ['Thigh.R', 'UpperLeg.R', 'Leg.R', 'RightUpLeg', 'RightLeg', 'LegR'])
    const leftArm = findFirstNode(cloned, ['UpperArm.L', 'Arm.L', 'LeftArm', 'Shoulder.L', 'ArmL'])
    const rightArm = findFirstNode(cloned, ['UpperArm.R', 'Arm.R', 'RightArm', 'Shoulder.R', 'ArmR'])

    return {
      assetId,
      wrapper,
      leftLeg,
      rightLeg,
      leftArm,
      rightArm,
      rest: {
        llx: leftLeg?.rotation.x ?? 0,
        rlx: rightLeg?.rotation.x ?? 0,
        lax: leftArm?.rotation.x ?? 0,
        rax: rightArm?.rotation.x ?? 0,
        raz: rightArm?.rotation.z ?? 0,
      },
    }
  }

  /** 驱动 GLB 角色精模的招手与步行动画（兼容有骨/无骨两种导出形态） */
  private animateCharacterRig(
    rig: CharacterAnimRig,
    mode: 'wave' | 'walk' | 'idle',
    elapsed: number,
  ) {
    const hasLegNodes = Boolean(rig.leftLeg && rig.rightLeg)
    const hasRightArm = Boolean(rig.rightArm)

    if (mode === 'walk') {
      const swing = Math.sin(elapsed * 11.5) * 0.54
      if (hasLegNodes) {
        rig.leftLeg!.rotation.x = rig.rest.llx + swing
        rig.rightLeg!.rotation.x = rig.rest.rlx - swing
      }
      if (rig.leftArm) rig.leftArm.rotation.x = rig.rest.lax - swing * 0.45
      if (rig.rightArm) {
        rig.rightArm.rotation.x = rig.rest.rax + swing * 0.45
        rig.rightArm.rotation.z = rig.rest.raz
      }
      // 无论是否绑骨，附加轻柔步伐起伏与自然微倾
      rig.wrapper.position.y = Math.abs(Math.sin(elapsed * 11.5)) * (hasLegNodes ? 0.04 : 0.08)
      rig.wrapper.rotation.z = Math.sin(elapsed * 11.5) * (hasLegNodes ? 0.02 : 0.05)
    } else if (mode === 'wave') {
      if (hasLegNodes) {
        rig.leftLeg!.rotation.x = rig.rest.llx
        rig.rightLeg!.rotation.x = rig.rest.rlx
      }
      if (rig.leftArm) rig.leftArm.rotation.x = rig.rest.lax
      if (hasRightArm) {
        rig.rightArm!.rotation.x = rig.rest.rax - 2.35
        rig.rightArm!.rotation.z = rig.rest.raz - 0.28 + Math.sin(elapsed * 7.2) * 0.30
        rig.wrapper.position.y = 0
        rig.wrapper.rotation.z = 0
      } else {
        // 暂未绑骨的静态精模：施加明显的招手期待微跃与微摇动效
        rig.wrapper.position.y = Math.max(0, Math.sin(elapsed * 5.6)) * 0.06
        rig.wrapper.rotation.z = Math.sin(elapsed * 5.6) * 0.045
      }
    } else {
      if (hasLegNodes) {
        rig.leftLeg!.rotation.x = rig.rest.llx
        rig.rightLeg!.rotation.x = rig.rest.rlx
      }
      if (rig.leftArm) rig.leftArm.rotation.x = rig.rest.lax
      if (rig.rightArm) {
        rig.rightArm.rotation.x = rig.rest.rax
        rig.rightArm.rotation.z = rig.rest.raz
      }
      rig.wrapper.position.y = 0
      rig.wrapper.rotation.z = 0
    }
  }

  /** 构建全城 3D 电子监控龙门架与路口抓拍摄像杆（含 GLB 精模热替换子槽） */
  private buildTrafficCameraRigs() {
    const poleMat = new THREE.MeshStandardMaterial({ color: 0xd4dde6, roughness: 0.42, metalness: 0.55 })
    const camBoxMat = new THREE.MeshStandardMaterial({ color: 0x262e3a, roughness: 0.35, metalness: 0.4 })
    const stripMat = new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.45, depthWrite: false })

    for (const cam of GZ_TRAFFIC_CAMERAS) {
      const g = new THREE.Group()
      const proceduralGroup = new THREE.Group()
      const glbSlot = new THREE.Group()
      const baseY = roadHeightAt(cam.x, cam.z)
      g.position.set(cam.x, baseY, cam.z)
      const flashMat = new THREE.MeshBasicMaterial({ color: 0x38bdf8 })
      let signTex: THREE.CanvasTexture | null = null

      if (cam.kind === 'speed_line') {
        const halfSpan = cam.axis === 'z' ? 11.2 : 12.6
        if (cam.axis === 'x') g.rotation.y = Math.PI / 2

        const leftPost = new THREE.Mesh(new THREE.CylinderGeometry(0.18, 0.22, 6.8, 8), poleMat)
        leftPost.position.set(-halfSpan, 3.4, 0)
        const rightPost = new THREE.Mesh(new THREE.CylinderGeometry(0.18, 0.22, 6.8, 8), poleMat)
        rightPost.position.set(halfSpan, 3.4, 0)
        const beam = new THREE.Mesh(new THREE.BoxGeometry(halfSpan * 2 + 0.5, 0.32, 0.32), poleMat)
        beam.position.set(0, 6.65, 0)
        proceduralGroup.add(leftPost, rightPost, beam)

        for (const cx of [-6.5, -2.5, 2.5, 6.5]) {
          const box = new THREE.Mesh(new THREE.BoxGeometry(0.38, 0.32, 0.65), camBoxMat)
          box.position.set(cx, 6.32, 0)
          const led = new THREE.Mesh(new THREE.BoxGeometry(0.24, 0.14, 0.72), flashMat)
          led.position.set(cx, 6.18, 0)
          proceduralGroup.add(box, led)
        }

        signTex = createSpeedLimitSignTexture(cam.speedLimitKmh)
        this.dynamicTextures.push(signTex)

        const signMat = new THREE.MeshBasicMaterial({ map: signTex, side: THREE.DoubleSide })
        const sign = new THREE.Mesh(new THREE.PlaneGeometry(3.6, 1.8), signMat)
        sign.position.set(0, 6.65, 0.2)
        const signBack = new THREE.Mesh(new THREE.PlaneGeometry(3.6, 1.8), signMat)
        signBack.position.set(0, 6.65, -0.2)
        signBack.rotation.y = Math.PI
        proceduralGroup.add(sign, signBack)

        // 地面两条白色测速感应标线（精模热替换后仍常驻保留）
        const line = new THREE.Mesh(new THREE.PlaneGeometry(halfSpan * 1.85, 0.28), stripMat)
        line.rotation.x = -Math.PI / 2
        line.position.y = 0.08
        g.add(line)
      } else {
        const post = new THREE.Mesh(new THREE.CylinderGeometry(0.14, 0.18, 6.6, 8), poleMat)
        post.position.set(13.2, 3.3, 13.2)
        const arm = new THREE.Mesh(new THREE.BoxGeometry(5.2, 0.2, 0.2), poleMat)
        arm.position.set(10.8, 6.3, 13.2)
        const camBox = new THREE.Mesh(new THREE.BoxGeometry(0.45, 0.34, 0.58), camBoxMat)
        camBox.position.set(8.6, 6.08, 13.2)
        const led = new THREE.Mesh(new THREE.SphereGeometry(0.16, 8, 8), flashMat)
        led.position.set(8.6, 5.86, 13.2)
        proceduralGroup.add(post, arm, camBox, led)
      }

      g.add(proceduralGroup, glbSlot)
      g.visible = false
      this.root.add(g)
      this.cameraRigs.push({ cam, group: g, proceduralGroup, glbSlot, flashMat, signTex, upgraded: false })
    }
  }

  /** 在当前激活停靠泊位旁自动放置精模网约车港湾候车亭（入库 gz-prop-taxi-bay-shelter 后生效） */
  private syncTaxiShelter(stop: TaxiStopGeometry | null, visible: boolean) {
    if (!this.shelterTemplate || !stop || !visible) {
      this.shelterGroup.visible = false
      return
    }
    if (!this.shelterInstance || this.shelterLastPoiId !== stop.poiId) {
      if (this.shelterInstance) {
        this.shelterGroup.remove(this.shelterInstance)
        this.shelterInstance = null
      }
      const cloned = this.shelterTemplate.scene.clone(true)
      const wrapped = wrapAndGroundModel(cloned, 2.8)
      const signTex = createShelterSignTexture(stop.poiName)
      this.dynamicTextures.push(signTex)
      applyCanvasToSignNode(wrapped, signTex, this.dynamicMaterials)
      this.shelterGroup.add(wrapped)
      this.shelterInstance = wrapped
      this.shelterLastPoiId = stop.poiId
    }

    // 放在乘客站位侧后方（人行道内侧退后 1.4m，沿道路方向侧移 2.6m 避免遮挡招手乘客）
    const { fx: toRoadX, fz: toRoadZ } = obbAxes(stop.passengerYaw)
    const { fx: roadDirX, fz: roadDirZ } = obbAxes(stop.stopYaw)
    const sx = stop.passengerX - toRoadX * 1.4 + roadDirX * 2.6
    const sz = stop.passengerZ - toRoadZ * 1.4 + roadDirZ * 2.6
    const sy = roadHeightAt(sx, sz)
    this.shelterGroup.position.set(sx, sy, sz)
    this.shelterGroup.rotation.y = stop.passengerYaw
    this.shelterGroup.visible = true
  }

  /** 计算停靠车辆离乘客更近一侧的后排车门坐标，确保乘客不会穿车身绕行 */
  private computeDoorTarget(carX: number, carZ: number, carYaw: number, refX: number, refZ: number) {
    const { fx, fz, rx, rz } = obbAxes(carYaw)
    const leftDoor = { x: carX + rx * 1.42 - fx * 0.35, z: carZ + rz * 1.42 - fz * 0.35 }
    const rightDoor = { x: carX - rx * 1.42 - fx * 0.35, z: carZ - rz * 1.42 - fz * 0.35 }
    const dLeft = Math.hypot(leftDoor.x - refX, leftDoor.z - refZ)
    const dRight = Math.hypot(rightDoor.x - refX, rightDoor.z - refZ)
    return dLeft < dRight ? leftDoor : rightDoor
  }

  update(input: TaxiVisualInput) {
    this.lastCarX = input.carX
    this.lastCarZ = input.carZ

    // 0. 同步玩家车 3D 左右转向灯 / 双闪警示灯与 Shift 深踩尾光
    const carY = roadHeightAt(input.carX, input.carZ)
    this.carLightsGroup.position.set(input.carX, carY, input.carZ)
    this.carLightsGroup.rotation.set(-(input.carPitch ?? 0), input.carYaw, 0, 'YXZ')
    const blinkOn = Math.floor(input.elapsed * 2.5) % 2 === 0
    const haz = Boolean(input.hazardOn)
    this.leftSignalGroup.visible = blinkOn && (haz || input.turnSignal === 'left')
    this.rightSignalGroup.visible = blinkOn && (haz || input.turnSignal === 'right')
    this.boostGlowMesh.visible = Boolean(input.boosting)
    if (this.boostGlowMesh.visible) {
      this.boostGlowMesh.scale.set(1, 0.9 + Math.sin(input.elapsed * 18) * 0.2, 1)
    }

    // 1. 按距离显隐电子监控 3D 龙门架并让警示灯规律微闪
    const camPulse = Math.floor(input.elapsed * 2.2) % 2 === 0
    for (const rig of this.cameraRigs) {
      const d = Math.hypot(rig.cam.x - input.carX, rig.cam.z - input.carZ)
      rig.group.visible = d <= 420
      if (rig.group.visible) {
        rig.flashMat.color.setHex(
          rig.cam.kind === 'intersection'
            ? (camPulse ? 0xff4d4f : 0x5c191b)
            : (camPulse ? 0x38bdf8 : 0x164e63),
        )
      }
    }

    // 2. 停靠泊位框 + 精模港湾候车亭
    const stop = input.stop
    const showStop = Boolean(stop) && (input.stage === 'to_pickup' || input.stage === 'boarding' || input.stage === 'to_dropoff' || input.stage === 'alighting')
    this.stopVisible = showStop
    this.stopGroup.visible = showStop
    this.syncTaxiShelter(stop, showStop)

    if (showStop && stop) {
      const sy = roadHeightAt(stop.parkX, stop.parkZ)
      this.stopGroup.position.set(stop.parkX, sy, stop.parkZ)
      this.stopGroup.rotation.y = stop.stopYaw
      this.stopWorldPos.set(stop.parkX, sy + 1.9, stop.parkZ)

      const isPickup = input.stage === 'to_pickup' || input.stage === 'boarding'
      const targetTex = isPickup ? this.bayPickupTex : this.bayDropoffTex
      if (this.bayMat.map !== targetTex) {
        this.bayMat.map = targetTex
        this.bayMat.needsUpdate = true
      }

      const baseHex = input.parkedInStop
        ? 0x4ade80
        : input.insideStop
          ? 0x38f2ff
          : isPickup
            ? 0x22e3a8
            : 0xf2b632
      this.borderMat.color.setHex(baseHex)
      this.pillarMat.color.setHex(baseHex)
      this.outerRingMat.color.setHex(baseHex)
      this.chevronMat.color.setHex(baseHex)
      this.tallBeamMat.color.setHex(baseHex)

      const pulse = 1 + Math.sin(input.elapsed * (input.insideStop ? 7.5 : 3.6)) * 0.08
      this.outerRing.scale.set(pulse, pulse, 1)
      this.outerRingMat.opacity = input.parkedInStop ? 0.85 : input.insideStop ? 0.72 : 0.42

      this.chevronGroup.visible = !input.parkedInStop && (input.stage === 'to_pickup' || input.stage === 'to_dropoff')
      this.chevronMat.opacity = 0.48 + Math.sin(input.elapsed * 5.2) * 0.34

      const distToStop = Math.hypot(stop.parkX - input.carX, stop.parkZ - input.carZ)
      this.tallBeam.visible = distToStop > 24 && (input.stage === 'to_pickup' || input.stage === 'to_dropoff')
      this.tallBeamMat.opacity = Math.min(0.22, Math.max(0.05, (distToStop - 24) / 140))
    }

    // 3. 乘客 3D 实体与招手 / 上车 / 下车动画（自动尝试热替换为对应乘客 GLB 精模）
    const showPax = Boolean(stop) && (input.stage === 'to_pickup' || input.stage === 'boarding' || input.stage === 'alighting')
    this.paxVisible = showPax
    this.paxGroup.visible = showPax

    if (showPax && stop) {
      const wantAssetId = resolvePassengerAssetId(input.passengerName, input.passengerLook)
      if (wantAssetId) {
        this.ensurePassengerRig(wantAssetId)
      }
      const nextRig = (wantAssetId && this.paxRigs.get(wantAssetId)) || null
      if (this.activePaxRig !== nextRig) {
        if (this.activePaxRig) this.activePaxRig.wrapper.visible = false
        this.activePaxRig = nextRig
        if (this.activePaxRig) this.activePaxRig.wrapper.visible = true
      }
      this.paxProceduralGroup.visible = !this.activePaxRig

      if (!this.activePaxRig && input.passengerLook) {
        this.paxCoatMat.color.setHex(input.passengerLook.coatColor)
        this.paxPantsMat.color.setHex(input.passengerLook.pantsColor)
        this.paxBagMat.color.setHex(input.passengerLook.bagColor)
      }

      let px = stop.passengerX
      let pz = stop.passengerZ
      let pyaw = stop.passengerYaw
      let walking = false
      let waving = false

      if (input.stage === 'to_pickup') {
        waving = true
      } else if (input.stage === 'boarding') {
        const door = this.computeDoorTarget(input.carX, input.carZ, input.carYaw, stop.passengerX, stop.passengerZ)
        const t = Math.max(0, Math.min(1, input.animProgress))
        px = stop.passengerX + (door.x - stop.passengerX) * t
        pz = stop.passengerZ + (door.z - stop.passengerZ) * t
        pyaw = Math.atan2(door.x - stop.passengerX, door.z - stop.passengerZ)
        walking = t < 0.94
      } else if (input.stage === 'alighting') {
        const door = this.computeDoorTarget(input.carX, input.carZ, input.carYaw, stop.passengerX, stop.passengerZ)
        const t = Math.max(0, Math.min(1, input.animProgress))
        px = door.x + (stop.passengerX - door.x) * t
        pz = door.z + (stop.passengerZ - door.z) * t
        pyaw = t < 0.85
          ? Math.atan2(stop.passengerX - door.x, stop.passengerZ - door.z)
          : Math.atan2(input.carX - stop.passengerX, input.carZ - stop.passengerZ)
        walking = t < 0.85
        waving = t >= 0.85
      }

      const py = roadHeightAt(px, pz)
      this.paxGroup.position.set(px, py, pz)
      this.paxGroup.rotation.y = pyaw
      this.paxWorldPos.set(px, py + 2.35, pz)

      const animMode: 'wave' | 'walk' | 'idle' = walking ? 'walk' : waving ? 'wave' : 'idle'
      if (this.activePaxRig) {
        this.animateCharacterRig(this.activePaxRig, animMode, input.elapsed)
      } else if (walking) {
        const swing = Math.sin(input.elapsed * 11.5) * 0.62
        this.paxLeftLeg.rotation.x = swing
        this.paxRightLeg.rotation.x = -swing
        this.paxLeftArm.rotation.x = -swing * 0.55
        this.paxRightArm.rotation.x = swing * 0.55
        this.paxRightArm.rotation.z = 0
      } else if (waving) {
        this.paxLeftLeg.rotation.x = 0
        this.paxRightLeg.rotation.x = 0
        this.paxLeftArm.rotation.x = 0
        this.paxRightArm.rotation.x = -2.65
        this.paxRightArm.rotation.z = -0.35 + Math.sin(input.elapsed * 7.2) * 0.34
      } else {
        this.paxLeftLeg.rotation.x = 0
        this.paxRightLeg.rotation.x = 0
        this.paxLeftArm.rotation.x = 0
        this.paxRightArm.rotation.x = 0
        this.paxRightArm.rotation.z = 0
      }

      this.paxDiamond.visible = input.stage === 'to_pickup'
      this.paxBeaconBeam.visible = input.stage === 'to_pickup'
      this.paxRing.visible = input.stage === 'to_pickup'
      if (input.stage === 'to_pickup') {
        this.paxDiamond.rotation.y = input.elapsed * 2.4
        this.paxDiamond.position.y = 2.55 + Math.sin(input.elapsed * 4.2) * 0.16
        const rPulse = 1 + Math.sin(input.elapsed * 4.2) * 0.12
        this.paxRing.scale.set(rPulse, rPulse, 1)
      }
    }

    // 4. 碰瓷男子 GLB 精模同步（仅当 gz-npc-scammer 已入库且场景中存在碰瓷事件时显示）
    const scam = input.scammerPose
    if (scam && this.scammerRig) {
      const sy = roadHeightAt(scam.x, scam.z)
      this.scammerGroup.position.set(scam.x, sy, scam.z)
      this.scammerGroup.rotation.y = scam.yaw
      this.scammerGroup.visible = true
      this.animateCharacterRig(this.scammerRig, scam.walking ? 'walk' : 'idle', input.elapsed)
    } else {
      this.scammerGroup.visible = false
    }
  }

  private projectPoint(
    worldPos: THREE.Vector3,
    camera: THREE.Camera,
    width: number,
    height: number,
  ): ScreenMarkerProjection {
    if (width <= 0 || height <= 0) return { ...EMPTY_MARKER }
    const dist = Math.round(Math.hypot(worldPos.x - this.lastCarX, worldPos.z - this.lastCarZ))

    this.projVec.copy(worldPos).project(camera)
    const sx = (this.projVec.x * 0.5 + 0.5) * width
    const sy = (-this.projVec.y * 0.5 + 0.5) * height
    const inFront = this.projVec.z < 1

    const padX = 86
    const padTop = 76
    const padBottom = 135

    if (inFront && sx >= padX && sx <= width - padX && sy >= padTop && sy <= height - padBottom) {
      return {
        visible: true,
        clamped: false,
        x: Math.round(sx),
        y: Math.round(sy),
        edgeAngleDeg: 0,
        distanceM: dist,
      }
    }

    const cx = width / 2
    const cy = height / 2
    let dx = sx - cx
    let dy = sy - cy
    if (!inFront) {
      dx = -dx
      dy = -dy
    }
    if (Math.hypot(dx, dy) < 0.001) {
      dy = 1
    }
    const maxDx = width / 2 - padX
    const maxDy = Math.min(height / 2 - padTop, height / 2 - padBottom)
    const scale = Math.min(
      Math.abs(dx) > 0.001 ? maxDx / Math.abs(dx) : Infinity,
      Math.abs(dy) > 0.001 ? maxDy / Math.abs(dy) : Infinity,
    )
    const clampedX = Math.max(padX, Math.min(width - padX, cx + dx * scale))
    const clampedY = Math.max(padTop, Math.min(height - padBottom, cy + dy * scale))
    const edgeAngleDeg = Math.round((Math.atan2(dy, dx) * 180) / Math.PI + 90)

    return {
      visible: true,
      clamped: true,
      x: Math.round(clampedX),
      y: Math.round(clampedY),
      edgeAngleDeg,
      distanceM: dist,
    }
  }

  projectMarkers(camera: THREE.Camera, width: number, height: number): TaxiProjectedMarkers {
    return {
      passenger: this.paxVisible ? this.projectPoint(this.paxWorldPos, camera, width, height) : { ...EMPTY_MARKER },
      stopZone: this.stopVisible ? this.projectPoint(this.stopWorldPos, camera, width, height) : { ...EMPTY_MARKER },
    }
  }

  dispose() {
    this.disposed = true
    this.bayPickupTex.dispose()
    this.bayDropoffTex.dispose()
    for (const t of this.dynamicTextures) t.dispose()
    this.dynamicTextures = []
    for (const m of this.dynamicMaterials) m.dispose()
    this.dynamicMaterials = []

    this.root.traverse(obj => {
      if (obj instanceof THREE.Mesh) {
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
      }
    })
    this.paxRigs.clear()
    this.activePaxRig = null
    this.scammerRig = null
    this.shelterTemplate = null
    this.shelterInstance = null
    this.root.removeFromParent()

    if (this.ownsAssets) {
      this.assets.dispose()
    }
  }
}
