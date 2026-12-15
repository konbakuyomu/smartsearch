---
kind: issue
title: "按次选择在本机提取论文 PDF 文字层"
type: ff
status: closed
created: 2026-12-15
---

# 按次选择在本机提取论文 PDF 文字层

`fetch` 增加 `--local-pdf`。默认命令和 `research` 沿用原路径。适用于 arXiv、PMLR 和 ACL Anthology 的部分公开 PDF 直链，用户需要自行提供 Poppler。

- 改动涉及 CLI、共用的正文读取流程、双语说明和参考页。本机读取只提取文字层，页数和逐页文字检查通过才返回。不可用时沿用已有云端回退规则。
- 验证覆盖 46 项新增用例、24 项模拟冒烟检查和三个公开样本的 41 页。全量 pytest 有 1,563 项通过、4 项跳过。三项 macOS 临时签名测试在未改的主线与候选上都因找不到签名身份失败。
- codestable: 已同步 `spec/research-evidence.md`
