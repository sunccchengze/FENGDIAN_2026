# Overleaf elsarticle · Paper 1 初稿 v1（2026-12-17 晚）

- **状态**：Draft v1 —— "零数据依赖半部"已成文（Title / Highlights / Abstract 协议句 /
  Introduction / Methods 全部小节 / Limitations / Figure 1 占位 / 引用脚手架）；
  **Results / Conclusion 数字句冻结**，解锁条件见 `docs/research/2026-12-17_论文写作现状.md` §4。
- **用法**：整目录上传 Overleaf（或 git 接入），主文件 `main.tex`，编译器 pdfLaTeX；
  本地无 TeX 不必本地编译（Overleaf 自带 elsarticle/siunitx）。
- **起草技能**：latex-paper-composer（主将，双轨）+ energy-research-ideator +
  energy-cfd-vvuq-auditor + sciml-surrogate-auditor（门禁）+ nature-fig-forge（图注纪律）；
  academic-slop-buster 排队做定稿前两遍终审。
- **三条开写纪律**（见现状文件 §2）：① 结果章不写未验证数字；② 每个数字走
  `\label` ↔ `sections/traceability.csv` ↔ 单源文件；③ 红色 `\missing{}` 不许悄悄删除。
- **占位规则**：红色 `\missing{...}` = `[MISSING-EVIDENCE]`，**有单源证据才可删除**；
  删除时同步 `traceability.csv`。
- **引用规则**：正文文献引用一律 `\cite{TBD_*}`，bibliography 全部标 `[UNVERIFIED]`，
  按四级阶梯（UNVERIFIED → METADATA_FOUND → ABSTRACT_CHECKED → FULL_TEXT_VERIFIED）逐条核验；
  bibliography 中**无内部文档条目**——内部溯源只走 `traceability.csv`。
- **图件规范**见上级目录 `论文图件规范.md`；图放 `figures/`（矢量 PDF）。
- **提交前必做**：slop-buster 两遍 + 双视角模拟审稿、JCR/期刊主页复核、Elsevier AI 声明、
  作者单位以申请书封面为准。
