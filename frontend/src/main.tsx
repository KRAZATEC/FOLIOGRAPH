import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  Layers,
  GitFork,
  Box,
  Search,
  Upload,
  ShieldCheck,
  FileCode2,
  Download,
  Columns2,
  KeyRound,
  PackageOpen,
  X,
  CheckCircle2,
  AlertCircle,
  Copy,
  ChevronRight,
  Network,
  RefreshCw,
  Plus,
  Minus,
  FlaskConical,
} from "lucide-react";
import { Lab } from "./Lab";
import type { Route } from "./routes";
const LazyThumb = React.lazy(() =>
  import("./Viewer").then((x) => ({ default: x.Thumb })),
);
const LazyViewer = React.lazy(() =>
  import("./Viewer").then((x) => ({ default: x.Viewer })),
);
function Thumb({ id }: { id: string }) {
  return (
    <React.Suspense fallback={<Box />}>
      <LazyThumb id={id} />
    </React.Suspense>
  );
}
function Viewer({ id, overlay }: { id: string; overlay?: number[] }) {
  return (
    <React.Suspense fallback={<div className="stage">Loading…</div>}>
      <LazyViewer id={id} overlay={overlay} />
    </React.Suspense>
  );
}
import "./studio.css";
type Item = {
  manifest: string | null;
  tool: string;
  project: string;
  action: string;
  claimed_at: string;
  actor_key_id: string;
  capture_method: string;
  inputs: { version_id: string; manifest_digest: string }[];
  outputs: {
    version_id: string;
    asset_id: string;
    name: string;
    size: number;
    blob_digest: string;
  }[];
};
type Report = {
  root: string;
  lineage: string;
  checked_at: string;
  issues: string[];
  claims: {
    signature: string;
    trust: string;
    outputs: {
      version_id: string;
      blob_digest: string;
      name: string;
      bytes: string;
      components: string;
    }[];
  }[];
};
const out = (p: Item) => p.outputs[0],
  id = (p: Item) => out(p).version_id,
  name = (p: Item) => out(p).name.replace(/\.[^.]+$/, ""),
  size = (p: Item) =>
    out(p).size < 1048576
      ? Math.ceil(out(p).size / 1024) + " KB"
      : (out(p).size / 1048576).toFixed(1) + " MB";
const fmt = (s: string) =>
  s
    ?.toLowerCase()
    .replaceAll("_", " ")
    .replace(/^./, (c) => c.toUpperCase());
