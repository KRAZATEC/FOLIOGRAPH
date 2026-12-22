import { useEffect, useState } from "react";
import { Download, Play, Activity } from "lucide-react";
type Job = {
  id: string;
  kind: string;
  state: string;
  created: string;
  progress: number;
  attempts: number;
};
type Run = {
  seed: number;
  hits_at_1: number;
  pairs: number;
  verify_ms: number;
  captured_steps: number;
  scripted_steps: number;
  storage_bytes: number;
};
type Detail = Job & { result: { runs?: Run[]; limits?: string[] } | null };
export function Lab({
  version,
  request,
  fail,
}: {
  version?: string;
  request: (path: import("./routes").Route, post?: boolean, body?: FormData) => Promise<any>;
  fail: (e: Error) => void;
}) {
  const [rows, R] = useState<Job[]>([]),
    [current, C] = useState<Detail>(),
    [health, H] = useState<Record<string, string>>({}),
    [selection, S] = useState("");
  useEffect(() => {
    let active = true;
    async function load() {
      const list: Job[] = await request("jobs");
      if (!active) return;
      R(list);
      const target = selection || list.find((j) => j.kind === "benchmark")?.id;
      if (target) {
        const data = await request(`jobs/${target}`);
        if (active) C(data);
      }
    }
    request("health").then(H).catch(fail);
    load().catch(fail);
    const timer = setInterval(() => load().catch(fail), 1500);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [selection]);
  async function queue(kind: "verify" | "benchmark") {
    const f = new FormData();
    if (kind === "verify" && version) f.set("version", version);
    const job = await request(kind, true, f);
    C(undefined);
    S(job.id);
  }
  return (
    <>
      <div className="systems">
        {Object.entries(health).map(([k, x]) => (
          <span key={k}>
            {k} <b>{x}</b>
          </span>
        ))}
      </div>
      <h2>Research lab</h2>
      <p>
        Run three seeded raster trials locally. Each trial measures retrieval
        for eight resized images and records how metadata, pixels, renaming and
        missing files affect verification.
      </p>
      <div className="buttons">
        <button
          className="primary"
          onClick={() => queue("benchmark").catch(fail)}
        >
          <Play />
          Run benchmark
        </button>
        {version && (
          <button onClick={() => queue("verify").catch(fail)}>
            <Activity />
            Queue verification
          </button>
        )}
      </div>
      {current && (
        <section>
          <h4>
            {current.kind} · {current.state}
          </h4>
          {current.result?.runs && (
            <>
              <table>
                <thead>
                  <tr>
                    <th>Seed</th>
                    <th>Top match</th>
                    <th>Steps</th>
                    <th>Verify</th>
                    <th>Storage</th>
                  </tr>
                </thead>
                <tbody>
                  {current.result.runs.map((r) => (
                    <tr key={r.seed}>
                      <td>{r.seed}</td>
                      <td>
                        {r.hits_at_1}/{r.pairs}
                      </td>
                      <td>
                        {r.captured_steps}/{r.scripted_steps}
                      </td>
                      <td>{r.verify_ms.toFixed(1)} ms</td>
                      <td>{(r.storage_bytes / 1024).toFixed(0)} KiB</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <p>{current.result.limits?.join(" · ")}</p>
            </>
          )}
          {current.result ? (
            <>
              <details>
                <summary>Inspect result</summary>
                <pre>{JSON.stringify(current.result, null, 2)}</pre>
              </details>
              <button
                className="wide"
                onClick={() => {
                  const a = document.createElement("a");
                  a.download = current.kind + "-" + current.id + ".json";
                  a.href = URL.createObjectURL(
                    new Blob([JSON.stringify(current.result, null, 2)], {
                      type: "application/json",
                    }),
                  );
                  a.click();
                  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
                }}
              >
                <Download />
                Save report
              </button>
            </>
          ) : (
            <progress max="100" value={current.progress} />
          )}
        </section>
      )}
      <h4>Recent jobs</h4>
      {!rows.length && <p>No queued work yet.</p>}
      {rows.map((j) => (
        <div className="job" key={j.id}>
          <button onClick={() => S(j.id)}>
            {j.kind} · {j.created.slice(0, 16).replace("T", " ")} UTC
          </button>
          <small>{j.state}</small>
          {["queued", "running"].includes(j.state) && (
            <button
              onClick={() =>
                request(`jobs/${j.id}/cancel`, true).catch(fail)
              }
            >
              Cancel
            </button>
          )}
        </div>
      ))}
    </>
  );
}
