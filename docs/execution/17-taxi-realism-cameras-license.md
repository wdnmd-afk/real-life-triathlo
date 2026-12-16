# 《跑完这单就回家》网约车转向手感设置、真实 3D 动态路况导演、电子监控抓拍与 12 分驾照系统执行单

2026-12-16 · 分支 `main`。承接 `16-taxi-full-gameplay-loop.md`，响应实机试玩反馈，在不触碰并行地图/建筑建模资产的前提下，对网约车核心驾驶手感、动态场景真实发生机制与交规电子监控惩罚闭环进行全面升级。

## 一、目标

1. **方向盘手感优化与用户自定义驾驶设置（`client/driveSettings.ts`）**：
   - 重调 `physics3d.ts` 转向角与角速度响应曲线，解决方向盘沉重迟钝问题；
   - 新增持久化驾驶设置中心（`localStorage`），支持用户随时调节**方向盘灵敏度（0.5x ~ 2.0x）**与**自动回正速度（0.6x ~ 1.8x）**，并在首页「按键与驾驶设置」面板及网约车内虚拟手机/HUD 中均可实时调节立即生效。
2. **真实 3D 物理动态事件导演（`client/drive3d/scenarioDirector.ts`）**：
   - 废除凭空弹出“被追尾 / 被别车 / 前方塞车”选择题的文字冒险模式，改为在 3D 道路中**真实生成并驱动 NPC 实体演出**：
     - **真实被追尾**：在玩家低速/等红灯时于正后方真实生成一辆未减速的社会车高速冲来，提前 1.8s 预警（玩家加速变道可真躲开），撞上车尾后对方亮双闪刹停才触发真实追尾定责现场；
     - **真实恶意别车**：旁车道 NPC 车突然不打灯强行切入玩家车头，玩家靠刹车/打方向真实躲避即可赢得乘客夸赞与记录仪举报奖励，撞上才进事故定责；
     - **玩家主动撞车 / 撞行人**：基于真实 3D SAT OBB 碰撞方向（车头/车身撞上社会车、临停车或行人）区分责任，真实触发事故现场；
     - **真实前方塞车**：在前方同向道路真实生成 3~4 辆低速亮刹车灯的排队车流，玩家自主跟车或变道绕行；
     - **真实路边碰瓷**：路边行人突然冲到车前假摔，玩家及时刹停触发拆穿碰瓷现场，未刹住则按真实碰撞处理；
   - 乘客轻量互动（空调/催促）改为底部不锁屏的快捷响应条（按 `Y` 响应或自然忽略），不再强行中断驾驶；仅尾号核验、真实事故现场与遗落物弹出模态交互。
3. **电子监控抓拍系统（闯红灯 / 超速 / 压实线）**：
   - 在 `shared/taxi.ts` 定义覆盖广州主干道与跨江桥的电子监控点位（路口闯红灯+压实线电子眼、路段区间测速电子眼），零侵入 `shared/map/*`；
   - 在 `client/drive3d/taxiVisuals.ts` 中独立渲染 3D 电子眼龙门架/悬臂抓拍杆（带警示灯与感应线圈），接近 120m 时顶部给出导航电子眼播报，抓拍瞬间触发屏幕闪光灯与罚单横幅；
   - 实车物理判定三类抓拍：
     - **闯红灯**（红灯越过监控路口）：扣 **6 分**、罚 **¥50**（试配值）
     - **超速**（通过测速电子眼时车速超出限速 +5 km/h）：扣 **3 分**、罚 **¥30**（试配值）
     - **压实线**（在监控路口实线区横向跨道变道，或跨越道路中央双黄实线）：扣 **1 分**、罚 **¥20**（试配值）
4. **驾驶证 12 分权威持久化与扣光停运一周（7 天）**：
   - `shared/game.ts` 新增 `driverLicense?: DriverLicenseState`（满分 12 分、`suspendedUntilDay`、抓拍历史记录）；
   - `server/taxi.ts` 处理 `camera_ticket` 与 `real_collision` 权威扣分、罚款入账；
   - 驾照分扣至 `0` 时立即将 `suspendedUntilDay` 设为 `game.day + 7`（停运一周），强制中止网约车接单与听单；
   - `server/rules.ts` 在首页选择 `taxi` 时校验停运期，并在 `closeDay()` 跨过解禁日后自动恢复 12 分；首页 `HomeHub.vue` 与 `Gate.vue` 同步展示剩余驾照分与解禁倒计时。

## 二、并行开发隔离边界

- **禁止触碰（地图 agent 负责）**：`shared/map/*`、`client/public/models/*`、`client/drive3d/assetRegistry.ts`、`tools/assets/*`。
- **仅复用既有胶水入口，尽量不改 `scene3d.ts`**：电子眼 3D 抓拍杆全部放进 `client/drive3d/taxiVisuals.ts` 的 `root` 组，利用现有的 `updateTaxiVisuals()` 驱动显隐与动画，**零改动 `scene3d.ts`！**
- **新增文件**：
  - `docs/execution/17-taxi-realism-cameras-license.md`
  - `client/driveSettings.ts`
  - `client/drive3d/scenarioDirector.ts`
- **更新文件**：
  - `shared/taxi.ts`、`shared/game.ts`
  - `server/taxi.ts`、`server/rules.ts`、`server/api.ts`
  - `client/drive3d/physics3d.ts`、`client/drive3d/traffic3d.ts`、`client/drive3d/taxiVisuals.ts`
  - `client/drive3d/GuangzhouDrive.vue`、`client/drive3d/TaxiPhone.vue`、`client/drive3d/drive3d.css`
  - `client/home/HomeHub.vue`、`client/home/home.css`、`client/Gate.vue`
