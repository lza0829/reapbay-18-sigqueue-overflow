import json
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.db import 连接, 预置目录
from app.modules import 信号队列溢出, 进程信号收尸
from app.seed import 现在

api = APIRouter()


def 行(r):
    return dict(r) if r is not None else None


def _溢出HTTP(e: 信号队列溢出.溢出异常) -> HTTPException:
    # 廊回执失败令须带原因码，与页上溢出态同向；错码=队列已满。
    return HTTPException(
        409,
        detail={
            "错码": e.错码,
            "原因码": e.原因码,
            "令号": e.令号,
            "信息": str(e),
        },
    )


@api.get("/健康")
def 健康():
    return {"ok": True, "服务": "收尸湾"}


@api.get("/总览")
def 总览():
    c = 连接()
    try:
        return 进程信号收尸.总览(c)
    finally:
        c.close()


@api.get("/空桩")
def 空桩列表():
    c = 连接()
    rows = [行(r) for r in c.execute("SELECT * FROM 空桩 ORDER BY 名").fetchall()]
    c.close()
    return rows


@api.get("/进程树")
def 列进程():
    c = 连接()
    rows = [行(r) for r in c.execute("SELECT * FROM 进程树 ORDER BY 入树时, 进程号").fetchall()]
    c.close()
    return rows


class 进程入(BaseModel):
    进程号: str
    名: str
    父进程号: str = "1"


@api.post("/进程树")
def 写进程(body: 进程入):
    c = 连接()
    try:
        return 进程信号收尸.登记进程(c, body.进程号, body.名, body.父进程号)
    except 进程信号收尸.收尸异常 as e:
        raise HTTPException(409, str(e)) from e
    finally:
        c.close()


@api.get("/信号廊")
def 列信号():
    c = 连接()
    # rowid 单调：同秒多票也按真实插入顺序展示，溢出拒回执落在最新。
    rows = [行(r) for r in c.execute("SELECT * FROM 信号廊 ORDER BY rowid DESC").fetchall()]
    c.close()
    return rows


class 信号入(BaseModel):
    目标进程号: str
    信号名: str = "SIGTERM"


@api.post("/信号廊/投递")
def 投递(body: 信号入):
    c = 连接()
    try:
        # 投递同票入队；满员/冻结失败闭并留溢出证据（冻结戳+溢出拒回执）。
        return 信号队列溢出.同票投递(c, body.目标进程号, body.信号名)
    except 信号队列溢出.溢出异常 as e:
        raise _溢出HTTP(e) from e
    finally:
        c.close()


class 掩码入(BaseModel):
    进程号: str
    信号掩码: str = ""


@api.post("/进程树/掩码")
def 设掩码(body: 掩码入):
    c = 连接()
    p = c.execute("SELECT 1 FROM 进程树 WHERE 进程号=?", (body.进程号,)).fetchone()
    if not p:
        c.close()
        raise HTTPException(404, "进程不存在")
    c.execute(
        "UPDATE 进程树 SET 信号掩码=?, 更新时=? WHERE 进程号=?",
        (body.信号掩码, 现在(), body.进程号),
    )
    c.commit()
    c.close()
    return {"ok": True, "进程号": body.进程号, "信号掩码": body.信号掩码}


@api.get("/退出账")
def 列退出():
    c = 连接()
    rows = [行(r) for r in c.execute("SELECT * FROM 退出账 ORDER BY 退出时 DESC").fetchall()]
    c.close()
    return rows


class 退出入(BaseModel):
    进程号: str
    退出码: int = 0


@api.post("/退出账/标记")
def 标记退出(body: 退出入):
    c = 连接()
    try:
        return 进程信号收尸.标记退出(c, body.进程号, body.退出码)
    except 进程信号收尸.收尸异常 as e:
        raise HTTPException(409, str(e)) from e
    finally:
        c.close()


@api.get("/收尸账")
def 列收尸():
    c = 连接()
    rows = [行(r) for r in c.execute("SELECT * FROM 收尸账 ORDER BY 收割时 DESC").fetchall()]
    c.close()
    return rows


@api.get("/收割队列")
def 列队列():
    c = 连接()
    rows = [行(r) for r in c.execute("SELECT * FROM 收割队列 ORDER BY 编号").fetchall()]
    c.close()
    return rows


class 收割入(BaseModel):
    僵尸进程号: str
    收割方: str | None = None


@api.post("/收尸账/收割")
def 收割(body: 收割入):
    c = 连接()
    try:
        return 进程信号收尸.收割僵尸(c, body.僵尸进程号, body.收割方)
    except 进程信号收尸.收尸异常 as e:
        raise HTTPException(409, str(e)) from e
    finally:
        c.close()


