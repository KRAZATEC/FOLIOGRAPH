import React, { useRef, useEffect, useState } from "react";
import * as T from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { Box, Grid3x3, RotateCcw, Maximize, Minimize } from "lucide-react";

type Geometry = {
  positions: number[];
  indices: number[];
  color: [number, number, number];
};
const cache = new Map<string, Promise<string | Geometry | null>>();
const thumbs = new Map<string, string>();
let renderer: T.WebGLRenderer;
function load(id: string) {
  if (!cache.has(id)) {
    if (cache.size > 16) cache.delete(cache.keys().next().value!);
    cache.set(
      id,
      fetch("/api/v1/preview/" + id).then(async (r) => {
        if (!r.ok) return null;
        if (r.headers.get("content-type")?.includes("image"))
          return new Promise<string>((resolve, reject) => {
            const reader = new FileReader();
            reader.onload = () => resolve(String(reader.result));
            reader.onerror = () => reject(reader.error);
            r.blob()
              .then((b) => reader.readAsDataURL(b))
              .catch(reject);
          });
        return r.json();
      }),
    );
  }
  return cache.get(id)!;
}
function setup(g: Geometry, overlay?: number[]) {
  const scene = new T.Scene(),
    camera = new T.PerspectiveCamera(32, 1, 0.02, 100);
  const geo = new T.BufferGeometry();
  geo.setAttribute("position", new T.Float32BufferAttribute(g.positions, 3));
  geo.setIndex(g.indices);
  geo.computeBoundingBox();
  const center = geo.boundingBox!.getCenter(new T.Vector3());
  geo.center();
  geo.computeBoundingSphere();
  geo.computeVertexNormals();
  const mat = new T.MeshStandardMaterial({
    color: new T.Color(...g.color),
    side: T.DoubleSide,
    metalness: 0.25,
    roughness: 0.33,
  });
  const mesh = new T.Mesh(geo, mat);
  mesh.scale.setScalar(1 / geo.boundingSphere!.radius);
  let layer: T.Mesh<T.BufferGeometry, T.MeshBasicMaterial> | undefined;
  if (overlay && overlay.length === g.positions.length) {
    const wire = new T.BufferGeometry();
    wire.setAttribute("position", new T.Float32BufferAttribute(overlay, 3));
    wire.setIndex(g.indices);
    wire.translate(-center.x, -center.y, -center.z);
    layer = new T.Mesh(
      wire,
      new T.MeshBasicMaterial({
        color: 0x5dffdc,
        wireframe: true,
        transparent: true,
        opacity: 0.42,
        depthWrite: false,
      }),
    );
    mesh.add(layer);
  }
  scene.add(mesh, new T.HemisphereLight(0xf6faff, 0x55516d, 1.1));
  const light = (
    color: number,
    intensity: number,
    x: number,
    y: number,
    z: number,
  ) => {
    const l = new T.DirectionalLight(color, intensity);
    l.position.set(x, y, z);
    scene.add(l);
  };
  light(0xfff4ed, 3, -3, 4, 2);
  light(0x99caff, 3, 4, 1, 0);
  light(0xeee5ff, 4, 1, 3, -2);
  camera.position.set(0.3, 0.2, 4.1);
  camera.lookAt(0, 0, 0);
  return {
    scene,
    camera,
    mat,
    dispose: () => {
      geo.dispose();
      mat.dispose();
      layer?.geometry.dispose();
      layer?.material.dispose();
    },
  };
}
export function Thumb({ id }: { id: string }) {
  const host = useRef<HTMLSpanElement>(null);
  const [visible, show] = useState(false);
  useEffect(() => {
    const observer = new IntersectionObserver((entries) => {
      if (entries.some((e) => e.isIntersecting)) {
        show(true);
        observer.disconnect();
      }
    });
    observer.observe(host.current!);
    return () => observer.disconnect();
  }, []);
  const [url, set] = useState(thumbs.get(id));
  useEffect(() => {
    let active = true;
    if (visible && !thumbs.has(id))
      load(id)
        .then((g) => {
          if (!g || !active) return;
          if (typeof g === "string") return set(g);
          if (!thumbs.has(id)) {
            renderer ??= new T.WebGLRenderer({ alpha: true, antialias: true });
            renderer.setSize(146, 146);
            const s = setup(g);
            s.camera.position.z = 3.75;
            renderer.render(s.scene, s.camera);
            if (thumbs.size >= 96) thumbs.delete(thumbs.keys().next().value!);
            thumbs.set(id, renderer.domElement.toDataURL());
            s.dispose();
          }
          set(thumbs.get(id));
        })
        .catch(() => {});
    return () => {
      active = false;
    };
  }, [id, visible]);
  return (
    <span ref={host} className="thumb">
      {url ? <img src={url} alt="" /> : <Box />}
    </span>
  );
}
export function Viewer({ id, overlay }: { id: string; overlay?: number[] }) {
  const ref = useRef<HTMLDivElement>(null),
    reset = useRef(() => {}),
    toggle = useRef(() => {});
  const [mode, set] = useState("Loading preview…"),
    [wire, W] = useState(false),
    [full, F] = useState(false);
  useEffect(() => {
    const host = ref.current!;
    let active = true,
      cleanup = () => {};
    load(id)
      .then((g) => {
        if (!active) return;
        if (!g) return set("Preview unavailable");
        if (typeof g === "string") {
          set(g);
          return;
        }
        const r = new T.WebGLRenderer({ antialias: true, alpha: true });
        r.domElement.tabIndex = 0;
        r.domElement.setAttribute(
          "aria-label",
          "3D preview. Use arrow keys to orbit, plus and minus to zoom, Home to reset.",
        );
        r.domElement.setAttribute("role", "application");
        host.appendChild(r.domElement);
        r.setPixelRatio(Math.min(2, devicePixelRatio));
        const s = setup(g, overlay),
          c = new OrbitControls(s.camera, r.domElement);
        c.minDistance = 1.15;
        c.maxDistance = 12;
        r.domElement.onkeydown = (event) => {
          const key = event.key;
          if (
            ![
              "ArrowLeft",
              "ArrowRight",
              "ArrowUp",
              "ArrowDown",
              "=",
              "+",
              "-",
              "Home",
            ].includes(key) ||
            event.ctrlKey ||
            event.metaKey ||
            event.altKey
          )
            return;
          event.preventDefault();
          if (key === "Home") {
            c.reset();
            return;
          }
          const pos = new T.Spherical().setFromVector3(
            s.camera.position.clone().sub(c.target),
          );
          if (key === "ArrowLeft") pos.theta -= 0.12;
          if (key === "ArrowRight") pos.theta += 0.12;
          if (key === "ArrowUp") pos.phi -= 0.12;
          if (key === "ArrowDown") pos.phi += 0.12;
          if (key === "-") pos.radius *= 1.1;
          if (key === "+" || key === "=") pos.radius /= 1.1;
          pos.makeSafe();
          s.camera.position.setFromSpherical(pos).add(c.target);
          c.update();
        };
        const draw = () => r.render(s.scene, s.camera);
        c.addEventListener("change", draw);
        reset.current = () => {
          c.reset();
          draw();
        };
        toggle.current = () => {
          W((s.mat.wireframe = !s.mat.wireframe));
          draw();
        };
        const observer = new ResizeObserver(() => {
          let w = host.clientWidth,
            h = host.clientHeight;
          if (!w || !h) return;
          r.setSize(w, h);
          s.camera.aspect = w / h;
          s.camera.zoom = Math.min(1, w / h);
          s.camera.updateProjectionMatrix();
          draw();
        });
        observer.observe(host);
        cleanup = () => {
          observer.disconnect();
          c.dispose();
          s.dispose();
          r.dispose();
          r.forceContextLoss();
          r.domElement.remove();
        };
        set("3D");
      })
      .catch(() => set("Preview unavailable · Check WebGL"));
    return () => {
      active = false;
      cleanup();
    };
  }, [id, overlay]);
  return (
    <div
      className={"stage " + (full ? "full" : "")}
      onKeyDown={(e) => {
        if (e.key === "Escape") F(false);
      }}
    >
      <div className="render" ref={ref} />
      {mode !== "3D" && (
        <div className="render">
          {mode.startsWith("data:image/") ? (
            <img src={mode} alt="Raster preview" />
          ) : (
            mode
          )}
        </div>
      )}
      <div className="tag">{mode === "3D" ? "Perspective" : "Preview"}</div>
      <div className="tools">
        {mode === "3D" && (
          <>
            <button
              title="Toggle wireframe"
              aria-pressed={wire}
              className={wire ? "on" : ""}
              onClick={() => toggle.current()}
            >
              <Grid3x3 />
            </button>
            <button title="Reset camera" onClick={() => reset.current()}>
              <RotateCcw />
            </button>
          </>
        )}
        <button
          title={full ? "Collapse preview" : "Expand preview"}
          aria-expanded={full}
          onClick={() => F(!full)}
        >
          {full ? <Minimize /> : <Maximize />}
        </button>
      </div>
      {mode === "3D" && (
        <div className="hint">Drag to orbit　 ·　 Scroll to zoom</div>
      )}
    </div>
  );
}
