import { useState, useRef, useEffect, useCallback, useMemo, memo } from "react";
import TileLayer from "./TileLayer.jsx";
import { SymbolGlyph, markRadius } from "./Symbols.jsx";
import { detailTier, itemMarks } from "./canvas/detailTier.js";
import { STATUS, STATUS_RING, SYSTEM_HUE, systemFillOpacity, systemHue } from "../lib/vocabulary.js";
import { paperSize, toPaper, pointToPaper, paperDistanceToPoints } from "../lib/sheetGeometry.js";

export { SHEET_W, SHEET_H } from "../lib/sheetGeometry.js";

const MIN_SCALE = 0.25;
const MAX_SCALE = 6;

/* Whether this item has a place on the page at all.
   docs/specs/estimate-without-asking.md: a companion allowance has no
   position — nothing was read, so there is no coordinate and no
   evidence crop, and `x`/`y`/`path` are all null. The row says why the
   work is believed to be there instead.

   Without this guard such a line draws at an undefined position, which
   lands at the sheet's top-left corner. One visibly wrong marker costs
   the estimator's trust in every other marker on the page — the same
   argument ROADMAP 2.1 makes for extracting placements rather than
   estimating them. */
function located(item) {
  return Boolean(item.path?.length) || (Number.isFinite(item.x) && Number.isFinite(item.y));
}

function clamp(v, lo, hi) {
  return Math.min(hi, Math.max(lo, v));
}

function pathLength(points) {
  let total = 0;
  for (let i = 1; i < points.length; i += 1) {
    total += Math.hypot(points[i][0] - points[i - 1][0], points[i][1] - points[i - 1][1]);
  }
  return total;
}

/* --------------------------------------------------------------- */

/** The engine's reason is a full sentence that already says the sheet was
 *  not read and not counted, so the banner runs it straight into what to
 *  do next rather than prefixing "could not be read:" and saying it
 *  twice. Reasons end in a period (older stored ones too), and the
 *  banner supplies exactly one -- "counted.. Any items" is what
 *  appending ". " to a reason that carries its own produced. */
export function unreadableSentence(reason) {
  const trimmed = String(reason || "").trim().replace(/[.\s]+$/, "");
  return trimmed ? trimmed + "." : "";
}

/* The smallest comfortable pointer target, in paper units. A device
   mark is 6 units across and a 6-unit target is a miss waiting to
   happen, so anything smaller than this gets one transparent circle
   behind it. Medium and large marks are already big enough and stay a
   single element. */
const HIT_RADIUS = 10;

/* How large a collapsed cluster's mark may grow. A 400-placement item
   must stand out without swallowing the sheet. */
const CLUSTER_MAX_R = 24;

/* How far a pointer may travel between press and release and still
   count as a click rather than a pan. */
const DRAG_SLOP = 4;

/* How far outside the viewport a mark is still drawn. Generous, so a
   pan reveals marks that are already there rather than popping them
   in, but bounded -- a zoomed-in view must not render the thousands of
   placements that are nowhere near the screen. */
const CULL_MARGIN = 160;

/** One item's marks: every placement it was counted at.
 *
 *  Three channels, kept separate (CLAUDE.md): the FILL is the device
 *  system, the RING is the review status, the BADGE is a warning. The
 *  ring also carries a stroke treatment per status -- dashed for
 *  missing, doubled for approved, heavier for attention -- because the
 *  fill now has a hue of its own and status must survive a grayscale
 *  print without depending on hue.
 *
 *  One focusable element per item, never one per placement: a sheet
 *  with four hundred items must not become four thousand tab stops.
 *  The group carries the handlers, so a click on any mark selects the
 *  item it belongs to.
 *
 *  Memoised so approving one item re-renders that item's marks and
 *  nothing else on the sheet.
 *
 *  docs/specs/detections-on-the-drawing.md §6.5. */
