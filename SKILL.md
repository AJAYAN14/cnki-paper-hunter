---
name: cnki-paper-hunter
description: >-
  End-to-end Chinese literature research workflow for CNKI (知网): collects
  topic details, searches and autonomously triages abstracts with
  cnki-mcp-server, downloads real full-text PDFs in the background via an
  external desktop Chrome CDP session (port 9223) with exact title matching,
  non-false-positive captcha detection, and strict download-event + %PDF-/%%EOF
  validation (avoiding built-in WebView referer error 01 and truncated HTML
  trial-read pages), reads full papers to verify relevance honestly, filters
  out unsuitable papers, and delivers only verified suitable papers with a
  literature_index.md ledger and GB/T 7714-2015 citations.
---

# CNKI Paper Hunter（知网查文献 · 外部 Chrome CDP 下载真 PDF · 全文核验）

核心原则：**不要把“看标题猜哪篇好”甩给用户，不要用内置 WebView 撞 `来源应用不正确(01)`，不要把 HTML 试读页当全文。**
默认流程：**AI 自主检索与摘要初筛 → 外部真实 Chrome + CDP（`9223`）后台无感下载真 PDF（事件硬校验）→ 通读/核心章节精读核验 → 淘汰不合适的，只把真正合适的交付给用户。**

**不要跳步，不要编造文献信息，不要绕过真实验证码或付费墙。**

---

## Step 0: 前置环境检查

1. 确认 `cnki` MCP 工具已挂载可用（至少能看到 `search_cnki`、`get_paper_detail`、`format_citation`）。
2. 若 `cnki` MCP 不可用或报错：明确停下并提示排查 `scripts/setup_cnki_mcp.ps1` 与 `NO_PROXY=cnki.net,*.cnki.net`。
3. 禁止凭记忆编造论文标题、作者、引用数、摘要、公式、数据或链接。

---

## Step 1: 信息采集（极简门禁）

在调用 `search_cnki` 之前，确保**课题信息完整**：

- **必填项**：课题名称、核心关键词、专业/应用场景、研究方法或目标（如仿真软件、关键变量、对比对象）。若用户只给了模糊方向，先一次性问清再开搜。
- **可选项（有智能默认）**：
  - **保存文件夹**：默认按课题简称建在工作区或 `E:\论文文献_<课题简称>` 并告知用户；
  - **文献偏好**：默认高被引核心期刊 + 对口硕博学位论文；
  - **下载/核验数量**：默认由 AI 自主挑选最相关的 **Top 5～8 篇**进入下载与核验（除非用户明确说“先列清单我来挑”）。

---

## Step 2: 知网检索与摘要初筛（`cnki-mcp-server`）

1. 拆解 **2～3 组互补关键词**，**串行**调用 `search_cnki`（先查 `sort="被引"`，必要时补查 `sort="发表时间"`），避免并发冲突。
2. 按标题去重，挑出最相关的 **6～12 篇**，逐篇调用 `get_paper_detail` 获取**中文摘要、关键词、作者机构、年份、卷期页码、DOI、被引与下载量**。
3. 若空结果或跑偏，放宽/替换同义词重搜最多 **2 轮**；仍无好结果则汇报尝试过的关键词并请用户补充术语。
4. AI 自主按相关性、质量与被引选出 **Top 5～8 篇**进入 Step 3 下载。

---

## Step 3: 外部真实 Chrome + CDP 后台无感下载真 PDF（核心）

**不要使用内置 WebView (`browser` subagent) 下载知网 PDF！** 内置浏览器拦截 `window.open` 会导致 `bar.cnki.net` 报 `来源应用不正确(01)`。

### 3.1 启动独立外部 Chrome（端口 `9223`）
运行配套脚本（默认复用 `D:\ChromeCNKI` 里的校园网/机构认证，不抢前台焦点、不动鼠标）：

```powershell
powershell -ExecutionPolicy Bypass -File "scripts\start_chrome_cnki.ps1" -Port 9223 -UserDataDir "D:\ChromeCNKI" -DownloadDir "<目标PDF目录>"
```

关键避坑规则：
- **不要默认用 `9222`**（日常 Chrome 可能已占用且 `/json/version` 返回 404），改用 **`9223`**。
- 必须用 `Invoke-CimMethod Win32_Process.Create` 启动（脚本已内置），防止终端结束时 Chrome 被 Job Object 杀掉。
- 连接 CDP 前必须设置 **`NO_PROXY=127.0.0.1,localhost`**，防止本地调试端口被代理劫持。
- 首次启动前预写 `Default\Preferences`（`prompt_for_download: false`、`always_open_pdf_externally: true`、`default_directory`）。

### 3.2 严格下载与事件硬校验（优先调用 `scripts/download_cnki_cdp.py`）

```powershell
python "scripts\download_cnki_cdp.py" --title "<完整精确标题>" --dest-dir "<目标PDF目录>" --port 9223 --filename "年份_第一作者_短标题.pdf"
```

