---
kind: issue
title: "Windows 打包作业找不到 unzip"
type: ff
status: closed
created: 2026-12-14
---

# Windows 打包作业找不到 unzip

2026-12-10 起，`npm CLI / win32-x64`、`win32-arm64` 在 `jdx/mise-action@v4` 一步失败：`Unable to locate executable file: unzip`。同一版本的 action 在此前的运行里调用的是 `C:\Program Files\Git\usr\bin\unzip.exe`，失败的运行换了更新的运行器镜像，这个目录不再在 PATH 上。

- 改动：`npm-binaries.yml` 在 Windows 上先找 unzip，找不到就把 Git 的 usr/bin 加进 PATH，没有再用 choco 装。其他平台不受影响。
- 验证：看 PR 上两项 Windows 打包作业。
- codestable：只改 CI，不涉及结构目录和规格。
