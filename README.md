# cnki-paper-hunter

一个面向 **Google Antigravity** 的知网文献调研 Skill：**AI 自主初筛 → 外部真实 Chrome CDP（`9223`）后台无感下载真 PDF（精确标题匹配 + `download` 事件硬校验）→ 全文/核心章节精读核验 → 淘汰不合适的，只把真正合适的交付给你。**

> **设计原则**：不让非专业用户看标题盲选、不用内置 WebView 撞 `来源应用不正确(01)`、不把 HTML 试读截断页当全文、不编造、不绕过真实验证码或付费墙。

---

## 为什么改用外部 Chrome + CDP（而不是内置浏览器）？

- 宿主内置 WebView 会拦截 `window.open`，导致 `bar.cnki.net` 报 **`来源应用不正确(01)`**。
- 知网 HTML 阅读器（`reader/xml?...&loginType=trialRead`）顶栏目录完整，但正文常在 1.2 节处被截断并提示滑动验证。
- 独立启动的外部桌面 Chrome（端口 **`9223`**，避开日常 Chrome 占用的 `9222`）+ Playwright `connect_over_cdp` 可**后台无感、不抢焦点、不动鼠标**复用校园网/机构认证，实测约 1 秒捕获 `docdown.cnki.net` 真实 `DOWNLOAD_EVENT` 并落盘完整真 PDF。

---

## 目录结构

```text
cnki-paper-hunter/
├── SKILL.md                     # Skill 核心工作流与实测避坑规范
├── README.md                    # 本说明文件
└── scripts/
    ├── setup_cnki_mcp.ps1       # Windows 一键安装并配置 cnki-mcp-server
    ├── start_chrome_cnki.ps1    # 启动独立桌面 Chrome CDP（默认端口 9223）
    ├── download_cnki_cdp.py     # 精确标题匹配 + 无误报验证码检测 + 事件硬校验下载真 PDF
    └── validate_pdf.py          # PDF 校验（%PDF- 文件头/大小）与安全重命名搬运
```

---

## 前置准备

### 1. 安装并挂载 `cnki-mcp-server`

**Windows 一键脚本（推荐）：**

```powershell
powershell -ExecutionPolicy Bypass -File ".\scripts\setup_cnki_mcp.ps1"
```

**手动方式（Windows / macOS / Linux 通用）：**

```bash
pip install cnki-mcp-server
python -m playwright install chromium
```

在 Antigravity 的 `mcp_config.json` 中合并新增 `cnki` 节点（保留已有其他 MCP 服务）：

```json
{
  "mcpServers": {
    "cnki": {
      "command": "<Python完整绝对路径>",
      "args": ["-m", "cnki_mcp"],
      "env": {
        "NO_PROXY": "cnki.net,*.cnki.net"
      }
    }
  }
}
```

### 2. 启动外部 Chrome CDP（Windows）

```powershell
powershell -ExecutionPolicy Bypass -File ".\scripts\start_chrome_cnki.ps1" -Port 9223 -UserDataDir "D:\ChromeCNKI" -DownloadDir "E:\毕业论文参考文献"
```

- 通过 `Invoke-CimMethod Win32_Process.Create` 启动，避免命令结束时子进程被 Job Object 杀掉。
- 启动前自动预写 `Default\Preferences`（静默下载、禁用内置 PDF 预览）。
- 可单独测试下载单篇真 PDF：

```powershell
python ".\scripts\download_cnki_cdp.py" --title "基于虾螯的仿生多胞薄壁管耐撞性分析及优化" --dest-dir "E:\毕业论文参考文献" --port 9223
```

---

## 安装此 Skill（二选一）

### 方式一：全局安装（推荐，所有对话和项目通用）

- **Windows（PowerShell）**
  ```powershell
  mkdir -Force "$env:USERPROFILE\.gemini\config\skills"
  Copy-Item -Recurse -Force ".\cnki-paper-hunter" "$env:USERPROFILE\.gemini\config\skills\cnki-paper-hunter"
  ```
- **macOS / Linux**
  ```bash
  mkdir -p ~/.gemini/config/skills
  cp -r ./cnki-paper-hunter ~/.gemini/config/skills/cnki-paper-hunter
  ```

最终路径：`%USERPROFILE%\.gemini\config\skills\cnki-paper-hunter\SKILL.md`（macOS/Linux 为 `~/.gemini/config/skills/cnki-paper-hunter/SKILL.md`）。

### 方式二：项目安装（仅对当前项目生效，适合团队随仓库共享）

- **Windows（PowerShell）**
  ```powershell
  mkdir -Force ".\.agents\skills"
  Copy-Item -Recurse -Force "<下载路径>\cnki-paper-hunter" ".\.agents\skills\cnki-paper-hunter"
  ```
- **macOS / Linux**
  ```bash
  mkdir -p .agents/skills
  cp -r <下载路径>/cnki-paper-hunter .agents/skills/cnki-paper-hunter
  ```

最终路径：`<你的项目根目录>/.agents/skills/cnki-paper-hunter/SKILL.md`（同名时优先级：**项目安装 > 全局安装**）。

---

## 实测避坑速查表

| 坑点 | 原因 | 本 Skill 的解决方案 |
| :--- | :--- | :--- |
| `9222` 端口 `/json/version` 404 | 日常 Chrome 可能已占用 | 改用独立端口 **`9223`** + 独立目录 `D:\ChromeCNKI` |
| `bar.cnki.net` 报 `来源应用不正确(01)` | 内置 WebView 拦截 `window.open` 或直接 `goto` 直链 | 外部 Chrome + `expect_page()` 从检索页点击进入 |
| 搜到隐藏登录框 `#oauth1-name` | 用了 `input[placeholder*='输入']` | 改用 `#txt_search:visible, input.search-input:visible` |
| 误下同团队姊妹篇 | 盲点搜索结果首条 | 在 `table.result-table-list td.name a.fz14` 中去标点/空格**精确匹配标题** |
| 学位论文找不到 PDF 按钮 | 硕博页「PDF下载」的 `id` 也叫 `cajDown` | 用 `#pdfDown:visible, a[href*='bar.cnki.net']:has-text('PDF下载'):visible` |
| 100% 误报验证码 | 知网预渲染 `.tencent-captcha-dy__content`（`y=-1000000`, 父元素 `opacity:0`） | 检查宽高≥180×120、在视口内、且向上遍历父元素全部可见 |
| 未登录 / 非校园网 | 无法自动识别学校权限，跳转 `login.cnki.net` / `fsso.cnki.net` / 登录弹窗 | 返回 `login_required` 并保留 Chrome 窗口，暂停请用户自己登录，完成后回复「已登录，继续」 |
| 误判下载成功 / 假 PDF | 只扫目录变化或存下 HTML 报错页 | 强制捕获 `download` 事件 + `dl.save_as()` + 校验 `>10KB`、`%PDF-`、`%%EOF` |
| HTML 阅读器截断 | `trialRead` 在 1.2 节后提示滑动验证 | 优先下载真实 PDF，不把试读页当全文 |

---

## 使用示例

```text
请使用 cnki-paper-hunter 帮我找适合我毕业论文的知网文献，后台下载真 PDF 并读完筛选后，只把真正合适的给我。
课题名称：仿生金属多胞薄壁结构的吸能特性仿真分析
适合专业：车辆工程
目标和方法：利用有限元仿真软件，对比传统与仿生薄壁管的吸能特性，分析冲击速度和壁厚的影响。
PDF 保存文件夹：E:\毕业论文参考文献
```
