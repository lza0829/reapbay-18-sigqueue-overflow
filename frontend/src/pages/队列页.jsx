import React, { useEffect, useState } from "react";
import { 取, 递 } from "../api.js";
import Table from "../Table.jsx";

// 硬上限只由后端核证常量给出；本页没有任何可改上限的滑杆/输入。
const 灯 = (亮, 色, 文) => (
  <span className={亮 ? `灯 ${色}` : "灯 灭"} aria-label={文}>
    {亮 ? 文 : "灭"}
  </span>
);

export default function 队列页() {
  const [rows, setRows] = useState([]);
  const [戳s, set戳s] = useState([]);
  const [核, set核] = useState(null);
  const [pid, setPid] = useState("301");
  const [err, setErr] = useState("");
  const [info, setInfo] = useState("");

  const reload = () =>
    Promise.all([取("/信号队列"), 取("/冻结戳"), 取("/信号队列/核证")])
      .then(([w, f, k]) => {
        setRows(w);
        set戳s(f);
        set核(k);
      })
      .catch((e) => setErr(String(e.message || e)));

  useEffect(() => {
    reload();
  }, []);

  // 失败令结构化回执：原因码与页上溢出态同向；不写「已投递」。
  const 报失败 = (e) => {
    let m = String(e.message || e);
    try {
      const d = JSON.parse(m);
      const detail = d.detail || d;
      m = `投递被拒（错码：${detail.错码 || "—"}｜原因码：${detail.原因码 || "—"}｜令号：${detail.令号 || "—"}）`;
    } catch (_) {
      /* 非结构化错误原样展示 */
    }
    setInfo("");
    setErr(m);
  };

  const 投 = async () => {
    try {
      const r = await 递("/信号廊/投递", { 目标进程号: pid, 信号名: "SIGTERM" });
      setErr("");
      setInfo(`投递成功 令号 ${r.令号}｜队长 ${r.队长}/${r.硬上限}`);
    } catch (e) {
      报失败(e);
    }
    reload();
  };

  const 出 = async () => {
    try {
      const r = await 递("/信号队列/出队", { 目标进程号: pid });
      setErr("");
      setInfo(`出队 令号 ${r.令号}｜余队长 ${r.队长}`);
    } catch (e) {
      setInfo("");
      setErr(String(e.message || e));
    }
    reload();
  };

  const 撕 = async (戳号) => {
    try {
      await 递("/冻结戳/撕", { 戳号 });
      setErr("");
      setInfo(`已撕冻结戳 ${戳号}（只删证据，队长与回执不动）`);
    } catch (e) {
      setErr(String(e.message || e));
    }
    reload();
  };

  // 滑杆妄改上限的模拟：任何妄改都被驳回，只另开审计行，硬上限核证值不变。
  const 妄改 = async () => {
    const r = await 递("/上限审计", { 拟改上限: 99 });
    setInfo(`${r.提示}（审计行 ${r.审号}，硬上限仍 ${r.硬上限}）`);
    reload();
  };

  return (
    <div>
      <h1 className="题">信号队列</h1>
      <p className="述">
        五列同源：队长、硬上限、冻结灯、成功灯、溢出态。队长是唯一水位真相（队列行数），进度条像素不算水位。
        满员新投同票打冻结戳并整拒；成功灯在满员拒时必灭，蓝冻结灯与绿成功灯分色。
      </p>
      {err && <pre className="码 拒底">{err}</pre>}
      {info && <pre className="码 通底">{info}</pre>}

      <div className="行">
        <input value={pid} onChange={(e) => setPid(e.target.value)} placeholder="目标进程号" />
        <button className="主钮" onClick={投}>
          投递 SIGTERM
        </button>
        <button className="次" onClick={出}>
          出队腾位
        </button>
        <button className="次" onClick={reload}>
          刷新
        </button>
      </div>

      <Table
        columns={[
          { key: "进程号", title: "进程号" },
          {
            key: "队长",
            title: "队长",
            render: (r) => `${r.队长} / ${r.硬上限}`,
          },
          { key: "硬上限", title: "硬上限", render: (r) => <b>{r.硬上限}</b> },
          {
            key: "冻结灯",
            title: "冻结灯",
            render: (r) => 灯(r.冻结灯, "蓝灯", "冻结"),
          },
          {
            key: "成功灯",
            title: "成功灯",
            render: (r) => 灯(r.成功灯, "绿灯", "成功"),
          },
          {
            key: "溢出态",
            title: "溢出态",
            className: (r) => (r.溢出态 ? "拒" : ""),
            render: (r) => r.溢出态 || "—",
          },
          {
            key: "核对位",
            title: "核对位",
            className: (r) => (r.核对位 === "一致" ? "通" : "拒"),
          },
        ]}
        rows={rows}
      />

      <h2 className="节题">队列核证（含硬上限）</h2>
      {核 && (
        <div className="格">
          {[
            ["臂", 核.臂],
            ["硬上限", 核.硬上限],
            ["总队长", 核.总队长],
            ["冻结灯", String(核.冻结灯)],
            ["在途令", 核.在途令数],
            ["溢出拒令", 核.溢出拒令数],
            ["冻结戳", 核.冻结戳数],
            ["审计行", 核.审计行数],
            ["核对位", 核.核对位],
          ].map(([k, v]) => (
            <div className="格项" key={k}>
              <b>{String(v)}</b>
              <span>{k}</span>
            </div>
          ))}
        </div>
      )}

      <div className="行">
        <button className="次" onClick={妄改}>
          模拟滑杆妄改上限（应驳回仅入审计）
        </button>
      </div>

      <h2 className="节题">溢出窗 · 冻结戳证据（不写「已投递」）</h2>
      <Table
        columns={[
          { key: "戳号", title: "戳号" },
          { key: "目标进程号", title: "目标进程号" },
          { key: "令号", title: "关联拒令" },
          { key: "原因码", title: "原因码", className: () => "拒" },
          { key: "打戳时", title: "打戳时" },
          {
            key: "操作",
            title: "操作",
            render: (r) => (
              <button className="次" onClick={() => 撕(r.戳号)}>
                撕证
              </button>
            ),
          },
        ]}
        rows={戳s}
        empty="无溢出证据（队列未满）"
      />
    </div>
  );
}
