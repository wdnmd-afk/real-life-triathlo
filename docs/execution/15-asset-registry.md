# 3D 半写实美术资产与图片素材分类总登记表

2026-12-16 · 遵循[半写实素材方案](06-ai-semi-realistic-assets.md)与[Blender 生产规则](../blender-agent-guide.md)「生产文件与运行文件分开、参考图分类归档、登记可追溯」规范维护。机读单一事实来源为 [`tools/assets/registry.json`](../../tools/assets/registry.json)（Schema v2）。

## 一、图片素材分类目录与归档命令

- **参考图分类存档（已被 `.gitignore` 忽略，不进入前端构建）**：
  - `.data/art/references/inbox/` —— **一键收件箱**（AI 生成完图按 `<资产ID>.png` 丢进来即可）
  - `.data/art/references/characters/` —— 玩家男女主角、头盔、NPC 路人
  - `.data/art/references/vehicles/` —— 九号电动车三档、网约车三档、NPC 车流
  - `.data/art/references/interiors/` —— 石牌东 201 室室内、握手楼楼梯与一楼雨棚
  - `.data/art/references/buildings/` —— 广州四大片区通用建筑母版
  - `.data/art/references/facilities/` —— 街坊商铺、换电柜、保安岗亭、智能取餐柜
  - `.data/art/references/props/` —— 取餐架、外卖汤面袋、岭南行道树、街景构件
  - 各资产独立副本：`.data/art/<资产ID>/_ref/<资产ID>-ref-v<N>.<ext>`
- **自动分类归档与 SHA-256 登记工具**：
  ```sh
  # 查看全量进度与本机参考图情况
  node tools/assets/register_ref.mjs --list

  # 自动扫描 inbox 与各分类目录，分拣归档并回写 tools/assets/registry.json
  node tools/assets/register_ref.mjs --scan

  # 手动指定单张参考图登记到指定资产
  node tools/assets/register_ref.mjs --asset gz-char-male --file "路径/图片.png" --angle front-apose
  ```
- **游戏运行产物位置**：仅审核通过的自包含 `.glb` 与 `manifest.json` 进入 `client/public/models/`，不包含参考原图与 `.blend`。

---

## 二、2D / UI 图片素材登记（仓库内，共 3 项）

| 素材 ID | 名称 | 分类 | 仓库路径 | 分辨率 / 体积 | SHA-256（前 12 位） | 状态 |
| --- | --- | --- | --- | --- | --- | --- |
| `ui-home-hero-sunset` | 羊城霓虹落日主首页主视觉背景图 | `ui-hero` | `client/home/hero-gz-sunset.png` | `1672×941` / `470.9 KB` | `189265dcbcd9` | 已上线（`HomeHub.vue`） |
| `ui-legacy-yuchuan-map` | 旧版 2D 榆川街区底图 | `ui-legacy-2d` | `client/drive/yuchuan.svg` | 矢量 / `16.9 KB` | `89dda28c9cb5` | 过渡保留（旧原型） |
| `ui-legacy-south-gate` | 旧版 2D 保安南门插画 | `ui-legacy-2d` | `client/south-gate.svg` | 矢量 / `25.7 KB` | `b49987c678c1` | 过渡保留（旧原型） |

---

## 三、3D 美术资产分类总登记表（共 25 项）

> 进度汇总：**已入库上线 4 项** · **已有脚本待入库/精修 7 项** · **待生图待建模 14 项**

### 1. 通用建筑 · `buildings/`（4 项 · 全部已入库上线）