const ItemMarks = memo(function ItemMarks({ item, sheet, tier, onScreen, selected, remote, dim, showWarning, onSelect, onHover }) {
  const marks = itemMarks(item);
  if (!marks.length) return null;

  const meta = STATUS[item.status] || STATUS.ready;
  const ring = STATUS_RING[item.status] || STATUS_RING.ready;
  const fill = systemHue(item.system);
  const fillOpacity = String(systemFillOpacity(item.system));
  /* An item standing for one placement has nothing to collapse: folding
     it would grow the mark and label it "1", which is louder than the
     thing it replaced rather than quieter. */
  const clustered = tier === "clustered" && marks.length > 1;
  const base = markRadius(item.symbol);

  /* Collapsed, the mark stands for the whole cluster, so it grows with
     the count -- capped, because a 400-placement item must not swallow
     the sheet. */
  const r = clustered ? Math.min(CLUSTER_MAX_R, base + 6 + Math.sqrt(marks.length)) : base;
  const width = selected ? ring.width + 1.4 : ring.width;

  /* Collapsed, there is one mark and it sits at the cluster's centre of
     gravity. Otherwise every placement draws -- less the ones nowhere
     near the screen, because the tier is chosen from what is in the
     viewport and a zoomed-in view would otherwise still render the
     thousands that are not. */
  const all = clustered
    ? [[marks.reduce((s, p) => s + p[0], 0) / marks.length, marks.reduce((s, p) => s + p[1], 0) / marks.length]]
    : marks;
  const drawn = clustered ? all : all.filter((p) => onScreen(pointToPaper(p, sheet)));
  if (!drawn.length) return null;
  const [bx, by] = pointToPaper(drawn[0], sheet);

  return (
    <g
      opacity={dim ? 0.18 : 1}
      style={{ cursor: "pointer" }}
      onClick={(e) => {
        e.stopPropagation();
        onSelect(item.id);
      }}
      onMouseLeave={() => onHover(null)}
      tabIndex={0}
      role="button"
      aria-label={`${item.name}, ${meta.label}, ${item.quantity} ${item.unit}`}
      onKeyDown={(e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          onSelect(item.id);
        }
      }}
    >
      {drawn.map((p, i) => {
        const [cx, cy] = pointToPaper(p, sheet);
        return (
          <g key={i} onMouseEnter={() => onHover({ id: item.id, at: [cx, cy] })}>
            {r < HIT_RADIUS && <circle cx={cx} cy={cy} r={HIT_RADIUS} fill="transparent" />}
            {/* Two tones, because the sheet is near-white and so is most
                of a rendered tile -- a white-only halo is invisible on
                exactly the page it has to read against. */}
            {selected && (
              <>
                <circle className="marker__halo" cx={cx} cy={cy} r={r + 4.6} fill="none" stroke={meta.color} strokeWidth="3.4" opacity="0.5" />
                <circle className="marker__halo" cx={cx} cy={cy} r={r + 3.2} fill="none" stroke="#fff" strokeWidth="1.8" opacity="0.95" />
              </>
            )}
            {remote && !selected && (
              <circle cx={cx} cy={cy} r={r + 3.5} fill="none" stroke={remote.color} strokeWidth="1.6" strokeDasharray="4 3" />
            )}
            <circle
              className={"marker__mark" + (selected ? " marker--selected" : "")}
              data-item-id={item.id}
              cx={cx}
              cy={cy}
              r={r}
              fill={fill}
              fillOpacity={fillOpacity}
              stroke={meta.color}
              strokeWidth={String(width)}
              {...(ring.dash ? { strokeDasharray: ring.dash } : {})}
            />
            {ring.double && (
              <circle
                className="marker__mark"
                data-item-id={item.id}
                cx={cx}
                cy={cy}
                r={Math.max(1.5, r - 3.2)}
                fill="none"
                stroke={meta.color}
                strokeWidth="1.1"
                strokeOpacity="0.85"
              />
            )}

            {/* What the collapsed mark stands for. Without it this is
                the single centroid marker the whole change exists to
                replace. */}
            {clustered && (
              <text
                x={cx}
                y={cy}
                fill={meta.color}
                fontSize={Math.max(9, r * 0.9)}
                fontWeight="700"
                textAnchor="middle"
                dominantBaseline="central"
                pointerEvents="none"
              >
                {marks.length}
              </text>
            )}

            {/* Close in, the disc is wide enough for the drafting
                symbol, so device type stops depending on colour. */}
            {tier === "glyph" && (
              <g className="marker__glyph" transform={`translate(${cx} ${cy}) scale(${(r * 1.55) / 26})`} pointerEvents="none">
                <SymbolGlyph kind={item.symbol} color={meta.color} />
              </g>
            )}
          </g>
        );
      })}

      {/* Once per item. Forty-seven exclamation marks is noise, not a
          warning. */}
      {item.warnings?.length > 0 && showWarning && (
        <g className="marker__badge" transform={`translate(${bx + r * 0.72} ${by - r * 0.72})`} aria-hidden="true">
          <circle r="5" fill={meta.color} stroke="#fff" strokeWidth="1.5" />
          <text y="0.4" fill="#fff" fontSize="7.5" fontWeight="700" textAnchor="middle" dominantBaseline="central">
            !
          </text>
        </g>
      )}
    </g>
  );
});

