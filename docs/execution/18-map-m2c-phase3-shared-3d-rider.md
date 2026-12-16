# 广州 3D 地图 M2-C 阶段 3（共享 3D 城市双载具架构 + 九号电动车轻量化入库 + 外卖员 3D 骑行接入）执行单

2026-12-16 · 承接[广州半写实大地图规划](11-guangzhou-semi-realistic-map.md)、[外卖员玩法 M2 执行单](12-rider-delivery-gameplay.md)及[M2-C 阶段 1/2 执行单](16-map-m2c-assets-integration.md)。将 `gz-scooter-02`（九号基础款外卖电动车）生成符合运行时面数红线的轻量化版本并正式入库 `client/public/models/`，将 `DriveEngine3D`、`world.ts` 与 `GuangzhouScene3D` 扩展为支持 `car`（网约车）/ `scooter`（外卖电动车）双载具模式的共享 3D 城市底座，并把 `RiderWorkspace.vue` 从 2D Canvas 过渡视口升级为与网约车完全共享同一座广州 3D 开放城市的沉浸式骑行体验。

## 目标

1. **九号基础款外卖电动车运行时轻量化导出与正式入库（`gz-scooter-02`）**：
   - 在 `tools/assets/scooter_02.py` 末尾追加运行时轻量化导出产物 `scooter-02-near.glb`（沿用原 7 个运动枢轴 `Scooter02`/`Steering`/`FrontWheel`/`RearWheel`/`Stand`/`CargoBox`/`Lid` 与全部骑手挂点，对合批子网格按面数权重减面至 **`≤ 25,000` 三角面**、体积 **`≤ 1.0 MB`**，符合 `docs/blender-agent-guide.md` 性能红线）；
   - 重导入 `scooter-02-near.glb` 校验指标与三视角目视验收，发布至 `client/public/models/gz-scooter-02/v005/near.glb`，登记进 `client/public/models/manifest.json` 并回写 `docs/美术资源需求表.md`。
2. **共享 3D 物理与碰撞层双载具扩展（`world.ts`、`physics3d.ts`）**：
   - `buildStaticColliders(mode: 'car' | 'scooter' = 'car')`：汽车模式保持 D 级微巷入口汽车禁行石墩碰撞体；电动车模式放行 D 级城中村微巷（石牌东/西关/客村穿村微巷），同时保留建筑、江堤、三桥护栏与 A 级机非隔离护栏；
   - `nearestRoadSpot(x, z, mode = 'car')`：电动车复位可吸附至最近合法道路（含 D 级微巷与非机动车道侧）；
   - `DriveEngine3D` 新增可选构造参数 `vehicleKind: 'car' | 'scooter' = 'car'`（完全向后兼容网约车）：
     - 电动车模式使用紧凑车身包络（`halfLength: 0.92, halfWidth: 0.42, height: 1.50`）、轻快电动车动力学（极速约 `50 km/h`、轴距 `1.32m`、灵活小半径转向、无汽车占用非机动车道违章提示、允许 `findRoadRoute(..., 'scooter')` 沿微巷导航）；
     - 新增 `syncExternalPose(x, z, yaw, speed, steerAngle)` 供外卖「沿路巡航」平滑驱动 3D 车辆位置、桥面高度/坡度、车轮旋转与动态车流步进。
3. **共享 3D 渲染层双载具扩展（`client/drive3d/scene3d.ts`）**：
   - `GuangzhouScene3D` 新增可选参数 `vehicleKind: 'car' | 'scooter' = 'car'`（零改动兼容 `GuangzhouDrive.vue`）；
   - 电动车模式构建程序化首帧占位 + 异步加载 `gz-scooter-02` 实车 GLB：
     - 绑定 `Steering` 车把/前叉转向、`FrontWheel`/`RearWheel` 前后轮滚动、`Stand` 起步自动收起中撑、`Stop lens` 刹车尾灯高亮、过弯自然压弯倾角；
     - 在 `Seat` 挂点搭载风格化半写实骑手身形，并暴露 `setRiderHelmet(helmetOn: boolean)` 实时切换亮黄色外卖头盔显隐（严格联动方案 B「佩戴头盔」按钮）；
     - 适配电动车专属追尾第三人称机位、车把正上方第一人称骑行视角（保留车头弯把可见、隐藏骑手自身躯干）与高空俯视视角。
