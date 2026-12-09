# Phase 0 交付物 01｜系统架构、目录结构、运行环境与数据安全

---

## 1. 系统架构图

```
┌─────────────────────────────────────────────────────────────┐
│                    浏览器 (Chrome/Edge)                       │
│   http://127.0.0.1:8800  ·  桌面优先 + 手机响应式             │
└──────────────────────────┬──────────────────────────────────┘
                           │ HTTP / JSON
┌──────────────────────────▼──────────────────────────────────┐
│                前端 React SPA（静态文件）                      │
│  React 18 + TypeScript + Vite + Tailwind + shadcn/ui        │
│  React Router（页面路由） · TanStack Query（数据请求/缓存）     │
│  FullCalendar（日历视图） · Recharts（图表）                   │
└──────────────────────────┬──────────────────────────────────┘
                           │ /api/v1/*
┌──────────────────────────▼──────────────────────────────────┐
│              后端 FastAPI（uvicorn，本机 8800 端口）           │
│                                                              │
│  API 层（路由 + Pydantic 请求/响应校验 + 统一错误处理）         │
│  ├── Domains   ├── Tasks      ├── Projects    ├── Calendar   │
│  ├── Reviews   ├── Insights   ├── AI          ├── Settings   │
│  └── Backup                                                 │
│                                                              │
│  业务服务层（Service）                                        │
│  TaskService · CalendarService · ProjectService              │
│  ReviewService · AnalyticsService · BackupService            │
│  AIService ──→ 模型适配器（OpenAI-compatible）                │
│                 │  ← 只读受控接口取数，产出 ai_suggestions     │
│                 ▼                                            │
│            用户配置的 AI API（DeepSeek 等，可换）              │
└──────────────────────────┬──────────────────────────────────┘
                           │ SQLAlchemy 2.0
┌──────────────────────────▼──────────────────────────────────┐
│  SQLite（WAL 模式，单文件）                                   │
│  D:\WorkLifeOS\data\worklifeos.db                                  │
│  Alembic 迁移管理表结构变更                                    │
└─────────────────────────────────────────────────────────────┘
```

关键架构决策与理由：

| 决策 | 理由 |
|------|------|
| 前端构建产物由 FastAPI 静态托管，单端口 8800 | 只需启动一个进程，双击脚本即用，无跨域问题 |
| 后端绑定 127.0.0.1 | 首期仅本机访问，安全性最高；局域网访问后期显式开关 |
| AI Service 独立模块 + 适配器模式 | 换模型供应商只改配置不改业务代码；AI 挂掉不影响其他 Service |
| AI 不直接读写数据库 | AI 取数走后端受控只读接口；写操作必须经 ai_suggestions → 用户确认 |
| SQLite WAL 模式 | 单人本地使用性能足够；备份 = 复制文件，最简单可靠 |

## 2. 项目目录结构

```
D:\WorkLifeOS\
├── start.bat                  # 一键启动（双击运行）
├── backup.bat                 # 一键备份（双击运行）
├── restore.bat                # 一键恢复（选择备份文件）
├── README.md                  # 安装与使用说明入口
├── docs\                      # Phase 0 设计文档 + 后续使用手册
│
├── backend\
│   ├── app\
│   │   ├── main.py            # FastAPI 入口 + 前端静态托管
│   │   ├── config.py          # 路径、端口等配置
│   │   ├── database.py        # SQLAlchemy 引擎/会话（WAL）
│   │   ├── models\            # SQLAlchemy ORM 模型（16 张表）
│   │   ├── schemas\           # Pydantic 请求/响应 schema
│   │   ├── api\               # 路由：domains, tasks, projects,
│   │   │                      #   calendar, reviews, insights,
│   │   │                      #   ai, settings, backup
│   │   ├── services\          # 业务逻辑（见架构图服务层）
│   │   ├── ai\                # AI 适配器 + prompt 模板 + schema 校验
│   │   └── utils\
│   ├── alembic\               # 数据库迁移脚本
│   ├── requirements.txt
│   └── tests\                 # pytest 测试
│
├── frontend\
│   ├── src\
│   │   ├── pages\             # 8 个一级页面（Dashboard 等）
│   │   ├── components\        # 通用组件（任务卡、时间轴、确认弹窗…）
│   │   ├── api\               # 后端 API 调用封装
│   │   ├── stores\            # 轻量全局状态
│   │   └── styles\
│   ├── package.json
│   └── vite.config.ts
│
├── data\                      # 全部用户数据（备份时整体复制）
│   ├── worklifeos.db              # SQLite 主库
│   ├── settings.json          # AI Key 等后端配置（Key 不进前端）
│   └── backups\               # 自动备份归档（带时间戳）
│
└── scripts\                   # 维护脚本（建索引、清理日志等）
```