export default function BlueprintCanvas({
  sheet,
  items,
  selectedId,
  onSelect,
  layers,
  tool,
  onCalibrate,
  remoteSelections,
  searchTerm,
}) {
  const viewportRef = useRef(null);
  const [view, setView] = useState({ scale: 1, tx: 0, ty: 0 });
  const [size, setSize] = useState({ w: 900, h: 600 });
  const [panning, setPanning] = useState(false);
  const [hover, setHover] = useState(null);
  const [calibPoints, setCalibPoints] = useState([]);
  const dragRef = useRef(null);
  const draggedRef = useRef(false);

  /* --- fit ------------------------------------------------------ */

  /* Every coordinate this component draws is in PAPER units: the page's
     real aspect at 1000 wide (sheetGeometry.paperSize). Items are stored
     in 1000 x 750 sheet space and converted at each draw site, so the
     numbers in the store never move. */
  const paper = paperSize(sheet);

  const fit = useCallback(
    (w = size.w, h = size.h) => {
      const pad = 48;
      const scale = Math.min((w - pad * 2) / paper.w, (h - pad * 2) / paper.h);
      setView({ scale, tx: (w - paper.w * scale) / 2, ty: (h - paper.h * scale) / 2 });
    },
    [size.w, size.h, paper.w, paper.h]
  );

  useEffect(() => {
    const el = viewportRef.current;
    if (!el) return undefined;
    const ro = new ResizeObserver(([entry]) => {
      const { width, height } = entry.contentRect;
      setSize({ w: width, h: height });
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const bootRef = useRef(false);
  useEffect(() => {
    if (size.w > 0 && !bootRef.current) {
      bootRef.current = true;
      fit(size.w, size.h);
    }
  }, [size, fit]);

  // Pages differ in aspect now, so a sheet whose paper is a different
  // shape from the last one gets fitted again; same-shaped sheets keep
  // the estimator's zoom, as before.
  const paperRef = useRef(`${paper.w}x${paper.h}`);
  useEffect(() => {
    const key = `${paper.w}x${paper.h}`;
    if (bootRef.current && paperRef.current !== key) fit();
    paperRef.current = key;
  }, [paper.w, paper.h, fit]);

  useEffect(() => {
    setCalibPoints([]);
  }, [tool, sheet.id]);

  /* Bring the selected marker into view (DESIGN.md, "Blueprint and table
     synchronization"). A selection can arrive from the table, from "Open
     next issue", or from J/K, with the marker anywhere on the page --
     and with nothing reading selectedId here, it used to land clipped
     at the edge or off screen entirely. When the marker is outside the
     viewport, pan so it sits at the centre, keeping the estimator's
     zoom. When it is already visible -- a click on the marker itself --
     leave the view alone: a canvas that jumps on every click is one you
     stop clicking. Declared after the boot effect above so a selection
     present on mount (a deep link) is applied to the fitted view. */
  useEffect(() => {
    if (!selectedId || !bootRef.current) return;
    const it = items.find((i) => i.id === selectedId && !i.path);
    if (!it) return;
    const at = toPaper({ x: it.x, y: it.y }, sheet);
    setView((v) => {
      const sx = v.tx + at.x * v.scale;
      const sy = v.ty + at.y * v.scale;
      const margin = 24;
      if (sx >= margin && sx <= size.w - margin && sy >= margin && sy <= size.h - margin) return v;
      return { ...v, tx: size.w / 2 - at.x * v.scale, ty: size.h / 2 - at.y * v.scale };
    });
    // Only a change of selection (or of sheet) moves the view; a pan or
    // zoom the estimator makes afterwards must not be undone by a
    // re-render.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedId, sheet.id]);

  /* --- imperative zoom API through window events ----------------- */

  const zoomAt = useCallback((factor, cx, cy) => {
    setView((v) => {
      const next = clamp(v.scale * factor, MIN_SCALE, MAX_SCALE);
      const k = next / v.scale;
      return { scale: next, tx: cx - (cx - v.tx) * k, ty: cy - (cy - v.ty) * k };
    });
  }, []);

  useEffect(() => {
    function onCmd(e) {
      const { type } = e.detail || {};
      if (type === "in") zoomAt(1.25, size.w / 2, size.h / 2);
      if (type === "out") zoomAt(0.8, size.w / 2, size.h / 2);
      if (type === "fit") fit();
    }
    window.addEventListener("canvas-cmd", onCmd);
    return () => window.removeEventListener("canvas-cmd", onCmd);
  }, [zoomAt, fit, size]);

  /* --- pointer --------------------------------------------------- */

  /** A screen position as a point on the paper (paper units). */
  function toPaperPoint(clientX, clientY) {
    const rect = viewportRef.current.getBoundingClientRect();
    return {
      x: (clientX - rect.left - view.tx) / view.scale,
      y: (clientY - rect.top - view.ty) / view.scale,
    };
  }

  function onWheel(e) {
    e.preventDefault();
    const rect = viewportRef.current.getBoundingClientRect();
    const cx = e.clientX - rect.left;
    const cy = e.clientY - rect.top;
    zoomAt(e.deltaY < 0 ? 1.12 : 0.89, cx, cy);
  }

  function onPointerDown(e) {
    if (tool === "calibrate") return;
    dragRef.current = { x: e.clientX, y: e.clientY, tx: view.tx, ty: view.ty, moved: 0 };
    setPanning(true);
    e.currentTarget.setPointerCapture?.(e.pointerId);
  }

  function onPointerMove(e) {
    if (!dragRef.current) return;
    const d = dragRef.current;
    d.moved = Math.max(d.moved, Math.hypot(e.clientX - d.x, e.clientY - d.y));
    setView((v) => ({ ...v, tx: d.tx + (e.clientX - d.x), ty: d.ty + (e.clientY - d.y) }));
  }

  function onPointerUp(e) {
    /* Remembered for the click that follows: a drag that began on a
       mark must pan the sheet, not select the device it started on.
       Marks now cover most of a populated bay, so without this a pan
       is impossible there and every attempt swaps the item panel. */
    draggedRef.current = (dragRef.current?.moved || 0) > DRAG_SLOP;
    dragRef.current = null;
    setPanning(false);
    if (e.currentTarget.hasPointerCapture?.(e.pointerId)) e.currentTarget.releasePointerCapture(e.pointerId);
  }

  /** A mark's click, filtered: a press that travelled was a pan. */
  const selectFromMark = useCallback(
    (id) => {
      if (draggedRef.current) {
        draggedRef.current = false;
        return;
      }
      onSelect(id);
    },
    [onSelect]
  );

  function onClick(e) {
    if (tool !== "calibrate") return;
    const p = toPaperPoint(e.clientX, e.clientY);
    const next = [...calibPoints, [p.x, p.y]];
    if (next.length === 2) {
      // The two clicks are paper points; what goes up is the distance
      // between them in the page's own points, so a calibrated scale
      // is expressed against the real page rather than the 1000-wide
      // paper the canvas happens to draw.
      onCalibrate(paperDistanceToPoints(pathLength(next), sheet));
      setCalibPoints([]);
    } else {
      setCalibPoints(next);
    }
  }

  /* --- derived --------------------------------------------------- */

  const visible = useMemo(
    () =>
      items.filter((it) => {
        if (it.sheetId !== sheet.id) return false;
        /* The system toggles filter what is DRAWN, never what is
           counted -- same contract the status layers above keep. An
           older caller passes no `systems` map at all, which means
           everything is on rather than nothing is.
           docs/specs/detections-on-the-drawing.md §6.4.1. */
        if (layers.systems) {
          const bucket = SYSTEM_HUE[it.system] ? it.system : "Unknown";
          if (layers.systems[bucket] === false) return false;
        }
        if (it.status === "approved") return layers.approved;
        if (it.status === "rejected") return layers.rejected;
        return layers.detected;
      }),
    [items, sheet.id, layers]
  );

  /* How much detail the marks carry, decided by how many of them land
     in the viewport rather than by the zoom factor alone. That is what
     makes the layer and system toggles load-bearing: switching a system
     off drops below the budget and buys the detailed view at the same
     zoom. docs/specs/detections-on-the-drawing.md §6.4. */
  const pointItems = useMemo(() => visible.filter((it) => !it.path), [visible]);
  const tierRef = useRef("individual");
  const { tier, marksInView } = useMemo(() => {
    /* Carrying the current tier in gives the threshold hysteresis:
       without it, panning along the edge of a dense bay crosses the
       budget repeatedly and the whole sheet collapses and expands
       several times in one drag. */
    const next = detailTier({ items: pointItems, sheet, view, size, current: tierRef.current });
    tierRef.current = next.tier;
    return next;
  }, [pointItems, sheet, view, size]);

  /** Whether a paper point is near enough the viewport to be worth
   *  drawing. Shared with every mark so the arithmetic happens once. */
  const onScreen = useCallback(
    ([px, py]) => {
      const x = px * view.scale + view.tx;
      const y = py * view.scale + view.ty;
      return x > -CULL_MARGIN && x < size.w + CULL_MARGIN && y > -CULL_MARGIN && y < size.h + CULL_MARGIN;
    },
    [view.scale, view.tx, view.ty, size.w, size.h]
  );

  const dimmed = (it) =>
    searchTerm && !(it.name + " " + it.description + " " + it.system).toLowerCase().includes(searchTerm.toLowerCase());

  const scaleUnknown = sheet.scale === "none" || sheet.scale === "mixed";

  return (
    <div
      ref={viewportRef}
      className={"viewport" + (panning ? " viewport--panning" : "") + (tool === "calibrate" ? " viewport--measuring" : "")}
      onWheel={onWheel}
      onPointerDown={onPointerDown}
      onPointerMove={onPointerMove}
      onPointerUp={onPointerUp}
      onPointerLeave={onPointerUp}
      onClick={onClick}
      role="application"
      aria-label={`Blueprint canvas for sheet ${sheet.number}`}
    >
      <div
        className="stage"
        style={{ transform: `translate(${view.tx}px, ${view.ty}px) scale(${view.scale})` }}
      >
        <div className="sheetpaper" style={{ width: paper.w, height: paper.h }}>
          {/* The real page, as tiles, under every marker. It shares this
              transformed paper with the SVG, so a marker at (x, y) sits
              on the pixel the engine counted. Before the render lands it
              is blank paper carrying the sheet's number. */}
          <TileLayer sheet={sheet} view={view} size={size} />
          <svg className="sheetpaper__markers" width={paper.w} height={paper.h} viewBox={`0 0 ${paper.w} ${paper.h}`}>
            {/* measured runs */}
            {layers.measurements &&
              visible
                .filter((it) => it.path?.length)
                .map((it) => {
                  const meta = STATUS[it.status];
                  const sel = it.id === selectedId;
                  const path = it.path.map((p) => pointToPaper(p, sheet));
                  const mid = path[Math.floor(path.length / 2)];
                  return (
                    <g key={it.id + "-path"} opacity={dimmed(it) ? 0.18 : 1}>
                      <polyline
                        points={path.map((p) => p.join(",")).join(" ")}
                        fill="none"
                        stroke={meta.color}
                        strokeWidth={sel ? 4.5 : 3}
                        strokeLinejoin="round"
                        strokeLinecap="round"
                        strokeDasharray={it.status === "missing" ? "9 6" : undefined}
                        opacity={sel ? 1 : 0.85}
                      />
                      {path.map((p, i) => (
                        <circle key={i} cx={p[0]} cy={p[1]} r="3.4" fill="#fff" stroke={meta.color} strokeWidth="2" />
                      ))}
                      <g transform={`translate(${mid[0] + 10} ${mid[1] - 10})`}>
                        <rect x="0" y="-13" width="74" height="19" rx="3" fill="#fff" stroke={meta.color} strokeWidth="1.1" />
                        <text x="6" y="0" fill={meta.color} fontSize="12" fontWeight="700">
                          {it.quantity} {it.unit}
                        </text>
                      </g>
                    </g>
                  );
                })}

            {/* Every counted placement, one mark each. An item stands for
                a cluster, and a single marker at its centroid tells the
                estimator nothing about where the devices are -- the
                centroid of a run that wraps a corridor sits in a room
                with none of them in it. */}
            {pointItems
              .map((it) => (
                <ItemMarks
                  key={it.id}
                  item={it}
                  sheet={sheet}
                  tier={tier}
                  onScreen={onScreen}
                  selected={it.id === selectedId}
                  remote={remoteSelections.find((r) => r.itemId === it.id)}
                  dim={dimmed(it)}
                  showWarning={Boolean(layers.warnings)}
                  onSelect={selectFromMark}
                  onHover={setHover}
                />
              ))}

            {/* calibration in progress */}
            {calibPoints.length === 1 && (
              <circle cx={calibPoints[0][0]} cy={calibPoints[0][1]} r="5" fill="none" stroke="#23528f" strokeWidth="2" />
            )}
          </svg>
        </div>
      </div>

      {/* hover tooltip */}
      {hover &&
        (() => {
          const it = items.find((i) => i.id === hover.id);
          if (!it || it.path) return null;
          const meta = STATUS[it.status];
          /* The placement under the cursor, not the item's first one --
             on a corridor run those can be most of a sheet apart, and a
             label floating over a different device is worse than none. */
          const [ax, ay] = hover.at;
          return (
            <div className="tooltip" style={{ left: view.tx + ax * view.scale, top: view.ty + ay * view.scale - 22 }}>
              {it.name}
              <span>
                {it.quantity} {it.unit} · {meta.label}
              </span>
            </div>
          );
        })()}

      {/* A sheet the processing could not read says so. Without this it
          would render as a sheet with nothing on it, and an empty sheet
          reads as a finished one — the silence-is-completeness failure
          the review workspace exists to prevent. */}
      {sheet.unreadableReason ? (
        <div className="overlay" style={{ top: 14, left: 14, right: 176 }}>
          <div className="banner banner--missing">
            <div style={{ flex: 1 }}>
              <strong>Nothing was read from {sheet.number}</strong>
              <p>
                {unreadableSentence(sheet.unreadableReason)} Any items it carries are not in this
                takeoff, so count them by hand or replace the sheet with a clearer copy.
              </p>
            </div>
          </div>
        </div>
      ) : null}

      {/* scale banner */}
      {!sheet.unreadableReason && scaleUnknown && (
        <div className="overlay" style={{ top: 14, left: 14, right: 176 }}>
          <div className={"banner " + (sheet.scale === "none" ? "banner--missing" : "banner--attention")}>
            <div style={{ flex: 1 }}>
              <strong>{sheet.scale === "none" ? "Missing scale" : "Scale needs confirmation"}</strong>
              <p>
                {sheet.scale === "none"
                  ? `${sheet.number} has no scale label, so measured items on this sheet are estimates only. Set the scale or calibrate against a known dimension.`
                  : `${sheet.number} shows two scale labels, so measured conduit lengths may be incorrect. Select the scale for the warehouse plan before approving its measured items.`}
              </p>
            </div>
            <button
              className="btn"
              style={{ flex: "0 0 auto" }}
              onClick={() => window.dispatchEvent(new CustomEvent("open-scale"))}
            >
              {sheet.scale === "none" ? "Set scale" : "Confirm scale"}
            </button>
          </div>
        </div>
      )}

      {tool === "calibrate" && (
        <div className="overlay" style={{ top: 14, left: "50%", transform: "translateX(-50%)" }}>
          <div className="banner" style={{ borderColor: "var(--blue-line)", borderLeft: "3px solid var(--blue)", borderRadius: "0 6px 6px 0" }}>
            <div>
              <strong>Calibrating</strong>
              <p>
                {calibPoints.length === 0
                  ? "Click the first end of a dimension you know."
                  : "Now click the other end."}
              </p>
            </div>
          </div>
        </div>
      )}

      {/* Which detail tier is showing. Without it an estimator cannot
          tell a device filtered away from one folded inside a grouped
          mark. docs/specs/detections-on-the-drawing.md §6.4.1. */}
      <div className="overlay tierbadge" style={{ left: 14, top: 14 }}>
        {tier === "clustered" ? "Grouped by item" : "Every placement"}
        <span className="tabular"> · {marksInView} on screen</span>
      </div>

      {/* legend */}
      {layers.legend && (
        <div className="overlay legend" style={{ left: 14, bottom: 14 }}>
          <h4>Review status</h4>
          {/* Drawn as the ring an estimator actually sees. Status is no
              longer a block of colour: beside a coloured fill it is the
              stroke treatment that carries the label in grayscale, and
              a legend showing solid swatches would describe a rendering
              that no longer exists. */}
          {["missing", "attention", "ready", "approved"].map((k) => (
            <div className="legend__row" key={k}>
              <svg width="16" height="16" aria-hidden="true">
                <circle
                  data-status={k}
                  cx="8"
                  cy="8"
                  r="5.6"
                  fill={SYSTEM_HUE.Unknown}
                  fillOpacity="0.3"
                  stroke={STATUS[k].color}
                  strokeWidth={STATUS_RING[k].width}
                  {...(STATUS_RING[k].dash ? { strokeDasharray: STATUS_RING[k].dash } : {})}
                />
                {STATUS_RING[k].double && (
                  <circle cx="8" cy="8" r="2.6" fill="none" stroke={STATUS[k].color} strokeWidth="1.1" />
                )}
              </svg>
              {STATUS[k].label}
            </div>
          ))}
          <div className="legend__note">The disc's fill is the device system; switch one off under Layers.</div>
          <h4 style={{ marginTop: 9 }}>Overlay</h4>
          <div className="legend__row">
            <svg width="16" height="10">
              <line x1="0" y1="5" x2="16" y2="5" stroke="#b0322a" strokeWidth="2.4" strokeDasharray="5 3" />
            </svg>
            Unverified measurement
          </div>
          <div className="legend__row">
            <svg width="16" height="12">
              <circle cx="8" cy="6" r="5" fill="#9c5f06" />
              <text x="8" y="6" fill="#fff" fontSize="7" fontWeight="700" textAnchor="middle" dominantBaseline="central">
                !
              </text>
            </svg>
            Item has a warning
          </div>
        </div>
      )}

      {/* minimap */}
      <div className="overlay minimap" style={{ right: 14, bottom: 14 }}>
        <div className="minimap__frame" style={{ width: 136, height: 136 * (paper.h / paper.w) }}>
          {/* Same coordinate guard the markers use. A dot at 0,0 would
              be a claim that something sits in the sheet's top-left
              corner. */}
          {visible.filter(located).map((it) => {
            const [px, py] = it.path?.length ? pointToPaper(it.path[0], sheet) : pointToPaper([it.x, it.y], sheet);
            return (
              <span
                key={it.id}
                className="minimap__dot"
                style={{
                  left: (px / paper.w) * 100 + "%",
                  top: (py / paper.h) * 100 + "%",
                  background: STATUS[it.status].color,
                }}
              />
            );
          })}
          <div
            className="minimap__view"
            style={{
              left: clamp((-view.tx / view.scale / paper.w) * 100, 0, 100) + "%",
              top: clamp((-view.ty / view.scale / paper.h) * 100, 0, 100) + "%",
              width: clamp((size.w / view.scale / paper.w) * 100, 0, 100) + "%",
              height: clamp((size.h / view.scale / paper.h) * 100, 0, 100) + "%",
            }}
          />
        </div>
      </div>
    </div>
  );
}
