# 23 · 广州全城三批 3D 建模补齐、马路渲染优化与游戏内实时提示窗口

> 日期：2026-12-17  
> 关联文档：`docs/blender-agent-guide.md`、`docs/美术资源需求表.md`、`docs/execution/11-guangzhou-semi-realistic-map.md`、`docs/execution/21-taxi-assets-and-minimap-upgrade.md`、`docs/execution/22-driving-characters-and-detail.md`

---

## 一、目标

全面补齐广州 3.2km × 2.4km 3D 开放城市地图中仍存在的建模短板与占位方块，系统升级路人/乘客/NPC 人物模型质量并补齐功能性角色，修复并优化马路与道路设施质感，同时为网约车与外卖骑手双模式统一提供游戏内实时路况与红绿灯提示窗口。

---

## 二、范围

### 第一批：路人、乘客与功能性人物体系升级（Blender PBR 轻量化人物 + 人群扩充）
1. **统一高质量轻量 NPC 构造器**（`tools/assets/npc_char_v3.py`）：引入程序化面部 PBR 贴图（自然眉眼鼻唇）、织物法线纹理、自然肩胯过渡、领口袖口细节、手掌轮廓及 `Arm.L/R`、`Leg.L/R`、`Head` 独立动画枢轴（单款 `≤ 4,000` 三角面）。
2. **重构升级已有 10 名步行 NPC 与 1 名电瓶车骑手**：
   - 6 名网约车乘客：`gz-pax-aunt-fang`、`gz-pax-office-chen`、`gz-pax-lady-lin`、`gz-pax-uncle-wang`、`gz-pax-youth-qiang`、`gz-pax-mom-su`；
   - 1 名碰瓷男子：`gz-npc-scammer`；
   - 街边市民路人组 `gz-npc-pedestrian`：升级 `npc-ped-01~03` 并扩充至 6 款（新增 `npc-ped-04` 拖行李箱旅客、`npc-ped-05` 雨天撑伞路人、`npc-ped-06` 买菜街坊），保留 `TopCloth` 动态换色；
   - 街面电瓶车骑手 `gz-npc-ebike-rider` 重做（独立前后轮 `Wheel.F/R` 枢轴 + 真实骑姿）。
3. **新增 4 类玩法与广州特色人物**（`tools/assets/npc_roles_gz.py`）：
   - `gz-npc-traffic-police`（路口执勤交警，部署于 `enforcement: true` 路口）；
   - `gz-npc-guard`（社区门岗保安，部署于 `guard` 岗亭旁）；
   - `gz-npc-shop-clerk`（餐饮档口店员，部署于 `shop` 门面取餐口）；
   - `gz-npc-rider-delivery`（黄/蓝制服同行外卖骑手电动车，接入全城非机动车道动态车流）。
4. **路人生态接入增强**（`traffic3d.ts`、`scene3d.ts`）：提升街区行人数量与种类多样性，将乘客模型混入街景人群，新增地铁口/商圈/公交站/广场的静态候车与休闲人群，雨天自动切换撑伞路人变体。

### 第二批：消灭地图显眼方块占位（核心地标 + 设施 + 201 室入库）
1. **入库已建成的 201 室模型**：发布 `gz-home-201-room`（`v002`）与 `gz-home-201-stair`（`v002`）至 `client/public/models/` 并登记进 `manifest.json`；在 `scene3d.ts` 将 `home.shipai_201` 室外锚点热替换为 `gz-home-201-stair` 真实单元门与雨棚。
2. **核心地标与桥梁补齐**（`tools/assets/gz_landmarks_batch2.py`）：
   - `gz-landmark-west-tower`（珠江新城西塔 IFC 流线斜交网玻璃塔）；
   - `gz-landmark-east-tower`（珠江新城东塔 CTF 四级阶梯收分塔）；
   - `gz-landmark-bridge-guangzhou`（广州大桥主桥连续梁、V 型墩、桥栏与双臂灯）；
   - `gz-prop-pearl-boat`（珠江夜游双层观光游轮，含夜间暖光舱灯）。
