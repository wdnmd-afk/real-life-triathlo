# 21 · 广州全城与网约车 3D 资产全量合龙、精模驾驶舱及导航小地图升级执行单

- 日期：2026-12-17
- 基线：承接 `docs/execution/20-taxi-browser-performance.md`（性能专项优化已落地）与 `docs/美术资源需求表.md`
- 关联规则：`Agent.md`、`docs/blender-agent-guide.md`

---

## 一、目标

1. **把所有与地图/网约车相关的已有 3D 资产全部接入游戏运行时**（不留已入库却未挂载的孤儿单件）：
   - `gz-prop-ac-unit`（空调外机）→ 挂接至石牌东与海珠老社区临街建筑立面（按 Chunk `InstancedMesh` 合批）；
   - `gz-prop-qilou-arch`（岭南老西关骑楼廊柱拱券）→ 沿老西关示范街区人行道合批铺设，增强老西关独有街景辨识度。
2. **补齐网约车当前缺失的核心 3D 美术资源（AI 生图 → Blender 建模 → 轻量化入库 → 接入游戏）**：
   - `gz-car-cockpit`（粤 A 新能源网约车第一人称精模驾驶舱：含包覆皮革方向盘 `SteeringWheel`、曲面连体仪表台、中控导航大屏、A 柱、车门扶手、后视镜与副驾仪表装饰，彻底替换 `scene3d.ts` 当前纯方块占位驾驶舱，确保 `V` 键第一人称视角真实耐看）；
   - `gz-prop-road-sign-gz`（广州蓝底白字道路指路牌/限速龙门指引立牌：含悬臂单柱立牌与 `SignFace` 动态 Canvas 贴图面，沿主干道与跨江桥入口布置，真实呈现「猎德大桥 / 珠江新城 / 天河路 / 海珠桥」广州路牌感）。
3. **重做网约车左下角导航小地图（GPS 跟随雷达）**：
   - 彻底告别当前“黑底生硬几条粗线 + 几个裸圆点”的粗糙 SVG 观感；
   - 改为**高贴合度广州车载导航风格**：支持车头朝上旋转（Heading-Up）与北上切换、真实街区地块轮廓 + 绿化公园 + 珠江水道发光岸线 + 道路外边/中线/桥梁分层 + 发光导航折线与前方转向指引胶囊 + 方向感 NPC 车流胶囊/公交车标 + 电子眼/红绿灯/POI 微标 + 简洁车速/舒适度/电量融合底部条，同时严格控制 DOM/Canvas 渲染开销不拖累主 3D 帧率。
4. **每完成一项接入均做一次浏览器性能实测验证**：
   - 沿用 `20-taxi-browser-performance.md` 的验证方法，在本地 Vite + 独立浏览器 WebGL 2 环境下采样每步接入后的平均 FPS、P95 帧间隔、`>50ms` 帧数、Draw Calls 与三角面数，确保新增资产与小地图改版不回退已优化的帧率表现（不写入真实玩家存档）。

---

## 二、范围

- **文档与资产台账**：`docs/美术资源需求表.md`、`tools/assets/registry.json`、`client/public/models/manifest.json`
- **新增 Blender 建模脚本**：
  - `tools/assets/car_cockpit.py` → 产出 `gz-car-cockpit`（`client/public/models/gz-car-cockpit/v001/near.glb`）
  - `tools/assets/road_sign_gz.py` → 产出 `gz-prop-road-sign-gz`（`client/public/models/gz-prop-road-sign-gz/v001/near.glb`）
- **客户端 3D 场景与小地图**：
  - `client/drive3d/scene3d.ts`（接入 `gz-prop-ac-unit`、`gz-prop-qilou-arch`、`gz-car-cockpit`、`gz-prop-road-sign-gz`）
  - `client/drive3d/GuangzhouDrive.vue` & `client/drive3d/drive3d.css`（车载导航小地图全面视觉与交互升级，优先使用高性能 Canvas 2D 渲染替代高频 DOM diff 的 SVG 节点重绘，反向降低 HUD CPU 耗时）

不修改服务端存档结构、经济结算规则、外卖业务接口。

---

## 三、分步操作与每步性能验收节点

### 步骤 0 · 建立当前性能基线（Baseline）
- 启动本机 Vite 服务，用 Playwright 无头/硬件加速浏览器打开网约车场景（拦截 `/api/game` 或只读启动，不破坏 `.data/week.sqlite`），采集静止 + 按 `W` 连续行驶的基线指标（平均 FPS、P95 帧间隔、Draw Calls、Triangles、控制台错误）。

### 步骤 1 · 挂接全部已入库但未挂载的街景单件（`gz-prop-ac-unit` + `gz-prop-qilou-arch`）
- 在 `scene3d.ts` 的 `hydrateStreetFurniture` 中加载 `gz-prop-ac-unit` 与 `gz-prop-qilou-arch`（均采用按 Chunk `InstancedMesh` 合批，并纳入现有 Chunk 视距裁切）；
  - `gz-prop-qilou-arch`：沿老西关示范主街人行道两侧精准对齐布置，避让所有路口与 POI；
  - `gz-prop-ac-unit`：沿石牌东城中村与海珠老社区临街立面二至四层错落挂载，增强广州生活烟火气。
