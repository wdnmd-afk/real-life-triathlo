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

/**
 * 广州 3D 场景异步 GLB 资产注册表（对齐执行单 06 与 14）：
 * - 按 client/public/models/manifest.json 异步加载自包含 GLB；
 * - 拆解为保留局部变换矩阵的图元列表供 InstancedMesh 合批；
 * - 场景卸载后自动拦截并释放迟到的异步加载结果，防止显存泄漏。
 */
export class AssetRegistry {
  private loader = new GLTFLoader()
  private manifestPromise: Promise<ModelManifest | null> | null = null
  private templatePromises = new Map<string, Promise<LoadedBuildingTemplate | null>>()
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

  loadBuildingTemplate(assetId: string): Promise<LoadedBuildingTemplate | null> {
    if (this.disposed) return Promise.resolve(null)
    const cached = this.templatePromises.get(assetId)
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
        console.warn(`加载建筑 GLB 失败，保留占位：${assetId}`, error)
        return null
      }

      // 场景卸载后到达的 GLB 立即释放，不再挂载。
      if (this.disposed) {
        disposeObjectResources(gltf.scene)
        return null
      }

      gltf.scene.updateMatrixWorld(true)
      const primitives: InstancedModelPrimitive[] = []

      gltf.scene.traverse(obj => {
        if (!(obj instanceof THREE.Mesh) || !obj.geometry || !obj.material) return
        const localMatrix = obj.matrixWorld.clone()
        const mats = Array.isArray(obj.material) ? obj.material : [obj.material]
        const mat = mats[0]
        if (!mat) return

        // 按早/午/晚时段调节建筑窗格与塔冠自发光强度，确保白天克制、夜晚自然亮窗。
        if (mat instanceof THREE.MeshStandardMaterial && mat.emissiveIntensity > 0) {
          mat.emissiveIntensity *= this.night ? 1.85 : 0.45
        }

        this.ownedGeometries.add(obj.geometry)
        this.ownedMaterials.add(mat)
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

    this.templatePromises.set(assetId, task)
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
    this.templatePromises.clear()
  }
}
