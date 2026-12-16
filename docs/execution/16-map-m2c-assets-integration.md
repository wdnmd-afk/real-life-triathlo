# 广州 3D 地图 M2-C 资产大换血（行道树、玩家 Aion Y、NPC 车流与商铺门面套件）执行单

2026-12-16 · 承接[广州半写实大地图规划](11-guangzhou-semi-realistic-map.md)、[纯半写实 PBR 升级与通用建筑接入](14-map-pbr-and-buildings-integration.md)及[美术资源需求表](../美术资源需求表.md)。将仓库 `tools/assets/` 中已完成参数化建模的 6 套通用地图/载具/商铺资产经 Blender 后台导出验收并发布至 `client/public/models/`，升级 `AssetRegistry` 与 `scene3d.ts`，彻底替换当前场景中的十二面体行道树、积木版玩家车/社会车流与方块商铺占位。

## 目标

1. **6 套资产标准化导出验收与正式入库（`client/public/models/` + `manifest.json`）**：
   - `gz-trees-lingnan`：细叶榕（`tree-banyan.glb`）、红花木棉（`tree-kapok.glb`）、大王椰棕榈（`tree-palm.glb`）；
   - `gz-car-aion-y`：玩家广汽埃安 Aion Y（含 `Steer.FL/FR`、`Wheel.FL/FR/RL/RR`、`PlateFrontFace` / `PlateRearFace` 与 `Tail bar LED`）；
   - `gz-npc-cars`：街面简化车组（`npc-sedan.glb`、`npc-suv.glb`、`npc-truck.glb`，统一 `BodyPaint` 可换色材质）；
   - `gz-shop-front`：广州街坊 4m 商铺门面母版（含 `SignFace` 空白灯箱面与 `RackAnchor` 挂点）；
   - `gz-pickup-rack`：双层不锈钢取餐架（含 `BagLeft` / `BagRight` 挂点）；
   - `gz-soup-bag`：软质外卖汤面餐袋母版（含 `TicketFace` 票号贴纸面）。
2. **扩展 `client/drive3d/assetRegistry.ts` 支持三类运行时加载模式**：
   - **图元合批模板（`loadInstancedTemplate`）**：沿用现有通用建筑逻辑并复用于岭南三款行道树（支持按 `Chunk` 批量 `InstancedMesh`）；
   - **可换色车模模板（`loadSceneTemplate`）**：缓存 GLB 原始场景并在克隆时仅针对 `BodyPaint` / 招牌 / 车牌 / 票号按需克隆材质，原始几何体与未改材质全局共享、统一由 `AssetRegistry.dispose()` 释放；
   - **安全异步与回退**：任意资产加载失败或场景卸载后迟到回调均静默回退现有程序化占位并立刻释放资源，杜绝白屏与显存泄漏。
3. **升级 `client/drive3d/scene3d.ts` 全城街景与载具视觉**：
   - **岭南行道树重构**：按片区真实配树（花城广场/珠城/滨江大道配**大王椰**，老西关/石牌东/客村老街配**细叶榕**，主干道错落点缀**红花木棉**），补齐南北向干道绿化，并自动避让路口与 28 处 POI 门面；
   - **玩家 Aion Y 实车接入**：替换程序化方盒外壳，绑定 `Steer.FL/FR` 转向与四轮滚动、刹车尾灯高亮及前后 `粤A·D8688` 动态绿牌 Canvas 贴图，同时保留第一人称驾驶舱切换；
   - **NPC 车流与临停车实车接入**：`sedan` / `coupe` / `suv` / `truck` 异步替换为 `gz-npc-cars` 对应 GLB（`coupe` 复用 `npc-sedan` 略压扁比例），按实体 `color` 动态着色 `BodyPaint`，保留双闪灯与阴影；
   - **全城 8 处商铺 POI 门面套件接入**：石牌东小满面馆及全城商铺 POI 异步替换为 `gz-shop-front` + 挂接于 `RackAnchor` 的 `gz-pickup-rack` + 挂接于 `BagLeft`/`BagRight` 的两份 `gz-soup-bag`（动态 Canvas 店名贴于 `SignFace`、差异化雨棚色与 `21`/`27` 票号贴于 `TicketFace`）。

## 范围

