"""夹具册 6 · 邻进程水位串用拒册（跨进程隔离）。

覆盖：
- A 灌满甚至冻结，B 的队长纹丝不动，B 仍可正常投到自己的硬上限；
- A 的冻结戳/溢出态不外溢到 B（蓝灯按进程分区）；
- 撕 A 的戳不影响 B；出队 A 不动 B；
- 两进程各自计数，总队长 = 两进程之和，互不串水位。
"""

import os
import tempfile
import unittest

os.environ.setdefault("数据目录", tempfile.mkdtemp(prefix="reapbay-of-iso-"))

from app import seed  # noqa: E402
from app.db import 连接  # noqa: E402
from app.modules import 信号队列溢出 as 溢  # noqa: E402
from app.modules import 进程信号收尸 as 收  # noqa: E402


class 邻进程水位隔离册(unittest.TestCase):
    def setUp(self):
        seed.初始化库()
        c = 连接()
        收.演示复位(c)
        收.登记进程(c, "401", "邻甲", "1")
        收.登记进程(c, "402", "邻乙", "1")
        c.close()

    def _行(self, c, pid):
        return next(x for x in 溢.列水位(c) if x["进程号"] == pid)

    def test_甲灌满冻结_乙队长不动且可正常投(self):
        c = 连接()
        for _ in range(3):
            溢.同票投递(c, "401", "SIGTERM")
        with self.assertRaises(溢.溢出异常):
            溢.同票投递(c, "401", "SIGTERM")  # 甲冻结
        # 乙未受任何影响
        self.assertEqual(溢._队长(c, "402"), 0)
        self.assertFalse(self._行(c, "402")["冻结灯"])
        self.assertEqual(self._行(c, "402")["溢出态"], "")
        for i in range(1, 4):
            r = 溢.同票投递(c, "402", "SIGUSR1")
            self.assertEqual(r["队长"], i)
        # 乙到自己的硬上限才满，与甲无关
        with self.assertRaises(溢.溢出异常) as cm:
            溢.同票投递(c, "402", "SIGUSR1")
        self.assertEqual(cm.exception.原因码, 溢.原因码满员)
        self.assertEqual(溢._队长(c, "401"), 3)
        self.assertEqual(溢._队长(c, "402"), 3)
        self.assertEqual(溢.队列核证(c)["总队长"], 6)
        c.close()

    def test_撕甲戳与甲出队_乙水位不变(self):
        c = 连接()
        for _ in range(3):
            溢.同票投递(c, "401", "SIGTERM")
        for _ in range(2):
            溢.同票投递(c, "402", "SIGTERM")
        with self.assertRaises(溢.溢出异常):
            溢.同票投递(c, "401", "SIGTERM")
        乙长前 = 溢._队长(c, "402")
        戳 = c.execute("SELECT 戳号 FROM 冻结戳 WHERE 目标进程号='401'").fetchone()
        溢.撕证(c, 戳["戳号"])
        溢.出队(c, "401")
        self.assertEqual(溢._队长(c, "402"), 乙长前)  # 乙=2 不动
        self.assertEqual(溢._队长(c, "401"), 2)
        # 乙的戳集合为空，甲撕戳没把乙的灯带灭（乙本无灯）
        self.assertEqual(
            c.execute("SELECT COUNT(*) n FROM 冻结戳 WHERE 目标进程号='402'").fetchone()["n"], 0
        )
        self.assertEqual(溢.队列核证(c)["核对位"], "一致")
        c.close()

    def test_邻进程回执原因码不串(self):
        c = 连接()
        for _ in range(3):
            溢.同票投递(c, "401", "SIGTERM")
        with self.assertRaises(溢.溢出异常):
            溢.同票投递(c, "401", "SIGTERM")
        # 乙全部廊回执里不应出现任何原因码
        码 = [
            r["原因码"]
            for r in c.execute("SELECT 原因码 FROM 信号廊 WHERE 目标进程号='402'").fetchall()
        ]
        self.assertTrue(all(m == "" for m in 码))
        c.close()


if __name__ == "__main__":
    unittest.main()
