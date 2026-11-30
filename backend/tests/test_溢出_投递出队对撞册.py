"""夹具册 5 · 投递出队对撞册。

覆盖：
- 灌满后，另一连接持写锁（BEGIN IMMEDIATE）不退，投递同窗口对撞必须失败闭：
  锁等待耗尽抛 OperationalError，队长不动、无半截回执/孤票；
- 持锁方释放并出队腾位后，等待方再投成功，水位收敛回硬上限；
- 高并发连投令号全局唯一，禁双写、禁越硬上限。
"""

import os
import sqlite3
import tempfile
import unittest

os.environ.setdefault("数据目录", tempfile.mkdtemp(prefix="reapbay-of-coll-"))

from app import seed  # noqa: E402
from app.db import 连接  # noqa: E402
from app.modules import 信号队列溢出 as 溢  # noqa: E402
from app.modules import 进程信号收尸 as 收  # noqa: E402


class 投递出队对撞册(unittest.TestCase):
    def setUp(self):
        seed.初始化库()
        c = 连接()
        收.演示复位(c)
        收.登记进程(c, "305", "撞工", "1")
        c.close()

    def test_持锁对撞投递失败闭_释放腾位后再投成功(self):
        c1 = 连接()
        c1.execute("PRAGMA busy_timeout=250")  # 快速失败，不拖 5s
        c2 = 连接()
        for _ in range(3):
            溢.同票投递(c1, "305", "SIGTERM")
        # c2 抢占写锁并持有，模拟出队/投递同窗交错
        c2.execute("BEGIN IMMEDIATE")
        try:
            with self.assertRaises(sqlite3.OperationalError):
                溢.同票投递(c1, "305", "SIGTERM")  # 锁等待耗尽
            # 失败闭：队长不动、无任何半截写入
            self.assertEqual(溢._队长(c1, "305"), 3)
            self.assertEqual(
                c1.execute("SELECT COUNT(*) n FROM 信号廊 WHERE 目标进程号='305'").fetchone()["n"], 3
            )
            self.assertEqual(
                c1.execute("SELECT COUNT(*) n FROM 冻结戳 WHERE 目标进程号='305'").fetchone()["n"], 0
            )
        finally:
            c2.execute("ROLLBACK")
        # 释放后由 c2 出队腾位
        溢.出队(c2, "305")
        self.assertEqual(溢._队长(c1, "305"), 2)
        # c1 再投成功，水位收敛回硬上限
        r = 溢.同票投递(c1, "305", "SIGTERM")
        self.assertTrue(r["ok"])
        self.assertEqual(溢._队长(c1, "305"), 3)
        self.assertEqual(溢.队列核证(c1)["核对位"], "一致")
        c1.close()
        c2.close()

    def test_连投令号全局唯一_不双写不越上限(self):
        c = 连接()
        收.登记进程(c, "305b", "撞工乙", "1")
        令s = []
        for _ in range(3):
            令s.append(溢.同票投递(c, "305b", "SIGTERM")["令号"])
        with self.assertRaises(溢.溢出异常):
            溢.同票投递(c, "305b", "SIGTERM")
        self.assertEqual(len(set(令s)), 3)
        # 令号在信号廊与信号队列各至多一行（禁双写水位）
        for 令 in 令s:
            self.assertEqual(
                c.execute("SELECT COUNT(*) n FROM 信号廊 WHERE 令号=?", (令,)).fetchone()["n"], 1
            )
            self.assertEqual(
                c.execute("SELECT COUNT(*) n FROM 信号队列 WHERE 令号=?", (令,)).fetchone()["n"], 1
            )
        self.assertLessEqual(溢._队长(c, "305b"), 溢.硬上限)
        c.close()


if __name__ == "__main__":
    unittest.main()
