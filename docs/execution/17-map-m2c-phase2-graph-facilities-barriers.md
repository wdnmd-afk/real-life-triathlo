# 广州 3D 地图 M2-C 阶段 2（路网 POI 精准切分、街边高频设施建模入库、机非隔离护栏与全城动态街景）执行单

2026-12-16 · 承接[广州半写实大地图规划](11-guangzhou-semi-realistic-map.md)与[M2-C 阶段 1 资产换血执行单](16-map-m2c-assets-integration.md)。补齐地图基础设施的四个核心短板：路网中段 POI 精确切分、P1 三大高频街边设施（换电柜 / 取餐柜 / 保安岗亭与红塑料凳）建模与热替换、A 级主干道机非隔离护栏（共享数学区间 + 静态 OBB + InstancedMesh）及远区动态临停与行人覆盖。

## 目标

1. **路网 POI 节点精准切分与边投影寻路（`shared/map/graph.ts`）**：
   - 将 `GZ_POIS` 全部 28 处 POI 在所属道路（`poi.roadId`）上的精确投影点作为显式路网节点切分进道路边；
   - `findRoadRoute(fromX, fromZ, toX, toZ, mode)` 升级为将起点与终点投影到最近合法可通行道路边（含同路段直连捷径，且绝不跨过珠江），彻底消除前往路段中段 POI（如石牌东小满面馆、花城大道糖水铺、阅江西路蓝棚等）时的折线折返或斜穿街区问题；
   - 保持零 Three.js/DOM 依赖，前后端派单（`server/delivery.ts`、`shared/delivery.ts`、`shared/taxi.ts`）与 3D GPS 导航同步受益。
2. **3 套 P1 街边高频设施 Blender 建模、导出验收与入库上线**：
   - `gz-charger-cabinet`（`tools/assets/charger_cabinet.py`）：宽 `2.80m × 高 2.20m × 深 0.90m`，深翠绿与浅灰白拼色烤漆钣金箱体、顶部防雨斜檐、12 格带观察窗与指示灯电池仓、中央无字深色触摸屏与扫码区、底部防水底座；替换全城 6 处 `charger` POI。
   - `gz-delivery-locker`（`tools/assets/delivery_locker.py`）：宽 `3.40m × 高 2.30m × 深 0.80m`，暖鹅黄与浅灰白拼色金属烤漆柜体、防雨挑檐、透明亚克力视窗格口与暖白隔板、中央深色交互屏与底部金属脚架；替换全城所有 `buildingMeta?.hasLocker` 的交付点 POI。
   - `gz-guard-booth`（`tools/assets/guard_booth.py`）：岗亭主体宽 `3.20m × 高 2.70m × 深 2.00m`，蓝灰与米白镀锌钢板、四面圆角铝合金推拉透明玻璃窗、白色小檐雨棚、室内简易桌台轮廓，右侧地面配经典广式大红色四脚塑料方凳；替换全城 2 处 `guard` POI 以及纯门岗类 `hasGuardPost` 交付点。
3. **A 级主干道机非隔离护栏（共享数学区间 + 物理碰撞 + InstancedMesh 渲染）**：
   - 在 `shared/map/roads.ts` 新增纯函数 `getBikeLaneBarrierSegments()`：沿全部 A 级主干道（`width=28`, `bikeLaneWidth=2.8`）双侧机非分隔白线（距道路中心 `±11.2m`）生成连续护栏段，并在所有相交道路中心前后留足 **`26m` 过渡开口**、在所有同路同侧 POI 停靠点前后留足 **`18m` 进出开口**；
   - `client/drive3d/world.ts` 消费 `getBikeLaneBarrierSegments()` 生成薄型静态 OBB 碰撞体（`category: 'bridge_rail'`，标签 `'机非隔离护栏'`），自动纳入 `50m SpatialHashOBB`；
   - `client/drive3d/scene3d.ts` 消费同一数据按 `400m Chunk` + `InstancedMesh` 批量渲染白色烤漆栏杆横梁、竖栅与灰黑底座墩，视觉与碰撞 1:1 严格对齐。
