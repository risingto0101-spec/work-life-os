# -*- coding: utf-8 -*-
"""测试环境：把数据目录指向临时目录，避免污染真实数据。"""
import os
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BACKEND = HERE.parent
TMP_DATA = HERE / ".tmpdata"

if TMP_DATA.exists():
    shutil.rmtree(str(TMP_DATA))
TMP_DATA.mkdir(parents=True)

os.environ["WLO_DATA_DIR"] = str(TMP_DATA)

sys.path.insert(0, str(BACKEND))
