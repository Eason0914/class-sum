---
name: class-sum
description: 把一节课的录音转写整理成结构化课堂笔记、生成交互式 HTML 讲解（含自测题），并同步进 DeepTutor 对应科目的知识库。当用户输入 /class-sum、提到 class-sum，或粘贴一段上课录音的转写文字并说“总结这节课 / 整理课堂笔记 / 上课录音”时使用。
---

# class-sum：课堂录音 → 笔记 + 交互讲解 + DeepTutor 知识库

调用方式：
- Claude Code：`/class-sum [科目] [日期] <转写文字 或 .txt/.docx 路径>`
- Antigravity：“用 class-sum 总结这节课 [科目] [日期]”，再接转写或文件路径

科目和日期都可以省略。

本 skill 同时给 Claude Code（`~/.claude/skills/class-sum`）和 Antigravity（`~/.gemini/config/skills/class-sum`）使用，两边可以用目录联接共用同一份文件。
本 skill 目录就是这个 SKILL.md 所在的文件夹（下文记作 `$SKILL`）。下面的命令为了简短写成 `$SKILL`、`$PY`，**真正执行时要换成完整路径**（PowerShell 里没有这两个变量）。

**每次开始前先读 `$SKILL/config/subjects.json`**，下文的路径都从这里取：`materials_root`（资料根目录）、`html_root`（讲解 HTML 根目录）、`deeptutor.python`（即 `$PY`）。如果这个文件不存在，就让用户复制 `config/subjects.example.json` 为 `subjects.json`，填好自己的路径后再继续。
- `config/subjects.json`：科目对应表（科目 → 资料文件夹 → 知识库名 → 授课语言 → 出题风格）。这是个人配置，不进 git 仓库
- `glossary/<科目key>.md`：术语表，用来纠正转写错误
- `templates/lesson.html` + `scripts/build_html.py`：交互讲解的模板和生成脚本
- `scripts/sync_kb.py`：同步 DeepTutor；`scripts/kb_search.py`：入库后检索验证
- `pending.json`：同步失败时排队，等下次再同步

运行脚本用 DeepTutor 的 Python，也就是 subjects.json 里的 `deeptutor.python`（下文记作 `$PY`）。完整写法示例：
```
& "<deeptutor.python>" "<$SKILL 的完整路径>\scripts\sync_kb.py" status
```
所有脚本都只在最后一行输出一个 JSON，以那一行为准。

## 只做什么
第一版只处理**单节课的一份转写**。不转写音频（拿到音频文件就告诉用户先用转写工具转成文字），不批量处理，不把错题回流到 DeepTutor。

## 第 0 步：先补同步积压
运行 `$PY $SKILL/scripts/sync_kb.py status`。如果 `pending` 不为空，先运行 `sync_kb.py flush`，并用一句话告诉用户补同步的结果。

## 第 1 步：读入转写，确定科目和日期
1. 输入可以是粘贴的文字，也可以是文件路径。.docx 用 `$PY` 加 python-docx 读取，这个环境里已经装好了，例如：`& $PY -c "import docx,sys; print('\n'.join(p.text for p in docx.Document(sys.argv[1]).paragraphs))" "<路径>"`。
2. **科目**：用户写了科目，就用 `subjects.json` 的 key 或 `aliases` 匹配。没写科目，就根据内容判断。判断依据要明确，比如出现了 stoichiometry、mol 之类的词就是化学。**只有一个科目明显吻合时才直接用**；如果有两个科目都说得通，或者内容太少无法判断，就停下来问用户。无论哪种情况，最后的回复里都要写明“科目：xxx（自动判断）”。
3. **日期**：用户给了日期就用用户的；没给就用今天，格式 `YYYY-MM-DD`。
4. **主题**：总结出一个短标题，不超过 30 个字符，也不能含文件名非法字符 `\/:*?"<>|`。授课语言是英文时用英文标题，比如 `Limiting Reactants`。

