# cnki-paper-hunter

一个面向 **Google Antigravity** 的知网文献调研 Skill：从**需求确认 → 知网检索与摘要初筛 → 内置浏览器下载 PDF → 文件完整性校验 → 全文/核心章节精读 → 生成台账与 GB/T 7714-2015 引文**，形成完整闭环。

> **设计原则**：不盲下、不编造、不绕过验证码或付费墙；严格区分「仅摘要初筛」与「已读全文」；引用具体页码时同时标注 PDF 页码与论文页码。

---

## 工作流程

1. **需求采集（门禁）**：先确认课题方向/关键词与目标 PDF 保存文件夹，未确认前不开搜。
2. **知网检索与摘要初筛**：通过 `cnki-mcp-server` 多组关键词检索（`search_cnki`），拉取摘要与元数据（`get_paper_detail`）。
3. **候选清单确认**：输出推荐表格，由你拍板要下载哪几篇（避免盲下）。
4. **内置浏览器下载与校验**：调用 `/browser` 打开论文详情页点击 **PDF 下载**，将文件从浏览器沙盒下载目录搬运至你指定的文件夹，过滤非法字符重命名（`年份_第一作者_短标题.pdf`），并强制校验文件大小 > 10 KB 且文件头为 `%PDF-`。
5. **全文/核心章节精读核验**：短篇期刊论文通读全文；长篇硕博学位论文分层/逐篇精读，判定是否适合你的课题并给出证据。
6. **输出台账与引文**：在目标文件夹自动维护 `literature_index.md`（总览表、精读卡、适用度评级、可借鉴点/不足、`GB/T 7714-2015` 参考文献格式）。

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

### 1. 安装依赖与浏览器内核

在终端执行（Windows 推荐先运行 `where python`，macOS/Linux 用 `which python3`，记下绝对路径）：

```bash
pip install cnki-mcp-server
python -m playwright install chromium
```

### 2. 配置 `mcp_config.json`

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

安装完成后，在 Antigravity 对话中直接说明你的需求即可触发：

```text
使用 cnki-paper-hunter 帮我找几篇适合我毕业论文的文献，下载到 E:\论文参考文献，并逐篇读完判断合不合适。
课题名称：仿生金属多胞薄壁结构的吸能特性仿真分析
专业：车辆工程
```

或者直接说：

```text
帮我去知网查几篇关于“XX”的论文并下载到指定文件夹，然后读全文评估相关性。
```

---

## 内置边界情况处理

| 场景 | 处理方式 |
| :--- | :--- |
| 课题或保存目录未给全 | 先向用户一次性问清必填项，未确认前不开搜 |
| 目录不存在 / 标题含非法字符 | 自动创建目录，过滤 `\/:*?"<>|`，防重名覆盖 |
| 重复下载 | 扫描目标文件夹和 `literature_index.md`，有效 PDF 直接跳过 |
| 弹出验证码 / 人机校验 | 立即暂停，提示用户在可见浏览器中手动完成，**绝不尝试绕过** |
| 未登录学校账号 / 校外网络 | 提示开启校园网/VPN 或登录，未取得权限时标记为「仅摘要已读」 |
| 下载到假 PDF（HTML 报错页） | 校验文件大小 > 10 KB 且文件头为 `%PDF-`，否则判定失败并清理 |
| 仅提供 CAJ / 无 PDF | 明确标注「仅 CAJ / 无 PDF」，不伪造下载成功 |
| 检索结果为空或跑偏 | 自动放宽/替换关键词重搜最多 2 轮 |

---

## 安全与使用边界

- **关于学校权限**：下载 PDF 依赖用户本机当前网络/浏览器已有的校园网 IP 或账号权限，工具不会共享账号，也不绕过付费墙。
- **关于第三方 MCP**：`cnki-mcp-server` 在本地以当前用户权限运行，建议安装前核查开源仓库与来源。
- **关于 AI 阅读精度**：对曲线图中未标注的数字仅作估算说明，不会编造精确数值。