| 资产编号 | 名称 | 优先级 | 参考图记录（SHA-256 前 12 位） | 建模脚本 | 最新草稿 / 已发布 | 当前状态 |
| --- | --- | --- | --- | --- | --- | --- |
| `gz-bldg-village` | 石牌东城中村握手楼（6层） | P0 | `ref-v1` · `1199×1312` (`0fc40bfc2d15`) | `tools/assets/gz_buildings.py` | `v004` / `v004` | 已入库上线 |
| `gz-bldg-qilou` | 老西关岭南骑楼（3层半） | P0 | `ref-v1` · `1199×1312` (`cf9d08294bca`) | `tools/assets/gz_buildings.py` | `v003` / `v003` | 已入库上线 |
| `gz-bldg-cbd` | 珠江新城 CBD 玻璃幕墙写字楼 | P0 | `ref-v1` · `1024×1536` (`49ab820eac4a`) | `tools/assets/gz_buildings.py` | `v003` / `v003` | 已入库上线 |
| `gz-bldg-haizhu` | 海珠客村 90 年代马赛克步梯楼 | P0 | `ref-v1` · `1312×1199` (`d6402f613bae`) | `tools/assets/gz_buildings.py` | `v003` / `v003` | 已入库上线 |

### 2. 角色与装备 · `characters/`（4 项 · 3 项已完成照图建模 / 1 项待生图）

| 资产编号 | 名称 | 优先级 | 参考图记录 | 建模脚本 | 最新草稿 / 已发布 | 当前状态 |
| --- | --- | --- | --- | --- | --- | --- |
| `gz-char-male` | 玩家男性角色（含默认服装） | P0 | `ref-v1` · `1086×1448` (`c154c074ce63`) | `tools/assets/char_male.py` | `v004` / 未入库 | 已完成建模（待入库） |
| `gz-char-female` | 玩家女性角色（含默认服装） | P0 | `ref-v1` · `1500×2000` (`4884046ba5ea`) | `tools/assets/char_female.py` | `v003` / 未入库 | 已完成建模（待入库） |
| `gz-helmet-rider` | 骑手外卖头盔（独立切换件） | P0 | `ref-v1` · `2000×2000` (`27d9df79457f`) | `tools/assets/helmet_rider.py` | `v003` / 未入库 | 已完成建模（待入库） |
| `gz-npc-pedestrian` | 街边简模路人组（三款市民剪影） | P2 | 待生图 | `tools/assets/npc_pedestrian.py` | - / 未入库 | 待生图 |

### 3. 载具与车流 · `vehicles/`（7 项 · 3 项已建模待入库 / 4 项待生图）

| 资产编号 | 名称 | 优先级 | 参考图记录 | 建模脚本 | 最新草稿 / 已发布 | 当前状态 |
| --- | --- | --- | --- | --- | --- | --- |
| `gz-scooter-02` | 02 · 九号基础款外卖电动车 | P0 | `ref-v1` · `1329×1183` (`5c8f5338d330`) | `tools/assets/scooter_02.py` | `v005` / 未入库 | 样车过审，待补轻量化版 |
| `gz-car-aion-y` | 平台网约车（广汽埃安 Aion Y） | P0 | 无（参数化初版，可选补图精修） | `tools/assets/car_aion_y.py` | `v003` / 未入库 | 初版完成待入库/精修 |
| `gz-npc-cars` | NPC 简化街面车组（轿车/SUV/厢货） | P2 | 无（参数化初版） | `tools/assets/npc_cars.py` | `v002` / 未入库 | 初版完成待入库 |
| `gz-scooter-03` | 九号长续航款外卖电动车 | P1 | 待生图 | `tools/assets/scooter_03.py` | - / 未入库 | 待生图 |
| `gz-scooter-04` | 九号稳送款外卖电动车 | P1 | 待生图 | `tools/assets/scooter_04.py` | - / 未入库 | 待生图 |
| `gz-car-econ` | 自有经济型纯电网约车 | P1 | 待生图 | `tools/assets/car_econ.py` | - / 未入库 | 待生图 |
| `gz-car-comfort` | 自有舒适型纯电网约车 | P1 | 待生图 | `tools/assets/car_comfort.py` | - / 未入库 | 待生图 |

### 4. 室内与下楼通道 · `interiors/`（2 项 · 全部已完成照图建模）

