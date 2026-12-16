# 《跑完这单就回家》Blender 3D 美术生产 Agent 规则与建模总规划

> **文档性质**：本项目长期有效的 **3D 美术生产说明与 Agent 工作规则文档**（非一次性执行单）。
> **联动台账**：所有具体 3D 素材的立项、状态、文件路径与 AI 生图参考提示词，统一登记在 [`docs/美术资源需求表.md`](美术资源需求表.md) 中。
> **适用对象**：任何承担 3D 建模、参考图整理、Blender 脚本编写、材质/减面处理、GLB 导出或入库工作的协作者与 AI Agent。

---

## 一、适用范围与触发时机

凡涉及以下任意工作，必须先完整阅读本文件与 [`docs/美术资源需求表.md`](美术资源需求表.md)，再开始编写脚本或运行 Blender：

1. 在开发或策划过程中发现需要新的 3D 美术资源（车辆、角色、建筑门面、室内家具、交互道具等）；
2. 准备使用“**AI 生成参考图 → 拿参考图进 Blender 建模**”或“**本地 Blender Python 参数化建模**”方式制作素材；
3. 对已有模型进行参考图修订、减面、LOD 拆分、补挂点/枢轴、重导 GLB 或审核入库。

> **美术大方向锚点**：本项目统一采用**贴近真实广州比例的半写实 3D 风格**（自然三时段光影、克制 PBR 反光、岭南烟火气），面向**电脑浏览器 WebGL 2（GPU）**渲染，不做移动端贴图降级套图。详细材质色盘与街景验收标准延续 [`docs/execution/06-ai-semi-realistic-assets.md`](execution/06-ai-semi-realistic-assets.md) 与 [`docs/execution/11-guangzhou-semi-realistic-map.md`](execution/11-guangzhou-semi-realistic-map.md)。

---

## 二、Blender Agent 强制工作规则

### 1. 需求先登记，再建模（台账硬约束）

- **开发过程中只要产生新 3D 资源需求，必须先在 [`docs/美术资源需求表.md`](美术资源需求表.md) 登记**，写明：资源编号、名称、在哪里使用、当前状态、预期/实际文件路径，以及**一段话完整的 AI 提示词**。
- 采用“AI 生图 → 拿图进 Blender 建模”流程时，可使用项目内置脚本 `tools/assets/generate_image.mjs` 生成参考图或接收用户提供的参考图；**仅可在用户明确要求或确认清单后调用生图接口，严禁未经批准自动批量扣费、开通订阅或调用未授权的第三方付费服务**。
- 每完成一个版本建模、参考图修订或审核入库，必须同步回写 [`docs/美术资源需求表.md`](美术资源需求表.md) 中的状态、最新版本号和生成文件路径，确保账实一致。

### 2. Blender 运行与环境隔离规则

- **本机 Blender 路径（当前工作站）**：`D:\Blender\blender.exe`（当前验证版本 `5.3.1`；如迁移机器须先核实实际路径）。
- **强制后台独立运行**：所有自动化建模脚本必须且只能在 Blender 独立后台进程执行，并在脚本入口校验 `bpy.app.background`，禁止连接或修改用户正在打开的图形界面工程。
- **标准执行命令（仓库根目录 PowerShell）**：

```powershell
& 'D:\Blender\blender.exe' --background --factory-startup --python-exit-code 1 --python tools/assets/<脚本名>.py
```

- **AI 参考图生成命令（OpenAI Images API 格式，Node.js 零依赖，支持双渠道）**：
  - **渠道 1（`orbitix`，默认）**：`node tools/assets/generate_image.mjs`，自动从 `IMAGE_API_KEY`、`.env.image` 或 `~/.cc-switch/cc-switch.db`（`new.orbitix.site`）读取密钥，默认模型 `gpt-image-2.6-flare`。
  - **渠道 2（`yeelo`）**：`node tools/assets/generate_image_yeelo.mjs`（或主脚本加 `--channel yeelo`），自动从 `YEELO_IMAGE_API_KEY`、`.env.image` 或本地 `api.txt`（已加入 `.gitignore`）读取配置（`https://demo.yeelo.fun/v1/images/generations`），唯一模型 `gpt-image-2.6`，自动下载 R2 图片并回报剩余积分 `credit.balance`。
  - 严禁将任何密钥写入仓库代码或文档。
  - 查看远端可用模型 / 待生图清单：
  ```sh
  node tools/assets/generate_image.mjs --models
  node tools/assets/generate_image_yeelo.mjs --models
  node tools/assets/generate_image.mjs --list-pending
  ```
  - 按资产 ID 自动提取 [`docs/美术资源需求表.md`](美术资源需求表.md) 中的完整提示词生图，并自动归档登记到 `.data/art/references/<分类>/`、`.data/art/<资产编号>/_ref/` 与 `tools/assets/registry.json`（推荐 Agent 调用时附带 `--json`，批量执行前先用 `--dry-run` 核对）：
  ```sh
  node tools/assets/generate_image.mjs --asset <资产编号> --register --json
  node tools/assets/generate_image_yeelo.mjs --asset <资产编号> --register --json
  ```
  - 自由提示词生图（UI 图、概念图或补充角度）：
  ```sh
  node tools/assets/generate_image.mjs --prompt "<提示词>" --out .data/art/generated/demo.png --size 1024x1024 --json
  node tools/assets/generate_image_yeelo.mjs --prompt "<提示词>" --out .data/art/generated/demo.png --size 1024x1024 --json
  ```