3. **POI 与交通设施补齐**（`tools/assets/gz_facilities_batch2.py`）：
   - `gz-facility-repair-shop`（广州街边电动车维修补胎档，替换 `repair` POI 蓝方块）；
   - `gz-prop-canton-awning`（阅江西路广州塔蓝棚，替换 `drop.canton_awning`）；
   - `gz-prop-overhead-gantry`（30m 跨路桁架大指路龙门架，替换 5 处程序化门架）；
   - `gz-prop-redlight-camera`（L 型路口单臂电子警察抓拍杆，替换 `taxiVisuals.ts` 路口程序化抓拍杆）。

### 第三批：建筑/商铺变体、广场景观与广州烟火气街景
1. **四大片区建筑变体与琶洲会展中心**（`tools/assets/gz_buildings_batch2.py`，复用 `pbr_textures.py`）：
   - `gz-bldg-cbd-b`（CBD 横纹玻璃弧角写字楼 B）；
   - `gz-bldg-village-b`（石牌东浅蓝灰条砖握手楼 B）；
   - `gz-bldg-qilou-b`（老西关暖黄青砖骑楼 B）；
   - `gz-bldg-haizhu-b`（海珠红褐条砖步梯楼 B）；
   - `gz-bldg-pazhou-expo`（琶洲会展中心波浪钢构展馆，落位 `s6`）；
   - 在 `scene3d.ts` 中按确定性哈希将每片区 A/B 两套母版混合 `InstancedMesh` 合批，显著降低重复感。
2. **商铺门面业态变体**（`tools/assets/gz_plaza_and_street_batch4.py`）：
   - `gz-shop-modern`（茶饮/轻食现代落地窗门面）；
   - `gz-shop-roast`（广式烧腊/糖水/牛杂明档门面）。
3. **广场景观与街景烟火气道具**（`tools/assets/gz_plaza_and_street_batch4.py`）：
   - `gz-prop-plaza-fountain`（花城广场/广州塔广场多层石材喷泉水景）；
   - `gz-prop-plaza-bench`（广场木条石材长椅+草坪灯）；
   - `gz-prop-shared-bikes`（地铁口/商圈成排停放共享单车阵列）；
   - `gz-prop-alley-gate`（D 级微巷限宽黄黑石墩与禁行牌）；
   - `gz-prop-utility-box`（路边市政变电箱+消防栓）；
   - `gz-npc-car-police`（广州交警执勤巡逻车，停靠于重点执勤路口旁）。

### 第四部分：马路渲染与道路设施优化
1. **沥青 PBR 质感升级**：为路面生成配套微颗粒凹凸/粗糙度贴图（`bumpMap` + `roughnessMap`），优化晴/雨天路面反射质感与横向标线对比度；
2. **十字路口铺装升级**：为路口补块生成含颗粒与网状禁停线的专用贴图，消除路口纯色方片割裂感；
3. **修复中央京式护栏稀疏与坐标偏差**：修正 `scene3d.ts` 中 `rz = 470` 错位为正确 `440`（阅江西路）并补齐黄埔大道、临江大道及南北主干道，将护栏间距从 `9.6m` 收紧至 `3.22m` 形成连续护栏；
4. **修复测速龙门架柱脚压线**：`taxiVisuals.ts` 调整 A 级主干道龙门架跨度至 `29.4m` 使底座稳落人行道缘石外侧；
5. **升级路面积水洼视觉**：将纯蓝扁圆柱替换为不规则软边水渍反光贴图。

### 第五部分：游戏内统一实时提示窗口（含红绿灯倒计时）
1. 在 `shared/map/roads.ts` 导出 `signalDetailAt(inter, elapsed, axis)`，精准计算灯色与剩余秒数；
2. 在 `client/drive3d/physics3d.ts` 新增 `upcomingSignal`（探测前方 130m 顺行路口信号灯、倒计时、距离与执勤状态）；
3. 新建共用组件 `client/shared-ui/DriveNoticeWindow.vue`，统一展示：
   - **红绿灯实时倒计时模块**（红/黄/绿拟真灯珠 + 大号秒数 + 路口名/距离 + 行车建议 + 交警执勤徽标）；
   - **电子眼与限速提醒、前方障碍预警、骑手头盔/车道合规提醒、事件与系统提示流**；
   - 支持折叠/展开，同时接入 `client/drive3d/GuangzhouDrive.vue` 与 `client/delivery/RiderWorkspace.vue`。

