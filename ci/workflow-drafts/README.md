# GitHub Actions 工作流草案

激活步骤、原因和顺序见 [`../README.md`](../README.md)。只有 `ci.yml` 需要现在激活；其余三份等对应目录解冻后再说。

激活任何一份之前，先在本地跑通等价命令：

| 草案 | 本地等价命令 |
|---|---|
| `ci.yml` | `python3 -m unittest discover -s tests` 与 `python3 ci/repo_quality.py --base origin/main` |
| `twin-quality.yml` | `cd twin && npm run verify` |
| `viz-quality.yml` | `python viz/site/check_contract.py && python viz/site/verify_all_pages.py` |
| `optimization-quality.yml` | `python -m unittest discover -s optimization_control/tests`（仓库根执行） |

“文件已存在”“工作流已触发”“状态检查已成为合并门禁”是三个不同状态，不要混说。
