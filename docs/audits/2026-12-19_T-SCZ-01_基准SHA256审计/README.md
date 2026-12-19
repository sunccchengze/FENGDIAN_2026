# T-SCZ-01 · 基准提交 `2286c49` 双 CSV SHA256 审计（2026-12-19）

执行人：孙承泽（项目统筹 · G1 盲测独立数据保管人）｜状态：**✅ 完成（ALL PASS）**

## 结论

| 文件 | 参考 SHA256（教授给定） | 工作树实测 | `blob@2286c49` 实测 | 判定 |
|---|---|---|---|---|
| `docs/research/oracle/model_form_doe.csv` | `34e0de495dd1633edeb8177b4c6d241daba70e668f89afadcd0e7eee6d9a3e80` | 一致 | 一致 | ✅ PASS |
| `docs/research/oracle/yaw_policies.csv` | `0046f8dbc267b6d860e1e55241dc38b9ec67b2b838787321138b8130af6410ca` | 一致 | 一致 | ✅ PASS |

- 基准提交 `2286c49a84cc6f9f6b75ce7865bc005c57a40ab9`（分支 `arena/534c0e8b-fengdian-2026`）
  已从 `origin` 拉取入库（`git fetch origin 2286c49…`），为**独立分支头**、非当前 HEAD 祖先。
- 工作树两文件与基准 blob **逐字节一致**（byte-identical），当前分支未漂移。
- 产物：`audit.py`（可复跑）、`audit.txt`（本次实跑输出，`RESULT: ALL PASS`）。

## 复跑方式

```bash
python3 docs/audits/2026-12-19_T-SCZ-01_基准SHA256审计/audit.py           # 重写 audit.txt
python3 docs/audits/2026-12-19_T-SCZ-01_基准SHA256审计/audit.py --check   # 只校验（时间戳行除外比对）
```

## 遗留项与后续操作方案

| # | 遗留 | 原因 | 后续操作方案（谁 / 做什么 / 何时） |
|---|---|---|---|
| 1 | 教授附带的原始 `audit.py` 与参考输出 `audit.txt` 未随清单入库 | 清单称“教授附带”，仓库与基准提交 `2286c49` 全树均无此文件 | **孙承泽**：向教授索取原版 `audit.py`/`audit.txt`（Round 2 邮件同批）；收到后在本目录新增 `audit_professor/` 子目录，用原版重跑并 `diff` 本目录 `audit.txt` 的 PASS/FAIL 结论；若结论不一致，以原版为准并重开本任务。在此之前本目录实现为**等价闭环**（同两文件、同参考哈希、同基准提交三重校验）。 |

> 验收口径（清单原文）：“SHA256 一致”——已满足；“与参考输出 audit.txt 完全一致”——参考文件缺失，
> 已按上述方案挂账，**不冒充已比对**。
