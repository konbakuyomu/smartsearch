---
kind: issue
title: "接入 SearchApi 网页搜索（实验性，作者为 SearchApi 员工）"
type: ff
status: closed
created: 2026-12-22
---

# 接入 SearchApi 网页搜索（实验性，作者为 SearchApi 员工）

新增 SearchApi 服务商，只提供网页搜索：`SEARCHAPI_API_KEY` 配好后，每次搜索是一次 `GET https://www.searchapi.io/api/v1/search?engine=google&q=...`，取 Google 自然结果的标题、链接和摘要。按 `CONTRIBUTING.md` 的服务商规则接入：用户自带 Key，有 `SEARCHAPI_ENABLED` 开关，没 Key 时不显示为已配置；接在网页搜索兜底链最后（SpecStream 之后）；简介中立；标为实验性，等维护者实测。

- 改动：`src/smart_search/providers/searchapi.py` 新适配器：Bearer 认证、不跟随重定向（3xx 报 provider_error 并给出目标）、遵守 `SSL_VERIFY`；不发送 `num`（Google 已不支持，每页最多 10 条），本地截取；HTTP 200 加 `error: "Google didn't return any results."` 或已完成的搜索（带 `search_metadata`）没有 `organic_results` 算零结果，既无结果也无 `search_metadata`、或列表里没有一条可用结果算 parse_error，200 上的其他 `error` 算 provider_error；`domain` 写进 `source`。部分链接是 `google.com/goto` 跳转，`SEARCHAPI_RESOLVE_LINKS`（默认 `true`）开启时批量调用 Google Resolve 换成原网页地址，总时长不超过一个超时（最多 60 秒），两轮没有进展就停；没换成的或调用失败都保留跳转链接，不会让成功的搜索变成错误。`config.py` 注册四个 `SEARCHAPI_*` 键和开关，超时和开关在写入时校验；`ui_metadata.py`、`service.py`（`PROVIDER_PROFILES`、`RESEARCH_PROFILE_ORDER`、能力状态、凭据来源、`doctor` 与 `providers test` 探针，探针只发一次搜索、不还原链接）、`jev_search.py` 派发、`cli.py`（doctor 表格、显示名、`setup --advanced` 提示、回归清单）、`provider_descriptions.py` 同步；中英词表（含 macOS 副本）、README、配置和研究指南、`docs/jev-routing.md`、Skill 参考两份副本同步，参考页重新生成。
- 验证：`tests/test_searchapi_provider.py` 43 项覆盖缺 Key、401/403/429/5xx、超时、格式不对、零结果、重定向与 TLS、密钥脱敏、链接还原（一次批量、未就绪重发、错误保留、两轮无进展停止、失败保留、开关关闭不发请求）、顺序、探针、doctor 和 Jev 派发；`tests/test_provider_enablement.py` 加入 SearchApi，三处写死兜底链的断言补上 SearchApi。全量 pytest 1564 passed、4 skipped；`node npm/scripts/check-skill-parity.js` 通过；用真实 Key 跑过一次搜索和链接还原（结果见 PR 描述）。
- codestable：已同步 `spec/index.md`（能力与选路表网页搜索一行加上 SearchApi（实验性），兜底链示例改为排到 SearchApi）。
