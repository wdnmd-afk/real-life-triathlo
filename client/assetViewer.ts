import * as THREE from 'three'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js'
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js'
import type { ArtCatalogResponse, ArtVersionEntry } from '../server/artApi'

type LightPreset = 'studio' | 'morning' | 'noon' | 'night'
type CameraPreset = 'hero' | 'front' | 'side' | 'rear' | 'top' | 'fit'

interface RigHandles {
  steering: THREE.Object3D | null
  lid: THREE.Object3D | null
  stand: THREE.Object3D | null
  frontWheel: THREE.Object3D | null
  rearWheel: THREE.Object3D | null
  baseQuats: Map<THREE.Object3D, THREE.Quaternion>
}

interface PivotMarkerItem {
  node: THREE.Object3D
  sphere: THREE.Mesh
  labelEl: HTMLDivElement
}

function byId<T extends HTMLElement>(id: string): T {
  const el = document.getElementById(id)
  if (!el) throw new Error(`缺少页面元素 #${id}`)
  return el as T
}

const elWorkspace = byId<HTMLElement>('workspace')
const elCrumb = byId<HTMLSpanElement>('crumb')
const elAssetCount = byId<HTMLSpanElement>('asset-count')
const elAssetList = byId<HTMLDivElement>('asset-list')
const elNodeTree = byId<HTMLDivElement>('node-tree')
const elViewportWrap = byId<HTMLElement>('viewport-wrap')
const elCanvas = byId<HTMLCanvasElement>('viewport')
const elPivotLabels = byId<HTMLDivElement>('pivot-labels')
const elHudStatus = byId<HTMLDivElement>('hud-status')
const elDropOverlay = byId<HTMLDivElement>('drop-overlay')
const elFileInput = byId<HTMLInputElement>('file-input')

const elStatSize = byId<HTMLDivElement>('stat-size')
const elStatLowY = byId<HTMLDivElement>('stat-low-y')
const elStatBytes = byId<HTMLDivElement>('stat-bytes')
const elStatTris = byId<HTMLDivElement>('stat-tris')
const elStatCounts = byId<HTMLDivElement>('stat-counts')
const elMetaBlender = byId<HTMLSpanElement>('meta-blender')

const elValExposure = byId<HTMLSpanElement>('val-exposure')
const elRngExposure = byId<HTMLInputElement>('rng-exposure')
const elChkShadows = byId<HTMLInputElement>('chk-shadows')
const elChkTurntable = byId<HTMLInputElement>('chk-turntable')

const elRigEmpty = byId<HTMLDivElement>('rig-empty')
const elRigControls = byId<HTMLDivElement>('rig-controls')
const elCtrlSteering = byId<HTMLDivElement>('ctrl-steering')
const elCtrlLid = byId<HTMLDivElement>('ctrl-lid')
const elCtrlStand = byId<HTMLDivElement>('ctrl-stand')
const elCtrlWheels = byId<HTMLDivElement>('ctrl-wheels')
const elRngSteering = byId<HTMLInputElement>('rng-steering')
const elValSteering = byId<HTMLSpanElement>('val-steering')
const elRngLid = byId<HTMLInputElement>('rng-lid')
const elValLid = byId<HTMLSpanElement>('val-lid')
const elRngStand = byId<HTMLInputElement>('rng-stand')
const elValStand = byId<HTMLSpanElement>('val-stand')
const elChkSpinWheels = byId<HTMLInputElement>('chk-spin-wheels')

const elChkGrid = byId<HTMLInputElement>('chk-grid')
const elChkAxes = byId<HTMLInputElement>('chk-axes')
const elChkPivots = byId<HTMLInputElement>('chk-pivots')
const elChkBbox = byId<HTMLInputElement>('chk-bbox')
const elChkWireframe = byId<HTMLInputElement>('chk-wireframe')
const elMatList = byId<HTMLDivElement>('mat-list')
const elRenderSection = byId<HTMLElement>('render-section')
const elRenderGrid = byId<HTMLDivElement>('render-grid')
const elLightbox = byId<HTMLDivElement>('lightbox')
const elLightboxImg = byId<HTMLImageElement>('lightbox-img')
const elLightboxCaption = byId<HTMLDivElement>('lightbox-caption')

// ---------------------------------------------------------------------------
// Three.js 场景、渲染器与光照预设（三时段光色对齐 client/drive3d/scene3d.ts）
// ---------------------------------------------------------------------------
const renderer = new THREE.WebGLRenderer({ canvas: elCanvas, antialias: true, powerPreference: 'high-performance' })
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2))
renderer.outputColorSpace = THREE.SRGBColorSpace
renderer.toneMapping = THREE.ACESFilmicToneMapping
renderer.toneMappingExposure = 1.0
renderer.shadowMap.enabled = true
renderer.shadowMap.type = THREE.PCFSoftShadowMap