## 第 2 步：清洗转写
读取 `$SKILL/glossary/<key>.md`（文件不存在就跳过），然后：
- **纠正术语**：按术语表和上下文改正转写错误。改动可能改变意思的地方，在笔记的“易错点 & 存疑”里列出“原文疑似：xxx → 理解为 yyy”。
- **删除无关内容**：点名、闲聊、维持纪律、设备调试、和课程无关的对话都删掉。
- **同学匿名**：同学的名字按出现顺序统一换成“同学A、同学B……”，英文课写成 Student A、Student B。老师的称呼保留。
- 删完后保留原来的说话顺序，按意思分段。这就是“清洗稿”。
- 本次学到的新术语（尤其是被转错的词）追加到 `glossary/<key>.md`，每行格式为 `正确写法 ← 常见误转写`。

## 第 3 步：写总结
输出语言和授课语言一致（参考 `subjects.json` 里的 `lang`，最终以转写的实际语言为准）。英文课的关键术语第一次出现时附中文，比如 `limiting reactant（限量反应物）`。

总结固定写成下面 5 块，**内容只能来自转写**，不要补充课上没讲的内容。为了讲清楚而做的补充，必须标注“（补充）”：
1. **本节大纲**：分层列出知识点。
2. **核心概念、公式与例题**：保留老师的讲法和例题的解题步骤，公式用 LaTeX（`$...$`）。
3. **老师强调的重点 / 考点**：转写里出现“这个要考”“注意”“记住”“common mistake”“on the exam”这类话的地方，尽量逐条引用原话。
4. **易错点 & 存疑**：包括老师提醒的易错点、转写没讲清楚或疑似转错的地方。
5. **作业 · 通知 · 下节预告**：截止日期写清楚；没有就写“无”。

第 3、5 块单独成块，不要混进正文。

## 第 4 步：写入文件
设 `F = <materials_root>\<科目的 folder>`（如果 folder 本身是绝对路径，就直接用它），`H = <html_root>\<folder 的最后一级名字>`，`N = <日期>-<主题>`。

| 文件 | 位置 | 进知识库? |
|---|---|---|
| 总结 | `F\课堂笔记\N.md` | ✅ |
| 清洗稿 | `F\课堂笔记\N.transcript.md` | ✅ |
| 讲解 HTML | `H\N.html` | ❌（绑定文件夹以外） |
| HTML 数据 | `H\N.lesson.json` | ❌ |
| 原始转写 | `H\N.raw.txt` | ❌（只存本地，里面有同学的真名） |

- 文件用 UTF-8 写入。路径里有中文和空格，命令行里一定要加引号。
- 同一科目、同一日期、同一主题的文件已经存在时，说明是重跑，直接**覆盖**。如果用户说明这是同一天另一节课，就在 N 后面加 `-2`。
- 总结和清洗稿开头都写 YAML front matter，方便检索：
  ```
  ---
  subject: AP Chemistry
  date: 2026-11-24
  topic: Limiting Reactants
  type: lesson-summary   # 清洗稿写 lesson-transcript
  key_points:
    - ...
  ---
  ```