4. **外卖工作台 3D 升级（`client/delivery/RiderWorkspace.vue`、`client/delivery/delivery.css`）**：
   - 主视口由 2D Canvas 替换为全屏 `GuangzhouScene3D(..., 'scooter')` + `DriveEngine3D(..., 'scooter')`，完整复用全城半写实建筑、岭南行道树、商铺门面+取餐架+双袋、换电柜、取餐柜、保安岗亭、A 级机非隔离护栏与动态交通；
   - 保留左下角小型 2D GPS 沿路雷达画布（显示非机动车道、D 级黄虚线微巷、紫粉沿路折线与 POI 点位）及 `M` 键全城 2D 总览地图弹窗；
   - 保留 `V` 键切换骑行视角、`R` 键回正车道、`C` 键 OBB 碰撞线框调试，且 100% 保持现有服务端 `tick`、方案 B 执勤路口检查、`RiderPhone` 多单派单/取餐/爬楼交付与快捷键绑定。

## 范围

- 新增执行单：`docs/execution/18-map-m2c-phase3-shared-3d-rider.md`
- 修改建模脚本：`tools/assets/scooter_02.py`（增加运行时轻量化 `scooter-02-near.glb` 导出与指标记录）
- 新增运行资产：`client/public/models/gz-scooter-02/v005/near.glb` 与更新 `client/public/models/manifest.json`
- 更新台账：`docs/美术资源需求表.md`
- 修改共享 3D 底座：`client/drive3d/world.ts`、`client/drive3d/physics3d.ts`、`client/drive3d/scene3d.ts`
- 升级外卖工作台：`client/delivery/RiderWorkspace.vue`、`client/delivery/delivery.css`

不在本轮范围内：不修改网约车业务（`GuangzhouDrive.vue` / `server/taxi.ts`）、不修改外卖服务端规则（`server/delivery.ts`）或存档结构；201 室室内场景与男女精细角色模型留待下一阶段接入。

## 操作步骤

1. 在 `tools/assets/scooter_02.py` 增加轻量化导出 `scooter-02-near.glb`（各枢轴网格保留结构与材质并减面至总面数 `≤ 25,000`），通过本机 Blender 后台运行并目视验收，发布至 `client/public/models/gz-scooter-02/v005/near.glb`，同步更新 `manifest.json` 与 `docs/美术资源需求表.md`。
2. 升级 `client/drive3d/world.ts` 与 `client/drive3d/physics3d.ts` 支持 `mode / vehicleKind: 'car' | 'scooter'`（放行电动车进 D 级微巷、校准电动车物理与 OBB、提供 `syncExternalPose`）。
3. 升级 `client/drive3d/scene3d.ts` 支持 `vehicleKind: 'scooter'`（`gz-scooter-02` 异步挂载、车把/双轮/中撑/尾灯/压弯动画、骑手与 `setRiderHelmet` 头盔显隐、电动车专属三视角）。
4. 升级 `client/delivery/RiderWorkspace.vue` 与 `delivery.css` 接入 `GuangzhouScene3D` 与 `DriveEngine3D`，同步聚焦目标光柱、头盔显隐、左下雷达与 `M` 键全城总览弹窗，确保组件卸载时完整 `dispose()` 释放 WebGL 与纹理资源。

## 实施建议与潜在风险

- **网约车零回归**：`buildStaticColliders`、`nearestRoadSpot`、`DriveEngine3D`、`GuangzhouScene3D` 新增的载具模式参数一律默认 `'car'`，保证 `GuangzhouDrive.vue` 零改动且行为不变。
- **外卖骑手初始点防卡死**：服务端开局坐标落在石牌东 201 门前 `parkX/parkZ`，初始化 `DriveEngine3D` 时同步该坐标与朝向，且将起点与焦点 POI 传入 `generateGuangzhouScenarios` 避让列表，避免刚进外卖场景与路边临停车重叠。
- **WebGL 上下文与显存安全**：外卖同班内维持单一 `GuangzhouScene3D` 实例（按 `shiftId` 复用），`onUnmounted` 严格调用 `scene3d.dispose()` 并取消动画帧与窗口监听。

## 验证方式

1. 核对 `gz-scooter-02` 轻量化版 `asset.json`（面数 `≤ 25,000`、体积 `≤ 1 MB`、`lowest_z_m ≈ 0`、7 枢轴完整）及重导入渲染图。
2. 静态审阅 `world.ts`、`physics3d.ts`、`scene3d.ts`、`RiderWorkspace.vue`、`delivery.css` 的 TypeScript 类型、双载具分支、事件清理与 `dispose()` 链路。
3. 未经用户明确授权，不执行 `tsc`、`lint`、`build`、测试或浏览器自动化；在最终汇报中如实列出全部实测指标与本机 `npm run dev` 实机目检要点。