const scene = new THREE.Scene()
scene.background = new THREE.Color('#cfd2d6')

const pmrem = new THREE.PMREMGenerator(renderer)
const roomEnv = new RoomEnvironment()
const envTexture = pmrem.fromScene(roomEnv, 0.04).texture
scene.environment = envTexture
scene.environmentIntensity = 0.72
roomEnv.dispose()
pmrem.dispose()

const camera = new THREE.PerspectiveCamera(38, 1, 0.02, 200)
const controls = new OrbitControls(camera, elCanvas)
controls.enableDamping = true
controls.dampingFactor = 0.08
controls.maxDistance = 40
controls.minDistance = 0.25

const hemiLight = new THREE.HemisphereLight(0xffffff, 0x777d85, 0.85)
scene.add(hemiLight)

const keyLight = new THREE.DirectionalLight(0xfffaf2, 1.45)
keyLight.position.set(3.2, 4.4, 3.0)
keyLight.castShadow = true
keyLight.shadow.mapSize.set(2048, 2048)
keyLight.shadow.bias = -0.0004
keyLight.shadow.normalBias = 0.015
keyLight.shadow.camera.near = 0.2
keyLight.shadow.camera.far = 20
keyLight.shadow.camera.left = -2.4
keyLight.shadow.camera.right = 2.4
keyLight.shadow.camera.top = 2.4
keyLight.shadow.camera.bottom = -2.4
scene.add(keyLight)

const fillLight = new THREE.DirectionalLight(0xdce8f7, 0.55)
fillLight.position.set(-3.0, 2.2, -2.5)
scene.add(fillLight)

const streetLamp = new THREE.PointLight(0xffb86b, 0, 12, 1.6)
streetLamp.position.set(1.6, 3.2, 1.8)
scene.add(streetLamp)

// 接触阴影地面与 1m 网格辅助
const shadowFloor = new THREE.Mesh(
  new THREE.PlaneGeometry(30, 30),
  new THREE.ShadowMaterial({ opacity: 0.24 }),
)
shadowFloor.rotation.x = -Math.PI / 2
shadowFloor.receiveShadow = true
scene.add(shadowFloor)

const gridHelper = new THREE.GridHelper(10, 20, 0x555c66, 0x9aa2ad)
gridHelper.position.y = 0.0005
const gridMats = Array.isArray(gridHelper.material) ? gridHelper.material : [gridHelper.material]
for (const m of gridMats) {
  m.transparent = true
  m.opacity = 0.42
}
scene.add(gridHelper)

const axesHelper = new THREE.AxesHelper(0.65)
axesHelper.position.y = 0.002
scene.add(axesHelper)

// 模型挂载根与辅助线框组
const modelHolder = new THREE.Group()
scene.add(modelHolder)

const pivotMarkerGroup = new THREE.Group()
pivotMarkerGroup.visible = false
scene.add(pivotMarkerGroup)

let bboxHelper: THREE.Box3Helper | null = null
let activeModel: THREE.Object3D | null = null
let activeBlobUrl: string | null = null
let activeModelCenter = new THREE.Vector3(0, 0.6, 0)
let activeModelRadius = 1.2
let pivotMarkers: PivotMarkerItem[] = []
let catalogData: ArtCatalogResponse = { assets: [] }
let selectedKey = ''
let wheelSpinAngle = 0

const rig: RigHandles = {
  steering: null,
  lid: null,
  stand: null,
  frontWheel: null,
  rearWheel: null,
  baseQuats: new Map(),
}

const loader = new GLTFLoader()

