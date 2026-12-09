# -*- coding: utf-8 -*-
"""打包便携版：生成 dist/WorkLifeOS-<版本>-portable.zip

包含：自带 Python 运行时 + 后端 + 已构建前端 + 启动脚本 + 文档
不包含：你的数据(data/)、备份、开发依赖(node_modules)、测试缓存
"""
import os
import shutil
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VERSION = "2.1.0"
DIST = os.path.join(ROOT, "dist")
STAGE = os.path.join(DIST, "WorkLifeOS")

INCLUDE_FILES = ["start.bat", "backup.bat", "restore.bat", "README.md", "AGENTS.md"]
INCLUDE_DIRS = [
    ("backend/app", "backend/app"),
    ("backend/alembic", "backend/alembic"),
    ("backend/alembic.ini", "backend/alembic.ini"),
    ("backend/run.py", "backend/run.py"),
    ("backend/requirements.txt", "backend/requirements.txt"),
    ("web", "web"),
    ("runtime/python", "runtime/python"),
    ("scripts", "scripts"),
    ("docs", "docs"),
]

SKIP_DIRS = {"__pycache__", ".pytest_cache", ".mypy_cache", "node_modules", ".tmpdata"}
SKIP_FILES = {"_gen_bats.py", "_gen_envcheck.py", "env-check-result.txt"}


def ignore(directory, names):
    return [n for n in names if n in SKIP_DIRS]


def copy_tree(src, dst):
    shutil.copytree(
        src,
        dst,
        ignore=ignore,
        dirs_exist_ok=False,
    )


def main():
    if os.path.exists(STAGE):
        shutil.rmtree(STAGE)
    os.makedirs(STAGE)

    for name in INCLUDE_FILES:
        src = os.path.join(ROOT, name)
        if os.path.exists(src):
            shutil.copy2(src, os.path.join(STAGE, name))

    for rel_src, rel_dst in INCLUDE_DIRS:
        src = os.path.join(ROOT, rel_src)
        dst = os.path.join(STAGE, rel_dst)
        if not os.path.exists(src):
            print("[跳过] 缺少", rel_src)
            continue
        if os.path.isdir(src):
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            copy_tree(src, dst)
        else:
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(src, dst)

    # scripts 里清理生成器脚本
    scripts_dir = os.path.join(STAGE, "scripts")
    if os.path.isdir(scripts_dir):
        for name in list(os.listdir(scripts_dir)):
            if name in SKIP_FILES:
                os.remove(os.path.join(scripts_dir, name))

    # 空数据目录（首次启动自动建库，不打包你自己的数据）
    data_dir = os.path.join(STAGE, "data")
    os.makedirs(data_dir, exist_ok=True)
    with open(os.path.join(data_dir, "PUT-YOUR-DATA-HERE.txt"), "w", encoding="utf-8") as f:
        f.write("此目录用于存放 Work-Life OS 的数据。\n首次启动会自动创建 worklifeos.db。\n迁移时把旧电脑的 data 文件夹整体复制过来即可。\n")

    # 带上默认端口配置：V2 与原版并存时用 8810，避免抢 8800。
    src_cfg = os.path.join(ROOT, "data", "config.json")
    if os.path.exists(src_cfg):
        shutil.copy2(src_cfg, os.path.join(data_dir, "config.json"))

    # 带上默认端口配置：V2 与原版并存时用 8810，避免抢 8800。
    src_cfg = os.path.join(ROOT, "data", "config.json")
    if os.path.exists(src_cfg):
        shutil.copy2(src_cfg, os.path.join(data_dir, "config.json"))

    zip_path = os.path.join(DIST, "WorkLifeOS-%s-portable.zip" % VERSION)
    if os.path.exists(zip_path):
        os.remove(zip_path)

    count = 0
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for root, dirs, files in os.walk(STAGE):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
            for name in files:
                full = os.path.join(root, name)
                arc = os.path.relpath(full, STAGE)
                zf.write(full, os.path.join("WorkLifeOS", arc))
                count += 1

    size = os.path.getsize(zip_path) / 1024 / 1024
    print("打包完成: %s" % zip_path)
    print("文件数: %d  大小: %.1f MB" % (count, size))
    return 0


if __name__ == "__main__":
    sys.exit(main())
