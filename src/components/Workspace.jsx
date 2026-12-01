import { useCallback, useEffect, useMemo, useState } from "react";
import { SYSTEMS, SYSTEM_HUE } from "../lib/vocabulary.js";
import { Link, useNavigate } from "react-router-dom";
import { useWorkspaceContext } from "./project/useWorkspaceContext.js";
import { useConversationView, useConversationScreenContext } from "./conversation/screenContext.jsx";
import TopBar from "./TopBar.jsx";
import SheetsRail from "./SheetsRail.jsx";
import CanvasPane, { canvasCmd } from "./CanvasPane.jsx";
import ItemDetailPanel from "./ItemDetailPanel.jsx";
import SummaryDrawer from "./SummaryDrawer.jsx";
import FinishReviewModal from "./FinishReviewModal.jsx";
import { ScaleModal, EvidenceModal, DeleteModal, HelpModal } from "./MiscModals.jsx";
import ApplyNotesBanner from "./notes/ApplyNotesBanner.jsx";
import { unappliedContextNotes } from "./notes/noteVocabulary.js";

/** The review workspace itself (spec §5, screen F) — everything between
 *  signing in and Finish review. Owns local UI state only (filters,
 *  modals, the in-progress edit draft); the store subscription and the
 *  cross-view selection now live in ProjectWorkspaceLayout, shared with
 *  every other view of the same project (the takeoff spreadsheet is the
 *  next one), reached here through useWorkspaceContext(). */
