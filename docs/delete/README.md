# 本地待清理区

2026-11-23 将下表原件移到本目录的 `2026-11-23/` 子目录，目录内保留源路径。合计 335 个文件，约 47 MiB。用户可以从文件管理器手动清除这个日期子目录。Git 只跟踪本说明，待清理内容留在本机。

| 原路径 | 文件数 | 内容 |
| --- | ---: | --- |
| `docs/effectwitness-migration/` | 21 | RPF-79 旧迁移材料，逐文件 SHA-256 已核对。原版本也可从 Git 取回。 |
| `dist/` | 3 | 旧 Vite 构建 |
| `control-plane/target/` | 223 | 旧 Maven 编译、测试与打包生成物 |
| `runtime/__pycache__/` | 3 | CPython 缓存 |
| `runtime/runproof_runtime/__pycache__/` | 26 | CPython 缓存 |
| `runtime/runproof_runtime/effectwitness/__pycache__/` | 21 | CPython 缓存 |
| `runtime/tests/__pycache__/` | 17 | CPython 缓存 |
| `ci/__pycache__/` | 2 | CPython 缓存 |
| `demo/__pycache__/` | 1 | CPython 缓存 |
| `node_modules/.vite/` | 17 | Vite 转换缓存 |
| `node_modules/.vite-temp/` | 1 | Vite 临时文件 |

验证或开发可以在原工作目录重新生成缓存。本目录之外的 `ci-results/`、注册的工作树和 `.local/` 研究现场保留各自的证据用途。[历史定位与取回](../history/MAINTENANCE_ARCHIVE.md)

## 2026-11-27 · RPF-127

`2026-11-27/rpf-127/` 按源相对层级存放一棵 RPF-126 构建暂存树，内有 320 个文件、5,181,298 字节。每个文件与原位保留的验收 ZIP 成员逐项一致，移动前后和备用恢复路径均已复核。该同盘移动释放空间为 0 字节。用户可按需手动清理该任务子目录。逐文件摘要和恢复回执留在本机 RPF-127 证据目录。[验收及回滚说明](../../spikes/rpf-127/RESULT.md)

## 2026-12-08 · RPF-251

`2026-12-08/rpf-251/` 按原相对路径存放下列生成物。移动前后 81 个文件、43,459,076 字节逐项对照通过。验证过将旧 JAR 复制到独立目录的恢复方式，摘要一致。此为同盘移出，空间将在用户手动清理时释放。

| 原路径 | 文件数 | 重建入口 |
| --- | ---: | --- |
| `control-plane/target/` | 80 | `mvn -q -B test package -f control-plane/pom.xml` |
| `node_modules/.vite/` | 1 | `npm test` |
| `node_modules/.vite-temp/` | 0 | `npm run build` |

本机逐项清单是 `.local/rpf-251/cleanup-before.json` 和 `cleanup-moved.json`。如需还原旧产物，先检查原路径是否已有新输出，再从待清理区取对应原件。 [阶段验收](../project/STAGE_CLOSEOUT.md)

## 2026-12-10 RPF-289

`2026-12-10/rpf-289/` 按原相对路径保留 164 个可替换文件，共 10,932,967 字节。

| 内容 | 数量 | 恢复来源 |
| --- | ---: | --- |
| GitHub 制品下载副本 | 102 | 原目录保留的已核验 ZIP，与副本原字节相同。 |
| CI 日志的 Base64 编码副本 | 61 | 原目录保留已解码的完整日志。 |
| Vitest 测试结果缓存 | 1 | `npm test` 可重新生成。 |

逐项记录在该目录的 `inventory.json`，包括原路径、现路径、文件指纹与保留副本。三类分别复制回独立验收目录，原字节均通过比对。移动在同一磁盘完成。需要释放空间时，可以手动清除本次任务的待清理目录。需要恢复时，先检查原位置，再按清单取对应文件。 [阶段快照](../project/STAGE_CLOSEOUT.md#2026-12-10-收口)

## 2026-12-20 RPF-566

`2026-12-20/rpf-566/` 保留 RPF-534～565 中 80 次成功的合成浏览器测试产生的缓存，合计 1,440 个文件，逻辑长度 336,389,234 字节。240 个 HTTP 缓存文件，另有三种图形缓存各 400 个。只在同一磁盘移动，未释放空间。13 次失败的现场以及数据库、日志、证据和用户文件保留原位。

移出前后逐项核对指纹，四类各取一件在独立目录恢复。原路径、来源日志、长度与 SHA-256 见本机该目录下的 `inventory.json`，备用清单和验证记录在 `.local/rpf-566/cache-before.json` 与 `.local/rpf-566/cache-verified.json`。恢复时按清单的仓库相对路径取回，先核对摘要，确认原位没有新文件。浏览器可以重新生成这些缓存。
