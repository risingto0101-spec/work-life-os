# AGENTS.md

给以后接手 Work-Life OS 的 AI 读。人类用户不用看这个文件。

## 硬规则：一个版本做完，必须打包

用户在 2026-12-01 明确要求：**每次开发完成一个版本，必须打包成压缩包交付，不能只留源码。** 打包之后要自己解压、自己跑一遍，确认能用，再把压缩包的绝对路径和体积告诉用户。

没打包就等于这个版本没交付。

## 这个目录是 V2.1 分支（当前主线）

`D:\AI开发源代码\WorkLifeOS` 是 V2.1，端口 **8810**。上级目录的 `D:\WorkLifeOS`（v0.7.1）和
`D:\WorkLifeOS\v2`（v2.0.1）是历史分支，只读参考，不要在上面继续开发。

- 数据在各自 `data\` 下，互不影响；迁移数据整份复制 `data` 文件夹。
- 构建产物 `web\`，打包产物 `dist\`。
- **色板只有一个来源**：`frontend/tailwind.config.js` + `frontend/src/index.css` 的 CSS 变量。
  页面里出现零散色值（`#xxxxxx`）就是 bug，改成令牌。
- **对比度闸门**：`node frontend/scripts/contrast-audit.mjs`，三档门槛（正文 14px+ 要 7、
  12–13px 要 5、11px 及以下 4.5），不过不许打包。
- **空间判定只有一处**：`backend/app/services/space_router.py`。词表加词就改那里，
  别把判定逻辑散到前端或提示词里。

## 这个目录是 V2 分支

`D://WorkLifeOS//v2` 是视觉升级版（v2.0.0），原版还在 `D://WorkLifeOS`（v0.7.0），两份都能跑。

- V2 默认端口 **8810**（原版 8800），配置在 `data\config.json`，别改回去，否则两份抢端口。
- 两份的 `data` 是各自独立的库，不要互相覆盖；要同步数据就整份复制 `data` 文件夹。
- V2 的构建产物在 `v2\web`，打包在 `v2\dist`，和原版互不影响。
- 改 V2 只改视觉相关的东西（令牌、组件类名、色值），功能逻辑跟着原版走；不要在 V2 里单独加功能。

## 打包产物是什么

`dist\WorkLifeOS-<版本>-portable.zip`

里面是自带 Python 3.8.10 运行时的便携版，启动方式是双击 `start.bat`。**包内没有 .exe**：这是 Win7 + 免安装 + 避免杀毒误报的取舍。用户口语说的「EXE 压缩包」，指的就是这个 zip。

2026-12-01 已就此征询过用户，用户明确选择「保持 start.bat，不做 .exe 启动器」。别自作主张加 exe。

## 每次打包的固定动作

1. **对齐版本号**（两处必须一致，漏一处就会出现界面显示旧版本）
   - `backend/app/main.py` 里的 `APP_VERSION` 和 `PHASE`
   - `scripts/package.py` 里的 `VERSION`
2. **构建前端**：`cd frontend && npm run build` → 产物落到 `web/`
3. **后端测试全绿**：`runtime\python\python.exe -m pytest backend/tests -q`
   - 基线：v0.7.0 是 `100 passed`。少一条都要先查，不许带着红测试打包。
4. **界面检查**：先起服务，再 `BASE_URL=http://127.0.0.1:8800 node frontend/scripts/check-overflow.mjs`
   - 8 个页面 × 390/1440 两个宽度，要求零溢出、零控制台报错。
5. **清干净暂存目录**：`dist\WorkLifeOS\` 是打包中间产物，打完必须删，别留在 dist 里让人困惑。
6. **打包**：`runtime\python\python.exe scripts\package.py`
7. **自己验一遍（不能跳）**：解压到临时目录（如 `D:\_pkg`），双击逻辑同 `start.bat`，确认
   - 能建库启动，接口返回正常
   - 建一条任务 → `POST /calendar/schedule-task` → 日历出块
   - 停服务，删临时目录
8. **清测试数据**：打包前把自己造的任务、日程、迁移批次从 `data\worklifeos.db` 清掉，别把脏数据塞进交付物。
9. **更新文档**：`docs\README.md` 的版本表、`README.md` 的说明、`docs\12_test-report-phaseN.md`。
10. **汇报**：给 zip 的绝对路径、体积、测试条数、验证结论。

## 已知的坑

- 建日程块必须走 `POST /calendar/schedule-task`。只在建任务时传 `planned_*` 不会生成日历块，测试会假通过。
- 删任务要连带软删它的日历事件。v0.7.0 修过一次，别退回去。
- 中文内容别用 bash heredoc 直接写，容易乱码。写成临时 `.py` 脚本再执行，用完删掉。
- `dist\WorkLifeOS\` 残留会让 zip 变小或变旧，打包前先确认它不存在。
- V2 改完视觉必须跑 `node frontend/scripts/contrast-audit.mjs`，它会把不达标的色值、字号、文本一起打出来；只要有一条 ≤4.5（大字 ≤3），就不许打包。

## 版本记录

| 版本 | 打包文件 | 体积 |
|------|----------|------|
| v0.6.0 | `dist\WorkLifeOS-0.6.0-portable.zip` | 21.5 MB |
| v0.7.0 | `dist\WorkLifeOS-0.7.0-portable.zip` | 23.2 MB |
| v2.0.0（V2 分支） | `dist\WorkLifeOS-2.0.0-portable.zip` | 24.1 MB |
| v2.0.1（V2 分支） | `dist\WorkLifeOS-2.0.1-portable.zip` | 24.1 MB |
| v2.1.0（V2.1 主线） | `dist\WorkLifeOS-2.1.0-portable.zip` | 25.0 MB |

新版本打完，往这张表加一行。
