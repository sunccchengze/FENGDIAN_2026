# 仓库门禁

`repo_quality.py` 只用标准库、不联网，任何一条 error 退出码为 1。它查仓库契约，不判断科学结论对错。

```bash
python3 -m unittest discover -s tests              # 门禁和关键数字的回归测试
python3 ci/repo_quality.py --base origin/main      # 提交前；不带 --base 只查当前文件树
```

## 拦什么，因为哪次事故

| 规则 | 起因 |
|---|---|
| 根目录只允许 `ROOT_ALLOWED` 里的条目 | `c468ca2` 把 `my-17-skills-complete.zip` 传进根目录 |
| Office / PDF 文件头必须是真的 | `65fb46f` 网页改名把 2.6 MB 的 docx 截成 2 字节 |
| PR 里不许有默认提交信息 “Add files via upload” | `main` 上已有 10 次，最近一次 `e110903` |
| 冻结目录不收新文件、冻结代码不许改（`FREEZES` 表） | `96ade25`、`8136e81` 靠目录内自拟豁免绕过冻结 |
| 读不到文件列表或比对基准时报错 | 旧版 git 一出错就按 0 个文件放行 |
| 死链、镜像、SHA256、大文件、JSON/Python 语法等 11 项 | 原有规则，未改 |

**已知边界**：有写权限的人仍能在同一个 PR 里改门禁本身。它会出现在 `ci/` 的 diff 里，合并前要看；仓库只有一名 CODEOWNER，暂时没法强制第二人批准。

**解冻**：改 `FREEZES` 表，并在 PR 里附书面确认（[ADR-2026-007 §4](../docs/decisions/ADR-2026-007_冻结令_MADDPG与twin_viz.md)）。不认目录里的 `FROZEN.md` 豁免。

## 激活（一次性，必须由仓库所有者操作）

Agent 用的 GitHub App 没有 `workflows` 和 `administration` 权限。2026-12-22 两次实测都被 GitHub 拒绝：

> refusing to allow a GitHub App to create or update workflow `.github/workflows/ci.yml` without `workflows` permission
>
> Resource not accessible by integration (HTTP 403)

**顺序不能反**：先有检查，再要求检查，否则所有 PR 都会一直等一个不存在的检查。

1. 把 [`workflow-drafts/ci.yml`](workflow-drafts/ci.yml) 原样提交为 `.github/workflows/ci.yml`。PR 上出现绿色的 `Repository contracts` 即成功；没出现就到 Settings → Actions → General 确认允许运行 Actions。
2. Settings → Rules → Rulesets → New ruleset → **Import a ruleset**，选 [`ruleset-main.json`](ruleset-main.json) → Create。

命令行等价做法（本人账号，`gh auth login -s workflow` 之后）：

```bash
mkdir -p .github/workflows && cp ci/workflow-drafts/ci.yml .github/workflows/ci.yml
git add .github && git commit -m "ci: activate repository gate" && git push
gh api -X POST repos/sunccchengze/FENGDIAN_2026/rulesets --input ci/ruleset-main.json
```

规则集的内容：`main` 禁止删除、禁止强推、只收 PR、必须通过 `Repository contracts`，没有任何绕过名单。批准人数设为 0，因为 CODEOWNERS 只有一人，设成 1 会让你合不了自己的 PR。

## 文件

| 文件 | 用途 |
|---|---|
| `repo_quality.py` | 门禁本体 |
| `ruleset-main.json` | `main` 的分支保护，可直接导入 |
| `workflow-drafts/ci.yml` | 门禁工作流，激活后以 `.github/workflows/ci.yml` 为准 |
| `workflow-drafts/{twin,viz,optimization}-quality.yml` | 三个模块的检查草案，**未激活**；冻结期内代码不改，暂不需要 |
| `qa-gates.yml` | R38 以来的历史草案，不要与 `twin-quality.yml` 同时激活 |
