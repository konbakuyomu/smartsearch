---
kind: issue
title: "按指定渠道并发收集未读链接"
type: ff
status: closed
created: 2026-12-10
---

# 按指定渠道并发收集未读链接

普通 search 只需一次成功，research 会继续读页并评估证据。如果调用方要自行选取原文，比较不同服务商各自找到的链接，原来需要分别调用并自行合并结果。

- 改动：新增 collect 命令，必须显式指定渠道。复用现有渠道目录、执行器和健康检查，按同一时限并发检索。按 URL 去重后保留首次发现的原始地址和 found_by。所有链接均标记未读。模型服务只支持带联网工具的 OpenAI 兼容 Responses，并核对完成记录。原有命令的路由不变。
- 验证：新增 22 项离线用例，覆盖并发、去重、渠道限制、冷却、超时、模型联网证据、脱敏和命令输出。全量 pytest 通过 1526 项，跳过 4 项。双语参考已生成，公开和打包技能一致。实连 Exa、Tavily 和 OpenAI 兼容 Responses 的一次联合查询，三个渠道均返回链接。
- codestable：已同步 `spec/research-evidence.md`