| 资产编号 | 名称 | 优先级 | 参考图记录 | 建模脚本 | 最新草稿 / 已发布 | 当前状态 |
| --- | --- | --- | --- | --- | --- | --- |
| `gz-home-201-room` | 石牌东 201 室单间与居家家具套件 | P0 | `ref-v1` · `2000×1125` (`bf7e9da91084`) | `tools/assets/home_201_room.py` | `v002` / 未入库 | 已完成建模（待入库） |
| `gz-home-201-stair` | 握手楼楼梯平台与一楼单元门雨棚 | P0 | `ref-v1` · `2000×1125` (`3fc2672b8610`) | `tools/assets/home_201_stair.py` | `v002` / 未入库 | 已完成建模（待入库） |

### 5. 商铺与街道设施 · `facilities/`（4 项 · 1 项已建模待入库 / 3 项待生图）

| 资产编号 | 名称 | 优先级 | 参考图记录 | 建模脚本 | 最新草稿 / 已发布 | 当前状态 |
| --- | --- | --- | --- | --- | --- | --- |
| `gz-shop-front` | 广州街坊商铺门面母版（4m 开间） | P0 | 无（参数化初版） | `tools/assets/shop_front.py` | `v003` / 未入库 | 初版完成待入库 |
| `gz-charger-cabinet` | 街边共享换电柜 | P1 | 待生图 | `tools/assets/charger_cabinet.py` | - / 未入库 | 待生图 |
| `gz-guard-booth` | 社区保安岗亭与红塑料凳 | P1 | 待生图 | `tools/assets/guard_booth.py` | - / 未入库 | 待生图 |
| `gz-delivery-locker` | 智能外卖取餐柜 | P1 | 待生图 | `tools/assets/delivery_locker.py` | - / 未入库 | 待生图 |

### 6. 交互道具、植被与街景构件 · `props/`（4 项 · 3 项已建模待入库 / 1 项待生图）

| 资产编号 | 名称 | 优先级 | 参考图记录 | 建模脚本 | 最新草稿 / 已发布 | 当前状态 |
| --- | --- | --- | --- | --- | --- | --- |
| `gz-pickup-rack` | 双层不锈钢外卖取餐架 | P0 | 无（参数化初版） | `tools/assets/pickup_rack.py` | `v002` / 未入库 | 初版完成待入库 |
| `gz-soup-bag` | 软质外卖汤面餐袋母版 | P0 | 无（参数化初版） | `tools/assets/soup_bag.py` | `v002` / 未入库 | 初版完成待入库 |
| `gz-trees-lingnan` | 岭南行道树组（细叶榕/红棉/大王椰） | P2 | 无（参数化初版） | `tools/assets/trees_lingnan.py` | `v002` / 未入库 | 初版完成待入库 |
| `gz-street-props` | 示范街区岭南构件套件（空调外机/水马/锥桶/骑楼廊柱） | P2 | 待生图 | `tools/assets/street_props.py` | - / 未入库 | 待生图 |

---

## 四、四栋通用建筑照图精修记录（已上线）

四张建筑参考图确立了本项目的广州半写实质感标尺，均已通过 `tools/assets/pbr_textures.py` 内嵌程序化 PBR 贴图（Color + Roughness + Normal 打包进 GLB）并发布上线：
- `gz-bldg-village`（`v004`）：骨白小方瓷砖与雨水流痕、内凹阳台、防盗网窗笼、首层卷帘铺面与不锈钢单元门；
- `gz-bldg-qilou`（`v003`）：三跨真半圆拱柱廊、暖赭岭南批荡外墙、满洲彩玻弧顶窗、铸铁雕花挑阳台与巴洛克山花；
- `gz-bldg-haizhu`（`v003`）：米褐马赛克瓷砖、中央错层步梯间、双侧内凹生活阳台与风化混凝土基座；
- `gz-bldg-cbd`（`v003`）：两层挑高石材裙房、斜拉索玻璃雨棚、蓝灰幕墙玻璃（带室内灯带纵深）、双级退台与塔冠。
