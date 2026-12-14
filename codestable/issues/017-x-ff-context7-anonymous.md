---
kind: issue
title: "Context7 命令不填 key 也能匿名使用"
type: ff
status: closed
created: 2026-12-14
---

# Context7 命令不填 key 也能匿名使用

修 #89。Context7 官方允许不带 API key 访问，只是限额较低。适配器在没有 key 时本来就不发认证头，拦住请求的是 service 层的 key 检查。

- 改动：`context7-library`、`context7-docs` 不再要求 `CONTEXT7_API_KEY`，没有 key 时匿名请求；匿名请求遇到限流或鉴权错误时，错误里提示设置 key。自动路由、doctor 连接测试和冒烟用例仍只在填了 key 时使用 Context7：默认搜索不因此多出网络请求，也不会被匿名限额拖进冷却。
- 验证：匿名请求不带 Authorization、有 key 时带上、匿名 429 给出提示、无 key 时连接测试不发请求；全量 pytest 通过。
- codestable：已在 `spec/index.md` 的文档检索一行注明匿名使用的边界。
