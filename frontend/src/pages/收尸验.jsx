import React, { useEffect, useState } from "react";
import { 取 } from "../api.js";
import Table from "../Table.jsx";

export default function 收尸验() {
  const [v, setV] = useState(null);
  const [err, setErr] = useState("");
  const reload = () => 取("/收尸验").then(setV).catch((e) => setErr(String(e.message || e)));
  useEffect(() => {
    reload();
  }, []);
  const 摘要 = v
    ? [
        { 项: "valid", 值: String(v.valid) },
        { 项: "口径", 值: v.口径 },
        { 项: "僵尸数", 值: v.僵尸数 },
        { 项: "待收数", 值: v.待收数 },
      ]
    : [];
  const 幽灵 = (v?.幽灵僵尸无队 || []).map((x) => ({ 进程号: x }));
  const 多队 = (v?.队列无对应僵尸 || []).map((x) => ({ 进程号: x }));
  const 溢出差异 = v?.溢出差异区 || [];
  const 核 = v?.队列核证 || null;
  return (
    <div>
      <h1 className="题">收尸验</h1>
      <p className="述">
        核对僵尸态与收割队列同票；溢出差异独立成段，禁把溢出记成已退。硬上限核证值同屏展示，审计变更不改核证。
      </p>
      {err && <pre className="码">{err}</pre>}
      <div className="行">
        <button className="次" onClick={reload}>
          刷新
        </button>
      </div>
      <h2 className="节题">校验摘要</h2>
      <Table
        columns={[
          { key: "项", title: "项" },
          {
            key: "值",
            title: "值",
            className: (r) => (r.项 === "valid" ? (r.值 === "true" ? "通" : "拒") : ""),
          },
        ]}
        rows={摘要}
        empty="尚未校验"
      />
      <h2 className="节题">幽灵僵尸无队</h2>
      <Table columns={[{ key: "进程号", title: "进程号" }]} rows={幽灵} empty="无" />
      <h2 className="节题">队列无对应僵尸</h2>
      <Table columns={[{ key: "进程号", title: "进程号" }]} rows={多队} empty="无" />

      <h2 className="节题">队列核证（含硬上限）</h2>
      {核 && (
        <Table
          columns={[
            { key: "项", title: "项" },
            {
              key: "值",
              title: "值",
              className: (r) => (r.项 === "核对位" ? (r.值 === "一致" ? "通" : "拒") : ""),
            },
          ]}
          rows={[
            { 项: "臂", 值: 核.臂 },
            { 项: "硬上限", 值: 核.硬上限 },
            { 项: "总队长", 值: 核.总队长 },
            { 项: "冻结灯", 值: String(核.冻结灯) },
            { 项: "溢出拒令数", 值: 核.溢出拒令数 },
            { 项: "冻结戳数", 值: 核.冻结戳数 },
            { 项: "审计行数", 值: 核.审计行数 },
            { 项: "核对位", 值: 核.核对位 },
          ]}
        />
      )}

      <h2 className="节题">溢出差异区（独立于退出账，禁记成已退）</h2>
      <Table
        columns={[
          { key: "进程号", title: "进程号", render: (r) => r.进程号 || "—" },
          { key: "令号", title: "令号", render: (r) => r.令号 || "—" },
          { key: "差异", title: "差异", className: () => "拒" },
        ]}
        rows={溢出差异}
        empty="无差异：溢出证据与队长同票，硬上限核证通过"
      />
    </div>
  );
}