function applyLightPreset(preset: LightPreset) {
  document.querySelectorAll<HTMLButtonElement>('[data-light]').forEach(btn => {
    btn.classList.toggle('active', btn.dataset.light === preset)
  })

  if (preset === 'studio') {
    scene.background = new THREE.Color('#cfd2d6')
    scene.environmentIntensity = 0.72
    hemiLight.color.setHex(0xffffff)
    hemiLight.groundColor.setHex(0x7c828a)
    hemiLight.intensity = 0.85
    keyLight.color.setHex(0xfffaf2)
    keyLight.intensity = 1.45
    keyLight.position.set(3.2, 4.4, 3.0)
    fillLight.color.setHex(0xdce8f7)
    fillLight.intensity = 0.55
    streetLamp.intensity = 0
    ;(shadowFloor.material as THREE.ShadowMaterial).opacity = 0.24
    setExposure(1.0)
  } else if (preset === 'morning') {
    // 对齐 scene3d.ts 早班（slot = 0）半写实暖斜阳
    scene.background = new THREE.Color('#e7dfd5')
    scene.environmentIntensity = 0.58
    hemiLight.color.setHex(0xf7e7d4)
    hemiLight.groundColor.setHex(0x747b70)
    hemiLight.intensity = 1.15
    keyLight.color.setHex(0xffe0b5)
    keyLight.intensity = 1.45
    keyLight.position.set(5.2, 1.8, -2.8)
    fillLight.color.setHex(0xcfe2f2)
    fillLight.intensity = 0.45
    streetLamp.intensity = 0
    ;(shadowFloor.material as THREE.ShadowMaterial).opacity = 0.28
    setExposure(1.02)
  } else if (preset === 'noon') {
    // 对齐 scene3d.ts 午班（校准基准）半写实正午
    scene.background = new THREE.Color('#d6e7f2')
    scene.environmentIntensity = 0.62
    hemiLight.color.setHex(0xeaf4fc)
    hemiLight.groundColor.setHex(0x747b70)
    hemiLight.intensity = 1.15
    keyLight.color.setHex(0xfff8ec)
    keyLight.intensity = 1.45
    keyLight.position.set(3.2, 4.2, -2.8)
    fillLight.color.setHex(0xcfe2f2)
    fillLight.intensity = 0.45
    streetLamp.intensity = 0
    ;(shadowFloor.material as THREE.ShadowMaterial).opacity = 0.26
    setExposure(1.02)
  } else {
    // 对齐 scene3d.ts 晚班半写实夜色 + 近距离街灯补光
    scene.background = new THREE.Color('#1a273c')
    scene.environmentIntensity = 0.24
    hemiLight.color.setHex(0x4c6b94)
    hemiLight.groundColor.setHex(0x1b242e)
    hemiLight.intensity = 0.72
    keyLight.color.setHex(0x99b8e6)
    keyLight.intensity = 0.55
    keyLight.position.set(3.2, 4.2, -2.8)
    fillLight.color.setHex(0x5d7ca3)
    fillLight.intensity = 0.28
    streetLamp.intensity = 7.5
    ;(shadowFloor.material as THREE.ShadowMaterial).opacity = 0.42
    setExposure(1.08)
  }
}

function setExposure(val: number) {
  renderer.toneMappingExposure = val
  elRngExposure.value = val.toFixed(2)
  elValExposure.textContent = val.toFixed(2)
}