- **参考图分类与自动登记命令（Node.js 零依赖）**：
  - 将 AI 生成的参考图按 `<资产编号>.png` 放入 `.data/art/references/inbox/`（或直接放入对应分类目录 `characters/`、`vehicles/`、`interiors/`、`buildings/`、`facilities/`、`props/`），运行：
  ```sh
  node tools/assets/register_ref.mjs --scan
  ```
  - 也可单张登记：`node tools/assets/register_ref.mjs --asset <资产编号> --file <图片路径> --angle <视角>`；查看全量进度：`node tools/assets/register_ref.mjs --list`。

- **版本自增不覆盖**：本地生产脚本输出至 `.data/art/<资产编号>/v001/`、`v002/`……每次运行自动检测并递增版本号，**严禁覆盖或删除历史预览版本**，确保每次参考图修订都可前后对比回溯。

### 3. 坐标系、单位、原点与轴向硬标准

所有交付 Three.js（`client/drive3d/` 及后续室内场景）的 GLB 资产，必须 100% 遵守以下几何契约，避免运行时反复加旋转补丁：

| 规范项 | Blender 源场景要求 | 导出 GLB（glTF 2.0 / Three.js）结果 |
| --- | --- | --- |
| **长度单位** | 米制（`scene.unit_settings.system = 'METRIC'`），1 单位 = 1 米 | 1 世界单位 = 1 米，对齐 `shared/map/` 与 `collision3d.ts` |
| **正前朝向** | 车辆/角色/门面正面朝 **`-Y`**，顶部朝 **`+Z`** | GLB 自动转换后：正面朝 **`+Z`**，顶部朝 **`+Y`**（零偏航对齐 `world.ts`） |
| **地面落地** | 最低可见点（轮胎接地/鞋底/底座）位于 `Z ≈ 0`（误差控制在 `±2mm` 内） | 放入场景 `y = roadHeightAt(...)` 或地板高度时零悬空、零陷地 |
| **根节点原点** | 车辆：前后轮中心连线地面投影中点；角色：双脚中心地面点；门面：临街最前沿地面中点；单件道具：底面中心 | 与 `shared/map/pois.ts` 的 `anchorX/anchorZ/facingYaw` 直接对接 |
| **活动件枢轴** | 转向、车轮、箱盖、门板、撑脚等使用独立空物体（Empty）作局部旋转枢轴，静态件与活动件分离 | 车轮滚动不带卡钳，开箱盖不穿坐垫，转向仅动车把/前叉/前轮 |

#### 常用挂点与枢轴命名约定（参考已完成的 `gz-scooter-02`）

- **电动车**：根节点 `ScooterXX`，运动件 `Steering` → `FrontWheel`、`RearWheel`、`Stand`、`CargoBox` → `Lid`；骑手对接挂点 `Seat`、`Grip.L`、`Grip.R`、`Foot.L`、`Foot.R`。
- **网约车**：根节点 `CarXX`，运动件 `Wheel.FL` / `Wheel.FR` / `Wheel.RL` / `Wheel.RR`（前轮带转向父节点 `Steer.FL` / `Steer.FR`）、`SteeringWheel`（驾驶舱方向盘）；相机挂点 `CamFirstPerson`（主驾视线点）。
- **街边门面与道具**：门面挂点 `Sign`（Canvas 招牌替换面）、`RackAnchor`（取餐架位）；取餐架挂点 `BagLeft`、`BagRight`；餐袋挂点 `Ticket`（独立票号贴纸面）。
- **角色与头盔**：角色根 `CharMale` / `CharFemale`，头部装备挂点 `HelmetSocket`，手部递物挂点 `HandProp.R`。

