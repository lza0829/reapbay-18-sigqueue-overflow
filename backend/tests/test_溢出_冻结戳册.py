"""夹具册 2 · 冻结戳册（拍板臂：水位冻结戳臂的核心证据）。

覆盖：
- 满员打蓝冻结灯；成功投递绿灯，满员拒时成功灯必须灭（蓝绿分色）；
- 冻结期再投原因码=冻结，满员首拒原因码=满员（原因码仅两态）；
- 撕戳只删证据不动队长、不动廊回执；撕后再投按戳臂整拒；
- 腾位（出队）后成功投递自动清灯；
- 滑杆妄改硬上限只另开审计行，核证硬上限恒为 3。
"""

import os
import tempfile
import unittest

os.environ.setdefault("数据目录", tempfile.mkdtemp(prefix="reapbay-of-frz-"))

from app import seed  # noqa: E402
from app.db import 连接  # noqa: E402
from app.modules import 信号队列溢出 as 溢  # noqa: E402
from app.modules import 进程信号收尸 as 收  # noqa: E402


class 冻结戳册(unittest.TestCase):
    def setUp(self):
        seed.初始化库()
        c = 连接()
        收.演示复位(c)
        收.登记进程(c, "302", "戳工", "1")
        c.close()

    def _灌满(self, c, pid="302"):
        for _ in range(溢.硬上限):
            溢.同票投递(c, pid, "SIGTERM")

    def test_蓝冻结灯与绿成功灯分色_满员拒时成功灯灭(self):
        c = 连接()
        self._灌满(c)
        # 灌满末条仍是成功：成功灯绿、冻结灯灭
        行 = {x["进程号"]: x for x in 溢.列水位(c)}["302"]
        self.assertTrue(行["成功灯"])
        self.assertFalse(行["冻结灯"])
        # 第四发拒 → 冻结灯蓝、成功灯灭、溢出态=满员
        with self.assertRaises(溢.溢出异常):
            溢.同票投递(c, "302", "SIGTERM")
        行 = {x["进程号"]: x for x in 溢.列水位(c)}["302"]
        self.assertTrue(行["冻结灯"])
        self.assertFalse(行["成功灯"])
        self.assertEqual(行["溢出态"], 溢.原因码满员)
        self.assertEqual(行["队长"], 3)
        self.assertEqual(行["硬上限"], 3)
        c.close()

    def test_冻结期再投原因码为冻结_仅两态(self):
        c = 连接()
        self._灌满(c)
        with self.assertRaises(溢.溢出异常) as e1:
            溢.同票投递(c, "302", "SIGTERM")
        self.assertEqual(e1.exception.原因码, 溢.原因码满员)
        with self.assertRaises(溢.溢出异常) as e2:
            溢.同票投递(c, "302", "SIGTERM")
        self.assertEqual(e2.exception.原因码, 溢.原因码冻结)
        # 全部原因码仅满员/冻结
        码 = {r["原因码"] for r in c.execute("SELECT DISTINCT 原因码 FROM 信号廊 WHERE 状态='溢出拒'")}
        self.assertTrue(码 <= {溢.原因码满员, 溢.原因码冻结})
        c.close()

    def test_撕戳不动队长不动廊回执(self):
        c = 连接()
        self._灌满(c)
        with self.assertRaises(溢.溢出异常):
            溢.同票投递(c, "302", "SIGTERM")
        廊数前 = c.execute("SELECT COUNT(*) n FROM 信号廊").fetchone()["n"]
        戳 = c.execute("SELECT 戳号 FROM 冻结戳 WHERE 目标进程号='302'").fetchone()
        溢.撕证(c, 戳["戳号"])
        self.assertEqual(溢._队长(c, "302"), 3)
        self.assertEqual(c.execute("SELECT COUNT(*) n FROM 信号廊").fetchone()["n"], 廊数前)
        self.assertEqual(溢.列冻结戳(c, "302"), [])
        # 撕不存在的戳失败闭
        with self.assertRaises(溢.溢出异常):
            溢.撕证(c, "FRZ-ghost")
        c.close()

    def test_腾位成功投递后自动清灯(self):
        c = 连接()
        self._灌满(c)
        with self.assertRaises(溢.溢出异常):
            溢.同票投递(c, "302", "SIGTERM")
        self.assertTrue(溢.列冻结戳(c, "302"))
        溢.出队(c, "302")  # 队长 3→2
        r = 溢.同票投递(c, "302", "SIGTERM")  # 成功
        self.assertEqual(r["状态"], "已投递")
        self.assertEqual(溢._队长(c, "302"), 3)
        self.assertEqual(溢.列冻结戳(c, "302"), [])
        行 = {x["进程号"]: x for x in 溢.列水位(c)}["302"]
        self.assertFalse(行["冻结灯"])
        self.assertTrue(行["成功灯"])
        c.close()

    def test_滑杆妄改硬上限只入审计_核证值恒定(self):
        c = 连接()
        r = 溢.上限审计(c, 99)
        self.assertFalse(r["ok"])
        self.assertEqual(r["硬上限"], 3)
        self.assertEqual(溢.硬上限, 3)
        self.assertEqual(溢.队列核证(c)["硬上限"], 3)
        self.assertEqual(c.execute("SELECT COUNT(*) n FROM 上限审计").fetchone()["n"], 1)
        审 = c.execute("SELECT * FROM 上限审计").fetchone()
        self.assertEqual(审["拟改上限"], 99)
        # 审计行不改核证：仍按 3 满员
        self._灌满(c)
        with self.assertRaises(溢.溢出异常):
            溢.同票投递(c, "302", "SIGTERM")
        c.close()


if __name__ == "__main__":
    unittest.main()
