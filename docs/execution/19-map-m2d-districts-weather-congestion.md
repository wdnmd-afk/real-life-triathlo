# 广州 3D 地图 M2-D（特色片区细化、岭南阵雨湿滑路况、早晚高峰跨江拥堵与高精街景资产接入）执行单

2026-12-16 · 承接[广州半写实大地图规划](11-guangzhou-semi-realistic-map.md)阶段 M2-D 及 M2-C 全三阶段成果。完成老西关连片骑楼长廊、海珠桥 3D 实体钢桁架拱、石牌东/客村城中村牌坊、岭南阵雨天气与湿滑 PBR 路面/物理联动、早晚高峰广州大桥动态拥堵博弈，以及 `gz-street-props`（施工水马锥桶）、`gz-helmet-rider`（高精骑手头盔）、`gz-npc-ebike-rider`（街面穿行电瓶车）与广州多品牌车流池的全面接入。

## 目标

1. **特色片区与地标建筑细化（`client/drive3d/scene3d.ts`）**：
   - **老西关连续骑楼商业长廊**：收紧 `oldtown` 沿街排布步距与 `gz-bldg-qilou` 宽度无缝衔接，形成连续首层拱廊骑楼街，并在西关/上下九沿街悬挂暖红/琥珀广府街灯点缀；
   - **海珠桥 3D 实体钢桁架拱桥升级**：将 `buildHaizhuSteelArchBridge()` 升级为真实 3D 立体钢桁架上下弦、斜腹杆与顶部横向风撑梁，呈现厚重老广近代工业桥梁剪影；
   - **石牌东 & 客村岭南城中村牌坊村口**：在石牌东老街口（`x=1040, z=-256`）与客村老街口（`x=-500, z=458`）架设四柱三间岭南仿古牌坊（翠绿琉璃瓦飞檐 + 动态村名匾额，主跨净宽 10m、净高 6.2m 绝不阻挡车辆与电动车通行）；
   - **珠江江景与动态波光**：为珠江江面增加缓慢流动的程序化微波纹高光纹理与两岸亲水护栏立柱细节。
2. **岭南阵雨天气系统（视觉 + 物理全链路联动）**：
   - 定义共享类型 `WeatherMode = 'clear' | 'rain'`；
   - `GuangzhouScene3D.setWeather(mode)`：
     - 切换阴雨天穹色板与轻薄雨雾，动态调低全部路面/路口/桥面沥青 `roughness`（`0.84 → 0.24`）并提高 `metalness`（`0.06 → 0.30`）呈现湿滑反光路面，同时提亮路面积水反光；
     - 在相机周边构建单 Draw Call 的 3D 倾斜下落雨丝粒子（`THREE.LineSegments`，650 根雨丝随相机循环）；
   - `DriveEngine3D.setWeather(mode)`：雨天湿滑路面降低制动抓地力（`×0.82`）、轻微放缓过弯上限并降低积水打滑触发速度阈值，并在 `RiderWorkspace.vue` 与 `GuangzhouDrive.vue` 顶部提供「晴 / 阵雨」实时切换按钮。
3. **早晚高峰跨江中桥（广州大桥）动态拥堵班次模拟（`client/drive3d/traffic3d.ts`）**：
   - 早班（`slot === 0`）与晚班（`slot === 2`）在广州大桥（`GUANGZHOU_BRIDGE_X = -120`，`z ∈ [90, 470]`）段自动触发早晚高峰慢行拥堵：桥上社会车流限速降至 `4.2~5.6 m/s` 并额外投放 4 辆桥面排队缓行车辆，创造真实「中桥拥堵 → 绕行猎德大桥/海珠桥」路线博弈；午班（`slot === 1`）保持畅通。
4. **街景道具与多品牌动态交通实模接入**：
   - 新建 `tools/assets/street_props.py` 导出并发布 `gz-street-props/v001/near.glb`（红白反光塑料注水施工水马 + 4 只橙白反光交通雪糕筒），热替换 `scene3d.ts` 中所有 `roadwork` 占位；
   - 将已验收的 `gz-helmet-rider`（`v003`）发布至 `client/public/models/gz-helmet-rider/v003/near.glb`，在 `scene3d.ts` 骑手头上异步热替换简易球壳头盔；
   - 消费 `manifest.json` 中已入库的 `gz-npc-ebike-rider` 替换横穿电瓶车方块占位，并将 `gz-npc-car-gztaxi`（广州蓝白出租车）、`gz-npc-car-byd`、`gz-npc-car-tesla`、`gz-npc-car-bba`、`gz-npc-car-suv-luxury`、`gz-npc-car-van` 纳入全城动态车流与临停车轮换池，大幅提升广州街头真实丰富度。

