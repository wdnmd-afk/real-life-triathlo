#!/usr/bin/env node
/**
 * 《跑完这单就回家》AI 生图脚本 · 第二渠道（demo.yeelo.fun / gpt-image-2.6）
 *
 * 密钥与接口读取优先级（严禁将真实 API Key 写入仓库）：
 *   1. 环境变量：YEELO_IMAGE_API_KEY、YEELO_IMAGE_API_URL、YEELO_IMAGE_API_MODEL
 *   2. 仓库根目录 .env.image / .env.local（已被 .gitignore 忽略）
 *   3. 仓库根目录 api.txt（格式：key：... / url：...，已被 .gitignore 忽略）
 *
 * 渠道特性：
 *   - 默认接口：https://demo.yeelo.fun/v1/images/generations
 *   - 唯一可用模型：gpt-image-2.6
 *   - 响应返回 R2 直链 URL 与剩余积分 credit.balance，本脚本自动下载保存并支持 --register 一键归档
 *
 * 常用命令（供协作者与 AI Agent 调用）：
 *   node tools/assets/generate_image_yeelo.mjs --models --json
 *   node tools/assets/generate_image_yeelo.mjs --asset gz-scooter-03 --register --dry-run --json
 *   node tools/assets/generate_image_yeelo.mjs --asset gz-scooter-03 --register --json
 *   node tools/assets/generate_image_yeelo.mjs --prompt "..." --out .data/art/generated/demo.png --json
 */

import { runImageCli } from './generate_image.mjs'

runImageCli({
  argv: process.argv.slice(2),
  defaultChannel: 'yeelo',
  scriptLabel: 'node tools/assets/generate_image_yeelo.mjs',
}).catch(err => {
  const isJson = process.argv.includes('--json')
  if (isJson) {
    console.log(JSON.stringify({ ok: false, channel: 'yeelo', error: err?.message || String(err) }, null, 2))
  } else {
    console.error(`[yeelo 渠道生图失败] ${err?.message || err}`)
  }
  process.exit(1)
})
