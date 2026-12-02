# class-sum

一个 AI agent skill：把**一节课的录音转写**整理成结构化课堂笔记，生成**交互式 HTML 讲解**（带自测题和可视化），再同步进 [DeepTutor](https://github.com/HKUDS/DeepTutor) 对应科目的知识库。

支持 **Claude Code** 和 **Google Antigravity**，两者的 skill 格式相同（`SKILL.md` + 脚本）。

## 它会做什么

1. **清洗转写**：按各科术语表纠正语音转写错误，删掉闲聊和点名，同学名字匿名成“同学A/B”。
2. **写总结**：固定 5 块，分别是大纲、核心概念与例题、老师强调的考点、易错点与存疑、作业与通知。
3. **生成交互讲解**：单文件 HTML，风格接近技术文档站（左侧导航，支持深浅色），内含 KaTeX 公式、自测题（作答进度存在浏览器本地）和可选的交互模型。出题密度按科目类型自动调整（理科 / 编程 / 写作研讨 / 人文）。同时生成一个所有课程的总目录页 `index.html`。
4. **同步 DeepTutor**：把总结和清洗稿写进科目资料文件夹，绑定到知识库后增量同步，等索引建完再检索一次，确认入库。DeepTutor 没开会自动启动；同步失败的会排队，下次运行时补上。

## 依赖

- Windows（脚本里有 PowerShell 和 Windows 路径的约定）
- 本地运行的 DeepTutor（REST API 默认在 `127.0.0.1:8001`），并且已配置向量模型
- DeepTutor 的 Python 环境（用来运行脚本；读取 .docx 需要 `python-docx`）

## 安装

```powershell
# Claude Code
git clone https://github.com/Eason0914/class-sum "$env:USERPROFILE\.claude\skills\class-sum"

# Antigravity：用目录联接共用同一份文件
New-Item -ItemType Junction -Path "$env:USERPROFILE\.gemini\config\skills\class-sum" -Target "$env:USERPROFILE\.claude\skills\class-sum"
```

然后复制配置并改成你自己的路径和科目：

```powershell
Copy-Item config\subjects.example.json config\subjects.json
```

`subjects.json` 里要填：
- `materials_root`：科目资料的根目录
- `html_root`：讲解 HTML 的存放目录
- `deeptutor`：DeepTutor 的安装位置、Python 路径和 API 地址
- `subjects`：每个科目的别名、文件夹、知识库名、授课语言和出题风格

## 使用

```
/class-sum [科目] [日期] <粘贴转写 或 .txt/.docx 路径>
```

科目和日期都可以省略：科目会自动判断，判断不准时会先问你；日期默认是今天。在 Antigravity 里说“用 class-sum 总结这节课”，再粘贴转写即可。

## 文件结构

```
SKILL.md                    agent 执行的完整步骤
config/subjects.example.json 配置示例（真实的 subjects.json 不进仓库）
glossary/<科目>.md           术语表：正确写法 ← 常见误转写，每次运行会自动追加
templates/lesson.html       单节课讲解模板
templates/index.html        总目录页模板
scripts/build_html.py       用 lesson.json 生成 HTML，并刷新总目录页
scripts/sync_kb.py          同步 DeepTutor（status / sync / create-kb / flush）
scripts/kb_search.py        入库后检索验证
```