### 4. 目录结构与文件边界

| 目录 | 是否进 Git | 存放内容与硬约束 |
| --- | --- | --- |
| `tools/assets/` | 是 | 可再生 Blender Python 脚本（如 `scooter_02.py`）与公共建模辅助模块 |
| `.data/art/<资产编号>/<版本>/` | 否（已忽略） | 本机草稿、参考图、可编辑 `.blend`、待审核 `.glb`、`asset.json` 检验指标、多角度预览 PNG（如 `front.png`、`side.png`、`rear-open.png`） |
| `client/public/models/<资产编号>/<版本>/` | 是 | **仅存放已审核通过的自包含游戏运行文件**（`near.glb`、`mid.glb`）；严禁放入 `.blend`、参考图、密钥或本机绝对路径 |
| `client/public/models/manifest.json` | 是 | 游戏运行时资产清单，记录已批准的资产编号、版本号、档位相对路径（如 `/models/gz-scooter-02/v005/near.glb`）及关键锚点 |

### 5. 材质、文字与性能红线

- **克制半写实 PBR**：保留广州真实底色（骨白 `#E5DFCF`、墨绿 `#286354`、朱红 `#B83E2F`、炭灰 `#343A3B`、骑手亮黄 `#F2B632`），靠粗糙度/金属度/倒角区分漆面、橡胶、金属、布料与砖墙；**禁止把夕阳偏色、地面阴影、霓虹光斑烤死在 BaseColor 上**。
- **动态文字留白**：店名、取餐票号（如 21/27）、车牌、菜单牌**一律不在 Blender 贴图里写死业务文字**，仅在模型上留平整 UV 空白面或独立挂点，运行时由 Three.js `CanvasTexture` 动态替换。
- **自包含导出**：所有材质与纹理必须内嵌于 GLB，不得引用本机外部贴图路径或系统字体文件；灯光、预览相机和预览地面**不得导出进 GLB**。
- **分档面数与贴图预算（试配上限，面向电脑浏览器 60fps）**：
  - 主角载具（玩家当前驾驶的电动车/网约车）：近景样车可先保轮廓验收（如 `gz-scooter-02` v005 约 `57k` 面），**入库运行时需提供优化版**（建议近景 `≤ 25,000` 三角面、中景 `≤ 6,000` 三角面，单文件 `≤ 2MB`）；
  - 玩家男女角色：单款近景 `≤ 18,000` 三角面，贴图最长边 `≤ 2,048`；
  - 街边示范商铺套件（门面+架+两袋）：合计近景 `≤ 25,000` 三角面、中景 `≤ 6,000` 三角面；
  - NPC 车流/路人/植被变体：单款 `≤ 2,500` 三角面，优先供 `InstancedMesh` 合批。

### 6. 每次建模的必做自检流程

1. 导出 GLB 后，**必须在脚本内把导出的 GLB 重新导入空白场景再渲染多角度预览图**（避免 `.blend` 看着正常、导出 GLB 却缺材质/翻法线/散件错位）；
2. 同步输出 `asset.json`，记录 Blender 版本、GLB 字节数、三角面数、网格数、材质列表、包围盒宽/长/高（米）、最低点 `lowest_z_m` 及全部枢轴世界坐标；
3. 至少输出三张验收图（例如：前 45° 低机位主视图、正侧视图、活动件展开/细节图如开箱转向图）；
4. 仅汇报实际生成的指标与目视检查结果，**未在游戏内联调验证的项不得写成已通过**；未经用户明确授权，不得顺带运行项目 `tsc`、`lint`、`build` 或浏览器自动化。

---

## 三、项目全量 3D 素材建模规划（哪些要建模 + 怎么做）

为避免陷入“3.2km 整座城市每栋楼都手工建模”的无底洞，全项目 3D 视觉资产严格分为 **三层生产策略**：

- **第 1 层 · Blender 精建资产（必须建模）**：玩家贴脸看、直接操控、或反复高频交互的对象（玩家载具、男女主角、201 室室内、核心街坊商铺母版、高频交互设施）。
- **第 2 层 · 模块化复用资产（少建多用）**：建 1 套通用母版或 3~4 个基础变体，通过换材质配色、换 Canvas 招牌文字或 `InstancedMesh` 实例化覆盖全城（餐饮小店、换电柜、路边树、NPC 简化车流/路人）。
- **第 3 层 · 程序化保留区（不逐个手建）**：3.2km 远景普通楼群、路网平面、跨江桥引桥基础结构与珠江基底，继续由 `client/drive3d/scene3d.ts` 分块程序化合批生成，后续只用少量 Blender 建筑构件做关键街区精修。

