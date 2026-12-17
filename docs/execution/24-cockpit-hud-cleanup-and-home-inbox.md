# 24 · 第一人称驾驶舱重塑、游戏 HUD 减负调优与首页信息中心（短信 / 公告 / 扣分缴罚 / 12315）

> 日期：2026-12-17  
> 关联文档：`docs/execution/22-driving-characters-and-detail.md`、`docs/execution/23-city-models-road-hud-upgrade.md`、`docs/美术资源需求表.md`

---

## 一、目标

1. **重塑网约车第一人称驾驶舱视角**：彻底消除当前驾驶舱塑料积木感、左右 A 柱露缝、粗笨后视镜、低质大字车机屏与僵硬双臂遮挡问题，达到现代新能源车通透干净的座舱观感。
2. **全面清理与调优 3D 驾驶/骑行画面 HUD**：修复 `DriveNoticeWindow` 因 `<header>` 标签受全局样式污染导致的文字重叠 Bug；合并重复播报，精简冗余键位墙与多层浮窗，恢复干净通透的驾驶视野。
3. **首页新增「信息中心」页面与服务端权威链路**：提供短信、平台/社区公告、广州交警 12123 扣分记录与「确认缴纳罚款」交互，以及「12315 维权/申诉发送」与官方受理回执闭环。

---

## 二、范围与改动清单

### A. 第一人称驾驶舱与仪表屏升级
1. `tools/assets/car_cockpit.py` → 产出并发布 `gz-car-cockpit` `v004`：
   - 引入程序化微粒深炭灰真皮/软包 PBR 材质、拉丝铝饰条与柔和青蓝座舱氛围灯带；
   - 重建加宽贴边双 A 柱、顶部前风挡眉梁与左右车门窗台/外后视镜轮廓，彻底堵死左右边缘露白缝隙；
   - 缩小并上抬无框内后视镜（`Z=1.685`）；
   - 抬高并收拢液晶仪表盘 `ClusterFace` 位于方向盘上拱窗内（避免被方向盘中心盖挡住时速）；
   - 重做低矮轻薄、微向主驾偏转的悬浮横屏中控 `NavScreenFace`，消除笨重黑块感。
2. `client/drive3d/scene3d.ts`：
   - 将 `instrumentScreen` 升级为精细新能源仪表盘（`512×192`，含弧形速度表、居中数字时速、档位、电池电量条、左右转向箭头与回收状态）与车载 CarPlay 风格中控导航屏（`512×320`，含状态栏、暗色路网导引卡、目的地/路名/距离与底栏图标）；
   - 调整第一人称相机眼点、注视高度与 FOV（`62°`），提升前风挡视野占比。
3. `client/drive3d/driverRig.ts`：
   - 调整汽车模式下双手握姿至自然 9:30 / 2:30 位置、放低肘部极向量，避免两条白袖管直插屏幕下缘。

### B. 游戏画面 HUD 减负与防重叠调优
1. `client/shared-ui/DriveNoticeWindow.vue`：
   - 将 `<header class='dnw-head'>` 改为 `<div class='dnw-head'>`，彻底隔绝 `client/style.css` 全局 `header { position: fixed }` 样式污染；
   - 收紧卡片尺寸（`width: 280px`），空闲无路口/无预警时自动收缩为极简单行状态胶囊；
   - 历史记录默认折叠（点小徽标按需展开）并对同类路口/预警去重，不再刷屏。
2. `client/drive3d/GuangzhouDrive.vue` & `client/drive3d/drive3d.css`：
   - 移除顶部中央重复的 `.taxi-cam-alert`（已统一由 `DriveNoticeWindow` 展示）；
   - 精简左上角 `.gta-toast`：移除常驻的 8 键大条幅，避免与 `DriveNoticeWindow` 重复显示红灯/障碍预警，仅在需要操作（如入泊位/刹停/接单提示）或展开帮助时简洁展示；
   - 压缩顶部进度条与右上角工具栏体量，整体画面更清爽。
3. `client/delivery/RiderWorkspace.vue`：同步优化提示窗位置，防止与顶部状态栏冲突。

### C. 首页「信息中心」（短信 / 公告 / 扣分缴罚 / 12315）
1. `shared/inbox.ts` & `shared/game.ts` & `shared/taxi.ts`：
   - 定义 `InboxMessage`、`InboxState`、`InboxAction`、`InboxRequestBody`；
   - `DriverLicenseViolation` 增加 `fineStatus?: 'unpaid' | 'paid' | 'waived'`；
   - `Game` 增加 `inbox?: InboxState`。
2. `server/inbox.ts` & `server/taxi.ts` & `server/delivery.ts` & `server/api.ts` & `vite.config.ts`：
   - 新增 `/api/inbox` 接口（与 `/api/shop`、`/api/taxi` 共用同一份 SQLite 与 `version` 乐观锁 + `opId` 幂等）；
   - 网约车电子眼抓拍（`camera_ticket`）立刻扣减驾照分并向信息中心推送「广州交警 12123」待缴罚款短信（不再当场强扣现金，改为在信息中心确认缴纳）；
   - 骑手路口执勤罚单同步推送「广州交警执勤通知」短信；
   - `ensureInbox(g)` 自动初始化系统公告、房东短信、平台公告，并兼容老存档已有的 `driverLicense.records` 自动补齐 12123 扣分短信；
   - 实现 `mark_read`、`mark_all_read`、`pay_fine`、`pay_all_fines`、`send_12315`（服务端生成 12315 受理编号、自动回执，对首笔未缴违章申诉或平台投诉给出合理核减/回应并限制每日频次防刷）。
3. `client/home/useInbox.ts`、`client/home/InboxModal.vue`、`client/home/HomeHub.vue`、`client/home/home.css`：
   - 首页主菜单新增「信息中心」入口（显示未读数与待缴罚单角标），顶部状态栏同步增加快捷消息图标；
   - 弹窗内置「全部 / 交警扣分与罚款 / 短信与公告 / 12315 发送」四栏，支持查看驾照剩余分、逐笔或一键确认缴纳罚款、以及发送 12315 投诉/申诉并实时查收受理回复。

---

## 三、潜在风险与验证方式

- **风险**：旧存档未含 `inbox` 或历史违章未带 `fineStatus` → 通过 `ensureInbox(g)` 在 `read()` 与 `fresh()` 中幂等初始化兼容。
- **验证**：Blender 后台重导 `gz-car-cockpit` `v004` 并目视审查 `driver-pov.png`；核对 `manifest.json`、TypeScript 接口字段与全链路调用；未经授权不执行 `tsc`/`lint`/`build`。