- 新增执行单：`docs/execution/16-map-m2c-assets-integration.md`
- 本地 Blender 导出（Git 忽略）：`.data/art/{gz-trees-lingnan,gz-car-aion-y,gz-npc-cars,gz-shop-front,gz-pickup-rack,gz-soup-bag}/`
- 新增运行时资产：`client/public/models/<asset>/<version>/*.glb` 与更新 `client/public/models/manifest.json`
- 更新台账：`docs/美术资源需求表.md`、`Readme.md`（同步最新资产入库状态）
- 修改运行时代码：`client/drive3d/assetRegistry.ts`、`client/drive3d/scene3d.ts`

不在本轮范围内：不修改 `shared/map/` 路网、不改 `world.ts` / `collision3d.ts` / `physics3d.ts` / `traffic3d.ts` 规则与存档格式；`gz-charger-cabinet`、`gz-delivery-locker`、`gz-guard-booth` 新建建模与外卖 3D 视口留待下一阶段。

## 操作步骤

1. 检查并核实本机 Blender 路径（`E:\blender.exe`），依次在后台独立进程执行 6 套建模脚本（`trees_lingnan.py`、`car_aion_y.py`、`npc_cars.py`、`pickup_rack.py`、`soup_bag.py`、`shop_front.py`，顺序保证 `shop_front.py` 自动拼装取餐架与两袋合体验收图）。
2. 逐项核查产出的 `asset.json`（三角面数、尺寸、接地 `lowest_z_m`、枢轴与文件体积）并目视检查三视图/合体图；若发现接地误差或材质瑕疵则微调脚本后重导。
3. 将验收通过的 GLB 发布至 `client/public/models/<asset>/<version>/`，更新 `client/public/models/manifest.json` 与 `docs/美术资源需求表.md`。
4. 扩展 `client/drive3d/assetRegistry.ts`：支持多子文件或单文件资产模板加载（`loadInstancedTemplate` / `loadSceneTemplate`）、安全克隆（共享几何体、记录派生克隆材质以便统一销毁）与名称归一化节点查找（兼容 Three.js `GLTFLoader` 对 `.` 的处理）。
5. 升级 `client/drive3d/scene3d.ts`：
   - 行道树按片区分树种（`banyan`/`kapok`/`palm`）+ 补齐南北向道路 + 异步热替换 `InstancedMesh` 并清理占位；
   - 玩家 Aion Y 异步挂载真实 GLB 并重新绑定 `frontWheels`、`allWheels`、刹车尾灯材质与前后绿牌 `CanvasTexture`；
   - NPC 动态车流与临停车异步挂载 `npc-sedan` / `npc-suv` / `npc-truck`（克隆 `BodyPaint` 着色）并清理旧积木网格；
   - 全城 8 处 `shop` POI 异步挂载 `gz-shop-front` + `gz-pickup-rack` + 双份 `gz-soup-bag`，绑定各店 Canvas 招牌与票号。
6. 审阅 `dispose()` 释放链，确保所有派生克隆材质、Canvas 贴图、占位几何体与 `AssetRegistry` 资源在退出或重建场景时零泄漏。

## 实施建议与潜在风险

- **Three.js 节点命名兼容**：`GLTFLoader` 会通过 `PropertyBinding.sanitizeNodeName` 清理 `.` 等字符（如 `Steer.FL` 可能变为 `SteerFL`），查找枢轴与挂点时需同时兼容原始名与去点名。
- **材质共享与换色隔离**：NPC 车流每车颜色不同、商铺招牌与餐袋票号各店不同，严禁直接修改 `AssetRegistry` 缓存模板上的共享材质，必须克隆目标材质并纳入 `scene3d.ts` 的派生材质释放集合。
- **树木接地与避让**：`gz-trees-lingnan` 的细叶榕原台账记录底板根最低点 `-0.017m`，在本次导出前可顺手检查并在脚本或实例 Y 偏移中确保完全贴地，同时排树逻辑跳过所有 POI 门口避免树干挡住商铺招牌。
- **性能控制**：行道树严格保持按 `400m Chunk` + 树种分桶 `InstancedMesh`；商铺套件仅挂载于 8 处 `shop` POI（分属不同 Chunk，随 5×5 区块显隐），不会拉高每帧 Draw Call。

## 验证方式

1. 核查 6 套 Blender 产物的 `asset.json` 与多角度渲染图（比例、接地、枢轴、面数与体积）。
2. 代码审阅 `manifest.json`、`assetRegistry.ts` 与 `scene3d.ts` 的严格类型、坐标系朝向（`+Z` 朝前）、资源回退与 `dispose()` 释放链路。
3. 未经用户明确授权，不执行 `tsc`、`lint`、`build` 或浏览器自动化；汇报中如实列出全部资产实测指标与待本机 `npm run dev` 实机目检点。
