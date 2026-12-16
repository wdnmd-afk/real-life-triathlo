# 《跑完这单就回家》外卖员玩法（M2）执行单

2026-12-16 · 分支 `feat/gz-3d-drive`。对齐 `Agent.md`、`04-open-city-delivery-plan.md`、`05-rider-delivery-scenes.md` 与 `11-guangzhou-semi-realistic-map.md`，按用户已确认的默认配置落地电脑浏览器端**外卖员核心玩法垂直切片**：前后端共用 `shared/gzMap.ts` 的 3.2km × 2.4km 广州路网与 28 处语义 POI（含 8 家商铺、10 处交付楼栋与 D 级城中村微巷），建立服务端权威派单、多单路线/时限试算、每日取消额度、楼层体力交付、评价与致歉/申诉、方案 B 执勤路口检查与电脑端虚拟 iPhone UI，保持 `.data/week.sqlite` 旧档 100% 兼容，并与正在推进的 3D 渲染底座解耦以便后续无缝合龙。

## 一、目标

1. **集中锁版默认策划配置（`shared/delivery.ts`）**：将 `04-open-city-delivery-plan.md` 第十五节的 6 项待确认规则按推荐默认值统一收口为 `DELIVERY_CONFIG`，所有价格、时长、体力、扣款与阈值集中管理，不在组件内散落硬编码。
2. **服务端权威外卖引擎（`server/delivery.ts` + `/api/delivery`）**：
   - 基于 `shared/gzMap.ts` 的 28 个真实 POI 与 `findRoadRoute(..., 'scooter')`（自动走 D 级城中村微巷）逐单计算真实骑行距离与承诺时限；
   - 支持后台强制派单（直接生效、每日最多主动取消 3 次且仅限未取餐强派单）、派单大厅多单自选（最多同时 3 单、允许跨店/取餐后加单、拦截预计必晚组合并给出明确超时原因）；
   - 支持商家取餐与餐品事件（正确袋号核验、商家延误、汤汁洒漏/缺餐具）、楼栋交付（6 楼及以上无电梯楼梯房触发体力消耗 / 一楼等候 / 接受加价 ¥5 上楼 / 报备平台）、每单即时入账与好评/差评（单次扣款封顶本单配送费、责任在我支持致歉请求撤评、恶意差评支持平台申诉退款）；
   - 支持执勤路口检查方案 B（`helmetOn && (laneZone === 'bike_lane' || laneZone === 'motor_right')` 放行，违规前 2 次各罚 ¥10 耗 1 分，第 3 次暂扣本班用车并由平台接手未完订单，与强派取消额度分账）与五类非致死事故记录；
   - 收工汇总只增加一次 `shifts` 并生成本班收据，绝不重复发钱；所有写操作携带幂等 `opId` 与存档 `version` 条件更新。
3. **电脑浏览器端外卖工作台与虚拟 iPhone UI（`client/delivery/`）**：
   - 上车即在右下角提供 `[佩戴头盔 / 已佩戴]`、`[接单大厅]`、`[在送]`、`[联系与回执]` 独立工具栏（电脑端鼠标点击 + 快捷键，不做手机触屏布局）；
   - 屏幕中央展开 iPhone 风格虚拟手机：查看系统派单、大厅勾选实时对比「多赚 / 多用 / 最紧余量 / 拦截原因」、在送订单切换导航与交接、处理差评撤评与申诉；
   - 打开虚拟手机继续计时，正式暂停 / 账本 / 页面失焦冻结时钟；
   - 提供基于 `shared/gzMap.ts` 真实路网的骑手导航视口（支持键盘 WASD 沿广州路网行驶、实时展示 `laneZoneAt` 与 D 级微巷/非机动车道及执勤路口检测），并与 3D `GuangzhouDrive.vue` 保持同一状态契约，后续无需重写业务即可切换为 3D 骑行渲染。

## 二、已确认默认配置（集中定义于 `DELIVERY_CONFIG`）

| 规则项 | 已确认默认值（试配参数） | 约束说明 |
| --- | --- | --- |
| 接单自由度 | 最多同时 `3` 单；允许跨店与取餐后加单；大厅**拦截预计必晚组合** | 勾选时逐单模拟取送路线与等餐时间，必晚时阻断并点名超时订单 |
| 主动退单 | 每日 `3` 次，仅限**未取餐强派单**；大厅确认接单后不可无理由退单 | 异常报备不扣次数；跨班/刷新/重复请求不重置，换日恢复 |
| 时间与班次 | 每班 `60` 游戏分钟，`1` 游戏分钟 = `10` 现实秒；**打开虚拟手机继续计时** | 正式暂停、账本或窗口失焦冻结时钟；到点后先清完在手单再收工 |
| 最后一段路 | 入口 + 楼层进度/选项交互；`6` 楼及以上无电梯触发楼梯房决策 | 计入上楼体力（每层 3 点）与下楼回车耗时（1 分钟），不强求全城室内 |
| 差评与收入 | 每单交付即入账；差评按原因扣 `¥2 / ¥4 / ¥6`，**单次封顶本单配送费** | 不倒扣其他订单收入；致歉撤评或恶意申诉成功仅退一次该单扣款 |
| 路口检查（方案 B） | 戴头盔 + 非机动车道或机动车道右侧放行；第 1/2 次罚 `¥10` 耗 1 分，第 3 次暂扣用车 | 与每日退单额度分账；转弯过渡区与未设执勤路口不处罚 |