@api.get("/收尸验")
def 收尸验(进程号: str | None = None):
    c = 连接()
    try:
        out = 进程信号收尸.校验收尸(c, 进程号)
        # 溢出差异区独立成段，不得并入退出账；硬上限核证值原样带出。
        核 = 信号队列溢出.队列核证(c)
        out["溢出差异区"] = 核["溢出差异"]
        out["队列核证"] = {
            "臂": 核["臂"],
            "硬上限": 核["硬上限"],
            "总队长": 核["总队长"],
            "冻结灯": 核["冻结灯"],
            "核对位": 核["核对位"],
            "溢出拒令数": 核["溢出拒令数"],
            "冻结戳数": 核["冻结戳数"],
            "审计行数": 核["审计行数"],
        }
        return out
    finally:
        c.close()


# ---- 信号队列溢出（水位冻结戳臂） ----

@api.get("/信号队列")
def 列信号队列():
    """队列页五列同源：队长、硬上限、冻结灯、成功灯、溢出态（附核对位）。"""
    c = 连接()
    try:
        return 信号队列溢出.列水位(c)
    finally:
        c.close()


@api.get("/信号队列/核证")
def 信号队列核证():
    c = 连接()
    try:
        return 信号队列溢出.队列核证(c)
    finally:
        c.close()


class 出队入(BaseModel):
    目标进程号: str


@api.post("/信号队列/出队")
def 信号出队(body: 出队入):
    c = 连接()
    try:
        return 信号队列溢出.出队(c, body.目标进程号)
    except 信号队列溢出.溢出异常 as e:
        raise _溢出HTTP(e) from e
    finally:
        c.close()


@api.get("/冻结戳")
def 列冻结戳(进程号: str | None = None):
    c = 连接()
    try:
        return 信号队列溢出.列冻结戳(c, 进程号)
    finally:
        c.close()


class 撕证入(BaseModel):
    戳号: str


@api.post("/冻结戳/撕")
def 撕冻结戳(body: 撕证入):
    c = 连接()
    try:
        return 信号队列溢出.撕证(c, body.戳号)
    except 信号队列溢出.溢出异常 as e:
        raise _溢出HTTP(e) from e
    finally:
        c.close()


class 上限入(BaseModel):
    拟改上限: int


@api.post("/上限审计")
def 提上限审计(body: 上限入):
    # 滑杆妄改上限直接驳回：只另开审计行，硬上限核证值不变。
    c = 连接()
    try:
        return 信号队列溢出.上限审计(c, body.拟改上限)
    finally:
        c.close()


class 故障入(BaseModel):
    名: str
    开: bool = True


@api.post("/演示/故障")
def 演故障(body: 故障入):
    # 仅演示/夹具：半截入队掐断点，验队长回滚。
    try:
        信号队列溢出.设故障(body.名, body.开)
    except KeyError as e:
        raise HTTPException(404, str(e)) from e
    return {"ok": True, "名": body.名, "开": body.开}


@api.post("/演示/复位")
def 演示复位():
    c = 连接()
    try:
        return 进程信号收尸.演示复位(c)
    finally:
        c.close()


@api.post("/演示/父子退出")
def 演示父子():
    c = 连接()
    try:
        进程信号收尸.演示复位(c)
        进程信号收尸.登记进程(c, "100", "父演示", "1")
        进程信号收尸.登记进程(c, "101", "子演示", "100")
        信号队列溢出.同票投递(c, "100", "SIGTERM")
        ex = 进程信号收尸.标记退出(c, "100", 15)
        child = 行(c.execute("SELECT * FROM 进程树 WHERE 进程号='101'").fetchone())
        return {"退出": ex, "子进程": child, "校验": 进程信号收尸.校验收尸(c)}
    except 进程信号收尸.收尸异常 as e:
        raise HTTPException(409, str(e)) from e
    finally:
        c.close()


@api.post("/演示/收割")
def 演示收割():
    c = 连接()
    try:
        z = c.execute("SELECT 进程号 FROM 进程树 WHERE 态='僵尸' ORDER BY 进程号 LIMIT 1").fetchone()
        if not z:
            进程信号收尸.演示复位(c)
            进程信号收尸.登记进程(c, "200", "待收演示", "1")
            进程信号收尸.标记退出(c, "200", 0)
            zpid = "200"
        else:
            zpid = z["进程号"]
        return 进程信号收尸.收割僵尸(c, zpid)
    except 进程信号收尸.收尸异常 as e:
        raise HTTPException(409, str(e)) from e
    finally:
        c.close()
