"""信号队列溢出 —— 水位冻结戳臂（拍板臂，只此一路物化）。

正确性口径（硬约束）：
1. 同票：新投递与溢出证据在同一事务内落库；拒投先提交证据再抛错，杜绝「显示成功却无痕丢令」。
2. 失败闭：队列满 / 已冻结时新投必须拒，并留可核溢出证据（冻结戳 + 信号廊溢出拒回执）。
3. 半截回滚：入票后、物化前注入故障，整事务回滚，队长回到调用前，无孤票。
4. 禁双写水位：队长只有一个真相源 —— 信号队列行数 COUNT；不另存任何计数列/镜像表。
5. 跨进程隔离：水位、冻结戳、回执全部按目标进程号分区，邻进程贴水位不动本进程队长。
6. 硬上限冻结：硬上限=3 为核证常量，滑杆妄改只追加审计行，永不改核证值。
7. 进度条像素不算水位：前端任何条形宽度仅为渲染，核证只认后端行数与硬上限。

原因码仅两态：满员 / 冻结。
错码：队列已满。
"""

from __future__ import annotations

import sqlite3
import uuid

from app.modules.进程信号收尸 import 事务, 收尸异常, 现在

__all__ = [
    "启用",
    "名",
    "臂名",
    "硬上限",
    "原因码满员",
    "原因码冻结",
    "溢出异常",
    "初始化",
    "同票投递",
    "出队",
    "撕证",
    "设故障",
    "列水位",
    "列冻结戳",
    "队列核证",
    "上限审计",
]

启用 = True
名 = "信号队列溢出"
臂名 = "水位冻结戳臂"
硬上限 = 3
原因码满员 = "满员"
原因码冻结 = "冻结"
_合法原因码 = (原因码满员, 原因码冻结)
_票态 = ("已投递", "已出队", "溢出拒", "掩码忽略")

# 故障注入开关（仅测试夹具使用）：入票后、队列物化前掐断，验半截回滚。
_故障 = {"半截入队": False}


def 设故障(名: str, 开: bool) -> None:
    if 名 not in _故障:
        raise KeyError(f"未知故障注入点: {名}")
    _故障[名] = bool(开)


class 溢出异常(收尸异常):
    """失败闭异常：携带错码与原因码，保证廊回执与页上溢出态同向。"""

    def __init__(self, 消息: str, *, 错码: str = "", 原因码: str = "", 令号: str = ""):
        super().__init__(消息)
        self.错码 = 错码
        self.原因码 = 原因码
        self.令号 = 令号


def _新令号() -> str:
    return "SIG-" + uuid.uuid4().hex[:10]


def _新戳号() -> str:
    return "FRZ-" + uuid.uuid4().hex[:10]


def _新审号() -> str:
    return "AUD-" + uuid.uuid4().hex[:10]


def 初始化(c: sqlite3.Connection) -> None:
    """建表 + 旧库迁移。幂等。"""
    c.execute(
        "CREATE TABLE IF NOT EXISTS 信号队列 ("
        "令号 TEXT PRIMARY KEY, "
        "目标进程号 TEXT NOT NULL, "
        "信号名 TEXT NOT NULL, "
        "入队时 TEXT NOT NULL)"
    )
    c.execute(
        "CREATE INDEX IF NOT EXISTS IX_信号队列_进程 ON 信号队列(目标进程号)"
    )
    c.execute(
        "CREATE TABLE IF NOT EXISTS 冻结戳 ("
        "戳号 TEXT PRIMARY KEY, "
        "目标进程号 TEXT NOT NULL, "
        "令号 TEXT NOT NULL, "
        "原因码 TEXT NOT NULL, "
        "打戳时 TEXT NOT NULL)"
    )
    c.execute(
        "CREATE INDEX IF NOT EXISTS IX_冻结戳_进程 ON 冻结戳(目标进程号)"
    )
    c.execute(
        "CREATE TABLE IF NOT EXISTS 上限审计 ("
        "审号 TEXT PRIMARY KEY, "
        "拟改上限 INTEGER NOT NULL, "
        "拒绝时 TEXT NOT NULL, "
        "说明 TEXT NOT NULL DEFAULT '')"
    )
    # 信号廊增列原因码（旧库迁移）；新库由 seed.建表 直接带上。
    廊列 = {r["name"] for r in c.execute("PRAGMA table_info(信号廊)").fetchall()}
    if 廊列 and "原因码" not in 廊列:
        c.execute("ALTER TABLE 信号廊 ADD COLUMN 原因码 TEXT NOT NULL DEFAULT ''")