## 范围

- 新增执行单：`docs/execution/19-map-m2d-districts-weather-congestion.md`
- 新增建模脚本：`tools/assets/street_props.py`
- 新增运行资产：`client/public/models/gz-street-props/v001/near.glb`、`client/public/models/gz-helmet-rider/v003/near.glb` 与更新 `client/public/models/manifest.json`
- 更新台账：`docs/美术资源需求表.md`
- 修改地图与天气/拥堵引擎：`client/drive3d/physics3d.ts`、`client/drive3d/traffic3d.ts`、`client/drive3d/scene3d.ts`
- 更新 UI 天气切换入口：`client/delivery/RiderWorkspace.vue`、`client/drive3d/GuangzhouDrive.vue`

不在本轮范围内：不修改存档 schema、不修改服务端规则（`server/`）或 `taxiVisuals.ts` 内部演出逻辑。

## 操作步骤

1. 编写并后台运行 `tools/assets/street_props.py`，核对 `asset.json` 与三视角渲染图；将 `gz-street-props/v001/near.glb` 与已验收的 `gz-helmet-rider/v003/near.glb` 发布至 `client/public/models/`，更新 `manifest.json` 与 `docs/美术资源需求表.md`。
2. 在 `client/drive3d/physics3d.ts` 增加 `WeatherMode` 类型与 `setWeather(mode)` 湿滑路面物理系数；在 `client/drive3d/traffic3d.ts` 实现早晚高峰广州大桥动态拥堵车流队列与限速。
3. 升级 `client/drive3d/scene3d.ts`：
   - 细化老西关连片骑楼步距与骑楼灯笼、海珠桥 3D 实体钢桁架拱、石牌东/客村岭南牌坊村口、珠江动态微波纹水光；
   - 接入 `setWeather(mode)`（湿滑 PBR 路面、阴雨天空雾效、相机循环 3D 雨丝粒子）；
   - 接入 `gz-street-props`（施工水马锥桶）、`gz-npc-ebike-rider`（横穿电瓶车）、`gz-helmet-rider`（骑手高精头盔）及广州多品牌 NPC 车流轮换池。
4. 在 `client/delivery/RiderWorkspace.vue` 与 `client/drive3d/GuangzhouDrive.vue` 顶部栏接入「晴 / 阵雨」实时切换按钮，并审阅全部 `dispose()` 释放链。

## 实施建议与潜在风险

- **城中村牌坊净空**：石牌东老街与客村老街为 16m 宽 C 级道路，牌坊立柱置于道路两侧人行道外缘（主门净宽 `10.8m`、横梁净高 `6.2m`），既呈现醒目岭南村口地标，又保证所有车辆与货车零碰撞穿行。
- **雨天湿滑反光克制**：仅对沥青路面与积水降低粗糙度，不把建筑墙面或树木变成镜面塑料；同时给雨丝粒子禁用 `castShadow` 与 `frustumCulled` 保证 1 Draw Call 稳跑 60fps。
- **并发编辑兼容**：仅读取与最小化追加 `GuangzhouDrive.vue` 的天气按钮，不改动网约车业务逻辑与 `taxiVisuals.ts`。

## 验证方式

1. 核对 `gz-street-props` 与 `gz-helmet-rider` 的 `asset.json` 与渲染验收图。
2. 静态审阅 `physics3d.ts`、`traffic3d.ts`、`scene3d.ts`、`RiderWorkspace.vue`、`GuangzhouDrive.vue` 的 TypeScript 类型、资源释放与回退逻辑。
3. 未经用户明确授权，不执行 `tsc`、`lint`、`build`、测试或浏览器自动化；在最终汇报中如实列出全部资产实测指标与本机 `npm run dev` 目检要点。
