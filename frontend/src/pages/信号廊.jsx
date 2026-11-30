import React, { useEffect, useState } from "react";
import { 取, 递 } from "../api.js";
import Table from "../Table.jsx";

export default function 信号廊() {
  const [rows, setRows] = useState([]);
  const [pid, setPid] = useState("301");
  const [err, setErr] = useState("");
  const [info, setInfo] = useState("");
  const reload = () => 取("/信号廊").then(setRows).catch((e) => setErr(String(e.message || e)));
  useEffect(() => {
    reload();
  }, []);

  // 失败令结构化回执：原因码与队列页溢出态同向；满员/冻结不冒充已投递。
  const 报失败 = (e) => {
    let m = String(e.message || e);
    try {
      const d = JSON.parse(m);
      const detail = d.detail || d;
      m = `投递失败闭｜错码 ${detail.错码 || "—"}｜原因码 ${detail.原因码 || "—"}｜令号 ${detail.令号 || "—"}（未入队，留溢出证据）`;
    } catch (_) {
      /* 非结构化原样 */
    }
    setInfo("");
    setErr(m);
  };

  const 投 = async () => {
    try {
      const r = await 递("/信号廊/投递", { 目标进程号: pid, 信号名: "SIGTERM" });
      setErr("");
      setInfo(`投递成功 令号 ${r.令号}｜状态 ${r.状态}`);
    } catch (e) {
      报失败(e);
    }
    reload();
  };

  return (
    <div>
      <h1 className="题">信号廊</h1>
      <p className="述">
        向运行中进程投递信号；满员/冻结走失败闭，回执状态为「溢出拒」并带原因码（满员/冻结），绝不写「已投递」冒充。
      </p>
      {err && <pre className="码 拒底">{err}</pre>}
      {info && <pre className="码 通底">{info}</pre>}
      <div className="行">
        <input value={pid} onChange={(e) => setPid(e.target.value)} placeholder="目标进程号" />
        <button className="主钮" onClick={投}>
          投递 SIGTERM
        </button>
        <button
          className="次"
          onClick={() => 递("/进程树/掩码", { 进程号: pid, 信号掩码: "SIGTERM" }).then(reload)}
        >
          设掩码 SIGTERM
        </button>
        <button className="次" onClick={reload}>
          刷新
        </button>
      </div>
      <Table
        columns={[
          { key: "令号", title: "令号" },
          { key: "目标进程号", title: "目标进程号" },
          { key: "信号名", title: "信号名" },
          {
            key: "状态",
            title: "状态",
            className: (r) =>
              r.状态 === "溢出拒" ? "拒" : r.状态 === "已出队" ? "收" : r.状态 === "掩码忽略" ? "" : "通",
          },
          {
            key: "原因码",
            title: "原因码",
            className: (r) => (r.原因码 ? "拒" : ""),
            render: (r) => r.原因码 || "—",
          },
          { key: "投递时", title: "投递时" },
          { key: "说明", title: "说明", render: (r) => r.说明 || "—" },
        ]}
        rows={rows}
      />
    </div>
  );
}