function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) return '--'
  if (bytes >= 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(2)} MB`
  return `${(bytes / 1024).toFixed(1)} KB`
}

// ---------------------------------------------------------------------------
// 资源彻底释放（避免反复切换模型造成显存与纹理泄漏）
// ---------------------------------------------------------------------------
function disposeMaterial(mat: THREE.Material) {
  const record = mat as unknown as Record<string, unknown>
  for (const value of Object.values(record)) {
    if (value instanceof THREE.Texture) {
      value.dispose()
    }
  }
  mat.dispose()
}

function clearActiveModel() {
  if (activeModel) {
    activeModel.traverse(obj => {
      if (obj instanceof THREE.Mesh) {
        obj.geometry?.dispose()
        if (Array.isArray(obj.material)) {
          obj.material.forEach(disposeMaterial)
        } else if (obj.material) {
          disposeMaterial(obj.material)
        }
      }
    })
    modelHolder.remove(activeModel)
    activeModel = null
  }

  if (bboxHelper) {
    modelHolder.remove(bboxHelper)
    bboxHelper.dispose()
    bboxHelper = null
  }
  modelHolder.rotation.set(0, 0, 0)

  for (const item of pivotMarkers) {
    item.sphere.geometry.dispose()
    ;(item.sphere.material as THREE.Material).dispose()
    pivotMarkerGroup.remove(item.sphere)
    item.labelEl.remove()
  }
  pivotMarkers = []

  if (activeBlobUrl) {
    URL.revokeObjectURL(activeBlobUrl)
    activeBlobUrl = null
  }

  rig.steering = null
  rig.lid = null
  rig.stand = null
  rig.frontWheel = null
  rig.rearWheel = null
  rig.baseQuats.clear()
  wheelSpinAngle = 0
}

// ---------------------------------------------------------------------------
// 姿态联调与机位控制
// ---------------------------------------------------------------------------
const AXIS_X = new THREE.Vector3(1, 0, 0)
const AXIS_Y = new THREE.Vector3(0, 1, 0)

function setRelativeAxisRotation(node: THREE.Object3D | null, axis: THREE.Vector3, radians: number) {
  if (!node) return
  const base = rig.baseQuats.get(node)
  if (!base) return
  const delta = new THREE.Quaternion().setFromAxisAngle(axis, radians)
  node.quaternion.copy(base).multiply(delta)
}

function applyRigPose() {
  const steerDeg = Number(elRngSteering.value)
  const lidDeg = Number(elRngLid.value)
  const standDeg = Number(elRngStand.value)

  elValSteering.textContent = `${steerDeg}°`
  elValLid.textContent = `${lidDeg}°`
  elValStand.textContent = `${standDeg}°`

  // Blender export_yup=True 导出到 Three.js 后：+Z 车头、+Y 向上、+X 骑手左侧。
  setRelativeAxisRotation(rig.steering, AXIS_Y, THREE.MathUtils.degToRad(steerDeg))
  // 餐箱后铰链在箱体后沿（-Z），绕 -X 旋转即可向上向后打开。
  setRelativeAxisRotation(rig.lid, AXIS_X, -THREE.MathUtils.degToRad(lidDeg))
  // 中撑腿向下延伸（-Y），绕 +X 旋转即向车尾方向收起离地。
  setRelativeAxisRotation(rig.stand, AXIS_X, THREE.MathUtils.degToRad(standDeg))
}

function resetRigPose() {
  elRngSteering.value = '0'
  elRngLid.value = '0'
  elRngStand.value = '0'
  elChkSpinWheels.checked = false
  elChkTurntable.checked = false
  modelHolder.rotation.y = 0
  wheelSpinAngle = 0
  setRelativeAxisRotation(rig.frontWheel, AXIS_X, 0)
  setRelativeAxisRotation(rig.rearWheel, AXIS_X, 0)
  applyRigPose()
}

function setCameraPreset(preset: CameraPreset) {
  const dist = Math.max(activeModelRadius * 2.55, 1.35)
  const target = activeModelCenter.clone()

  if (preset === 'hero' || preset === 'fit') {
    // 贴近参考图左前 3/4 低机位视角（+X 左侧，+Z 车头）
    camera.position.set(
      target.x + dist * 0.64,
      target.y + dist * 0.16,
      target.z + dist * 0.72,
    )
  } else if (preset === 'front') {
    camera.position.set(target.x, target.y + dist * 0.08, target.z + dist * 1.05)
  } else if (preset === 'side') {
    camera.position.set(target.x + dist * 1.05, target.y + dist * 0.04, target.z)
  } else if (preset === 'rear') {
    camera.position.set(target.x - dist * 0.55, target.y + dist * 0.42, target.z - dist * 0.85)
  } else if (preset === 'top') {
    camera.position.set(target.x + 0.01, target.y + dist * 1.25, target.z + 0.01)
  }

  controls.target.copy(target)
  controls.update()
}

function applyWireframe(enabled: boolean) {
  if (!activeModel) return
  activeModel.traverse(obj => {
    if (obj instanceof THREE.Mesh) {
      const mats = Array.isArray(obj.material) ? obj.material : [obj.material]
      for (const mat of mats) {
        if ('wireframe' in mat) {
          ;(mat as THREE.MeshStandardMaterial).wireframe = enabled
        }
      }
    }
  })
}

// ---------------------------------------------------------------------------
// 模型分析、节点树、材质列表、挂点可视化
// ---------------------------------------------------------------------------
function buildNodeTree(root: THREE.Object3D) {
  elNodeTree.innerHTML = ''
  const frag = document.createDocumentFragment()

  function walk(node: THREE.Object3D, depth: number) {
    const isMesh = node instanceof THREE.Mesh
    const isPivot = !isMesh && node !== root && Boolean(node.name)

    if (node !== root) {
      const row = document.createElement('div')
      row.className = 'tree-row'
      row.style.paddingLeft = `${depth * 12}px`

      const chk = document.createElement('input')
      chk.type = 'checkbox'
      chk.checked = node.visible
      chk.addEventListener('change', () => {
        node.visible = chk.checked
      })
      row.appendChild(chk)

      const badge = document.createElement('span')
      badge.className = `tree-badge ${isMesh ? 'mesh' : isPivot ? 'empty' : ''}`
      badge.textContent = isMesh ? 'MESH' : 'NODE'
      row.appendChild(badge)

      const label = document.createElement('span')
      label.className = 'tree-name'
      label.textContent = node.name || '(unnamed)'
      label.title = node.name || '(unnamed)'
      row.appendChild(label)

      frag.appendChild(row)
    }

    for (const child of node.children) {
      walk(child, node === root ? 0 : depth + 1)
    }
  }

  walk(root, 0)
  elNodeTree.appendChild(frag)
}

function inspectLoadedModel(root: THREE.Object3D, fileBytes: number, meta: Record<string, unknown> | null) {
  let meshCount = 0
  let triangleCount = 0
  const materials = new Map<string, THREE.Material>()

  const findNamed = (targetName: string): THREE.Object3D | null => {
    let found: THREE.Object3D | null = null
    root.traverse(obj => {
      if (!found && obj.name === targetName) found = obj
    })
    return found
  }

  root.traverse(obj => {
    if (obj instanceof THREE.Mesh) {
      meshCount++
      obj.castShadow = true
      obj.receiveShadow = true
      const geom = obj.geometry
      if (geom) {
        if (geom.index) {
          triangleCount += Math.floor(geom.index.count / 3)
        } else if (geom.attributes.position) {
          triangleCount += Math.floor(geom.attributes.position.count / 3)
        }
      }
      const mats = Array.isArray(obj.material) ? obj.material : [obj.material]
      for (const m of mats) {
        if (m) materials.set(m.name || `Material_${materials.size + 1}`, m)
      }
    } else if (obj !== root && obj.name) {
      // 为所有命名空节点/枢轴创建高亮球与 2D 浮标，便于检查骑手和店铺挂点。
      const sphere = new THREE.Mesh(
        new THREE.SphereGeometry(0.018, 12, 12),
        new THREE.MeshBasicMaterial({ color: 0xf2b632, depthTest: false }),
      )
      sphere.renderOrder = 999
      pivotMarkerGroup.add(sphere)

      const labelEl = document.createElement('div')
      labelEl.className = 'pivot-pill'
      labelEl.textContent = obj.name
      elPivotLabels.appendChild(labelEl)

      pivotMarkers.push({ node: obj, sphere, labelEl })
    }
  })

  // 记录活动枢轴与初始旋转四元数
  rig.steering = findNamed('Steering')
  rig.lid = findNamed('Lid')
  rig.stand = findNamed('Stand')
  rig.frontWheel = findNamed('FrontWheel')
  rig.rearWheel = findNamed('RearWheel')

  for (const node of [rig.steering, rig.lid, rig.stand, rig.frontWheel, rig.rearWheel]) {
    if (node) rig.baseQuats.set(node, node.quaternion.clone())
  }

  const hasAnyRig = Boolean(rig.steering || rig.lid || rig.stand || rig.frontWheel || rig.rearWheel)
  elRigEmpty.hidden = hasAnyRig
  elRigEmpty.textContent = hasAnyRig ? '' : '当前模型未检测到车辆/开箱活动枢轴'
  elRigControls.hidden = !hasAnyRig
  elCtrlSteering.hidden = !rig.steering
  elCtrlLid.hidden = !rig.lid
  elCtrlStand.hidden = !rig.stand
  elCtrlWheels.hidden = !(rig.frontWheel || rig.rearWheel)
  resetRigPose()

  // 计算真实包围盒与贴地误差
  root.updateMatrixWorld(true)
  const box = new THREE.Box3().setFromObject(root)
  const size = new THREE.Vector3()
  const center = new THREE.Vector3()
  box.getSize(size)
  box.getCenter(center)

  activeModelCenter = center
  activeModelRadius = Math.max(size.length() * 0.5, 0.35)

  // 根据资产实际尺度自动适配阴影投射范围（兼顾餐袋、电动车、网约车与 4m 商铺门面）。
  const shadowExtent = Math.max(activeModelRadius * 1.65, 2.2)
  keyLight.shadow.camera.left = -shadowExtent
  keyLight.shadow.camera.right = shadowExtent
  keyLight.shadow.camera.top = shadowExtent
  keyLight.shadow.camera.bottom = -shadowExtent
  keyLight.shadow.camera.far = Math.max(shadowExtent * 8, 20)
  keyLight.shadow.camera.updateProjectionMatrix()

  bboxHelper = new THREE.Box3Helper(box, 0xf2b632)
  bboxHelper.visible = elChkBbox.checked
  modelHolder.add(bboxHelper)

  elStatSize.textContent = `${size.x.toFixed(3)} × ${size.y.toFixed(3)} × ${size.z.toFixed(3)} m`
  const lowY = box.min.y
  const groundedOk = Math.abs(lowY) <= 0.0025
  elStatLowY.textContent = `${lowY.toFixed(4)} m${groundedOk ? ' ✓' : ''}`
  elStatLowY.className = `stat-val ${groundedOk ? 'ok' : 'warn'}`
  elStatBytes.textContent = formatBytes(fileBytes)
  elStatTris.textContent = triangleCount.toLocaleString('zh-CN')
  elStatCounts.textContent = `${meshCount} / ${materials.size}`
  elMetaBlender.textContent = typeof meta?.blender === 'string' ? `Blender ${meta.blender}` : ''

  // 渲染材质芯片清单
  elMatList.innerHTML = ''
  if (materials.size === 0) {
    elMatList.textContent = '无材质'
  } else {
    for (const [name, mat] of [...materials.entries()].sort((a, b) => a[0].localeCompare(b[0]))) {
      const chip = document.createElement('span')
      chip.className = 'mat-chip'
      const swatch = document.createElement('span')
      swatch.className = 'mat-swatch'
      if ('color' in mat && mat.color instanceof THREE.Color) {
        swatch.style.background = `#${mat.color.getHexString()}`
      }
      chip.appendChild(swatch)
      chip.appendChild(document.createTextNode(name))
      elMatList.appendChild(chip)
    }
  }

  applyWireframe(elChkWireframe.checked)
  buildNodeTree(root)
  setCameraPreset('hero')
}

