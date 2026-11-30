import React, { useEffect, useState } from "react";
import { 取, 递 } from "../api.js";
import Table from "../Table.jsx";

export default function 进程树() {
  const [rows, setRows] = useState([]);
  const [水位, set水位] = useState({});
  const [err, setErr] = useState("");

  const reload = async () => {
    const [树, 队] = await Promise.all([取("/进程树"), 取("/信号队列")]);
    setRows(树);
    // 待投徽标只认真实行数：队长/硬上限，按进程号隔离，不串邻进程水位。
    set水位(Object.fromEntries(队.map((x) => [x.进程号, x])));
  };

  useEffect(() => {
    reload().catch((e) => setErr(String(e.message || e)));
  }, []);
  const 加 = async () => {
    const n = String(Math.floor(Math.random() * 900) + 100);
    await 递("/进程树", { 进程号: n, 名: "demo-" + n, 父进程号: "1" });
    reload();
  };
  return (
    <div>
      <h1 className="题">进程树</h1>
      <p className="述">
        哨兵进程号固定为 1。待投徽标取该进程真实队列行数（非进度条像素）；满员显红，邻进程水位互不串。
      </p>
      {err && <pre className="码">{err}</pre>}
      <div className="行">
        <button className="主钮" onClick={加}>
          登记演示进程
        </button>
        <button className="次" onClick={reload}>
          刷新
        </button>
      </div>
      <Table
        columns={[
          { key: "进程号", title: "进程号" },
          { key: "名", title: "名" },
          { key: "父进程号", title: "父进程号", render: (r) => r.父进程号 || "—" },
          {
            key: "态",
            title: "态",
            className: (r) => (r.态 === "僵尸" ? "僵" : r.态 === "已收" ? "收" : "跑"),
          },
          {
            key: "待投",
            title: "待投徽标",
            render: (r) => {
              const w = 水位[r.进程号];
              if (!w) return <span className="徽">0</span>;
              const 满 = w.队长 >= w.硬上限;
              return (
                <span className={满 ? "徽 满" : "徽"}>
                  待投 {w.队长}/{w.硬上限}
                  {w.冻结灯 ? " · 冻结" : ""}
                </span>
              );
            },
          },
          { key: "信号掩码", title: "信号掩码", render: (r) => r.信号掩码 || "∅" },
          { key: "入树时", title: "入树时" },
          { key: "更新时", title: "更新时" },
        ]}
        rows={rows}
      />
    </div>
  );
}