def _队长(c: sqlite3.Connection, 进程号: str) -> int:
    # 唯一水位真相源：实时行数，不缓存、不双写。
    return c.execute(
        "SELECT COUNT(*) n FROM 信号队列 WHERE 目标进程号=?", (进程号,)
    ).fetchone()["n"]


def _进程OrRaise(c: sqlite3.Connection, 进程号: str) -> sqlite3.Row:
    p = c.execute("SELECT * FROM 进程树 WHERE 进程号=?", (进程号,)).fetchone()
    if p is None:
        raise 溢出异常(f"目标 {进程号} 不在树", 错码="目标不存在")
    if p["态"] in ("僵尸", "已收"):
        raise 溢出异常(f"目标态={p['态']} 拒投递", 错码="目标不可投递")
    return p


def 同票投递(c: sqlite3.Connection, 目标进程号: str, 信号名: str) -> dict:
    """满员新投同票打冻结戳；成功令与队列物化同票；拒投证据先提交再失败闭。"""
    ts = 现在()
    拒 = None  # (令号, 原因码, 队长)
    成功 = None
    with 事务(c):
        p = _进程OrRaise(c, 目标进程号)
        # 掩码忽略：不占队长、不物化，仅留廊回执
        掩 = [x for x in (p["信号掩码"] or "").split(",") if x]
        if 信号名 in 掩 and 信号名 not in ("SIGKILL", "SIGSTOP"):
            令号 = _新令号()
            c.execute(
                "INSERT INTO 信号廊(令号,目标进程号,信号名,状态,投递时,说明,原因码) "
                "VALUES(?,?,?,'掩码忽略',?,?,'')",
                (令号, 目标进程号, 信号名, ts, "命中掩码"),
            )
            成功 = {"令号": 令号, "状态": "掩码忽略"}
        else:
            n = _队长(c, 目标进程号)
            旧戳 = c.execute(
                "SELECT 1 FROM 冻结戳 WHERE 目标进程号=? LIMIT 1", (目标进程号,)
            ).fetchone()
            if n >= 硬上限:
                # 失败闭：满员是唯一闸门；已有未清戳则归因为冻结，否则满员。
                原因码 = 原因码冻结 if 旧戳 else 原因码满员
                令号 = _新令号()
                戳号 = _新戳号()
                c.execute(
                    "INSERT INTO 信号廊(令号,目标进程号,信号名,状态,投递时,说明,原因码) "
                    "VALUES(?,?,?,'溢出拒',?,?,?)",
                    (令号, 目标进程号, 信号名, ts, "队列已满，投递被拒未入队", 原因码),
                )
                c.execute(
                    "INSERT INTO 冻结戳(戳号,目标进程号,令号,原因码,打戳时) VALUES(?,?,?,?,?)",
                    (戳号, 目标进程号, 令号, 原因码, ts),
                )
                拒 = (令号, 原因码, n)
            else:
                令号 = _新令号()
                # 同票第一步：廊回执（成功令）
                c.execute(
                    "INSERT INTO 信号廊(令号,目标进程号,信号名,状态,投递时,说明,原因码) "
                    "VALUES(?,?,?,'已投递',?,?,'')",
                    (令号, 目标进程号, 信号名, ts, ""),
                )
                if _故障["半截入队"]:
                    # 夹具掐断点：回执已入、队列未物化 → 必须整票回滚。
                    raise RuntimeError("故障注入：半截入队掐断")
                # 同票第二步：队列物化，与回执共享同一令号
                c.execute(
                    "INSERT INTO 信号队列(令号,目标进程号,信号名,入队时) VALUES(?,?,?,?)",
                    (令号, 目标进程号, 信号名, ts),
                )
                # 新成功令落地 → 本进程历史冻结戳全部清灯（水位已回落并重新受理）
                c.execute("DELETE FROM 冻结戳 WHERE 目标进程号=?", (目标进程号,))
                c.execute(
                    "UPDATE 进程树 SET 更新时=? WHERE 进程号=?", (ts, 目标进程号)
                )
                成功 = {"令号": 令号, "状态": "已投递"}
    # 事务已提交后再抛错：溢出证据同票落库且可核，调用方拿到失败闭。
    if 拒 is not None:
        令号, 原因码, n = 拒
        raise 溢出异常(
            f"队列已满：队长={n} 硬上限={硬上限}，令号 {令号} 拒投留证",
            错码="队列已满",
            原因码=原因码,
            令号=令号,
        )
    return {
        "ok": True,
        "令号": 成功["令号"],
        "状态": 成功["状态"],
        "队长": _队长(c, 目标进程号),
        "硬上限": 硬上限,
        "原因码": None,
    }