function renderComparisonThumbs(versionEntry: ArtVersionEntry | null) {
  elRenderGrid.innerHTML = ''
  if (!versionEntry || versionEntry.renders.length === 0) {
    elRenderSection.hidden = true
    return
  }

  elRenderSection.hidden = false
  for (const imgFile of versionEntry.renders) {
    const btn = document.createElement('button')
    btn.type = 'button'
    btn.className = 'render-thumb'
    const img = document.createElement('img')
    img.src = imgFile.url
    img.alt = imgFile.name
    img.loading = 'lazy'
    const cap = document.createElement('span')
    cap.textContent = imgFile.name.replace(/\.[^.]+$/, '')
    btn.appendChild(img)
    btn.appendChild(cap)
    btn.addEventListener('click', () => {
      elLightboxImg.src = imgFile.url
      elLightboxCaption.textContent = `${imgFile.name}（点击任意位置关闭）`
      elLightbox.classList.add('visible')
    })
    elRenderGrid.appendChild(btn)
  }
}

async function loadGlbFromUrl(
  url: string,
  label: string,
  fileBytes: number,
  versionEntry: ArtVersionEntry | null,
  blobUrlToTrack: string | null = null,
) {
  elHudStatus.textContent = `加载中：${label}`
  elCrumb.textContent = label

  try {
    const gltf = await loader.loadAsync(url)
    clearActiveModel()
    activeBlobUrl = blobUrlToTrack
    activeModel = gltf.scene
    modelHolder.add(activeModel)
    inspectLoadedModel(activeModel, fileBytes, versionEntry?.meta ?? null)
    renderComparisonThumbs(versionEntry)
    elHudStatus.textContent = `已加载：${label}`
  } catch (error) {
    if (blobUrlToTrack) URL.revokeObjectURL(blobUrlToTrack)
    console.error('加载 GLB 失败', error)
    elHudStatus.textContent = `加载失败：${error instanceof Error ? error.message : String(error)}`
  }
}