## 三、范围

- 新增执行文档：`docs/execution/12-rider-delivery-gameplay.md`
- 同步锁版标注：`docs/execution/04-open-city-delivery-plan.md`、`Readme.md`
- 新增前后端共享外卖类型、默认配置与路线试算：`shared/delivery.ts`
- 扩展共享游戏状态与流水分类（向后兼容旧档）：`shared/game.ts`
- 新增服务端权威外卖引擎：`server/delivery.ts`
- 挂载同源外卖 API 与兼容存档更新：`server/api.ts`、`server/rules.ts`、`vite.config.ts`
- 新增电脑端外卖请求封装、虚拟 iPhone UI 与广州路网骑手工作台：
  - `client/delivery/useDelivery.ts`
  - `client/delivery/RiderPhone.vue`
  - `client/delivery/RiderWorkspace.vue`
  - `client/delivery/delivery.css`
- 最小侵入衔接入口与收据展示：`client/App.vue`、`client/Gate.vue`

不在本轮范围内：不修改 `client/drive3d/*`（避免与并行 3D 地图渲染会话产生文件冲突）；暂不接入 30 天长期生活月结与第三人称 201 室内行走；暂不加载离线 `.glb` 电动车模型。

## 四、操作步骤

1. **定义共享配置、类型与前后端同源路线试算（`shared/delivery.ts`）**
   - 导出 `DELIVERY_CONFIG`、订单/班次/每日计数/事故/罚单/评价/动作载荷完整 TypeScript 类型。
   - 实现纯函数 `estimateOrderPlan()`，调用 `shared/gzMap.ts` 的 `findRoadRoute(..., 'scooter')` 与 `poiById()` 逐单模拟取餐等待、骑行耗时、楼层交接与下楼回车，输出每单 ETA、余量、总收入、最终停靠 POI 及是否触发必晚拦截。
2. **扩展基础状态契约并确保旧档兼容（`shared/game.ts`）**
   - `Phase` 新增 `'delivery'`（保留旧 `'kitchen' | 'ride' | 'door' | 'shelf' | 'wait'` 供旧在途存档走完原流程）。
   - `Entry` 增加可选 `kind` 字段与 `orderId`，避免外卖单笔入账、罚单、退款在账本被误标为「日结」。
   - `Game` 增加可选 `schemaVersion`、`delivery`、`riderDaily`、`lastReceipt`，旧档缺省时由服务端惰性补齐。
3. **实现服务端权威外卖引擎（`server/delivery.ts`）**
   - 实现 `ensureDeliveryMeta(game)` 惰性初始化与换日重置。
   - 实现 `advanceDelivery(game, payload)`：按 `opId` 幂等去重，覆盖开始班次、上车佩戴/状态同步、上线派单、游戏钟推进与自动触发后台强派、取消强派、大厅多单试算与接单、切换导航焦点、到店核验与取餐事件、楼栋交接与楼梯房选项（直爬 / 一楼等 / 加价上楼 / 报备平台）、停稳休息恢复体力、评价致歉与平台申诉、方案 B 执勤路口检查、五类非致死事故登记以及本班收工汇总。
4. **挂载 `/api/delivery` 与规则衔接（`server/api.ts`、`server/rules.ts`、`vite.config.ts`）**
   - `server/rules.ts`：从 `home` 选择 `rider` 时进入新的 `'delivery'` 阶段（旧在途 `kitchen/ride/door/shelf/wait` 照旧支持）；`closeDay()` 与 `fresh()` 正确重置每日外卖计数（取消次数、违章次数、扣车标记、体力与头盔）。
   - `server/api.ts`：`gameApi()` 除 `handle` 外导出 `handleDelivery`，沿用同一 SQLite 连接与 `version` 乐观锁条件更新，请求体上限放宽至 16KB 以容纳结构化动作与坐标。
   - `vite.config.ts`：新增挂载 `server.middlewares.use('/api/delivery', api.handleDelivery)`。
