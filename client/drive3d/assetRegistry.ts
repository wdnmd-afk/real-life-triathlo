import * as THREE from 'three'
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js'

export interface ModelManifestEntry {
  version: string
  role: string
  near: string
  mid?: string
  dimensions_m: [number, number, number]
}

export interface ModelManifest {
  schema: number
  assets: Record<string, ModelManifestEntry>
}

export interface InstancedModelPrimitive {
  geometry: THREE.BufferGeometry
  material: THREE.Material
  localMatrix: THREE.Matrix4
}

export interface LoadedBuildingTemplate {
  id: string
  dimensions: [number, number, number]
  primitives: InstancedModelPrimitive[]
}

export interface LoadedSceneTemplate {
  id: string
  dimensions: [number, number, number]
  scene: THREE.Group
}

function disposeMaterialTree(mat: THREE.Material) {
  const record = mat as unknown as Record<string, unknown>
  for (const value of Object.values(record)) {
    if (value instanceof THREE.Texture) {
      value.dispose()
    }
  }
  mat.dispose()
}

function disposeObjectResources(root: THREE.Object3D) {
  const geometries = new Set<THREE.BufferGeometry>()
  const materials = new Set<THREE.Material>()
  root.traverse(obj => {
    if (obj instanceof THREE.Mesh) {
      if (obj.geometry) geometries.add(obj.geometry)
      if (Array.isArray(obj.material)) {
        obj.material.forEach(m => materials.add(m))
      } else if (obj.material) {
        materials.add(obj.material)
      }
    }
  })
  geometries.forEach(g => g.dispose())
  materials.forEach(disposeMaterialTree)
}

function resolvePublicUrl(relPath: string): string {
  const base = (import.meta.env.BASE_URL || '/').replace(/\/+$/, '')
  const clean = relPath.startsWith('/') ? relPath : `/${relPath}`
  return `${base}${clean}`
}

/** 归一化 GLTF 节点名，兼容 Three.js GLTFLoader 去除 `.` 或改写字符的情况 */
export function normalizeNodeName(name: string): string {
  return name.replace(/[^a-zA-Z0-9]/g, '').toLowerCase()
}

/** 在加载后的 GLB 场景中按原始名或归一化名查找节点（如 Steer.FL / SteerFL） */
export function findNodeByName(root: THREE.Object3D, targetName: string): THREE.Object3D | null {
  const exact = root.getObjectByName(targetName)
  if (exact) return exact
  const want = normalizeNodeName(targetName)
  let found: THREE.Object3D | null = null
  root.traverse(obj => {
    if (!found && obj.name && normalizeNodeName(obj.name) === want) {
      found = obj
    }
  })
  return found
}

/**
 * 广州 3D 场景异步 GLB 资产注册表（对齐执行单 06、14 与 16）：
 * - 按 client/public/models/manifest.json 异步加载自包含 GLB；
 * - 支持两类消费模式：
 *   1) loadInstancedTemplate / loadBuildingTemplate：拆解为带局部矩阵的图元列表供 InstancedMesh 合批（建筑、行道树）；
 *   2) loadSceneTemplate：保留完整节点树与枢轴/挂点，供玩家车、NPC 车流与商铺套件按需克隆并共享几何体；
 * - 场景卸载后自动拦截并释放迟到的异步加载结果，防止显存泄漏。
 */
export class AssetRegistry {
  private loader = new GLTFLoader()
  private manifestPromise: Promise<ModelManifest | null> | null = null
  private instancedPromises = new Map<string, Promise<LoadedBuildingTemplate | null>>()
  private scenePromises = new Map<string, Promise<LoadedSceneTemplate | null>>()
  private ownedGeometries = new Set<THREE.BufferGeometry>()
  private ownedMaterials = new Set<THREE.Material>()
  private disposed = false
  private night: boolean

  constructor(night: boolean) {
    this.night = night
  }

  private loadManifest(): Promise<ModelManifest | null> {
    if (!this.manifestPromise) {
      this.manifestPromise = fetch(resolvePublicUrl('/models/manifest.json'), { cache: 'no-cache' })
        .then(res => (res.ok ? (res.json() as Promise<ModelManifest>) : null))
        .catch(() => null)
    }
    return this.manifestPromise
  }

  private tuneMaterialForTime(mat: THREE.Material, role: string) {
    if (!(mat instanceof THREE.MeshStandardMaterial)) return
    if (role.startsWith('building.') && mat.emissiveIntensity > 0) {
      mat.emissiveIntensity *= this.night ? 1.85 : 0.45
    } else if (role.startsWith('vegetation.') && this.night) {
      mat.color.multiplyScalar(0.56)
    }
  }