// ---------------------------------------------------------------------------
// 本地资产库（/api/art）加载与渲染
// ---------------------------------------------------------------------------
function renderAssetCatalog() {
  elAssetList.innerHTML = ''
  const totalVersions = catalogData.assets.reduce((acc, a) => acc + a.versions.length, 0)
  elAssetCount.textContent = `${catalogData.assets.length} 类 / ${totalVersions} 版`

  if (catalogData.assets.length === 0) {
    elAssetList.innerHTML = '<div class="empty-note">未在 .data/art 或 client/public/models 发现 GLB 文件，可直接拖入本地 .glb 查看。</div>'
    return
  }

  for (const asset of catalogData.assets) {
    const card = document.createElement('div')
    card.className = 'asset-card'

    const head = document.createElement('div')
    head.className = 'asset-card-head'
    const nameEl = document.createElement('span')
    nameEl.className = 'asset-name'
    nameEl.textContent = asset.id
    const tag = document.createElement('span')
    tag.className = `tag ${asset.source}`
    tag.textContent = asset.source === 'draft' ? '草稿' : '正式库'
    head.append(nameEl, tag)
    card.appendChild(head)

    const verWrap = document.createElement('div')
    verWrap.className = 'version-list'
    let activeVer: ArtVersionEntry | null = null

    for (const ver of asset.versions) {
      const btn = document.createElement('button')
      btn.type = 'button'
      btn.className = 'ver-btn'
      const firstGlb = ver.glbs[0]
      const verKey = `${asset.source}:${asset.id}:${ver.version}`
      const isSelected = selectedKey.startsWith(`${verKey}:`)
      if (isSelected) {
        btn.classList.add('active')
        activeVer = ver
      }
      btn.textContent = ver.version
      btn.disabled = !firstGlb
      btn.addEventListener('click', () => {
        if (!firstGlb) return
        selectedKey = `${verKey}:${firstGlb.name}`
        renderAssetCatalog()
        void loadGlbFromUrl(firstGlb.url, `${asset.id} / ${ver.version} / ${firstGlb.name}`, firstGlb.bytes, ver)
      })
      verWrap.appendChild(btn)
    }
    card.appendChild(verWrap)

    // 如果当前选中的版本包含多个 GLB（例如 near.glb / mid.glb），提供切换列表
    if (activeVer && activeVer.glbs.length > 1) {
      const filesWrap = document.createElement('div')
      filesWrap.className = 'glb-files'
      for (const glb of activeVer.glbs) {
        const fKey = `${asset.source}:${asset.id}:${activeVer.version}:${glb.name}`
        const fBtn = document.createElement('button')
        fBtn.type = 'button'
        fBtn.className = `glb-file-btn${selectedKey === fKey ? ' active' : ''}`
        fBtn.innerHTML = `<span>${glb.name}</span><span>${formatBytes(glb.bytes)}</span>`
        const targetVer = activeVer
        fBtn.addEventListener('click', () => {
          selectedKey = fKey
          renderAssetCatalog()
          void loadGlbFromUrl(glb.url, `${asset.id} / ${targetVer.version} / ${glb.name}`, glb.bytes, targetVer)
        })
        filesWrap.appendChild(fBtn)
      }
      card.appendChild(filesWrap)
    }

    elAssetList.appendChild(card)
  }
}

