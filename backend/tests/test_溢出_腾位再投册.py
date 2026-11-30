"""夹具册 4 · 腾位再投册。

覆盖（正例闭环）：
- 灌满第四拒留证后，出队腾出一个名额，再投必须成功；
- 出队走 FIFO，廊回执改已出队，队长先降后升回硬上限；
- 空队出队失败闭；出队只动本进程。
"""

import os
import tempfile
import unittest

os.environ.setdefault("数据目录", tempfile.mkdtemp(prefix="reapbay-of-freed-"))

from app import seed  # noqa: E402
from app.db import 连接  # noqa: E402
from app.modules import 信号队列溢出 as 溢  # noqa: E402
from app.modules import 进程信号收尸 as 收  # noqa: E402


class 腾位再投册(unittest.TestCase):
    def setUp(self):
        seed.初始化库()
        c = 连接()
        收.演示复位(c)
        收.登记进程(c, "304", "腾工", "1")
        c.close()

    def test_灌满拒后出队腾位再投成功(self):
        c = 连接()
        令s = [溢.同票投递(c, "304", "SIGTERM")["令号"] for _ in range(3)]
        with self.assertRaises(溢.溢出异常):
            溢.同票投递(c, "304", "SIGTERM")
        # 腾一个名额
        出 = 溢.出队(c, "304")
        self.assertEqual(出["令号"], 令s[0])  # FIFO 队头
        self.assertEqual(出["队长"], 2)
        # 队头廊态改已出队
        态 = c.execute("SELECT 状态 FROM 信号廊 WHERE 令号=?", (令s[0],)).fetchone()["状态"]
        self.assertEqual(态, "已出队")
        # 再投必须成功
        r = 溢.同票投递(c, "304", "SIGTERM")
        self.assertTrue(r["ok"])
        self.assertEqual(r["状态"], "已投递")
        self.assertEqual(r["队长"], 3)
        self.assertEqual(溢._队长(c, "304"), 3)
        self.assertEqual(溢.队列核证(c)["核对位"], "一致")
        c.close()

    def test_空队出队失败闭(self):
        c = 连接()
        with self.assertRaises(溢.溢出异常) as cm:
            溢.出队(c, "304")
        self.assertEqual(cm.exception.错码, "无队可出")
        self.assertEqual(溢._队长(c, "304"), 0)
        c.close()

    def test_逐条出队至空_全程不越硬上限(self):
        c = 连接()
        for _ in range(3):
            溢.同票投递(c, "304", "SIGUSR1")
        for 余 in (2, 1, 0):
            r = 溢.出队(c, "304")
            self.assertEqual(r["队长"], 余)
        with self.assertRaises(溢.溢出异常):
            溢.出队(c, "304")
        核 = 溢.队列核证(c)
        self.assertEqual(核["总队长"], 0)
        self.assertEqual(核["核对位"], "一致")
        c.close()


if __name__ == "__main__":
    unittest.main()