def 出队(c: sqlite3.Connection, 目标进程号: str) -> dict:
    """FIFO 出队：删队列行与廊回执改已出队同票；空队失败闭。"""
    ts = 现在()
    with 事务(c):
        _进程OrRaise(c, 目标进程号)
        队头 = c.execute(
            "SELECT 令号, 信号名, 入队时 FROM 信号队列 "
            "WHERE 目标进程号=? ORDER BY rowid LIMIT 1",
            (目标进程号,),
        ).fetchone()
        if 队头 is None:
            raise 溢出异常(
                f"进程 {目标进程号} 队列空，无队可出，失败闭", 错码="无队可出"
            )
        c.execute("DELETE FROM 信号队列 WHERE 令号=?", (队头["令号"],))
        c.execute(
            "UPDATE 信号廊 SET 状态='已出队', 说明=? WHERE 令号=?",
            (f"出队时={ts}", 队头["令号"]),
        )
        余 = _队长(c, 目标进程号)
    return {"ok": True, "令号": 队头["令号"], "目标进程号": 目标进程号, "队长": 余, "硬上限": 硬上限}


def 撕证(c: sqlite3.Connection, 戳号: str) -> dict:
    """撕掉一枚冻结戳（戳臂的溢出证据）。只删戳，不动廊回执与队长。"""
    with 事务(c):
        戳 = c.execute("SELECT * FROM 冻结戳 WHERE 戳号=?", (戳号,)).fetchone()
        if 戳 is None:
            raise 溢出异常(f"冻结戳 {戳号} 不存在或已撕", 错码="证据不存在")
        c.execute("DELETE FROM 冻结戳 WHERE 戳号=?", (戳号,))
    return {"ok": True, "戳号": 戳号, "目标进程号": 戳["目标进程号"], "令号": 戳["令号"]}


def 上限审计(c: sqlite3.Connection, 拟改上限: int) -> dict:
    """滑杆妄改上限：只另开审计行，硬上限核证值永不改。"""
    ts = 现在()
    审号 = _新审号()
    with 事务(c):
        c.execute(
            "INSERT INTO 上限审计(审号,拟改上限,拒绝时,说明) VALUES(?,?,?,?)",
            (审号, int(拟改上限), ts, "硬上限冻结，变更驳回仅入审计"),
        )
    return {
        "ok": False,
        "审号": 审号,
        "拟改上限": int(拟改上限),
        "硬上限": 硬上限,
        "提示": "硬上限不可变，妄改已另开审计行",
    }


def _最新廊态(c: sqlite3.Connection, 进程号: str) -> sqlite3.Row | None:
    # rowid 单调反映插入顺序；时间戳仅秒级，同秒多行不可用其定序。
    return c.execute(
        "SELECT 状态, 原因码 FROM 信号廊 WHERE 目标进程号=? "
        "ORDER BY rowid DESC LIMIT 1",
        (进程号,),
    ).fetchone()


def 列冻结戳(c: sqlite3.Connection, 进程号: str | None = None) -> list[dict]:
    if 进程号:
        rows = c.execute(
            "SELECT * FROM 冻结戳 WHERE 目标进程号=? ORDER BY rowid", (进程号,)
        ).fetchall()
    else:
        rows = c.execute("SELECT * FROM 冻结戳 ORDER BY rowid").fetchall()
    return [dict(r) for r in rows]


def 列水位(c: sqlite3.Connection) -> list[dict]:
    """队列页五列同源：队长/硬上限/冻结灯/成功灯/溢出态 全部由后端一次算出。"""
    进程s = c.execute("SELECT 进程号 FROM 进程树 ORDER BY 进程号").fetchall()
    out = []
    for r in 进程s:
        pid = r["进程号"]
        队长 = _队长(c, pid)
        戳数 = c.execute(
            "SELECT COUNT(*) n FROM 冻结戳 WHERE 目标进程号=?", (pid,)
        ).fetchone()["n"]
        最新 = _最新廊态(c, pid)
        最新态 = 最新["状态"] if 最新 else ""
        成功灯 = 最新态 == "已投递"
        溢出态 = 最新["原因码"] if 最新态 == "溢出拒" else ""
        核 = _单行核对(c, pid, 队长, 戳数)
        out.append(
            {
                "进程号": pid,
                "队长": 队长,
                "硬上限": 硬上限,
                "冻结灯": 戳数 > 0,
                "成功灯": 成功灯,
                "溢出态": 溢出态,
                "核对位": 核,
            }
        )
    return out