async function refreshCatalog(autoLoadFirst = false) {
  try {
    const res = await fetch('/api/art', { cache: 'no-store' })
    if (!res.ok) throw new Error(`HTTP ${res.status}`)
    catalogData = (await res.json()) as ArtCatalogResponse
    renderAssetCatalog()

    if (autoLoadFirst) {
      for (const asset of catalogData.assets) {
        for (const ver of asset.versions) {
          const glb = ver.glbs[0]
          if (glb) {
            selectedKey = `${asset.source}:${asset.id}:${ver.version}:${glb.name}`
            renderAssetCatalog()
            await loadGlbFromUrl(glb.url, `${asset.id} / ${ver.version} / ${glb.name}`, glb.bytes, ver)
            return
          }
        }
      }
      elCrumb.textContent = '请拖入或选择本地 .glb 文件'
      elHudStatus.textContent = '就绪 · 支持拖入本地 .glb / .gltf 文件'
    }
  } catch (error) {
    console.warn('未能连接本地 /api/art 资产目录接口', error)
    elAssetList.innerHTML = '<div class="empty-note">未能访问 /api/art（请通过 npm run dev 打开）。你仍可直接拖入本地 .glb 文件预览。</div>'
    elCrumb.textContent = '离线模式（可拖入本地 GLB）'
    elHudStatus.textContent = '就绪 · 请拖入本地 .glb 文件'
  }
}

function loadLocalFile(file: File) {
  const blobUrl = URL.createObjectURL(file)
  selectedKey = ''
  renderAssetCatalog()
  void loadGlbFromUrl(blobUrl, `本地文件 / ${file.name}`, file.size, null, blobUrl)
}

// ---------------------------------------------------------------------------
// UI 事件绑定与快捷键
// ---------------------------------------------------------------------------
byId('btn-refresh').addEventListener('click', () => {
  void refreshCatalog(false)
})

byId('btn-open-file').addEventListener('click', () => {
  elFileInput.click()
})

elFileInput.addEventListener('change', () => {
  const file = elFileInput.files?.[0]
  if (file) loadLocalFile(file)
  elFileInput.value = ''
})

byId('btn-toggle-panels').addEventListener('click', () => {
  elWorkspace.classList.toggle('panels-hidden')
  resizeViewport()
})

byId('btn-show-all').addEventListener('click', () => {
  if (!activeModel) return
  activeModel.traverse(obj => {
    obj.visible = true
  })
  buildNodeTree(activeModel)
})

document.querySelectorAll<HTMLButtonElement>('[data-cam]').forEach(btn => {
  btn.addEventListener('click', () => {
    const preset = btn.dataset.cam as CameraPreset | undefined
    if (preset) setCameraPreset(preset)
  })
})

document.querySelectorAll<HTMLButtonElement>('[data-light]').forEach(btn => {
  btn.addEventListener('click', () => {
    const preset = btn.dataset.light as LightPreset | undefined
    if (preset) applyLightPreset(preset)
  })
})

elRngExposure.addEventListener('input', () => {
  setExposure(Number(elRngExposure.value))
})

elChkShadows.addEventListener('change', () => {
  renderer.shadowMap.enabled = elChkShadows.checked
  keyLight.castShadow = elChkShadows.checked
  shadowFloor.visible = elChkShadows.checked
})

elRngSteering.addEventListener('input', applyRigPose)
elRngLid.addEventListener('input', applyRigPose)
elRngStand.addEventListener('input', applyRigPose)

byId('btn-reset-pose').addEventListener('click', resetRigPose)
byId('btn-pose-reset-side').addEventListener('click', resetRigPose)