5. **构建电脑浏览器端外卖工作台与虚拟 iPhone UI（`client/delivery/*`）**
   - `useDelivery.ts`：统一管理 `POST /api/delivery`、幂等 `opId`、版本冲突 `409` 状态同步，以及受「暂停/账本/失焦」控制的游戏钟驱动（打开虚拟手机不冻结时钟）。
   - `RiderPhone.vue`：电脑屏中央 iPhone 风格虚拟手机，内置「派单大厅（勾选实时对比）」「在送订单（切换导航/取消强派/取餐与楼层交付交互）」「回执与申诉（好评/差评/致歉撤评/平台申诉/罚单事故）」。
   - `RiderWorkspace.vue` + `delivery.css`：全屏广州 3.2km × 2.4km 交互式骑行与导航画布（读取 `shared/gzMap.ts` 渲染四级道路、青绿非机动车道、D 级城中村微巷、三座大桥、28 处 POI 与实时沿路折线），右下角固定 `[佩戴头盔 / 已佩戴] [接单大厅] [在送] [联系]` 工具栏，支持键盘 WASD 骑行、实时车道区判定与执勤路口触发，预留与 3D `GuangzhouDrive.vue` 替换底图的清晰接口。
6. **最小侵入接入主入口与小票展示（`client/App.vue`、`client/Gate.vue`）**
   - `App.vue`：`phase === 'delivery'` 时渲染 `RiderWorkspace`，并将 `game` 同步回调接入 `useGame`；账本按 `entry.kind` 准确显示分类标签（不再把外卖单笔入账或罚单显示为「日结」）。
   - `Gate.vue`：当 `game.lastReceipt` 为外卖汇总收据时，展示本班单量、配送费、打赏、扣款/罚单与净收入，避免按旧固定班薪公式反推产生错误奖励。

## 五、实施建议

- 服务端路线试算与大厅前端勾选预览复用 `shared/delivery.ts` 的同一个 `estimateOrderPlan()`，保证玩家看到的预计收益/余量与服务端接单校验口径完全一致。
- 所有强派与大厅候选单从 `shared/gzMap.ts` 的真实 `shop` 与 `dropoff` POI 中按确定性伪随机生成，既覆盖近距老街（石牌东小满面馆 → 员村 6 楼老居民楼），也覆盖跨江与城中村微巷抄近路场景（糖水铺 → 广州塔蓝棚 / 客村 7 楼无电梯房）。
- 明确分离「上车（`active: true, online: false`）」与「上线接单（`online: true`）」：玩家上车后即可先点击右下角「佩戴头盔」或打开「接单大厅」查看行情，点「上线接单」或接下首单才开始消耗班次与推进订单计时。

## 六、潜在风险分析

1. **并行会话文件冲突**：另一个活跃会话正在维护 `client/drive3d/`；本执行单严禁改动 `client/drive3d/` 下的任何文件，所有外卖界面与调度画布独立放在 `client/delivery/`，等 3D 底座稳定后再做视口合龙。
2. **重复入账或重复退款**：网络抖动或连点可能导致同一单交付/撤评/收工重复入账。通过 `opId` 去重 + 订单 `settled` / `reviewStatus` 状态守卫 + SQLite `version` 条件更新三层兜底防止重复记账。
3. **旧存档兼容**：已有 `.data/week.sqlite` 中不含 `delivery` / `riderDaily` / `lastReceipt` 字段，或可能停在旧 `kitchen`/`ride`/`door` 阶段。通过可选字段 + 惰性补齐 + 保留旧 `rules.ts` 分支确保 100% 兼容。
4. **账本与收据展示失真**：旧 `App.vue` 将无 `job` 流水硬编码显示为「日结」，旧 `Gate.vue` 用固定 `jobs[job].gross` 反推奖励。本次同步扩展 `Entry.kind` 与 `Game.lastReceipt` 消除历史耦合。

## 七、优化方案

- 派单大厅采用「本地实时预估 + 服务端接单复核」双层机制，勾选复选框零网络延迟，同时保证最终成交由服务端权威校验。
- `processedOpIds` 仅保留最近 64 条，避免长期运行导致单档 JSON 无限膨胀。
- `RiderWorkspace.vue` 的骑手位置、朝向、车道区与路口检查触发抽象为独立事件契约，后续接入 3D 广州城市九号电动车时可直接复用全部 UI 与服务端逻辑。

## 八、验证方式

1. **静态全链路核对（默认执行）**：
   - 核对 `shared/delivery.ts`、`shared/game.ts`、`server/delivery.ts`、`server/api.ts`、`server/rules.ts`、`vite.config.ts`、`client/delivery/*`、`client/App.vue`、`client/Gate.vue` 的字段名、导出类型、调用链与旧档兼容性；
   - 核对未触碰 `client/drive3d/*` 与无关文件。
2. **命令与实机验证（需用户明确授权后执行）**：
   - 运行 `npx tsc --noEmit` 验证前后端与共享模块零类型错误；
   - 浏览器实机验证完整闭环：选择送外卖 → 上车先戴头盔 → 上线收到强派单 → 试退 3 次强派第 4 次拦截 → 大厅勾选多单触发必晚拦截与可行组合接单 → 经过执勤路口验证方案 B（戴盔+合规车道放行，违规 3 次扣车）→ 到店取餐 → 6 楼以上无电梯楼梯房（直爬 / 一楼等 / 加价 ¥5 / 报备）→ 单单入账与差评致歉撤评/恶意申诉 → 收工汇总小票与刷新恢复。
