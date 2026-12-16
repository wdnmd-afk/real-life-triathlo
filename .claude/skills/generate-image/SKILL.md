---
name: generate-image
description: 使用项目内置 OpenAI 兼容双渠道生图脚本（渠道 1：tools/assets/generate_image.mjs 读取 cc-switch 的 new.orbitix.site；渠道 2：tools/assets/generate_image_yeelo.mjs 或 --channel yeelo 读取本地 api.txt 的 demo.yeelo.fun）为 3D 建模参考图、UI 配图或概念图生成图片，并可一键归档登记到 tools/assets/registry.json。当用户要求生图、生成参考图、补齐「待生图」资产图片或切换生图渠道时使用。
---

# 项目 AI 生图工具调用指南（双渠道）

本项目内置零外部依赖的 Node.js 生图脚本（基于 OpenAI `/v1/images/generations` 标准格式），支持以下两个渠道：

| 渠道 | 调用方式 | 密钥来源（均不进 Git） | 可用模型 | 响应特点 |
| --- | --- | --- | --- | --- |
| **渠道 1：`orbitix`**（默认） | `node tools/assets/generate_image.mjs` | `IMAGE_API_KEY` → `.env.image` → `~/.cc-switch/cc-switch.db`（`new.orbitix.site`） | `gpt-image-2.6-flare`（默认）、`gpt-image-2.6-sunburst`、`gpt-image-2.5-flare`、`gpt-image-2.5-sunburst` | 同时返回 `b64_json` 与 `url` |
| **渠道 2：`yeelo`** | `node tools/assets/generate_image_yeelo.mjs`（或主脚本加 `--channel yeelo`） | `YEELO_IMAGE_API_KEY` → `.env.image` → 根目录 `api.txt`（已加入 `.gitignore`） | **仅 `gpt-image-2.6`** | 返回 R2 图片 `url`（脚本自动下载保存）及 `credit.balance` 剩余积分 |

## 使用前约束

1. **禁止硬编码密钥**：任何时候不得将 API Key 写入脚本、文档、提交或 `client/` 目录；确保 `api.txt` 保持在 `.gitignore` 中。
2. **控制调用成本**：仅在用户明确要求生图时发起真实请求；批量生图（超过 3 张）前先用 `--list-pending` 或 `--dry-run` 列出清单并向用户确认渠道、范围与张数。注意留意 `yeelo` 渠道返回的 `credit.balance` 剩余积分。
3. **先登记再建模**：若是新增 3D 资产参考图，按 `docs/blender-agent-guide.md` 先在 `docs/美术资源需求表.md` 登记条目与一段话 AI 提示词，再调用脚本生图。
4. **生成后目视验收**：生图完成后，必须用 `Read` 工具打开生成的图片检查构图、视角、是否存在多余文字/水印/杂物，再决定保留或补充提示词重绘。

## 标准命令

### 1. 检查渠道配置与可用模型
```bash
# 渠道 1（orbitix）
node tools/assets/generate_image.mjs --models --json

# 渠道 2（yeelo）
node tools/assets/generate_image_yeelo.mjs --models --json
```

### 2. 查看需求表中所有「待生图」资产
```bash
node tools/assets/generate_image.mjs --list-pending --json
```

### 3. 按资产 ID 生图并自动归档登记（推荐用于 3D 建模参考图）
脚本会自动从 `docs/美术资源需求表.md` 读取该资产的完整 AI 提示词，生图后自动写入：
- `.data/art/references/<分类目录>/<资产ID>-ref-v<N>.png`
- `.data/art/<资产ID>/_ref/<资产ID>-ref-v<N>.png`（含 `.meta.json`）
- `tools/assets/registry.json`（自动计算宽高与 SHA-256，并将状态由 `pending_reference` 推进为 `reference_ready_for_modeling`）

```bash
# 先演练确认渠道、模型、提示词与归档路径（不扣费）
node tools/assets/generate_image.mjs --asset gz-scooter-03 --register --dry-run --json
node tools/assets/generate_image_yeelo.mjs --asset gz-scooter-03 --register --dry-run --json

# 正式生图并归档登记（渠道 1）
node tools/assets/generate_image.mjs --asset gz-scooter-03 --register --json

# 正式生图并归档登记（渠道 2：yeelo / gpt-image-2.6）
node tools/assets/generate_image_yeelo.mjs --asset gz-scooter-03 --register --json
```

如需补充侧面/背面等额外视角，使用 `--prompt-suffix` 与 `--angle`：
```bash
node tools/assets/generate_image_yeelo.mjs --asset gz-scooter-03 --register --angle side --prompt-suffix "改为纯正侧面水平视图，完整展示前后轮轴距与车厢比例" --json
```

### 4. 自由提示词生图（用于 UI 背景、图标、概念图等）
```bash
node tools/assets/generate_image_yeelo.mjs \
  --prompt "一段完整的生图提示词" \
  --out .data/art/generated/my-concept.png \
  --size 1024x1024 \
  --json
```
提示词较长或包含特殊引号时，建议写入临时 UTF-8 文本文件后用 `--prompt-file <path>` 传入。

## 生图后收尾步骤

1. 解析 `--json` 返回的 `files[].path`，使用 `Read` 工具查看实际生成图像（若用 `yeelo` 渠道同时关注 `credit.balance`）。
2. 如画面合格且用于 3D 资产参考图，同步将 `docs/美术资源需求表.md` 对应行的状态从 `待生图` 更新为 `已生图待建模`（并注明 `ref-v<N>`）。
3. 严禁把原始参考图放进 `client/public/models/`（该目录只放审核通过的运行期 `.glb`）。