def _单行核对(c: sqlite3.Connection, pid: str, 队长: int, 戳数: int) -> str:
    """单行核对位：队列行 ⟺ 已投递回执（同票同令号集合），且不越硬上限。"""
    if 队长 > 硬上限:
        return "不一致"
    队票 = {
        r["令号"]
        for r in c.execute(
            "SELECT 令号 FROM 信号队列 WHERE 目标进程号=?", (pid,)
        ).fetchall()
    }
    票 = {
        r["令号"]
        for r in c.execute(
            "SELECT 令号 FROM 信号廊 WHERE 目标进程号=? AND 状态='已投递'", (pid,)
        ).fetchall()
    }
    if 队票 != 票:
        return "不一致"
    # 冻结戳只可能挂在本进程、原因码合法
    坏戳 = c.execute(
        "SELECT 1 FROM 冻结戳 WHERE 目标进程号=? AND 原因码 NOT IN (?,?) LIMIT 1",
        (pid, 原因码满员, 原因码冻结),
    ).fetchone()
    if 坏戳:
        return "不一致"
    return "一致"


def 队列核证(c: sqlite3.Connection) -> dict:
    """队列核证：回队长、溢出证据有无、冻结灯、核对位、硬上限。"""
    行 = 列水位(c)
    差异: list[dict] = []
    for x in 行:
        if x["核对位"] != "一致":
            差异.append({"进程号": x["进程号"], "差异": "队列行与已投递回执不同票或越硬上限"})
    # 非法原因码（原因码仅满员与冻结两态）
    for r in c.execute(
        "SELECT 令号, 原因码 FROM 信号廊 WHERE 状态='溢出拒'"
    ).fetchall():
        if r["原因码"] not in _合法原因码:
            差异.append({"令号": r["令号"], "差异": f"非法原因码 {r['原因码']}"})
    # 溢出拒令不得有队列行（拒投未入队），更不得被记成退出
    for r in c.execute(
        "SELECT l.令号 FROM 信号廊 l JOIN 信号队列 q ON q.令号=l.令号 "
        "WHERE l.状态='溢出拒'"
    ).fetchall():
        差异.append({"令号": r["令号"], "差异": "溢出拒令竟有队列行"})
    # 廊票态封闭
    for r in c.execute("SELECT DISTINCT 状态 FROM 信号廊").fetchall():
        if r["状态"] not in _票态:
            差异.append({"差异": f"信号廊出现未定义票态 {r['状态']}"})
    # 禁把溢出记成已退：溢出拒令号不得出现在退出账/收尸账
    for r in c.execute(
        "SELECT l.令号 FROM 信号廊 l JOIN 退出账 e ON e.账号=l.令号 "
        "WHERE l.状态='溢出拒' "
        "UNION ALL "
        "SELECT l.令号 FROM 信号廊 l JOIN 收尸账 s ON s.收号=l.令号 "
        "WHERE l.状态='溢出拒'"
    ).fetchall():
        差异.append({"令号": r["令号"], "差异": "溢出拒令被记成退出/收割"})
    总队长 = c.execute("SELECT COUNT(*) n FROM 信号队列").fetchone()["n"]
    return {
        "臂": 臂名,
        "硬上限": 硬上限,
        "总队长": 总队长,
        "冻结灯": any(x["冻结灯"] for x in 行),
        "成功令数": c.execute(
            "SELECT COUNT(*) n FROM 信号廊 WHERE 状态 IN ('已投递','已出队')"
        ).fetchone()["n"],
        "在途令数": c.execute(
            "SELECT COUNT(*) n FROM 信号廊 WHERE 状态='已投递'"
        ).fetchone()["n"],
        "溢出拒令数": c.execute(
            "SELECT COUNT(*) n FROM 信号廊 WHERE 状态='溢出拒'"
        ).fetchone()["n"],
        "冻结戳数": c.execute("SELECT COUNT(*) n FROM 冻结戳").fetchone()["n"],
        "审计行数": c.execute("SELECT COUNT(*) n FROM 上限审计").fetchone()["n"],
        "核对位": "一致" if not 差异 else "不一致",
        "溢出差异": 差异,
        "行": 行,
    }