---

### 分类建模清单与具体做法

#### 1. 玩家可驾驶载具（共 6 款 · 优先级 P0~P1）

| 类别 | 包含资产 | 制作方式（AI + Blender 分工） | 复用与拆件策略 |
| --- | --- | --- | --- |
| **九号外卖电动车（3 档）** | `gz-scooter-02` 基础款（**样车已完成**）、`gz-scooter-03` 长续航款、`gz-scooter-04` 稳送款 | **AI 生图定型 → Blender Python 照图分件建模** | 以已完成的基础款为母版，复用底盘/轮组/转向/挂点；长续航款改更大电池舱与双色涂装；稳送款改加固防震硬箱与防撞护杠 |
| **粤 A 网约车（3 档）** | `gz-car-aion-y` 平台 Aion Y、`gz-car-econ` 自有经济型、`gz-car-comfort` 自有舒适型 | **AI 生图（前 45°/正侧）→ Blender 建模外壳 + 独立四轮 + 简化第一人称仪表台/方向盘** | 必须与车库目录（`07`）三档车型外形一眼可区分；车牌留空白平面由运行时绘制粤 A 绿牌；碰撞尺寸同步回写配置 |

#### 2. 玩家角色与骑行装备（共 3 件 · 优先级 P0）

| 资产 | 制作方式 | 关键约束（严格对齐 `09-third-person-home.md`） |
| --- | --- | --- |
| `gz-char-male` 男主角、`gz-char-female` 女主角 | **AI 生成全身中性光正面/侧面参考图 → Blender 建人模或精修初模 + 统一 Rigify/人形骨架** | 默认日常工作服直接做在模型内，**不做换装、不做衣柜拆件、不做捏脸**；男女尽量共用同一套骨骼与动作（走路、待机、坐姿、骑车握把、递餐），方便与 `gz-scooter-02` 的 `Seat`/`Grip`/`Foot` 挂点对齐 |
| `gz-helmet-rider` 骑手外卖头盔 | **AI 参考图 → Blender 曲面建模** | 独立资产，挂接至角色 `HelmetSocket`，支持方案 B 一键“佩戴头盔”实时显隐切换 |

#### 3. 石牌东 201 室第三人称住所与下楼通道（1 套模块 · 优先级 P0）

| 资产 | 制作方式 | 关键约束（严格对齐 `09-third-person-home.md`） |
| --- | --- | --- |
| `gz-home-201-room` 201 室室内房间与可交互家具套件 | **AI 室内定调图 → Blender 模块化建房间壳体 + 分件家具**（单人床、矮桌与手机、小冰箱、洗手池/独立卫浴门、门边钥匙钩、衣柜布景、临街窗与晾衣杆） | 保持广州城中村真实紧凑尺度（约 18~24㎡），镜头留足转身与防穿墙空间；可交互家具独立节点便于高亮与触发提示 |
| `gz-home-201-stair` 楼梯平台与一楼门厅雨棚 | **Blender 参数化建模（贴合城中村水磨石/瓷砖楼梯）** | 承接 201 房门 → 楼梯 → 一楼单元门 → 楼下雨棚电动车位的连续步行路线；单元门外侧衔接 `home.shipai_201` 锚点 |

#### 4. 广州街坊商铺与高频交互设施（母版套件 · 优先级 P0~P1）

| 资产 | 制作方式 | 复用范围（对接 `shared/map/pois.ts`） |
| --- | --- | --- |
| `gz-shop-front` 广州街坊门面母版（4m 开间） | **AI 街景定调图 → Blender Python 参数化建门框/卷帘/布雨棚/空白灯箱/砖墙** | 换雨棚配色、卷帘开合度、柜台左右位及 Canvas 店名，零重做复用至小满面馆、糖水铺、茶饮站、广式烧腊、早茶、牛杂煲等 8+ 商铺 |
| `gz-pickup-rack` 双层不锈钢取餐架 | **Blender Python 参数化管件建模** | 挂接在商铺 `RackAnchor`，提供 `BagLeft`/`BagRight` 两个独立摆餐位 |
| `gz-soup-bag` 软质外卖汤面餐袋母版 | **AI 单体图（1:1 中性光）→ Blender 曲线褶皱建模（或经批准的云端初模后本地整理）** | 共用袋身，正面 `Ticket` 挂点独立贴票号（如 21 / 27），不合并两袋 |
| `gz-charger-cabinet` 街边换电柜 | **AI 参考图 → Blender 参数化建模** | 复用于全城换电站 POI，正面屏幕/指示灯可区分白天/夜间 |
| `gz-guard-booth` 社区保安岗亭与红塑料凳 | **AI 参考图 → Blender 参数化建模** | 复用于石牌东/客村/猎德保安门岗 POI，含经典广式红塑料凳 |
| `gz-delivery-locker` 智能取餐柜 / 电动快修摊位 | **Blender 参数化建模** | 复用于高层写字楼/小区交付点及路边补胎快修点 |

