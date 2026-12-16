# 《跑完这单就回家》广州 3D 网约车完整业务链路与场景提示执行单

2026-12-16 · 分支 `main`。对齐根目录 `Agent.md`、`Readme.md`、`13-taxi-scenarios-and-shared-ui.md` 与 `15-home-shop-and-menu-ui.md`，在不触碰并行地图/建筑建模资产模块的前提下，打通网约车**服务端权威化 + 完整接驾送客链路（派单/抢单 → 乘客定位与停靠区提示 → 乘客走向车辆上车 → 输入手机尾号后四位核验 → 安全带提醒与载客行驶 → 途中突发路况与乘客互动 → 到达停靠区下客 → 遗落物/好差评即时入账 → 续单或收工小票）**。

## 一、目标

1. **服务端权威网约车引擎（`server/taxi.ts` + `POST /api/taxi`）**：
   - 沿用与外卖 `/api/delivery`、商店 `/api/shop` 一致的 SQLite 持久化、`version` 乐观锁与 `opId` 幂等去重；
   - `shared/game.ts` 新增 `'taxi'` 阶段（保留旧 `'pickup' | 'hospital'` 向后兼容），账本支持 `taxi_order` / `taxi_tip` / `taxi_penalty` 精确分类；
   - 真正联动 `game.assets.equippedCarId`（平台 Aion Y / 自有经济型 / 舒适专车 / 轿跑 GT 的抽成与服务奖差异）及 `gear.dashcam`（4K 行车记录仪在碰瓷/追尾/别车中的铁证加成）；
   - 每单送达即权威入账并写入账本，收工时汇总生成结构化收据（`lastReceipt`），由 `Gate.vue` 准确展示本班单量、车费、小费、赔付、好评率与净收入，绝不重复发钱。
2. **完整且有仪式感的网约车单次行程状态机**：
   - `idle`（空车待命：支持开启系统自动派单 + 随时打开虚拟 iPhone 自主抢单）
   - `to_pickup`（前往上车点：沿路导航 + 明确区分「乘客站立位置」与「路边停靠泊位」）
   - `boarding`（停稳泊位后触发乘客从人行道迈步走向右侧车门上车的 3D 短演出）
   - `verify_tail`（**乘客落座报出手机尾号后四位，司机在车载核验终端通过键盘数字键或屏幕数字小键盘输入 4 位尾号核验**，输错提示核对重试，验过后再选择「提醒系后排安全带并开始计费」或「直接出发」）
   - `to_dropoff`（载客行驶至目的地：遵守交规、4 档动能回收、6 大突发路况与车内乘客互动）
   - `alighting`（到达目的地停靠区停稳 → 乘客下车走向目的地门前 + 偶发后座遗落物品提醒 → 服务端即时结算与好评/差评回执）
3. **四重清晰指引：明确提示「乘客位置」与「停靠让乘客上车/下客的位置」**：
   - **独立 3D 玩法视觉模块（`client/drive3d/taxiVisuals.ts`）**：与地图建筑/地形完全解耦（仅在 `scene3d.ts` 做极小挂载调用），绘制：
     - 路边人行道上**持续挥手招车的 3D 乘客实体**、脚下青色定位环、头顶旋转发光菱形定位标，以及 `boarding`/`alighting` 行走动画；
     - 沿道路切线对齐的**发光停靠泊位框**（矩形高亮边框 + 四角 L 型角标 + 地面动态流动「停靠」导引箭纹 + 远距高空光柱；接驾为青翠绿、送客为暖琥珀金；进框未停稳呼吸提示，停稳转亮绿）；
   - **3D 屏幕投影追踪标牌**：在视野内精准悬浮「👤 乘客：xxx · 距 xxm」与「🅿 上车停靠区 / 下客停靠区」两枚追踪标签，视野外自动贴边箭头指向；
   - **顶部四步行程胶囊 + 刹停距离/进度反馈**：实时提示当前环节与泊位内刹停进度；
   - **雷达小地图 + N 键全城大地图双标注**：同时标出沿路折线、停靠泊位圈与独立乘客人形脉冲点。
