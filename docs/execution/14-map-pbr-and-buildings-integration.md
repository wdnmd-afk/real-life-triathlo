# 广州 3D 地图纯半写实 PBR 升级与通用建筑 GLB 接入执行单

2026-12-16 · 承接[半写实素材方案](06-ai-semi-realistic-assets.md)、[广州半写实大地图规划](11-guangzhou-semi-realistic-map.md)与[四大片区通用建筑执行单](13-guangzhou-buildings.md)。将已验收通过的 4 款广州半写实通用建筑正式入库 `client/public/models/`，搭建 `AssetRegistry` 异步加载与显存释放机制，并升级 `client/drive3d/scene3d.ts` 为纯半写实 PBR 光照（PMREM 环境反射 + 随车近景动态阴影 + 真实 3D 实例化建筑群）。

## 目标

1. **正式资产入库与运行清单**：将 `.data/art/gz-bldg-{village,qilou,haizhu,cbd}/v002/*.glb` 审核发布为自包含 `near.glb` 入库 `client/public/models/<资产>/<版本>/near.glb`，建立 `client/public/models/manifest.json`（仅含公开运行所需字段，不含 `.blend`、参考图或本机路径）。
2. **建立异步 GLB 注册表（`client/drive3d/assetRegistry.ts`）**：按 `manifest.json` 异步加载 GLB，拆解为保留局部变换矩阵的图元列表供 `THREE.InstancedMesh` 合批复用；支持加载失败静默回退占位、卸载后拦截迟到回调，以及完整 `dispose()` 释放几何体、材质与纹理。
3. **升级 `scene3d.ts` 为纯半写实 PBR 渲染与真实 3D 建筑群**：
   - 接入 `RoomEnvironment` PMREM 环境反射贴图（按早/午/晚三时段分别校准反射强度），让玻璃幕墙、车漆与珠江水面呈现自然高光；
   - 开启 `PCFSoftShadowMap` 随车移动近景方向阴影（覆盖玩家周边 `±110m`，按 `4m` 步进量化防阴影边缘抖动）；
   - 将 33 个街区的通用建筑布局升级为「沿街四向临街立面朝向 + 内部院落错落排布」，自动避让 28 处语义 POI 锚点防遮挡，并按 `400m` Chunk + 多图元 `InstancedMesh` 批量渲染真实 3D GLB，未加载完或加载失败时平滑保留程序化占位盒；
   - 根据时段动态调节建筑窗格与塔冠自发光强度（午班克制、晚班自然点亮暖光窗口）。

## 范围

- 新增运行资产：
  - `client/public/models/manifest.json`
  - `client/public/models/gz-bldg-village/v002/near.glb`
  - `client/public/models/gz-bldg-qilou/v002/near.glb`
  - `client/public/models/gz-bldg-haizhu/v002/near.glb`
  - `client/public/models/gz-bldg-cbd/v002/near.glb`
- 新增：`client/drive3d/assetRegistry.ts`
- 修改：`client/drive3d/scene3d.ts`

不在本轮范围内：不修改 `world.ts` 碰撞体与路网、`physics3d.ts`、`traffic3d.ts`、`GuangzhouDrive.vue` 或存档接口；暂不替换 28 处 POI 门面占位或行道树（留待下一轮）。

## 操作步骤

1. 将 4 个已验收 `v002` GLB 复制到 `client/public/models/<asset>/v002/near.glb`，并编写 `client/public/models/manifest.json`。
2. 编写 `client/drive3d/assetRegistry.ts`：读取清单、加载 GLB、提取带局部矩阵的 `ModelPrimitive[]`、按时段调整建筑玻璃自发光，提供安全 `dispose()`。
3. 更新 `client/drive3d/scene3d.ts`：
   - 接入 PMREM `RoomEnvironment` 与随车近景方向光阴影（含 `shadow.bias` / `normalBias` 与 4m 量化防抖）；
   - 重写 `buildChunkedCityDistricts()`：计算每个街区的临街四向建筑槽位（严格落在街区碰撞盒内并避让 POI 锚点），先渲染轻量程序化占位，异步加载 4 款 GLB 完成后按 Chunk 替换为多图元 `InstancedMesh` 真实建筑群并释放占位资源；
   - 更新 `dispose()`：标记 `disposed = true` 拦截迟到异步回调，释放 PMREM 贴图与 `AssetRegistry` 资源。

## 实施建议与潜在风险

- **避免建筑侵入道路或挡住 POI**：所有建筑实例坐标按模型半宽/半深内缩在 `block.minX..maxX` / `block.minZ..maxZ` 之内，并与 `POIS` 锚点保持安全避让距离，确保小满面馆、石牌东 201、换电站等点位始终正面露出。
- **控制 Draw Call 与显存**：同一 Chunk 内同类建筑的每个材质图元仅创建 1 个 `InstancedMesh`，且 4 款模板的原始 `BufferGeometry` / `Material` 由 `AssetRegistry` 全局共享，切换进出场景 5 次不泄漏 GPU 资源。
- **阴影性能与防抖**：仅对近景 `±110m` 开启方向光阴影，不给极远端天际线和所有小路灯开阴影；阴影相机目标随玩家按 `4m` 网格量化移动，避免行驶时阴影边缘闪烁。

## 验证方式

1. 核对 `client/public/models/` 目录内容与 `manifest.json` 路径规范（不含盘符与 `public/` 前缀，可直接经 `/models/...` 访问）。
2. 代码审阅 `assetRegistry.ts` 与 `scene3d.ts` 的 TypeScript 严格类型、坐标朝向（Blender `-Y` → Three.js `+Z`）、实例矩阵合成、回退逻辑及 `dispose()` 完整释放链。
3. 未经用户明确要求，不执行 `tsc`、`lint`、`build` 或浏览器自动化；在最终汇报中如实告知，并说明本机 `npm run dev` 实测路径。
