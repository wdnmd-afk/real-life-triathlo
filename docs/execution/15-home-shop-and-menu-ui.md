# 《跑完这单就回家》主菜单视觉升级、网约车按单口径对齐与首页商店执行单

2026-12-16 · 分支 `feat/gz-3d-drive`。对齐 `Agent.md`、`07-home-garage-and-vehicles.md`、`08-open-ended-life.md`、`13-taxi-scenarios-and-shared-ui.md` 与 `14-home-hub-ui.md`，完成三项核心升级：美化全局主菜单并确立「返回大厅」主路径、将首页网约车卡片口径统一为「按单计算」、在首页落地前后端联动的权威「商店」系统（电动车 / 小汽车 / 买房置业 / 生活装备），保持 `.data/week.sqlite` 旧档 100% 兼容。

## 一、目标

1. **全面美化全局主菜单弹窗（`client/App.vue`、`client/style.css`）**：
   - 将旧版纸片风 `<dialog>` 升级为与羊城落日首页一致的暮紫深空毛玻璃 + 霓虹微光描边电影风菜单；
   - 主菜单核心顺序调整为：**继续游戏 → 返回大厅（主页）→ 收支账本**，将「重新开始人生」下沉至底部分隔区作为低频次要操作，避免误触与视觉廉价感；
   - 同步美化「返回大厅确认」「收支账本」「重新开始人生」三个子视图。
2. **对齐网约车按单计算口径（`client/home/HomeHub.vue`）**：
   - 首页「开始劳累」弹窗中的网约车卡片由旧固定班薪改为「按单计件 · 自由抢单 / 系统派单 + 平稳好评服务奖」，真实展示当前出勤网约车型与按单特性（与 `13-taxi-scenarios-and-shared-ui.md` 对齐）。
3. **新增首页权威商店系统（`shared/shop.ts`、`server/shop.ts`、`POST /api/shop`、`HomeHub.vue`）**：
   - 支持四大品类：**电动车**、**小汽车**、**买房置业**、**生活与职业装备**；
   - 服务端权威校验班外首页状态、商品目录价格、防重复购置、现金充足（不允许欠款购物）、幂等 `opId` 与 SQLite `version` 乐观锁；
   - 购买成功后单列 `kind: 'shop_buy'` 账本流水、不消耗班次、支持在商店与「我的资产」中自由切换当前出勤电动车、网约车与居住房产；
   - 「我的资产」页签实时反映真实拥有的全部资产（现金/欠款/名下车库/名下房产/已购装备/账本）。

## 二、范围

- 新增执行单：`docs/execution/15-home-shop-and-menu-ui.md`
- 新增共享商品目录与资产结构：`shared/shop.ts`
- 新增服务端权威商店规则引擎：`server/shop.ts`
- 扩展存档结构与路由：`shared/game.ts`、`server/api.ts`、`server/rules.ts`、`vite.config.ts`
- 升级全局主菜单与首页商店/资产/三职业界面：`client/App.vue`、`client/style.css`、`client/home/HomeHub.vue`、`client/home/home.css`、`client/home/useShop.ts`

不在本轮范围内：不修改 `client/drive3d/*` 与 `shared/map/*`（零触碰并行会话维护的 3D 驾驶与地图模块）；本次所有商品价格均标注为策划试配值。

## 三、操作步骤

1. **定义商店权威目录与玩家资产契约（`shared/shop.ts`、`shared/game.ts`）**：
   - 定义 4 大分类 17 项商品（含开局自有基础电动车/平台 Aion Y/石牌东 201 租住基准及可购升级款与生活装备）；
   - `Game` 增加可选字段 `assets?: PlayerAssets`，`LedgerEntryKind` 增加 `'shop_buy'`，旧档缺省时自动惰性补齐。
2. **实现服务端商店引擎与 API 挂载（`server/shop.ts`、`server/api.ts`、`server/rules.ts`、`vite.config.ts`）**：
   - 实现 `ensurePlayerAssets(g)` 与 `advanceShop(g, action, opId)`（支持 `buy`、`equip`），复用 SQLite `version` 条件更新并挂载 `POST /api/shop`。
3. **重做高颜值全局主菜单弹窗（`client/App.vue`、`client/style.css`）**：
   - 使用 `.gz-menu-dialog` 暮紫玻璃电影风重做主菜单、返回大厅确认、账本与重开确认，突出「返回大厅」并下沉「重新开始人生」；补齐 `shop_buy` 账本分类标签。
4. **落地首页「羊城商店」与升级「开始劳累 / 我的资产」（`client/home/useShop.ts`、`HomeHub.vue`、`home.css`）**：
   - 左侧主菜单扩展为「开始劳累 / 羊城商店 / 我的资产 / 按键设置」四大入口；
   - 商店弹窗支持四分类切换、余额/买后剩余/差额实时展示、一键购买与一键设为出勤/入住；
   - 「我的资产」动态渲染 `game.assets` 真实名下车库、房产与装备；「开始劳累」中网约车卡片同步为按单计件模式。

## 四、实施建议、风险与验证

- **严禁前端伪造价格或跳过校验**：客户端只传 `itemId` 与 `opId`，价格、归属与现金扣减完全由 `server/shop.ts` 决定。
- **防误扣款与防并发冲突**：采用 `opId` 去重 + 购买确认态 + SQLite `version` 乐观锁；`409` 时取回最新状态不自动重买。
- **静态核对**：逐项检查前后端字段、账本分类、旧档兼容性与改动范围（不碰 `client/drive3d/`）；命令检查与浏览器实机验收待用户授权后执行。