elChkGrid.addEventListener('change', () => {
  gridHelper.visible = elChkGrid.checked
})
elChkAxes.addEventListener('change', () => {
  axesHelper.visible = elChkAxes.checked
})
elChkPivots.addEventListener('change', () => {
  pivotMarkerGroup.visible = elChkPivots.checked
  elPivotLabels.style.display = elChkPivots.checked ? 'block' : 'none'
})
elChkBbox.addEventListener('change', () => {
  if (bboxHelper) bboxHelper.visible = elChkBbox.checked
})
elChkWireframe.addEventListener('change', () => {
  applyWireframe(elChkWireframe.checked)
})

elLightbox.addEventListener('click', () => {
  elLightbox.classList.remove('visible')
})

// 拖放本地 GLB / GLTF
let dragDepth = 0
window.addEventListener('dragenter', e => {
  e.preventDefault()
  dragDepth++
  elDropOverlay.classList.add('visible')
})
window.addEventListener('dragover', e => {
  e.preventDefault()
})
window.addEventListener('dragleave', () => {
  dragDepth = Math.max(0, dragDepth - 1)
  if (dragDepth === 0) elDropOverlay.classList.remove('visible')
})
window.addEventListener('drop', e => {
  e.preventDefault()
  dragDepth = 0
  elDropOverlay.classList.remove('visible')
  const file = e.dataTransfer?.files?.[0]
  if (file && /\.(glb|gltf)$/i.test(file.name)) {
    loadLocalFile(file)
  }
})

// 键盘快捷键
window.addEventListener('keydown', e => {
  if (e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement) return
  const key = e.key.toLowerCase()
  if (key === '1') setCameraPreset('hero')
  else if (key === '2') setCameraPreset('front')
  else if (key === '3') setCameraPreset('side')
  else if (key === '4') setCameraPreset('rear')
  else if (key === '5') setCameraPreset('top')
  else if (key === 'f') setCameraPreset('fit')
  else if (key === 'r') resetRigPose()
  else if (key === 'g') {
    elChkGrid.checked = !elChkGrid.checked
    gridHelper.visible = elChkGrid.checked
  } else if (key === 'w') {
    elChkWireframe.checked = !elChkWireframe.checked
    applyWireframe(elChkWireframe.checked)
  } else if (key === 'h') {
    elWorkspace.classList.toggle('panels-hidden')
    resizeViewport()
  } else if (key === 'escape') {
    elLightbox.classList.remove('visible')
  }
})

// ---------------------------------------------------------------------------
// 视口自适应与主循环
// ---------------------------------------------------------------------------
function resizeViewport() {
  const w = Math.max(elViewportWrap.clientWidth, 1)
  const h = Math.max(elViewportWrap.clientHeight, 1)
  camera.aspect = w / h
  camera.updateProjectionMatrix()
  renderer.setSize(w, h, false)
}

const resizeObserver = new ResizeObserver(resizeViewport)
resizeObserver.observe(elViewportWrap)

const worldPos = new THREE.Vector3()
const projected = new THREE.Vector3()
let lastTime = performance.now()

function animate(now: number) {
  requestAnimationFrame(animate)
  const dt = Math.min((now - lastTime) / 1000, 0.1)
  lastTime = now

  if (elChkTurntable.checked && activeModel) {
    modelHolder.rotation.y += dt * 0.45
  }

  if (elChkSpinWheels.checked && (rig.frontWheel || rig.rearWheel)) {
    wheelSpinAngle += dt * 6.5
    setRelativeAxisRotation(rig.frontWheel, AXIS_X, wheelSpinAngle)
    setRelativeAxisRotation(rig.rearWheel, AXIS_X, wheelSpinAngle)
  }

  controls.update()
  renderer.render(scene, camera)

  // 更新 3D 挂点与枢轴浮标投影位置
  if (pivotMarkerGroup.visible && pivotMarkers.length > 0) {
    const w = elViewportWrap.clientWidth
    const h = elViewportWrap.clientHeight
    for (const item of pivotMarkers) {
      item.node.getWorldPosition(worldPos)
      item.sphere.position.copy(worldPos)
      projected.copy(worldPos).project(camera)
      const visible = projected.z >= -1 && projected.z <= 1
      item.labelEl.style.display = visible ? 'block' : 'none'
      if (visible) {
        item.labelEl.style.left = `${(projected.x * 0.5 + 0.5) * w}px`
        item.labelEl.style.top = `${(-projected.y * 0.5 + 0.5) * h}px`
      }
    }
  }
}

window.addEventListener('beforeunload', () => {
  clearActiveModel()
  envTexture.dispose()
  renderer.dispose()
  resizeObserver.disconnect()
})

// 启动初始化
elPivotLabels.style.display = 'none'
applyLightPreset('studio')
resizeViewport()
setCameraPreset('hero')
requestAnimationFrame(animate)
void refreshCatalog(true)