> 开发期间我使用 `frontend`/`backend` 分离开发；交付给你的只有 `D:\WorkLifeOS` 这一个文件夹，日常你只需要碰 3 个 bat 文件。

## 3. Windows 运行环境与一键启动方案

### 环境要求

- Windows 10/11（64 位）
- Python 3.11+（启动脚本自动检测，没有则给出官方下载链接引导，只需安装一次）
- Node.js 仅**开发期**需要（构建前端）；交付给你的日常使用不需要 Node
- 浏览器：Edge / Chrome

### start.bat 启动流程（双击即可）

```
1. 检测 Python → 无则提示安装并暂停
2. 首次运行：创建虚拟环境 venv\，pip 安装 backend\requirements.txt（国内镜像加速）
   非首次：跳过（秒级）
3. 前端构建产物不存在时：使用仓库内已构建好的 dist\（你不需要装 Node）
4. 数据库不存在：自动初始化 + 写入默认领域/规则/作息初始值
5. 启动 uvicorn（127.0.0.1:8800）
6. 自动打开浏览器 http://127.0.0.1:8800
7. 关闭窗口即退出服务（数据已实时落库，无丢失风险）
```

- 端口 8800 可在 `config` 中修改；被占用时自动换 8801 并提示。
- 后续升级：新版本代码替换 backend/frontend 后，脚本自动执行 Alembic 迁移，数据无损。

## 4. 隐私与安全方案

| 项目 | 方案 |
|------|------|
| API Key | 只存 `data\settings.json`（后端读取）；任何 API 响应不回传 Key；前端设置页只能"已配置/未配置"状态 + 修改输入框，不回显明文 |
| AI 发送数据范围 | 每次调用只携带该功能所需最小上下文（如每日规划：今日任务+日程+规则），请求前在界面明示"将发送哪些数据"，设置页可全局关闭 AI |
| 日志 | 不记录 API Key、任务正文等敏感内容，只记录事件类型与错误码 |
| 本地访问 | 默认仅 127.0.0.1；局域网模式为后期显式开关 + 访问令牌，绝不直接暴露公网 |
| 删除保护 | 删除项目/领域等批量操作二次确认，且采用软删除（保留历史复盘数据） |

## 5. 备份、恢复与导出方案

| 操作 | 方式 | 说明 |
|------|------|------|
| 一键备份 | 双击 `backup.bat` 或设置页"立即备份" | 停写 1 秒 → 复制 worklifeos.db + settings.json 到 `data\backups\backup_20261130_0830\`，保留最近 30 份，自动清理更早的 |
| 一键恢复 | 双击 `restore.bat` 选择备份目录 | 覆盖前先把当前库再备份一份（防恢复失败） |
| 数据导出 | 设置页 → 导出 | 全量数据导出为单个 JSON（含所有表），可读、可迁移 |
| 数据导入 | 设置页 → 导入 | 校验 JSON 结构后导入，失败不落库 |
| 存储位置 | 数据集中在 `D:\WorkLifeOS\data\` | 换电脑 = 复制整个 data 文件夹 |
