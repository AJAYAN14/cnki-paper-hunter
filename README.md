# cnki-paper-hunter

一个面向 **Google Antigravity** 的知网文献调研 Skill：**AI 自主优选 + HTML 在线精读优先（避开知网下载 `来源应用不正确(01)` 报错）+ PDF 兜底校验 + 淘汰不合适的，只把真正合适的文献交付给你。**

> **设计原则**：不让非专业用户看标题盲选、不死磕下载报错、不编造、不绕过验证码或付费墙；严格区分「已读 HTML/PDF 全文」与「仅摘要核验」。

---

## 工作流程

1. **信息采集（极简门禁）**：只需确认你的课题信息；PDF/台账保存文件夹为可选（未指定时默认按课题简称建目录）。
2. **知网检索与 AI 自主初筛**：通过 `cnki-mcp-server` 多组关键词检索（`search_cnki`），拉取摘要与元数据（`get_paper_detail`），由 AI 自主挑出 **Top 5～8 篇**（除非你主动要求“先列清单我来挑”）。
3. **内置浏览器核验全文（HTML 优先）**：
   - 先访问 `https://www.cnki.net/` 建立会话，降低 **`来源应用不正确(01)`** 报错率；
   - **第 1 顺位**：优先点 **「HTML 阅读」** 在线核验目录、方法、参数与结论（更快、无需下载大文件）；
   - **第 2 顺位**：无 HTML 时再尝试 **「PDF 下载」**，并用 `scripts/validate_pdf.py` 校验文件大小 > 10 KB 且文件头为 `%PDF-`；
   - **兜底**：遇 `来源应用不正确(01)` / 仅 CAJ / 无权限时明确标注原因，不死磕。
4. **淘汰筛选**：依据实际核验内容分为 `核心推荐` / `可作参考` / `不太合适（已淘汰）`。
5. **只交付合适文献 + 维护台账**：在对话里先汇报漏斗，再重点交付真正合适的文献（直达链接、核心证据、可借鉴点、`GB/T 7714-2015` 引文），同时把完整记录（含已淘汰原因）写入 `literature_index.md` 防止下次重复查。

---

## 目录结构

```text
cnki-paper-hunter/
├── SKILL.md                     # Skill 核心工作流与边界处理规范
├── README.md                    # 本说明文件
└── scripts/
    ├── setup_cnki_mcp.ps1       # Windows 一键安装并配置 cnki-mcp-server
    └── validate_pdf.py          # PDF 校验（%PDF- 文件头/大小）与安全重命名搬运
```

---

## 前置准备：安装并挂载 `cnki-mcp-server`