---

## 三、操作步骤

1. 更新 `docs/美术资源需求表.md`，登记全部新增与迭代 3D 资产的用途、状态、路径与 AI 提示词。
2. 编写并后台运行（`E:\blender.exe --background --factory-startup --python-exit-code 1`）第一批人物建模脚本（`npc_char_v3.py`、`npc_roles_gz.py`），校验 `asset.json` 与渲染图后发布入库。
3. 入库 `gz-home-201-room` / `gz-home-201-stair`，编写并运行第二批地标/设施建模脚本（`gz_landmarks_batch2.py`、`gz_facilities_batch2.py`），校验后发布入库。
4. 编写并运行第三批建筑变体/商铺/广场/街景脚本（`gz_buildings_batch2.py`、`gz_plaza_and_street_batch4.py`），校验后发布入库。
5. 统一更新 `client/public/models/manifest.json`、`tools/assets/registry.json` 与 `docs/美术资源需求表.md`。
6. 修改 `shared/map/roads.ts`、`client/drive3d/physics3d.ts`、`client/drive3d/traffic3d.ts`、`client/drive3d/scene3d.ts`、`client/drive3d/taxiVisuals.ts`，完成三批资产全量挂接、路人密度与行为增强及马路优化。
7. 新建 `client/shared-ui/DriveNoticeWindow.vue` 并接入 `GuangzhouDrive.vue` 与 `RiderWorkspace.vue`。
8. 进行全链路代码审阅、资产 manifest 路径核对与预览图目视检查，汇总汇报。

---

## 四、实施建议与优化方案

- **面数与实例化合批**：新增通用建筑变体、广场长椅、共享单车、变电箱、花箱、护栏等全部采用零原点单件 GLB + Chunk 级 `InstancedMesh` 合批，避免 draw call 暴涨。
- **PBR 纹理尺寸克制**：NPC 人物贴图控制在 `256×256`，建筑 PBR 贴图 `512×512`，单件 NPC 控制在 `2,000~3,800` 面以内，确保电脑浏览器 2560×1440 分辨率下流畅运行。
- **零阻塞异步热替换**：所有新增 GLB 均走 `AssetRegistry` 异步加载，首帧保持已有占位或无感增量挂载，并严格管理克隆材质与动态贴图的 `dispose()`。

---

## 五、潜在风险分析

1. **建筑混排穿模风险**：新增 B 款建筑尺寸需严格对齐对应片区 `BUILDING_BASE_DIM`，防止与相邻建筑或 POI 重叠。
2. **中央护栏遮挡转弯/进出 POI**：护栏必须严格避让全部交叉路口前后 `30m` 范围，避免堵死十字路口与左转通道。
3. **龙门架跨度拉伸变形**：调整跨度时仅适度放宽 X 轴或对齐立柱位置，保持牌面文字清晰不畸变。
4. **提示窗口遮挡视野**：`DriveNoticeWindow.vue` 必须采用紧凑卡片、固定在屏幕边缘不与小地图/虚拟手机/行程步骤条重叠，且支持一键折叠。

---

## 六、验证方式

- **Blender 产物自检**：每份脚本自动重导 GLB 校验三角面数、包围盒尺寸、`lowest_z_m ≈ 0`、必要挂点/枢轴节点名，并渲染预览图目视核查外观与材质；
- **前端代码与资产校验**：核对 `manifest.json` 全部路径在 `client/public/models/` 真实存在、节点名与 `findNodeByName` 严格匹配、TypeScript 类型与上下游调用链完整无断链；
- 遵守全局开发规则：未经用户明确授权，不执行 `lint`、`tsc`、`test`、`build` 或浏览器自动化命令，并在最终汇报中如实说明。
