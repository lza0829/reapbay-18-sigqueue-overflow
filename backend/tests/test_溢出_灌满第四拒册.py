"""夹具册 3 · 灌满第四拒册。

覆盖（正例核心断言）：
- 硬上限三人灌满后第四条失败且留溢出证，成功令不增；
- 失败令经 HTTP 层仍带错码=队列已满、原因码与页上溢出态同向；
- 队列核证含硬上限，且第四拒后核对位仍一致。
"""

import os
import tempfile
import unittest

from fastapi import HTTPException

os.environ.setdefault("数据目录", tempfile.mkdtemp(prefix="reapbay-of-four-"))

from app import seed  # noqa: E402
from app.db import 连接  # noqa: E402
from app.modules import 信号队列溢出 as 溢  # noqa: E402
from app.modules import 进程信号收尸 as 收  # noqa: E402
from app.routers.核心 import 投递, 信号入  # noqa: E402


class 灌满第四拒册(unittest.TestCase):
    def setUp(self):
        seed.初始化库()
        c = 连接()
        收.演示复位(c)
        收.登记进程(c, "303", "满工", "1")
        c.close()

    def test_三条灌满第四条拒且留证_成功令不增(self):
        c = 连接()
        成功 = [溢.同票投递(c, "303", "SIGTERM") for _ in range(3)]
        self.assertEqual(len(成功), 3)
        self.assertEqual(溢._队长(c, "303"), 3)
        with self.assertRaises(溢.溢出异常):
            溢.同票投递(c, "303", "SIGTERM")
        # 成功令不增（仍 3），溢出拒令 +1
        self.assertEqual(
            c.execute(
                "SELECT COUNT(*) n FROM 信号廊 WHERE 状态 IN ('已投递','已出队')"
            ).fetchone()["n"],
            3,
        )
        self.assertEqual(
            c.execute("SELECT COUNT(*) n FROM 信号廊 WHERE 状态='溢出拒'").fetchone()["n"], 1
        )
        self.assertEqual(c.execute("SELECT COUNT(*) n FROM 冻结戳").fetchone()["n"], 1)
        self.assertEqual(溢._队长(c, "303"), 3)
        c.close()

    def test_HTTP失败令带错码与原因码_与页溢出态同向(self):
        c = 连接()
        for _ in range(3):
            溢.同票投递(c, "303", "SIGTERM")
        # 直接驱动路由函数，验证经 HTTP 层的结构化错误（不引额外依赖）
        with self.assertRaises(HTTPException) as cm:
            投递(信号入(目标进程号="303", 信号名="SIGTERM"))
        self.assertEqual(cm.exception.status_code, 409)
        d = cm.exception.detail
        self.assertEqual(d["错码"], "队列已满")
        self.assertIn(d["原因码"], (溢.原因码满员, 溢.原因码冻结))
        self.assertTrue(d["令号"])
        # 页上溢出态（列水位）与原因码同向
        行 = next(x for x in 溢.列水位(c) if x["进程号"] == "303")
        self.assertEqual(行["溢出态"], d["原因码"])
        self.assertTrue(行["冻结灯"])
        self.assertFalse(行["成功灯"])
        c.close()

    def test_核证含硬上限_第四拒后核对位一致(self):
        c = 连接()
        for _ in range(3):
            溢.同票投递(c, "303", "SIGTERM")
        with self.assertRaises(溢.溢出异常):
            溢.同票投递(c, "303", "SIGTERM")
        核 = 溢.队列核证(c)
        self.assertEqual(核["硬上限"], 3)
        self.assertEqual(核["总队长"], 3)
        self.assertEqual(核["冻结灯"], True)
        self.assertEqual(核["核对位"], "一致")
        self.assertEqual(核["溢出差异"], [])
        c.close()


if __name__ == "__main__":
    unittest.main()