- **性能复测 #1**：浏览器采样对比基线，检查 Draw Calls 增量与帧率是否稳定。

### 步骤 2 · 生图 + 建模 + 接入 `gz-prop-road-sign-gz`（广州蓝底指路牌）
- 先在 `docs/美术资源需求表.md` 登记条目与完整提示词；
- 调用 `node tools/assets/generate_image_yeelo.mjs --asset gz-prop-road-sign-gz --register --json` 生成参考图并目视验收；
- 编写 `tools/assets/road_sign_gz.py`，在 `E:\blender.exe` 后台建模（含镀锌 L 型立柱/双柱、反光蓝底空白 `SignFace` 挂点，单件 ≤ 1,200 面、Z=0 接地），重导 GLB 渲染三视图验收并发布入库；
- 接入 `scene3d.ts`：在跨江三桥引桥入口与天河路/花城大道/临江大道/阅江西路等核心主干道关键节点布置，通过运行时 `CanvasTexture` 绘制清晰广州指路牌文字（如「↑ 猎德大桥 · 琶洲」「← 珠江新城 CBD · 花城广场」）。
- **性能复测 #2**：浏览器采样对比步骤 1，确认新增路牌与动态贴图无帧率回退。

### 步骤 3 · 生图 + 建模 + 接入 `gz-car-cockpit`（第一人称网约车精模驾驶舱）
- 先在 `docs/美术资源需求表.md` 登记条目与完整提示词；
- 调用 `node tools/assets/generate_image_yeelo.mjs --asset gz-car-cockpit --register --json` 生成参考图并目视验收；
- 编写 `tools/assets/car_cockpit.py`，在 `E:\blender.exe` 后台建模（面向第一人称主驾视角优化：曲线分层仪表台、空调出风口镀铬条、双辐/三辐平底运动方向盘独立枢轴 `SteeringWheel`、全液晶仪表屏面 `ClusterFace`、悬浮中控导航大屏 `NavScreenFace`、左右 A 柱、车内后视镜与挡风玻璃上沿遮阳板，单件 ≤ 8,000 面）；
- 接入 `scene3d.ts`：`hydratePlayerAionY()` 异步加载 `gz-car-cockpit` 替换原方块驾驶舱，保留 `SteeringWheel` 随转向角平滑旋转，并把中控/仪表屏做夜间微自发光；
- **性能复测 #3**：浏览器切换至 `V` 键第一人称视角与第三人称视角分别采样与截图检查。

### 步骤 4 · 网约车左下角小地图全面升级（车载 Canvas 2D 高精跟随导航）
- 将 `GuangzhouDrive.vue` 左下角原本每帧 diff 上百个 SVG 节点的 `.gta-radar` 替换为高 DPI **车载导航 Canvas 2D 引擎**（保留 `N` 键全城大地图）：
  - **视觉贴合**：车载暗蓝夜航/昼间柔和深石板底图、八大片区与绿化地块真实轮廓、珠江渐变水面+双岸发光堤线、A/B/C/D 道路外描边+沥青面+中心虚线+桥梁高亮、发光渐变导航折线+前方转向方向提示、带朝向的动态车流小胶囊/公交车标/行人微点、电子眼限速微标、红绿灯发光点、停靠泊位脉冲光环与乘客青色波纹标、自车发光箭头+前方视野锥；
  - **交互增强**：默认车头朝上（Heading-Up）旋转跟随（最贴合真实开车导航直觉），支持一键/点击切换「车头朝上 / 正北朝上」，顶部叠加清晰下一路口距离与当前路名/泊位胶囊；
  - **性能收益**：Canvas 2D 单层绘制 + 节流重绘（约 20~30Hz 足够丝滑），大幅减少 Vue 模板对数十个动态 SVG 节点的响应式 diff 开销。
- **性能复测 #4（最终整体验收）**：采样空车/接驾/载客/第一人称行驶 FPS、P95、Draw Calls、Triangles 并截实机图目视核验。

---

## 四、潜在风险与规避方案

1. **InstancedMesh 过多导致额外 Draw Calls 或与建筑穿模**：
   - 空调外机与骑楼廊柱按 Chunk 归桶，且避让所有十字路口（≥ 26m）与 POI（≥ 16m）；骑楼廊柱仅铺设在老西关片区指定路段，空调外机仅挂在石牌东/海珠临街低中层外墙，严格控制实例数与面数预算。
2. **第一人称驾驶舱遮挡视野或坐姿对不准**：
   - `car_cockpit.py` 严格对齐 `scene3d.ts` 中 `first` 相机坐标（主驾眼点位置与 `SteeringWheel` 坐标），A 柱保持纤细真实角度，中控屏不遮挡前方红绿灯与斑马线视野。
3. **性能实测污染真实玩家存档**：
   - 测试脚本通过 Playwright `page.route` 拦截 `/api/game` 写操作，或仅在内存 mock 响应，确保 `.data/week.sqlite` 零污染。
4. **遵循安全边界**：
   - 未经明确要求不执行 `tsc`、`lint`、`build`；严格保持 `api.txt` 不入 Git、不硬编码任何密钥。