#### 5. 街面动态交通、路人与岭南植被（中低模合批件 · 优先级 P2）

| 资产 | 制作方式 | 性能与复用策略 |
| --- | --- | --- |
| `gz-npc-cars` NPC 简模车组（轿车 / SUV / 厢货 / NPC 电动车） | **Blender 简化曲面低模（单车 ≤ 2,000 面）** | 替代 `scene3d.ts` 现有纯长方体车流，保留车身主色替换能力 |
| `gz-npc-pedestrian` 街边简模路人（2~3 套基础剪影） | **Blender 简化低模** | 严禁加载玩家近景高模；仅保留基础腿臂摆动枢轴 |
| `gz-trees-lingnan` 岭南行道树组（细叶榕 / 红花木棉 / 大王椰） | **Blender 低多边形风格化半写实树干 + 分层叶簇** | 替代当前十二面体树冠，供 `InstancedMesh` 全城批量复用 |
| `gz-street-props` 示范街区街景构件（骑楼柱廊、空调外机、施工水马/雪糕筒） | **Blender 模块化小件** | 先装点石牌东老街与老西关示范路段，增强近景生活烟火气 |

---

### 明确不建模的边界（防范围膨胀）

1. **不做**顾客家室内与整栋握手楼所有住户房间（送餐楼栋只做外观入口、楼层进度与门厅交接）；
2. **不做**主角可替换服装、衣柜换装件、捏脸变形目标；
3. **不做**全城 3.2km 每栋普通住宅楼的手工独栋建模（保持 `InstancedMesh` 分块合批底座）；
4. **不把**店名、订单号、粤 A 车牌号烤死在模型底色图里。

---

## 四、推荐制作优先级（对齐垂直切片主线）

| 阶段 | 核心目标 | 本阶段必做资产 |
| --- | --- | --- |
| **P0 · 核心闭环切片** | 跑通「选人 → 201 室出门 → 骑车/开车 → 石牌东取餐」 | `gz-scooter-02`（样车已完成，待优化入库）、`gz-char-male`、`gz-char-female`、`gz-helmet-rider`、`gz-home-201-room`、`gz-home-201-stair`、`gz-car-aion-y`、`gz-shop-front`、`gz-pickup-rack`、`gz-soup-bag` |
| **P1 · 三职业与养车闭环** | 跑通车库升级、换电、维修与保安岗 | `gz-scooter-03`、`gz-scooter-04`、`gz-car-econ`、`gz-car-comfort`、`gz-charger-cabinet`、`gz-guard-booth`、`gz-delivery-locker` |
| **P2 · 广州街景质感跃升** | 告别车流/行道树积木感，打造石牌东与西关示范街区 | `gz-npc-cars`、`gz-npc-pedestrian`、`gz-trees-lingnan`、`gz-street-props` |

---

## 五、AI 生图参考图提示词编写规范（供登记 `美术资源需求表.md` 使用）

凡登记在 [`docs/美术资源需求表.md`](美术资源需求表.md) 的 AI 生图提示词，统一遵守以下写作规范，确保生成的图片能直接拿进 Blender 当建模三视图/造型参考：

1. **一段话完整表达**：用自然流畅的一段中文描述清楚主体、结构细节、材质质感、视角机位、光照和背景，不要堆砌混乱英文标签；
2. **写实比例 + 广州语境**：明确写出岭南/广州日常半写实气质，避免赛博霓虹、夸张反光、欧美街景或 Q 版卡通比例；
3. **中性漫射光 + 干净纯背景**（单体道具/载具/角色）：避免强夕阳染色、重投影、景深虚化和人物/杂物遮挡关键结构；
4. **明确禁止项**：结尾固定约束“不要文字、商标、水印、界面元素、多余人物或杂物”，确保贴图区域留白、轮廓干净易对照建模。