4. **电脑端键位统一（`client/keybindings.ts`）**：
   - `GuangzhouDrive.vue` 接入 `useKeybindings()`，首页自定义的油门/刹车/转向/手刹/虚拟手机/全城地图/视角/碰撞/复位/确认键实时生效。

## 二、模块范围与并行开发隔离

- **禁止触碰（交由负责地图的 agent 维护）**：
  - `shared/map/*`
  - `client/public/models/*`
  - `client/drive3d/assetRegistry.ts`
  - `tools/assets/*`
- **新增文件**：
  - `docs/execution/16-taxi-full-gameplay-loop.md`
  - `server/taxi.ts`
  - `client/drive3d/useTaxi.ts`
  - `client/drive3d/taxiVisuals.ts`
- **更新文件**：
  - `shared/taxi.ts`
  - `shared/delivery.ts`（扩展 `ShiftReceiptSummary` 兼容网约车小票）
  - `shared/game.ts`
  - `server/api.ts`、`server/rules.ts`、`vite.config.ts`
  - `client/drive3d/scene3d.ts`（仅最小胶水挂载 `TaxiVisuals` 与投影查询，不改地图/建筑/光照）
  - `client/drive3d/physics3d.ts`（支持停靠区精准判定、刹停进度 `stopProgress` 与上下车锁定）
  - `client/drive3d/TaxiEventModal.vue`（新增「手机尾号后四位输入核验 + 安全带发车」交互卡）
  - `client/drive3d/TaxiPhone.vue`
  - `client/drive3d/GuangzhouDrive.vue`、`client/drive3d/drive3d.css`
  - `client/App.vue`、`client/Gate.vue`

## 三、关键风险与应对

1. **与地图并行开发的合并冲突**：将所有网约车 3D 乘客、泊位框、发光角标、动画和投影逻辑独立收敛在 `client/drive3d/taxiVisuals.ts`，`scene3d.ts` 仅增约 20~30 行调用与资源释放。
2. **输入尾号时误触发驾驶快捷键**：在 `verify_tail` 模态激活期间完全拦截驾驶与系统快捷键，仅响应 `0-9`、`Numpad0-9`、`Backspace`、`Enter` 及验过后 `1/2` 快捷发车，防止边输尾号边误操作车辆或菜单。
3. **重复结算与旧存档兼容**：`POST /api/taxi` 采用 `opId` 去重 + 订单阶段守卫 + SQLite `version` 乐观锁；若旧档处于 `pickup` / `hospital` 阶段，读取存档时无缝兼容进入网约车模式，不丢现金也不报错。
4. **停靠位与乘客位置几何不穿墙**：通过 `shared/taxi.ts` 中的 `resolveTaxiStopGeometry(poiId)` 依据 `GZ_POIS` 的 `parkX/Z`、`anchorX/Z` 与所在 `GZ_ROADS` 轴向计算路边停靠朝向和人行道乘客站位，保证乘客站在人行道边缘面向泊位、停靠框严格平行于机动车道最右侧。

## 四、验证方式

1. **静态全链路核对（默认执行）**：逐项核查 `shared/taxi.ts`、`server/taxi.ts`、`server/api.ts`、`server/rules.ts`、`client/drive3d/*`、`client/App.vue`、`client/Gate.vue` 的类型契约、幂等去重、GPU 资源 `dispose()` 释放链及旧档兼容性；核查未改动任何地图/模型资产文件。
2. **授权后实机/类型检查**：待用户明确授权后执行 `npx tsc --noEmit` 并在电脑浏览器实测完整闭环（接单 → 跟随屏幕标牌与发光泊位找乘客 → 靠边停稳看乘客走来上车 → 键盘输入 4 位手机尾号核验 → 提醒安全带发车 → 途中事件 → 送达下客停靠区 → 即时入账好评/差评 → 收工小票与刷新续档）。