4. **全城八大片区动态临停与街边行人流式补位（`client/drive3d/traffic3d.ts`）**：
   - 将 `CURB_STRIPS`、`EBIKE_SPOTS`、`ROADWORK_SPOTS` 与人行道 `walkers` 扩展覆盖老西关、天河体育西、石牌东、猎德、海珠客村/赤岗与琶洲西岸；
   - 为 `parked_car` 与人行道 `walkers` 补充玩家半径外自动回收重投机制（严格避开全部 POI `parkZone` 与路口），确保驶入任意远区同样保持饱满自然的广州烟火气且动态实体上限恒定。

## 范围

- 新增执行单：`docs/execution/17-map-m2c-phase2-graph-facilities-barriers.md`
- 新增 Blender 脚本：`tools/assets/charger_cabinet.py`、`tools/assets/delivery_locker.py`、`tools/assets/guard_booth.py`
- 新增运行资产：`client/public/models/{gz-charger-cabinet,gz-delivery-locker,gz-guard-booth}/v001/near.glb` 与更新 `client/public/models/manifest.json`
- 更新台账：`docs/美术资源需求表.md`
- 修改共享地图：`shared/map/roads.ts`、`shared/map/graph.ts`
- 修改 3D 地图与交通：`client/drive3d/world.ts`、`client/drive3d/scene3d.ts`、`client/drive3d/traffic3d.ts`

不在本轮范围内：不修改存档 schema、不修改服务端业务逻辑、不把外卖骑手切换至 3D 视口（留待阶段 3）。

## 操作步骤

1. 在 `shared/map/roads.ts` 实现 `BikeLaneBarrierSegment` 与 `getBikeLaneBarrierSegments()`；在 `shared/map/graph.ts` 引入 `GZ_POIS` 切分节点并升级 `findRoadRoute()` 支持边投影起终点与同路段直连。
2. 编写并后台运行 3 套 P1 街道设施 Blender 脚本（`charger_cabinet.py`、`delivery_locker.py`、`guard_booth.py`），逐一核查重导入 `asset.json`（面数、尺寸、接地 `lowest_z_m ≈ 0`、文件体积）与三视角渲染图。
3. 发布 3 个自包含 `near.glb` 至 `client/public/models/`，更新 `client/public/models/manifest.json` 与 `docs/美术资源需求表.md`。
4. 在 `client/drive3d/world.ts` 接入机非隔离护栏静态 OBB；在 `client/drive3d/scene3d.ts` 新增 `buildChunkedBikeLaneBarriers()` 渲染护栏，并升级 `buildChunkedPoiLandmarks()` 异步热替换全城换电柜、取餐柜与保安岗亭（无 GLB 时保留占位回退，并在 `dispose()` 清理）。
5. 在 `client/drive3d/traffic3d.ts` 扩展全城八大片区临停带、电瓶车、施工与行人点位，并为临停车与非路口行人增加远离玩家自动回收补位逻辑。

## 实施建议与潜在风险

- **机非护栏开口防卡死**：A 级主干道与任何垂直道路（含 C 级老街与 D 级微巷）交汇处前后至少留 `26m` 净空，且所有 POI 停靠点前后至少留 `18m` 净空，保证网约车靠边上下客及右转进支路完全顺畅；保留 `R` 键回正兜底。
- **设施朝向与街区边缘贴齐**：3 套设施在 Blender 中统一正面朝 `-Y`（Three.js `+Z`），原点为底面前沿中心（或合理退入人行道内侧），挂载于 `poi.anchorX/Z` + `poi.facingYaw` 时确保不侵占非机动车道，也不深嵌进街区建筑墙体。
- **寻路跨江硬约束**：边投影起终点与同路段直连判断必须严格验证起终点在同一条可通行道路上，且绝不跨过珠江水域 `z ∈ [180, 380]`。

## 验证方式

1. 核对 3 套新资产的 `asset.json` 指标与 `front.png`/`side.png`/`rear.png` 目视验收图。
2. 代码审阅 `shared/map/roads.ts`、`shared/map/graph.ts`、`world.ts`、`scene3d.ts`、`traffic3d.ts` 的类型完整性、坐标系对齐、开口数学逻辑与 `dispose()` 释放链。
3. 未经用户明确授权，不执行 `tsc`、`lint`、`build`、测试或浏览器自动化；在汇报中如实列出实测资产指标与本机 `npm run dev` 实机目检要点。