const api = "/api/v1/";
async function request(
  path: Route,
  post = false,
  body?: FormData,
  token?: string,
  query = "",
) {
  const r = await fetch(api + path + query, {
    method: post ? "POST" : "GET",
    headers: {
      "X-Foliograph": "studio",
      ...(post ? { "Idempotency-Key": crypto.randomUUID() } : {}),
      ...(token ? { Authorization: "Bearer " + token } : {}),
    },
    body,
  });
  if (!r.ok)
    throw Error(
      r.status === 403
        ? "Authorization required or expired."
        : r.status === 409
          ? "Version or request conflict."
          : r.status === 413
            ? "Upload too large"
            : "Request failed. Check the file format and evidence integrity.",
    );
  return r.json();
}
function Hash({ value }: { value: string }) {
  const [c, C] = useState(false);
  return (
    <button
      className="hash"
      title={value}
      onClick={() =>
        navigator.clipboard.writeText(value).then(() => {
          C(true);
          setTimeout(() => C(false), 1200);
        })
      }
    >
      {c ? "Copied" : value.slice(0, 15) + "…" + value.slice(-7)}
      <Copy size={13} />
    </button>
  );
}
function Graph({
  p,
  all,
  choose,
}: {
  p: Item;
  all: Item[];
  choose: (v: string) => void;
}) {
  const [zoom, Z] = useState(1);
  const connected = new Set([id(p)]);
  const byId = new Map(all.map((a) => [id(a), a]));
  const links = new Map<string, string[]>();
  for (const a of all)
    for (const i of a.inputs) {
      const b = byId.get(i.version_id);
      if (!b || b.manifest !== i.manifest_digest) continue;
      for (const [from, to] of [
        [id(a), id(b)],
        [id(b), id(a)],
      ]) {
        if (!links.has(from)) links.set(from, []);
        links.get(from)!.push(to);
      }
    }
  for (const key of connected)
    for (const next of links.get(key) ?? []) connected.add(next);
  const component = all.filter((a) => connected.has(id(a))).reverse();
  const offset = Math.max(
    0,
    Math.min(component.length - 60, component.indexOf(p) - 30),
  );
  const arr = component.slice(offset, offset + 60);
  const visible = new Map(arr.map((a) => [id(a), a]));
  const boundary = [
    ...new Set(
      arr.flatMap((a) =>
        a.inputs
          .filter(
            (i) =>
              !visible.has(i.version_id) ||
              visible.get(i.version_id)?.manifest !== i.manifest_digest,
          )
          .map((i) => i.version_id),
      ),
    ),
  ];
  const selected = React.useRef<HTMLButtonElement>(null);
  React.useEffect(() => {
    selected.current?.scrollIntoView({ block: "nearest", inline: "nearest" });
  }, [p, offset]);
  const levels = new Map<string, number>();
  for (const a of arr)
    levels.set(
      id(a),
      1 + Math.max(-1, ...a.inputs.map((i) => levels.get(i.version_id) ?? -1)),
    );
  const n = 1 + Math.max(...levels.values());
  const coords = (a: Item) => {
    const l = levels.get(id(a))!,
      col = arr.filter((b) => levels.get(id(b)) === l);
    return [
      (100 * (l + 0.5)) / n,
      (100 * (col.indexOf(a) + 1)) / (col.length + 1),
    ];
  };
  return (
    <section className="gene">
      <div className="line">
        <Network />
        Lineage{" "}
        <small>
          {arr.length === component.length
            ? arr.length
            : arr.length + " of " + component.length}{" "}
          versions
        </small>
        <span className="push" />
        <button title="Zoom out" onClick={() => Z(Math.max(0.8, zoom - 0.2))}>
          <Minus />
        </button>
        <button title="Zoom in" onClick={() => Z(Math.min(2, zoom + 0.2))}>
          <Plus />
        </button>
      </div>
      {boundary.length > 0 && (
        <details className="boundary">
          <summary>
            {boundary.length} parent references outside this view or unresolved
          </summary>
          {boundary.map((k) =>
            byId.has(k) ? (
              <button key={k} onClick={() => choose(k)}>
                Inspect {name(byId.get(k)!)}
              </button>
            ) : (
              <p key={k}>Unavailable or unloaded · {k}</p>
            ),
          )}
        </details>
      )}
      <div
        className="map"
        tabIndex={0}
        role="region"
        aria-label="Scrollable version graph"
      >
        <div
          style={{
            width: zoom * 100 + "%",
            height: zoom * 100 + "%",
            minWidth: n * 170 * zoom,
            minHeight:
              Math.max(
                ...Array.from(levels.values()).map(
                  (l) => arr.filter((b) => levels.get(id(b)) === l).length,
                ),
              ) *
              89 *
              zoom,
          }}
        >
          <svg
            width="100%"
            height="100%"
            viewBox="0 0 1000 300"
            preserveAspectRatio="none"
          >
            {arr.flatMap((a) =>
              a.inputs.map((i) => {
                const b = visible.get(i.version_id);
                if (!b || b.manifest !== i.manifest_digest) return null;
                const [x, y] = coords(b),
                  [u, v] = coords(a),
                  m = 5 * (x + u);
                return (
                  <path
                    key={id(a) + id(b)}
                    d={[
                      "M",
                      10 * x,
                      3 * y,
                      "C",
                      m,
                      3 * y,
                      m,
                      3 * v,
                      10 * u,
                      3 * v,
                    ].join(" ")}
                    fill="none"
                    stroke={a.manifest ? "#53c7b4" : "#e4b365"}
                    strokeDasharray={a.manifest ? "" : "5 5"}
                    strokeWidth="1.6"
                    vectorEffect="non-scaling-stroke"
                  />
                );
              }),
            )}
          </svg>
          {arr.map((a) => {
            const [x, y] = coords(a);
            return (
              <button
                key={id(a)}
                ref={a === p ? selected : undefined}
                aria-current={a === p ? "true" : undefined}
                aria-description={a.inputs.length + " parents"}
                onClick={() => choose(id(a))}
                className={"node " + (a === p ? "selected" : "")}
                style={{
                  left: x + "%",
                  top: y + "%",
                  transform: "translate(-50%,-50%) scale(" + zoom + ")",
                }}
              >
                <Thumb id={id(a)} />
                <span>
                  {name(a)}
                  <small>{fmt(a.action)}</small>
                </span>
              </button>
            );
          })}
        </div>
      </div>
    </section>
  );
}
function App() {
  const [credential, setCredential] = useState<{
    external: string;
    state?: string;
    trusted?: boolean;
    reason?: string;
    version?: string;
  }>();
  const [truncated, setTruncated] = useState(false);
  const [candidates, setCandidates] =
    useState<{ name: string; version: string; distance: number }[]>();
  const [overlay, setOverlay] = useState(false);
  const [checking, setChecking] = useState(false);
  const [reviewed, W] = useState<{
    file: File;
    root: string;
    digest: string;
  }>();
  const [omit, L] = useState<string[]>([]);
  const [impact, I] = useState<{
    declared_descendants: string[];
    missing_bindings: Record<string, unknown>;
  }>();
  const [items, A] = useState<Item[]>([]),
    [current, S] = useState(""),
    [q, Q] = useState(""),
    [modal, M] = useState(""),
    [error, E] = useState(""),
    [ready, R] = useState(false),
    [received, V] = useState<Report>(),
    [snap, B] = useState<Record<string, string | number>>({}),
    [text, T] = useState(""),
    [other, O] = useState(""),
    [diff, D] = useState<any>(),
    [policy, K] = useState<Record<string, string>>({}),
    [busy, U] = useState(false),
    [proof, P] = useState(false);
  const p = items.find((a) => id(a) === current) ?? items[0],
    v = p ? id(p) : "",
    report = p?.manifest === received?.root ? received : undefined,
    r = report?.claims[0],
    o = r?.outputs.find((x) => x.version_id === v);
  const fail = (e: Error) => E(e.message);
  const selectedVersion = React.useRef(v);
  selectedVersion.current = v;
  const [cursor, setCursor] = useState<number | null>(null);
  const [paging, setPaging] = useState(false);
  const [impactPending, setImpactPending] = useState(false);
  const generation = React.useRef(0);
  const dialog = React.useRef<HTMLDialogElement>(null);
  const opener = React.useRef<HTMLElement | null>(null);
  React.useLayoutEffect(() => {
    const node = dialog.current;
    if (!modal || !node) {
      opener.current?.focus({ preventScroll: true });
      opener.current = null;
      return;
    }
    if (
      document.activeElement instanceof HTMLElement &&
      !node.contains(document.activeElement)
    )
      opener.current = document.activeElement;
    node.showModal();
    node.querySelector("button")?.focus();
    return () => node.close();
  }, [modal]);
  async function reload(before?: number) {
    const serial = ++generation.current;
    setPaging(true);
    try {
      const data = await request(
        "library",
        false,
        undefined,
        undefined,
        before ? "?before=" + before : "",
      );
      if (serial !== generation.current) return;
      const page = data.items.filter((a: any) => !a.error);
      A((old) => (before ? [...old, ...page] : page));
      setCursor(data.next);
      K(data.policy);
      R(true);
      if (data.items.some((a: any) => a.error))
        E("One or more claims failed validation. Run CLI verification.");
    } finally {
      if (serial === generation.current) setPaging(false);
    }
  }
  useEffect(() => {
    reload().catch(fail);
  }, []);
  useEffect(() => {
    let active = true;
    V(undefined);
    setCredential(undefined);
    setCandidates(undefined);
    I(undefined);
    L([]);
    B({});
    if (p) {
      request(`versions/${v}/components`)
        .then((x) => active && B(x))
        .catch(fail);
      if (p.manifest)
        request(`verify/${v}`, true)
          .then((x) => active && V(x))
          .catch(fail);
      O(
        items.find((a) => a !== p)
          ? out(items.find((a) => a !== p)!).version_id
          : "",
      );
    }
    return () => {
      active = false;
    };
  }, [p]);
  useEffect(() => {
    D(null);
    setOverlay(false);
    let active = true;
    if (other && v && modal === "Compare")
      request(`compare/${v}/${other}`, true)
        .then((data) => {
          if (active) D(data);
        })
        .catch(fail);
    return () => {
      active = false;
    };
  }, [other, v, modal]);
  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    U(true);
    E("");
    try {
      const form = new FormData(e.currentTarget);
      if (modal === "Import asset") {
        const version = await request("assets/import", true, form);
        await reload();
        S(version);
        M("");
      } else {
        W(undefined);
        const result = await request("import-proof", true, form);
        T(JSON.stringify(result, null, 2));
        if (result.anchored && result.lineage === "COMPLETE_FOR_DECLARED_SCOPE")
          W({
            file: form.get("file") as File,
            root: result.root,
            digest: result.archive_digest,
          });
      }
    } catch (e) {
      fail(e as Error);
    } finally {
      U(false);
    }
  }
  function open(m: string) {
    W(undefined);
    T("");
    E("");
    M(m);
  }
  function result(label: string, s?: string) {
    const good = [
      "MATCH",
      "VALID_SIGNATURE",
      "TRUSTED_BY_LOCAL_POLICY",
      "COMPLETE_FOR_DECLARED_SCOPE",
    ].includes(s || "");
    return (
      <div className="result">
        {label}
        <span className={good ? "ok" : "warn"}>
          {good ? <CheckCircle2 /> : <AlertCircle />}
          {s === "COMPLETE_FOR_DECLARED_SCOPE"
            ? "Declared scope complete"
            : s === "TRUSTED_BY_LOCAL_POLICY"
              ? "Locally trusted"
              : fmt(s || "NOT_CHECKED")}
        </span>
      </div>
    );
  }
  const options = items
    .filter((a) => a !== p)
    .map((a) => (
      <option key={id(a)} value={id(a)}>
        {out(a).name} · {id(a).slice(0, 6)}
      </option>
    ));
  return (
    <>
      <a className="skip" href="#workspace">
        Skip to workspace
      </a>
      <header>
        <h1 className="sr">Foliograph studio</h1>
        <div className="logo">
          <Layers />
          FOLIOGRAPH
        </div>
        <nav>
          <button aria-current="page" className="active" onClick={() => M("")}>
            <GitFork />
            Studio
          </button>
          <button
            disabled={!p || items.length < 2}
            onClick={() => open("Compare")}
          >
            <Columns2 />
            Compare
          </button>
          <button onClick={() => open("Evidence exchange")}>
            <PackageOpen />
            Evidence
          </button>
          <button onClick={() => open("Trust & keys")}>
            <KeyRound />
            Trust & keys
          </button>
          <button onClick={() => open("Lab & jobs")}>
            <FlaskConical />
            Lab & jobs
          </button>
        </nav>
        <span className="push" />
        <small className="local">
          {ready ? "Local workspace" : "Connecting…"}
        </small>
        <button className="primary" onClick={() => open("Import asset")}>
          <Upload />
          Import asset
        </button>
      </header>
      <main id="workspace" tabIndex={-1}>
        <aside aria-label="Asset library">
          <div className="line">
            Asset library <small>{items.length}</small>
            <span className="push" />
            <button
              title="Refresh library"
              onClick={() => reload().catch(fail)}
            >
              <RefreshCw />
            </button>
          </div>
          <label className="search">
            <Search />
            <input
              aria-label="Search loaded assets"
              placeholder="Search loaded assets…"
              value={q}
              onChange={(e) => Q(e.target.value)}
            />
          </label>
          <h2 className="eyebrow">
            {cursor ? "Loaded versions" : "All versions"}
          </h2>
          {items
            .filter((a) =>
              (out(a).name + a.project).toLowerCase().includes(q.toLowerCase()),
            )
            .map((a) => (
              <button
                key={id(a)}
                className={"asset " + (a === p ? "selected" : "")}
                aria-current={a === p ? "true" : undefined}
                onClick={() => S(id(a))}
              >
                <Thumb id={id(a)} />
                <span>
                  {out(a).name}
                  <small>
                    {a.manifest ? fmt(a.action) : "Draft"}　·　{size(a)}
                  </small>
                </span>
                {a === p && <ChevronRight />}
              </button>
            ))}
          {cursor && (
            <button
              className="wide"
              disabled={paging}
              onClick={() => reload(cursor).catch(fail)}
            >
              {paging ? "Loading…" : "Load older versions"}
            </button>
          )}
          <span className="sr" aria-live="polite">
            {items.length} versions loaded
          </span>
          {!items.length && ready && (
            <p>Import a file to start your library.</p>
          )}
        </aside>
        {p ? (
          <>
            <article>
              <div className="line breadcrumb">
                <Box />
                {p.project}
                <ChevronRight />
                <b>{out(p).name}</b>
                <span className="push" />
                <small>{size(p)}</small>
              </div>
              <Viewer key={v} id={v} />
              <Graph p={p} all={items} choose={S} />
            </article>
            <aside className="right" aria-label="Evidence inspector">
              <div className="line">
                <ShieldCheck />
                Evidence inspector
              </div>
              <section>
                <h2>{out(p).name}</h2>
                <small>
                  {fmt(p.capture_method)} · {p.claimed_at.slice(0, 10)}
                </small>
                {p.tool.startsWith("Foliograph generator") && (
                  <small>Synthetic demo · procedural geometry</small>
                )}
                <h3 className="eyebrow">Verification</h3>
                {p.manifest ? (
                  <>
                    {result("File bytes", o?.bytes)}
                    {result("Snapshot", o?.components)}
                    {result("Signature", r?.signature)}
                    {result("Signer", r?.trust)}
                    {result("Lineage", report?.lineage)}
                    {!impact && p.manifest && (
                      <button
                        className="wide"
                        disabled={impactPending}
                        onClick={async () => {
                          setImpactPending(true);
                          try {
                            const result = await request(
                              `versions/${v}/lineage`,
                            );
                            if (selectedVersion.current === v) I(result);
                          } catch (err) {
                            fail(err as Error);
                          } finally {
                            setImpactPending(false);
                          }
                        }}
                      >
                        {impactPending
                          ? "Checking declared impact…"
                          : "Check declared impact"}
                      </button>
                    )}
                    {impact && (
                      <details className="impact">
                        <summary>
                          Declared impact · {impact.declared_descendants.length}
                        </summary>
                        <p>
                          Dependent versions only. Their bytes may be unchanged.
                        </p>
                        {impact.declared_descendants.map((i) => (
                          <button
                            key={i}
                            disabled={!items.some((a) => id(a) === i)}
                            onClick={() => S(i)}
                          >
                            {items.find((a) => id(a) === i)?.outputs[0].name ||
                              i}
                          </button>
                        ))}
                        {Object.keys(impact.missing_bindings).length > 0 && (
                          <p className="warn">
                            Missing or inconsistent parent bindings
                          </p>
                        )}
                      </details>
                    )}
                    {report?.issues.map((x) => (
                      <p className="warn" key={x}>
                        {x}
                      </p>
                    ))}
                    <button
                      className="verify"
                      onClick={() => {
                        V(undefined);
                        request(`verify/${v}`, true).then(V).catch(fail);
                      }}
                    >
                      <ShieldCheck />
                      Verify again
                    </button>
                    <small className="center">
                      {report
                        ? "Checked " +
                          report.checked_at.slice(11, 19) +
                          " UTC · Local index root"
                        : "Checking…"}
                    </small>
                  </>
                ) : (
                  <>
                    <p className="warn">Unsigned draft</p>
                    <p>Review and sign in your local terminal.</p>
                    <code>uv run foliograph sign {v}</code>
                  </>
                )}
              </section>
              <section>
                <h3 className="eyebrow">Components</h3>
                <small>{snap.profile}</small>
                {String(snap.profile).startsWith("glb") && (
                  <>
                    <button
                      disabled={checking}
                      className="wide"
                      onClick={async () => {
                        setChecking(true);
                        try {
                          const data = await request(
                            `versions/${v}/candidates`,
                          );
                          if (selectedVersion.current === v) {
                            setTruncated(data.truncated);
                            setCandidates(data.results);
                          }
                        } catch (err) {
                          fail(err as Error);
                        } finally {
                          setChecking(false);
                        }
                      }}
                    >
                      <Search />
                      Find similar meshes
                    </button>
                    {candidates && (
                      <div className="similar">
                        {truncated && (
                          <small>
                            Search limited to 256 recent alternatives
                          </small>
                        )}
                        <small>
                          {candidates.length
                            ? "Candidate distances · lower is closer"
                            : "No comparable mesh found"}
                        </small>
                        {candidates.map((x) => (
                          <button
                            key={x.version}
                            onClick={() => {
                              O(x.version);
                              open("Compare");
                            }}
                          >
                            <span>{x.name}</span>
                            <b>{x.distance.toFixed(4)}</b>
                          </button>
                        ))}
                      </div>
                    )}
                  </>
                )}
                {/\.(png|jpe?g)$/i.test(out(p).name) && (
                  <>
                    <button
                      className="wide"
                      disabled={checking}
                      onClick={async () => {
                        setChecking(true);
                        try {
                          const result = await request(
                            `versions/${v}/credentials`,
                            true,
                          );
                          if (selectedVersion.current === v)
                            setCredential(result);
                        } catch (err) {
                          fail(err as Error);
                        } finally {
                          setChecking(false);
                        }
                      }}
                    >
                      Check C2PA offline
                    </button>
                    {credential && (
                      <p role="status">
                        C2PA · {fmt(credential.reason || credential.external)}
                        <br />
                        {credential.state && "SDK state · " + credential.state}
                        <br />
                        Certificate trust ·{" "}
                        {credential.trusted ? "SDK trusted" : "Not established"}
                      </p>
                    )}
                  </>
                )}
                {String(snap.profile).startsWith("glb") && (
                  <p>Preview shows the first primitive in local coordinates.</p>
                )}
                <details className="impact">
                  <summary>Inspect snapshot</summary>
                  <pre>{JSON.stringify(snap, null, 2)}</pre>
                </details>
                {Object.entries(snap)
                  .filter(([k, x]) => k !== "profile" && typeof x === "number")
                  .map(([k, x]) => (
                    <div className="result" key={k}>
                      {fmt(k)}
                      <b>{x.toLocaleString()}</b>
                    </div>
                  ))}
              </section>
              <section>
                <h3 className="eyebrow">Manifest</h3>
                <small>File SHA-256</small>
                <Hash value={out(p).blob_digest} />
                {p.manifest && (
                  <>
                    <small>Root manifest</small>
                    <Hash value={p.manifest} />
                    <small>Signer fingerprint</small>
                    <Hash value={p.actor_key_id} />
                  </>
                )}
                <button
                  className="wide"
                  onClick={async () => {
                    open("Manifest");
                    T(await (await fetch(api + "manifest/" + v)).text());
                  }}
                >
                  <FileCode2 />
                  View {p.manifest ? "manifest" : "draft"}
                </button>
                {p.manifest && (
                  <button
                    className="wide"
                    onClick={() => open("Evidence exchange")}
                  >
                    <Download />
                    Export evidence
                  </button>
                )}
              </section>
            </aside>
          </>
        ) : (
          <div className="empty">
            <Layers size={48} />
            <h2>{ready ? "Start a lineage" : "Opening workspace…"}</h2>
            <button className="primary" onClick={() => open("Import asset")}>
              Import asset
            </button>
          </div>
        )}
      </main>
      {modal && (
        <dialog
          ref={dialog}
          onCancel={(event) => {
            event.preventDefault();
            M("");
          }}
          aria-label={modal}
          className={
            "dialog " +
            (modal === "Compare"
              ? "large"
              : modal === "Lab & jobs"
                ? "lab"
                : "")
          }
        >
          <div className="line">
            {modal}
            <span className="push" />
            <button title="Close" aria-label="Close" onClick={() => M("")}>
              <X />
            </button>
          </div>
          {modal === "Lab & jobs" && (
            <Lab
              version={p?.manifest ? v : undefined}
              request={request}
              fail={fail}
            />
          )}
          {modal === "Import asset" && (
            <form onSubmit={submit}>
              <p>
                Capture an unsigned draft. Select only files you want stored
                locally. Maximum 256 MiB.
              </p>
              <input type="file" name="file" aria-label="Asset file" required />
              <label>
                Project
                <input
                  name="project"
                  defaultValue={p?.project || "Studio"}
                  required
                />
              </label>
              <details>
                <summary>Declare signed parents from this project</summary>
                {items
                  .filter((a) => a.manifest)
                  .map((a) => (
                    <label key={id(a)}>
                      <input name="parent" type="checkbox" value={id(a)} />
                      {out(a).name} · {a.project}
                    </label>
                  ))}
              </details>
              <button disabled={busy} className="primary">
                {busy ? "Capturing…" : "Save draft"}
              </button>
            </form>
          )}
          {modal === "Manifest" && (
            <>
              <p>
                Canonical JSON · Signed statements can contain inaccurate
                declarations.
              </p>
              <pre>{text}</pre>
            </>
          )}
          {modal === "Compare" && p && (
            <>
              <div className="pair">
                <div>
                  {out(p).name}
                  <Viewer
                    key={v}
                    id={v}
                    overlay={overlay ? diff?.alignment?.positions : undefined}
                  />
                </div>
                <div>
                  <select
                    aria-label="Version to compare"
                    value={other}
                    onChange={(e) => O(e.target.value)}
                  >
                    {other && !items.some((a) => id(a) === other) && (
                      <option value={other}>
                        {candidates?.find((x) => x.version === other)?.name ||
                          other}{" "}
                        · {other.slice(0, 6)}
                      </option>
                    )}
                    {options}
                  </select>
                  <Viewer key={other} id={other} />
                </div>
              </div>
              {diff?.surface_distance != null && (
                <div className="comparison">
                  <b>Surface distance · {diff.surface_distance.toFixed(5)}</b>
                  <small>
                    First primitive · lower is closer · candidate only
                  </small>
                  {diff.alignment ? (
                    <label>
                      <input
                        type="checkbox"
                        checked={overlay}
                        onChange={(e) => setOverlay(e.target.checked)}
                      />
                      Overlay aligned mesh in teal · RMS error{" "}
                      {(diff.alignment.rms * 100).toFixed(2)}%
                    </label>
                  ) : (
                    <small>
                      Overlay unavailable for this vertex correspondence.
                    </small>
                  )}
                </div>
              )}
              <h3 className="eyebrow">Changed snapshot fields</h3>
              {diff
                ? diff.changes.join(", ") ||
                  "No differences in inspected fields"
                : "Comparing…"}
              <p>
                Similarity is a navigation aid only.{" "}
                {diff?.axis_distance != null
                  ? "Bounding box ratio distance " + diff.axis_distance
                  : diff?.hamming_distance != null
                    ? "Image hash distance " + diff.hamming_distance
                    : ""}
              </p>
            </>
          )}
          {modal === "Evidence exchange" && (
            <>
              {p?.manifest && (
                <>
                  <h3 className="eyebrow">{out(p).name}</h3>
                  <label>
                    <input
                      type="checkbox"
                      checked={proof}
                      onChange={(e) => P(e.target.checked)}
                    />
                    Omit asset bytes
                  </label>
                  {!proof && report && (
                    <details>
                      <summary>Choose individual omissions</summary>
                      {[
                        ...new Map(
                          report.claims
                            .flatMap((c) => c.outputs)
                            .map((x) => [x.blob_digest, x]),
                        ).values(),
                      ].map((x) => (
                        <label key={x.blob_digest}>
                          <input
                            type="checkbox"
                            checked={omit.includes(x.blob_digest)}
                            onChange={(ev) =>
                              L(
                                ev.target.checked
                                  ? [...omit, x.blob_digest]
                                  : omit.filter((h) => h !== x.blob_digest),
                              )
                            }
                          />
                          Omit {x.name} · {x.blob_digest.slice(7, 15)}
                        </label>
                      ))}
                    </details>
                  )}
                  <p>
                    Includes declared ancestors and their snapshots. Share the
                    root digest separately.
                  </p>
                  <Hash value={p.manifest} />
                  <a
                    className="primary"
                    href={
                      api +
                      "export/" +
                      v +
                      "?proof=" +
                      proof +
                      omit.map((x) => "&omit=" + encodeURIComponent(x)).join("")
                    }
                  >
                    <Download />
                    Download ZIP
                  </a>
                </>
              )}
              <form onSubmit={submit}>
                <h3 className="eyebrow">Review a bundle locally</h3>
                <input
                  aria-label="Evidence ZIP"
                  type="file"
                  name="file"
                  onChange={() => {
                    W(undefined);
                    T("");
                  }}
                  required
                />
                <input
                  aria-label="Expected root digest"
                  name="expected"
                  onChange={() => {
                    W(undefined);
                    T("");
                  }}
                  placeholder="Expected root digest (optional)"
                />
                <button className="wide" disabled={busy}>
                  Verify bundle
                </button>
                {reviewed && (
                  <button
                    className="primary"
                    type="button"
                    disabled={busy}
                    onClick={async () => {
                      if (
                        !confirm(
                          "Store the reviewed versions and asset bytes locally without enrolling any signer?",
                        )
                      )
                        return;
                      U(true);
                      try {
                        const form = new FormData();
                        form.set("file", reviewed.file);
                        form.set("expected", reviewed.root);
                        form.set("commit_digest", reviewed.digest);
                        const x = await request("bundles/import", true, form);
                        await reload();
                        S(x.claims[0].outputs[0].version_id);
                        M("");
                      } catch (err) {
                        fail(err as Error);
                      } finally {
                        U(false);
                      }
                    }}
                  >
                    Import reviewed bundle
                  </button>
                )}
                {text && !reviewed && (
                  <small>
                    Import requires complete evidence and a matching expected
                    root.
                  </small>
                )}
                {text && <pre>{text}</pre>}
              </form>
            </>
          )}
          {modal === "Trust & keys" && (
            <>
              <p>
                Confirm fingerprints independently. Trust applies across this
                workspace, including earlier claims. Signing keys stay outside
                the browser.
              </p>
              {[
                ...new Set([
                  ...items.map((a) => a.actor_key_id).filter(Boolean),
                  ...Object.keys(policy),
                ]),
              ].map((k) => (
                <section key={k}>
                  <code>{k}</code>
                  <p>{policy[k] || "Unknown signer"}</p>
                  <div className="line">
                    {["trust", "revoke", "forget"].map((x) => (
                      <button
                        key={x}
                        className="wide"
                        onClick={async () => {
                          const cmd =
                            "uv run foliograph authorize " + x + " " + k;
                          const token = prompt(
                            "Run the following in your workspace and paste the one-time approval code within two minutes.\n\n" +
                              cmd,
                          );
                          if (token)
                            try {
                              await request(
                                `trust/${x}/${k}`,
                                true,
                                undefined,
                                token.trim(),
                              );
                              await reload();
                            } catch (err) {
                              fail(err as Error);
                            }
                        }}
                      >
                        {fmt(x)}
                      </button>
                    ))}
                  </div>
                </section>
              ))}
            </>
          )}
          {error && (
            <button className="error" onClick={() => E("")}>
              <span role="alert">{error}</span>
              <X />
            </button>
          )}
        </dialog>
      )}
      {!modal && error && (
        <button className="error" onClick={() => E("")}>
          <span role="alert">{error}</span>
          <X />
        </button>
      )}
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