  /** 加载适合 InstancedMesh 合批的静态资产（通用建筑、岭南行道树等） */
  loadInstancedTemplate(assetId: string): Promise<LoadedBuildingTemplate | null> {
    if (this.disposed) return Promise.resolve(null)
    const cached = this.instancedPromises.get(assetId)
    if (cached) return cached

    const task = (async (): Promise<LoadedBuildingTemplate | null> => {
      const manifest = await this.loadManifest()
      if (this.disposed || !manifest) return null
      const entry = manifest.assets[assetId]
      if (!entry?.near) return null

      let gltf
      try {
        gltf = await this.loader.loadAsync(resolvePublicUrl(entry.near))
      } catch (error) {
        console.warn(`加载合批 GLB 失败，保留占位：${assetId}`, error)
        return null
      }

      if (this.disposed) {
        disposeObjectResources(gltf.scene)
        return null
      }

      gltf.scene.updateMatrixWorld(true)
      const primitives: InstancedModelPrimitive[] = []
      const seenMats = new Set<THREE.Material>()

      gltf.scene.traverse(obj => {
        if (!(obj instanceof THREE.Mesh) || !obj.geometry || !obj.material) return
        const localMatrix = obj.matrixWorld.clone()
        const mats = Array.isArray(obj.material) ? obj.material : [obj.material]
        const mat = mats[0]
        if (!mat) return

        if (!seenMats.has(mat)) {
          seenMats.add(mat)
          this.tuneMaterialForTime(mat, entry.role)
          this.ownedMaterials.add(mat)
        }
        this.ownedGeometries.add(obj.geometry)
        primitives.push({ geometry: obj.geometry, material: mat, localMatrix })
      })

      if (primitives.length === 0) {
        disposeObjectResources(gltf.scene)
        return null
      }

      return {
        id: assetId,
        dimensions: entry.dimensions_m,
        primitives,
      }
    })()

    this.instancedPromises.set(assetId, task)
    return task
  }

  loadBuildingTemplate(assetId: string): Promise<LoadedBuildingTemplate | null> {
    return this.loadInstancedTemplate(assetId)
  }

  /** 加载保留完整层级与挂点/枢轴的 GLB 场景模板（玩家车、NPC 车流、商铺门面、取餐架、餐袋等） */
  loadSceneTemplate(assetId: string): Promise<LoadedSceneTemplate | null> {
    if (this.disposed) return Promise.resolve(null)
    const cached = this.scenePromises.get(assetId)
    if (cached) return cached

    const task = (async (): Promise<LoadedSceneTemplate | null> => {
      const manifest = await this.loadManifest()
      if (this.disposed || !manifest) return null
      const entry = manifest.assets[assetId]
      if (!entry?.near) return null

      let gltf
      try {
        gltf = await this.loader.loadAsync(resolvePublicUrl(entry.near))
      } catch (error) {
        console.warn(`加载场景 GLB 失败，保留占位：${assetId}`, error)
        return null
      }

      if (this.disposed) {
        disposeObjectResources(gltf.scene)
        return null
      }

      const seenMats = new Set<THREE.Material>()
      gltf.scene.traverse(obj => {
        if (!(obj instanceof THREE.Mesh)) return
        if (obj.geometry) this.ownedGeometries.add(obj.geometry)
        const mats = Array.isArray(obj.material) ? obj.material : obj.material ? [obj.material] : []
        for (const mat of mats) {
          if (!seenMats.has(mat)) {
            seenMats.add(mat)
            this.tuneMaterialForTime(mat, entry.role)
            this.ownedMaterials.add(mat)
          }
        }
      })

      return {
        id: assetId,
        dimensions: entry.dimensions_m,
        scene: gltf.scene,
      }
    })()

    this.scenePromises.set(assetId, task)
    return task
  }

  /** 判断某个几何体或材质是否由注册表托管（防止外层场景遍历时重复释放） */
  ownsResource(res: THREE.BufferGeometry | THREE.Material): boolean {
    if (res instanceof THREE.BufferGeometry) return this.ownedGeometries.has(res)
    return this.ownedMaterials.has(res)
  }

  dispose() {
    this.disposed = true
    this.ownedGeometries.forEach(g => g.dispose())
    this.ownedMaterials.forEach(disposeMaterialTree)
    this.ownedGeometries.clear()
    this.ownedMaterials.clear()
    this.instancedPromises.clear()
    this.scenePromises.clear()
  }
}