## 第 5 步：生成交互式 HTML（按科目自适应）
1. 先查看 `config/subjects.json` 中对应科目的 `profile` 和 `html_guide`，再写 `H\N.lesson.json`（字段说明见 `templates/lesson.html` 顶部注释）：
   - `summary`：一句话导语，显示在标题下面，说明这节课解决了什么问题。`key_points` 填第 3 块的考点，显示为顶部的提示框。`body_md` 里的 `> ` 引用块会渲染成蓝色 Note 提示框，适合放“记忆技巧”和“补充”。`sections` 按大纲分节，每节的 `body_md` 写讲解，可以比总结更展开：讲清楚“为什么”，加例题和类比。老师强调的句子前面加 `[老师]`。
   - **自测题与自查清单（按 `profile` 自适应，严禁一刀切）**：
     - **`stem-lab`（化学 / 物理）与 `stem-code`（CSA）**：每节配 **1–3 道**概念理解、计算、现象推理或代码追踪题（`choice` / `fill`，都要有 `explain` 解析），不考背原话。
     - **`seminar-writing`（Seminar / English / PBL / PD）**：**不要每节凑选择题**！全课只配 **0–3 道**高质量的情景判断 / 反例改错 / 审稿题；涉及写作规范、汇报要求、作业步骤的章节，优先使用可勾选的 `checklist`（自查清单，数组里每条为 Markdown）代替刷题。
     - **`humanities`（World History / Chinese）**：每节 **0–2 道**，聚焦因果链条、视角对比、文本细读或字词辨析；写作讲评类章节同样优先用 `checklist`。
   - **交互式代码模型（`viz_html`，按 `profile` 自适应）**：
     - **`stem-lab`（化学 / 物理）**：只要本节涉及实验装置、微观机理或定量参数关系，**主动编写**自包含的交互模型（原生 SVG / `<canvas>` + 原生 JS），例如：化学的原电池（电子/盐桥离子流向、电极质量与溶液颜色变化、$E^\circ_{\text{cell}}$ 计算器）、化学方程式配平检查器、量热计 $q = cm\Delta T$、平衡移动、滴定曲线；物理的受力分解、斜面/滑轮、运动学图像、能量守恒。
     - **`stem-code`（CSA）**：涉及循环、数组/ArrayList、递归、排序搜索或引用传递时，**主动编写**可点击“下一步”的执行过程 / 变量状态步进可视化。
     - **`seminar-writing` / `humanities`**：不要为了凑数硬塞滑块！只在交互时间线、因果图或结构对比确实有助于理解时才加，不适合就不加。
     - 所有 `viz_html` 均直接嵌入模板的 `.viz` 容器中（无需重复画外层卡片边框），颜色使用模板 CSS 变量（主色 `var(--clay)`，蓝 `var(--link)`，文字 `var(--ink)`，边框 `var(--line)`），确保深浅色模式下都正常。
   - `pitfalls`：存疑的条目以 `?` 开头。`homework` 对应第 5 块。
2. 运行生成脚本（会自动刷新全科目录页 `<html_root>\index.html`，并在桌面环境允许时用默认浏览器打开本节 HTML）：
   ```
   & $PY $SKILL/scripts/build_html.py "H\N.lesson.json" "H\N.html" --open
   ```
   如果报错，按提示修好 JSON 再重新运行。回复用户时看返回 JSON 的 `opened` 字段：为 `true` 才说已自动打开；为 `false`（如终端处于隔离桌面环境）则如实给出本节 HTML 路径和总目录页 `<html_root>\index.html`，提醒用户刷新或手动打开。

## 第 6 步：同步 DeepTutor
运行：
```
$PY $SKILL/scripts/sync_kb.py sync <科目key> --expect "N" --query "<本节的一个核心考点，用授课语言写>"
```
脚本会依次完成：检查 DeepTutor，没开就自动打开桌面应用 → 确认科目文件夹 `F` 已绑定到知识库 → 增量同步 → 等待建索引完成 → 用 query 检索，检查结果里是否包含文件 N。

根据退出码处理：
- `0`：成功，报告“✅ 已入库”。
- `3`（`need_kb`）：这个科目还没有知识库。**停下来问用户**：“<科目> 还没有 DeepTutor 知识库，要新建 `<建议名，比如 ap-physics-c>` 并绑定 `F` 吗？绑定后这个文件夹里现有的资料也会一起建索引，第一次会比较久。”用户同意后运行 `sync_kb.py create-kb <key> <kb名>`，它会自动写回 subjects.json，然后重新运行上面的 sync。
- `1`：同步失败，已记进 `pending.json`。把错误原因告诉用户，说明下次运行 class-sum 时会自动补上。笔记文件已经保存，不受影响。

## 第 7 步：回复用户
简短回复，内容包括：
- 科目（注明是不是自动判断的）、日期、主题
- 老师强调的考点（列出前 3 条）
- 作业和截止日期
- 三处产出的链接：总结 .md、讲解 .html，以及知识库状态（✅ 已入库 / ⏳ 已排队 / ❓ 等你决定是否建库）
- 本次改了几处转写错误，并列出存疑的地方