export default function Workspace() {
  const {
    snapshot, loading, loadError, saved, toast, dismissToast,
    itemError, clearItemError, setPresenceTarget, refresh,
    deleteItem, editItem, setScale, undo, redo, applyProposal,
    me, sheetId, setSheetId, selectedItemId, selectItem, project, projectId,
    store, phases,
  } = useWorkspaceContext();
  const navigate = useNavigate();

  // Moving one item to another phase: a takeoff mutation like any
  // other, so it goes through the store, lands in the action log, and
  // refreshes both the snapshot and the phase list the field reads.
  const setItemPhase = useCallback(
    async (itemId, phaseId) => {
      if (typeof store.setItemPhase !== "function") return;
      await store.setItemPhase(itemId, phaseId);
      await refresh();
    },
    [store, refresh],
  );

  // Notes (Task 4's listNotes/createNote/updateNote/deleteNote) sit
  // outside the polled review snapshot -- a note write never changes the
  // takeoff -- so this screen fetches them itself, the same way
  // NotesWorkspace.jsx does, purely to know whether the apply banner
  // below has anything to show. It never writes a note or triggers a
  // re-run itself; ApplyNotesBanner's action here is a link, not a
  // button, so there is exactly one place a re-run gets triggered from.
  const [notes, setNotes] = useState([]);
  useEffect(() => {
    let alive = true;
    store
      .listNotes(projectId)
      .then((rows) => {
        if (alive) setNotes(rows);
      })
      .catch(() => {
        /* the banner just doesn't show; NotesWorkspace surfaces the real error */
      });
    return () => {
      alive = false;
    };
  }, [store, projectId]);
  const unappliedNotes = unappliedContextNotes(notes);

  const [filter, setFilter] = useState("all");
  const [sheetQuery, setSheetQuery] = useState("");
  const [railOpen, setRailOpen] = useState(true);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [tool, setTool] = useState("pan");
  const [canvasQuery, setCanvasQuery] = useState("");
  const [showFind, setShowFind] = useState(false);
  /* `systems` filters which device systems are drawn on the canvas —
     every one on by default, and like the layers above it changes
     nothing that is counted.
     docs/specs/detections-on-the-drawing.md §6.4.1. */
  const [layers, setLayers] = useState({
    detected: true, approved: true, rejected: false, measurements: true, warnings: true, legend: true,
    systems: Object.fromEntries(Object.keys(SYSTEM_HUE).map((k) => [k, true])),
  });
  const [menu, setMenu] = useState(null);
  const [modal, setModal] = useState(null);
  const [edit, setEdit] = useState(null);
  const [ack, setAck] = useState(false);

  useConversationView({ filter: null, search: canvasQuery });

  // Spec §12: the blueprint stays the largest element. Under 1440px the
  // open panel would leave the canvas narrower than the two side panels,
  // so opening it collapses the sheets rail; the estimator can reopen
  // the rail, and the choice is theirs from then on.
  const { panelOpen } = useConversationScreenContext();
  useEffect(() => {
    if (panelOpen && window.innerWidth < 1440) setRailOpen(false);
  }, [panelOpen]);

  const sheets = snapshot?.sheets ?? [];
  const items = snapshot?.items ?? [];
  const sheet = sheets.find((s) => s.id === sheetId) ?? sheets[0] ?? null;
  const sel = items.find((i) => i.id === selectedItemId) ?? null;

  const resolveForItem = (text) => store.resolveItem(sel.id, text);
  const applyForItem = (proposal, opts) => applyProposal(sel.id, proposal, opts);
  const alsoMatchingItemId = sel
    ? (items.find((i) => i.sourceTag && i.sourceTag === sel.sourceTag && i.sheetId !== sel.sheetId && i.status !== "approved")?.id ?? null)
    : null;

  useEffect(() => {
    setPresenceTarget(sheetId, selectedItemId);
  }, [sheetId, selectedItemId, setPresenceTarget]);

  const others = snapshot?.presence ?? [];
  /* Memoised, with `select` below, because the canvas now draws one
     mark per placement and memoises each item's marks on its props. A
     fresh array or function identity here re-renders every mark on the
     sheet on every keystroke in find-on-sheet.
     docs/specs/detections-on-the-drawing.md §6.6. */
  const remoteSelections = useMemo(
    () => others.filter((p) => p.sheetId === sheetId && p.itemId).map((p) => ({ itemId: p.itemId, color: p.color, name: p.name })),
    [others, sheetId]
  );

  const select = useCallback(
    (id) => {
      selectItem(id);
      setEdit(null);
      clearItemError();
    },
    [selectItem, clearItemError]
  );

  function step(dir) {
    const list = items.filter((i) => i.sheetId === sheetId);
    if (!list.length) return;
    const i = list.findIndex((x) => x.id === selectedItemId);
    select(list[i === -1 ? 0 : (i + dir + list.length) % list.length].id);
  }

  function nextIssue() {
    const it = items.find((i) => i.status === "missing" && !i.rejected) || items.find((i) => i.status === "attention" && !i.rejected);
    if (it) select(it.id);
  }

  async function refreshItem() {
    await refresh();
    clearItemError();
  }

  function startEdit(item) {
    setEdit({ system: item.system, category: item.category, quantity: item.quantity, notes: item.notes || "", symbol: item.symbol });
  }

  async function saveEdit(item) {
    if (!edit) return;
    const changes = { system: edit.system, category: edit.category, quantity: Number(edit.quantity) || 0, notes: edit.notes, symbol: edit.symbol };
    const res = await editItem(item.id, changes, item.version);
    if (res) setEdit(null);
  }

  async function confirmDelete(item) {
    const res = await deleteItem(item.id, item.version);
    if (res) {
      if (selectedItemId === item.id) selectItem(null);
      setModal(null);
    }
  }

  async function doUndo() {
    try {
      await undo();
    } catch {
      /* saved-state already reflects the failure; nothing else to do */
    }
  }
  async function doRedo() {
    try {
      await redo();
    } catch {
      /* same as doUndo */
    }
  }

  async function applyScale(value) {
    try {
      await setScale(sheet.id, value);
      setModal(null);
      setTool("pan");
    } catch {
      /* saved-state already reflects the failure */
    }
  }

  useEffect(() => {
    const openScale = () => setModal({ kind: "scale" });
    window.addEventListener("open-scale", openScale);
    return () => window.removeEventListener("open-scale", openScale);
  }, []);

  useEffect(() => {
    function onKey(e) {
      const t = document.activeElement;
      const typing = t && (t.tagName === "INPUT" || t.tagName === "TEXTAREA" || t.tagName === "SELECT" || t.isContentEditable);
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "z") {
        e.preventDefault();
        if (e.shiftKey) doRedo();
        else doUndo();
        return;
      }
      // The decision box takes focus by itself only on an unclassified
      // item, and on E (say-what-it-is spec). While it holds focus the
      // single-key shortcuts below are suppressed, as in any text field;
      // Escape blurs it -- one press and they work again -- before the
      // typing early-return would otherwise swallow the Escape entirely.
      if (e.key === "Escape" && t?.id === "decision-box") { t.blur(); return; }
      if (typing || e.metaKey || e.ctrlKey) return;
      if (e.key === "Escape") { setModal(null); setMenu(null); setEdit(null); return; }
      if (e.key === "a" && sel) window.dispatchEvent(new CustomEvent("decision-cmd", { detail: { type: "confirm" } }));
      else if (e.key === "e" && sel) window.dispatchEvent(new CustomEvent("decision-cmd", { detail: { type: "focus" } }));
      else if (e.key === "r" && sel) window.dispatchEvent(new CustomEvent("decision-cmd", { detail: { type: "reject" } }));
      else if (e.key === "j") step(1);
      else if (e.key === "k") step(-1);
      else if (e.key === "+" || e.key === "=") canvasCmd("in");
      else if (e.key === "-") canvasCmd("out");
      else if (e.key === "0") canvasCmd("fit");
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  if (loading) {
    return (
      <div className="app">
        <p style={{ margin: "auto", fontSize: 14, color: "var(--ink-2)" }}>Loading this project…</p>
      </div>
    );
  }

  if (loadError || !sheet) {
    return (
      <div className="app">
        <div style={{ margin: "auto", textAlign: "center", maxWidth: 360 }}>
          <p style={{ fontSize: 14, color: "var(--ink-2)", marginBottom: 12 }}>{loadError || "This project has no sheets yet."}</p>
          <button className="btn btn--primary" onClick={refresh}>Try again</button>
        </div>
      </div>
    );
  }

  const totals = snapshot.totals;
  const counts = {
    missing: totals.missingCount,
    attention: totals.attentionCount,
    ready: Math.max(totals.remainingCount - totals.attentionCount - totals.missingCount, 0),
    approved: totals.approvedCount,
    rejected: items.filter((i) => i.rejected).length,
  };
  const blocking = items.filter((i) => i.status === "missing" && !i.rejected);
  const soft = items.filter((i) => i.status === "attention" && !i.rejected);
  const bySystem = SYSTEMS.map((s) => {
    const list = items.filter((i) => i.system === s);
    return { system: s, approved: list.filter((i) => i.status === "approved" && !i.rejected).length, total: list.length };
  }).filter((r) => r.total);
  const overall = counts.missing ? "missing" : counts.attention ? "attention" : counts.ready ? "ready" : "approved";
  const itemsOnSheet = items.filter((i) => i.sheetId === sheetId);
  const stepIndex = itemsOnSheet.findIndex((i) => i.id === selectedItemId) + 1;

  return (
    <div className="app">
      <p className="too-narrow">Use a larger screen to review drawings. This workspace needs at least 1024px of width.</p>

      <TopBar
        overall={overall}
        {...(project?.name ? { title: project.name } : {})}
        {...(project?.revisionSetLabel ? { subtitle: `Active set: ${project.revisionSetLabel}` } : {})}
        saved={saved}
        me={me}
        presence={others}
        undoState={snapshot.undo}
        onUndo={doUndo}
        onRedo={doRedo}
        onHelp={() => setModal({ kind: "help" })}
        onFinish={() => setModal({ kind: "finish" })}
      />

      <ApplyNotesBanner
        count={unappliedNotes.length}
        action={
          <Link className="btn btn--primary" to={`/projects/${projectId}/notes`}>
            Review in notes & assumptions
          </Link>
        }
      />

      <div className="workspace">
        <SheetsRail
          sheets={sheets}
          items={items}
          sheetId={sheetId}
          onSelectSheet={setSheetId}
          filter={filter}
          onFilter={setFilter}
          query={sheetQuery}
          onQuery={setSheetQuery}
          open={railOpen}
          onToggleOpen={() => setRailOpen((v) => !v)}
        />

        <CanvasPane
          sheet={sheet}
          items={items}
          selId={selectedItemId}
          onSelect={select}
          layers={layers}
          onLayersChange={setLayers}
          tool={tool}
          onToolChange={setTool}
          canvasQuery={canvasQuery}
          onCanvasQuery={setCanvasQuery}
          showFind={showFind}
          onToggleFind={() => setShowFind((v) => !v)}
          menu={menu}
          onToggleMenu={setMenu}
          remoteSelections={remoteSelections}
          onCalibrate={() => setModal({ kind: "scale" })}
        />

        <ItemDetailPanel
          sel={sel}
          sheets={sheets}
          currentSheet={sheet}
          edit={edit}
          onStartEdit={startEdit}
          onChangeEdit={setEdit}
          onSaveEdit={saveEdit}
          onCancelEdit={() => setEdit(null)}
          onResolve={resolveForItem}
          onApplyProposal={applyForItem}
          onUndo={doUndo}
          onSelectItem={(id) => { const it = items.find((i) => i.id === id); if (it) { setSheetId(it.sheetId); selectItem(id); } }}
          alsoMatchingItemId={alsoMatchingItemId}
          onRequestDelete={(item) => setModal({ kind: "delete", item })}
          onShowEvidence={(item) => setModal({ kind: "evidence", item })}
          onStep={step}
          stepIndex={stepIndex}
          stepCount={itemsOnSheet.length}
          itemError={itemError}
          onRefreshItem={refreshItem}
          onDismissItemError={clearItemError}
          phases={phases}
          onSetItemPhase={setItemPhase}
          counts={counts}
          itemsTotal={items.length}
          onNextIssue={nextIssue}
        />
      </div>

      <SummaryDrawer totals={totals} bySystem={bySystem} open={drawerOpen} onToggle={() => setDrawerOpen((v) => !v)} />

      {toast && (
        <div className="toast" role="status">
          {toast.text}
          <button onClick={() => { doUndo(); dismissToast(); }}>Undo</button>
        </div>
      )}

      {modal?.kind === "scale" && (
        <ScaleModal sheet={sheet} onApplyScale={applyScale} onCalibrate={() => { setModal(null); setTool("calibrate"); }} onClose={() => setModal(null)} />
      )}
      {modal?.kind === "evidence" && <EvidenceModal item={modal.item} onClose={() => setModal(null)} />}
      {modal?.kind === "delete" && <DeleteModal item={modal.item} onConfirm={confirmDelete} onClose={() => setModal(null)} />}
      {modal?.kind === "help" && <HelpModal onClose={() => setModal(null)} />}
      {modal?.kind === "finish" && (
        <FinishReviewModal
          blocking={blocking}
          soft={soft}
          ack={ack}
          onAckChange={setAck}
          onGoToItem={(item) => { setModal(null); select(item.id); }}
          onClose={() => setModal(null)}
          onComplete={() => {
            // Finishing review leads to the export preview (spec §11
            // path 5: resolve/acknowledge -> preview approved totals ->
            // export), not a terminal confirmation dialog.
            setModal(null);
            navigate(`/projects/${projectId}/export`);
          }}
        />
      )}
    </div>
  );
}
