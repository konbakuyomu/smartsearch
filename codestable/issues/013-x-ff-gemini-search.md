---
kind: issue
title: "实验性支持 Gemini 原生 Google 搜索"
type: ff
status: closed
created: 2026-12-10
---

# 实验性支持 Gemini 原生 Google 搜索

Gemini 原生接口通过 GenerateContent 请求 Google 搜索，来源在候选结果的 groundingMetadata 中。接入独立的网页搜索渠道，只有专用密钥和模型都已配置时才参与选路。本地兜底排在 SpecStream 之后，Jev 可按查询内容选择。只提取去重的网页链接和标题，引用正文仍需抓取原文。

- 改动覆盖服务商、配置、选路、诊断、界面元数据、中英文文档和两份技能参考。保留现有 OpenAI 兼容协议和抓取顺序。
- 验证通过全量 pytest（1523 通过、4 跳过）和技能文件一致性检查。新增的 18 个用例使用模拟 HTTP 响应，未使用真实 Gemini 密钥，暂标为实验性。
- codestable：已同步 `spec/index.md` 中的网页搜索能力和本地兜底顺序。