该脚本已固化以下 **全部实测必过规则**：
1. **搜索框选择器**：必须用 `#txt_search:visible, input.search-input:visible`（切勿用 `input[placeholder*='输入']`，会误中隐藏登录框 `#oauth1-name`）。
2. **精确标题匹配（禁止盲点首条）**：在 `table.result-table-list td.name a.fz14` 中去标点/空格后做精确匹配。知网默认排序常把同团队姊妹篇排在首位。
3. **保留完整 `Referer`**：用 `context.expect_page()` 从检索页点击进入详情页，再点下载按钮；**禁止直接 `goto` `bar.cnki.net` 直链**。
4. **PDF 按钮选择器（兼容期刊 + 硕博）**：
   `#pdfDown:visible, a[href*='bar.cnki.net']:has-text('PDF下载'):visible`
   （**关键坑**：硕博学位论文页「PDF下载」按钮的 `id` 居然也叫 `cajDown`，只查 `#pdfDown` 会漏掉所有学位论文！）
5. **硬性下载成功判定**：必须同时给 `work`、`detail` 和 `context.on("page")` 挂载 `download` 监听，**亲眼捕获 Playwright 的 `download` 事件** → `dl.save_as()` → 校验：
   - 文件大小 **> 10 KB**；
   - 文件头 **`raw.startswith(b"%PDF-")`**；
   - 尾部 2048 字节包含 **`b"%%EOF"`**。
   - **禁止**仅靠扫描目录变化猜测下载成功！
6. **无误报验证码检测**：
   - 知网每页预渲染 `.tencent-captcha-dy__content`（坐标 `y = -1000000` 且父元素 `opacity: 0`）。
   - 只有 `verify/home` in URL、`安全验证` in title，或 `.tencent-captcha-dy__content` / `.verify-wrap` **宽高 ≥ 180×120、在视口内、且向上遍历所有父元素均可见（无 `display:none`/`visibility:hidden`/`opacity:0`）** 时才判定为真实验证码。
   - 遇到真实验证码时**立即暂停**（保留 Chrome 窗口），提示用户在桌面 Chrome 手动完成，完成后告诉 AI 继续，**绝不尝试绕过**。
7. **未登录 / 非校园网检测（必须暂停等待用户）**：
   - 若用户未使用校园网、没有自动识别学校机构账号，或脚本返回 **`"reason": "login_required"`**（例如跳转 `login.cnki.net` / `fsso.cnki.net` / `CARSI` / 校外访问 / 弹出登录框要求输入学校账号）：
   - **立即暂停下载流程并保留打开的 Chrome 窗口**（不要关闭标签页）。
   - 明确提示用户：
     > 检测到你当前未登录知网学校账号（或未连接校园网/VPN），暂时无法下载 PDF 全文。请你先在打开的 Chrome 窗口里自己输入学校账号信息完成登录（或连上校园网/VPN），**登录完成后回来告诉我“已登录，继续”**，我就接着帮你下载剩余文献。
   - **绝不向用户索要账号密码，绝不尝试代填或绕过登录/付费墙**；等用户回复已登录后，从断点继续下载。
8. **不要依赖 HTML 阅读器试读页**：
   - `kns.cnki.net/reader/xml?...&loginType=trialRead` 顶栏目录完整，但**正文常在 1.2 节被截断**（提示滑动验证），务必优先下载真实 PDF。

---

## Step 4: 全文精读与适用度核验

对每一篇成功落盘且校验 `valid_pdf=True` 的真 PDF 进行阅读核验：

- **短篇期刊论文（≤ 15 页）**：完整读取全文文字、关键表格、图注与结论。
- **长篇学位论文（> 15 页）**：逐篇独立阅读（或派子代理返回结构化笔记），避免多篇长文同时塞爆上下文；重点核查**目录、中英文摘要、方法/仿真建模与参数设置、核心结果对比、结论与展望**，需要看图时按页查看原图。
- **诚实标注规则（红线）**：
  - 读取深度必须严格写明：`已读PDF全文` / `已读PDF核心章节` / `仅摘要核验（附原因）`。
  - 引用具体位置时**同时标注 PDF 页码与论文页码**（如 `PDF 第 24 页 / 论文第 16 页`）。
  - 未标数字的曲线值只能写“约/估算”，不得编造精确小数。

---

## Step 5: 淘汰不合适的 + 只交付真正合适的 + 维护台账

1. **先汇报漏斗**：共检索去重 X 篇 → 摘要初筛 Y 篇 → 成功下载真 PDF 并核验 Z 篇 → 淘汰 W 篇（简述原因）→ 最终精选出 N 篇合适文献。
2. **只重点展开 `核心推荐` 与 `可作参考`**（每篇附：标题与本地 PDF 链接、作者/来源/年份、被引/下载、读取深度、评级与大白话理由、核心方法/参数/结论证据、可借鉴点与创新切入点、`GB/T 7714-2015` 引文）。
3. **在目标文件夹维护 `literature_index.md`**：记录全部已核验与已淘汰论文，避免下次重复查重下载。

---

## 绝对禁止事项

- 使用内置 WebView 硬下知网 PDF 撞 `来源应用不正确(01)`。
- 盲点搜索结果第 1 条而不做精确标题匹配。
- 不挂载 `download` 事件、不校验 `%PDF-` 和 `%%EOF` 就报告下载成功。
- 仅凭 HTML 试读页顶部目录或详情页摘要冒充“已读全文”。
- 只查 `[class*="captcha"]` 造成 100% 假验证码误报；或试图绕过真实验证码/付费墙。
- 静默覆盖用户目录里已有的同名文件。
