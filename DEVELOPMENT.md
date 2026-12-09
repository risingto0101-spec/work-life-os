# 从源码运行

仓库里只有源码。`runtime/`（打包的 Python 运行时）、`web/`（前端构建产物）和 `dist/`（发行包）都不在版本库里，需要自己准备环境。

## 环境要求

| 依赖 | 版本 | 说明 |
|---|---|---|
| Python | 3.8+ | 后端依赖锁定在 Win7 可用的版本（FastAPI 0.110 / SQLAlchemy 2.0） |
| Node.js | 18+ | 仅前端构建需要 |

## 一、启动后端

```bash
cd backend
pip install -r requirements.txt
python run.py
```

启动后：

- 访问 `http://127.0.0.1:8800`
- 端口被占用会自动顺延（8800 → 8801 … 最多试 6 个）
- 首次启动在 `data/` 下自动创建 `worklifeos.db`
- 数据目录可用环境变量 `WLO_DATA_DIR` 改到别处

此时能打开页面但没有样式，因为 `web/` 还没构建。接着做第二步。

## 二、构建前端

```bash
cd frontend
npm install
npm run build
```

构建产物输出到 `../web`，由 FastAPI 直接托管——这是单端口部署的原因，浏览器只需要访问 8800。

## 三、前端开发模式（改界面时用）

```bash
cd frontend
npm run dev
```

打开 `http://127.0.0.1:5180`，Vite 会把 `/api` 代理到 `http://127.0.0.1:8800`。前后端各跑一个，改前端热更新，改后端重启 `run.py`。

## 四、跑测试

```bash
cd backend
pytest
```

测试会把数据目录指向 `tests/.tmpdata/`（见 `conftest.py`），不会碰你的真实数据。跑完可以整个删掉。

## 五、目录约定

```
data/            运行时数据（config.json + worklifeos.db），不入库
  config.json    端口、数据库地址、时区、是否开启登录
web/             前端构建产物，不入库
runtime/         打包的 Python 运行时，不入库
dist/            发行包，不入库
```

`data/config.json` 的字段：

```json
{
  "host": "127.0.0.1",
  "port": 8810,
  "database_url": "",
  "auth_enabled": false,
  "timezone": "Asia/Shanghai",
  "app_name": "Work-Life OS"
}
```

`database_url` 留空表示用 `data/worklifeos.db` 这个 SQLite 文件。

## 六、打包成发行版

`dist/WorkLifeOS-2.1.0-portable.zip` 是这样一个包：`runtime/python`（嵌入式 Python）+ `backend` + `web` + `data` 初始库 + `start.bat`。用户解压双击 `start.bat` 即可，不需要装任何东西。

打包脚本在 `scripts/package.py`，需要先准备好 `runtime/python` 和 `web/`。
