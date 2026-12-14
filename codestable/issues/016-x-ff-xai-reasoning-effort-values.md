---
kind: issue
title: "XAI_REASONING_EFFORT 接受 none 和 xhigh"
type: ff
status: closed
created: 2026-12-14
---

# XAI_REASONING_EFFORT 接受 none 和 xhigh

修 #88。xAI 文档写明 grok-4.6 及以上支持 `xhigh`，grok-4.3 支持 `none` 关闭推理，本地白名单只认 low / medium / high，设置 `xhigh` 会被当成参数错误拒绝。

- 改动：白名单加入 `none`、`xhigh`。不按模型做二次校验，上游不支持时照旧原样报错，不删字段重发。设置说明、双语配置手册和技能参考同步。
- 验证：配置校验、请求体、界面说明的用例覆盖新值；全量 pytest 通过。
- codestable：只放宽配置取值，不改模块边界和统一语言，spec 无需改动。
