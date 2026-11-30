"""夹具册 1 · 事件链册（水位冻结戳臂下的同票事件序列）。

覆盖：
- 成功令与队列行同票同令号，一一对应，无孤票；
- 满员新投同票追加「溢出拒回执 + 冻结戳」，撕掉链后再塞整拒；
- 撕证后再塞拆开验：有无新成功令、溢出证据能否查到，两件事分开断言；
- 半截入队掐断 → 整票回滚，队长回到调用前。
"""

import os
import tempfile
import unittest

os.environ.setdefault("数据目录", tempfile.mkdtemp(prefix="reapbay-of-chain-"))

from app import seed  # noqa: E402
from app.db import 连接  # noqa: E402
from app.modules import 信号队列溢出 as 溢  # noqa: E402
from app.modules import 进程信号收尸 as 收  # noqa: E402


class 事件链册(unittest.TestCase):
    def setUp(self):
        seed.初始化库()
        c = 连接()
        收.演示复位(c)
        收.登记进程(c, "301", "链工", "1")
        c.close()

    def _灌满(self, c, pid="301"):
        令s = []
        for _ in range(溢.硬上限):
            r = 溢.同票投递(c, pid, "SIGTERM")
            令s.append(r["令号"])
        return 令s

    def test_成功令与队列行同票同令号(self):
        c = 连接()
        令s = self._灌满(c)
        # 廊侧：恰好 3 条已投递
        廊 = c.execute(
            "SELECT 令号 FROM 信号廊 WHERE 目标进程号='301' AND 状态='已投递'"
        ).fetchall()
        self.assertEqual([r["令号"] for r in 廊], 令s)
        # 队侧：同令号集合，各令号在两表都恰好一行（不双写）
        for 令 in 令s:
            self.assertEqual(
                c.execute("SELECT COUNT(*) n FROM 信号廊 WHERE 令号=?", (令,)).fetchone()["n"], 1
            )
            self.assertEqual(
                c.execute("SELECT COUNT(*) n FROM 信号队列 WHERE 令号=?", (令,)).fetchone()["n"], 1
            )
        self.assertEqual(溢.队列核证(c)["核对位"], "一致")
        c.close()

    def test_满员同票追加溢出事件链行(self):
        c = 连接()
        self._灌满(c)
        with self.assertRaises(溢.溢出异常) as cm:
            溢.同票投递(c, "301", "SIGTERM")
        拒令 = cm.exception.令号
        # 事件链：溢出拒廊行与冻结戳同票同令号
        廊行 = c.execute("SELECT * FROM 信号廊 WHERE 令号=?", (拒令,)).fetchone()
        self.assertEqual(廊行["状态"], "溢出拒")
        self.assertEqual(廊行["原因码"], 溢.原因码满员)
        戳 = c.execute("SELECT * FROM 冻结戳 WHERE 令号=?", (拒令,)).fetchone()
        self.assertIsNotNone(戳)
        self.assertEqual(戳["目标进程号"], "301")
        # 拒令不得有队列行（未入队）
        self.assertIsNone(
            c.execute("SELECT 1 FROM 信号队列 WHERE 令号=?", (拒令,)).fetchone()
        )
        self.assertEqual(溢._队长(c, "301"), 溢.硬上限)
        c.close()

    def test_撕证后再塞_拆开验无新成功令且证据可查(self):
        c = 连接()
        令s = self._灌满(c)
        with self.assertRaises(溢.溢出异常):
            溢.同票投递(c, "301", "SIGTERM")
        戳 = c.execute("SELECT 戳号 FROM 冻结戳 WHERE 目标进程号='301'").fetchone()
        溢.撕证(c, 戳["戳号"])
        self.assertEqual(溢.列冻结戳(c, "301"), [])

        前成功 = c.execute(
            "SELECT COUNT(*) n FROM 信号廊 WHERE 状态 IN ('已投递','已出队')"
        ).fetchone()["n"]
        with self.assertRaises(溢.溢出异常) as cm:
            溢.同票投递(c, "301", "SIGTERM")
        # 拆验一：无新成功令
        后成功 = c.execute(
            "SELECT COUNT(*) n FROM 信号廊 WHERE 状态 IN ('已投递','已出队')"
        ).fetchone()["n"]
        self.assertEqual(前成功, 后成功)
        self.assertEqual(后成功, len(令s))
        # 拆验二：溢出证据仍可查到（新溢出拒回执 + 新戳，重新归因为满员）
        self.assertEqual(cm.exception.错码, "队列已满")
        self.assertEqual(cm.exception.原因码, 溢.原因码满员)
        新廊 = c.execute("SELECT * FROM 信号廊 WHERE 令号=?", (cm.exception.令号,)).fetchone()
        self.assertEqual(新廊["状态"], "溢出拒")
        self.assertTrue(溢.列冻结戳(c, "301"))
        c.close()

    def test_半截入队掐断_队长回滚到调用前(self):
        c = 连接()
        溢.设故障("半截入队", True)
        try:
            with self.assertRaises(RuntimeError):
                溢.同票投递(c, "301", "SIGTERM")
        finally:
            溢.设故障("半截入队", False)
        # 回滚到调用前：队长 0、无孤票、无队列行
        self.assertEqual(溢._队长(c, "301"), 0)
        self.assertEqual(
            c.execute("SELECT COUNT(*) n FROM 信号廊 WHERE 目标进程号='301'").fetchone()["n"], 0
        )
        self.assertEqual(
            c.execute("SELECT COUNT(*) n FROM 信号队列 WHERE 目标进程号='301'").fetchone()["n"], 0
        )
        # 故障解除后同进程可正常投，队长 0→1
        r = 溢.同票投递(c, "301", "SIGTERM")
        self.assertEqual(r["队长"], 1)
        self.assertEqual(溢.队列核证(c)["核对位"], "一致")
        c.close()


if __name__ == "__main__":
    unittest.main()