本 Skill 依赖开源 MCP 工具 [`cnki-mcp-server`](https://pypi.org/project/cnki-mcp-server/) 进行知网检索与摘要提取。

### 快捷方式（Windows 一键脚本）

```powershell
powershell -ExecutionPolicy Bypass -File ".\scripts\setup_cnki_mcp.ps1"
```

脚本会自动查找真实 Python 路径（避开 WindowsApps 占位程序）、安装 `cnki-mcp-server` 与 Chromium，并**安全合并** `cnki` 到 `%USERPROFILE%\.gemini\config\mcp_config.json`（保留原有服务且不打印密钥）。

### 手动方式（Windows / macOS / Linux 通用）

#### 1. 安装依赖与浏览器内核

在终端执行（Windows 推荐先运行 `where python`，macOS/Linux 用 `which python3`，记下绝对路径）：

```bash
pip install cnki-mcp-server
python -m playwright install chromium
```

#### 2. 配置 `mcp_config.json`

在 Antigravity 中打开 `mcp_config.json`（常见路径：`%USERPROFILE%\.gemini\config\mcp_config.json`，旧版在 `%USERPROFILE%\.gemini\antigravity\mcp_config.json`；macOS/Linux 在 `~/.gemini/config/mcp_config.json`）。

如果文件里已有其他 MCP 服务，**请保留原有配置，仅合并新增 `cnki` 节点**：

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

**常见避坑点：**
- **务必保留 `NO_PROXY`**：让知网走本地直连，避免代理 IP 被拦截；Playwright 不支持 `socks5h` 协议，开启全局代理时请避开。
- **使用绝对路径**：Windows JSON 中反斜杠需双写（如 `"D:\\Python312\\python.exe"`），避免命中 WindowsApps 占位 `python.exe`。
- **刷新生效**：保存后刷新 Antigravity 的 MCP 服务（或重启客户端），确认 `cnki` 已加载出 6 个工具：`search_cnki`、`get_paper_detail`、`find_best_match`、`format_citation`、`browse_journals`、`export_papers`。

---

## 安装此 Skill（二选一）

将本仓库下载或克隆到本地后，按你的使用范围选择**全局安装**或**项目安装**：

### 方式一：全局安装（推荐，所有对话和项目通用）

将整个 `cnki-paper-hunter` 文件夹复制到 Antigravity 的全局 Skills 目录：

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

最终路径应为：
- Windows：`%USERPROFILE%\.gemini\config\skills\cnki-paper-hunter\SKILL.md`
- macOS / Linux：`~/.gemini/config/skills/cnki-paper-hunter/SKILL.md`

### 方式二：项目安装（仅对当前项目生效，适合团队随仓库共享）

将整个 `cnki-paper-hunter` 文件夹放到你的**项目根目录**下的 `.agents/skills/` 中：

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

最终路径应为：
- `<你的项目根目录>/.agents/skills/cnki-paper-hunter/SKILL.md`

> **优先级说明**：当全局目录与项目目录存在同名 Skill 时，Antigravity 会优先加载**项目安装**的版本（Project > Global）。

---

## 使用示例

安装完成后，在 Antigravity 对话中直接说明你的课题即可触发（不再强制要求你先挑论文）：

```text
请使用 cnki-paper-hunter 帮我找适合我毕业论文的知网文献，自己读完筛选后把真正合适的给我。
课题名称：仿生金属多胞薄壁结构的吸能特性仿真分析
适合专业：车辆工程
目标和方法：利用有限元仿真软件，对比传统与仿生薄壁管的吸能特性，分析冲击速度和壁厚的影响。
```

---

## 内置边界情况处理

| 场景 | 处理方式 |
| :--- | :--- |
| 课题信息不完整 | 先向用户一次性问清课题方向与方法，未确认前不开搜 |
| PDF 下载提示 `来源应用不正确(01)` | 预热 `www.cnki.net` 首页会话 + 优先走「HTML 阅读」；仍报错重试 1 次后标为「仅摘要核验」 |
| 无 HTML 阅读按钮 | 回退尝试「PDF 下载」，用 `validate_pdf.py` 校验 `%PDF-` 文件头与大小 |
| 弹出验证码 / 人机校验 | 立即暂停，提示用户在可见浏览器中手动完成，**绝不尝试绕过** |
| 未登录学校账号 / 校外网络 | 提示开启校园网/VPN 或登录，未取得权限时标记为「仅摘要核验」 |
| 下载到假 PDF（HTML 报错页） | 校验文件大小 > 10 KB 且文件头为 `%PDF-`，否则判定失败并清理 |
| 仅提供 CAJ / 无 HTML 与 PDF | 明确标注「仅 CAJ / 无 HTML 与 PDF」，不伪造已读全文 |
| 检索结果为空或跑偏 | 自动放宽/替换关键词重搜最多 2 轮 |
| 重复核验 / 重复下载 | 检查目标目录与 `literature_index.md`，跳过已记录/已下载条目 |

---

## 安全与使用边界

- **关于学校权限**：HTML 阅读与 PDF 下载均依赖用户本机当前网络/浏览器已有的校园网 IP 或账号权限，工具不会共享账号，也不绕过付费墙。
- **关于第三方 MCP**：`cnki-mcp-server` 在本地以当前用户权限运行，建议安装前核查开源仓库与来源。
- **关于 AI 阅读精度**：对曲线图中未标注的数字仅作估算说明，不会编造精确数值。
