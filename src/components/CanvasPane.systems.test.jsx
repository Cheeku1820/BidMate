/* The system toggles. They exist for one reason beyond tidiness: the
   detail tier keys on how many marks land in the viewport, so switching
   a system off is how an estimator gets individual placements back on a
   dense sheet without zooming in. That makes them load-bearing rather
   than cosmetic.

   They filter what is DRAWN and never what is counted — the same rule
   the existing layer toggles follow (CLAUDE.md). No totals query learns
   about them.

   docs/specs/detections-on-the-drawing.md §6.4.1. */

import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import CanvasPane from "./CanvasPane.jsx";
import BlueprintCanvas from "./BlueprintCanvas.jsx";
import { SYSTEMS, SYSTEM_HUE } from "../lib/vocabulary.js";

class StubResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}
vi.stubGlobal("ResizeObserver", StubResizeObserver);

const LAYERS = { detected: true, approved: true, rejected: true, measurements: true, warnings: true, legend: false };
const allOn = Object.fromEntries(Object.keys(SYSTEM_HUE).map((k) => [k, true]));

const THREE_TWO = {
  id: "s1", number: "E2.1", title: "Power plan", widthPt: 2592, heightPt: 1728,
  renderStatus: "pending", renderError: "", maxZoom: null, scale: "",
};

const recept = (over = {}) => ({
  id: "i1", sheetId: "s1", x: 100, y: 100, status: "ready", system: "Power",
  symbol: "receptacle", name: "r", quantity: 1, unit: "ea", description: "", ...over,
});

function canvas(sheet, items, extra = {}) {
  return render(
    <BlueprintCanvas
      sheet={sheet}
      items={items}
      selectedId={null}
      onSelect={() => {}}
      layers={LAYERS}
      tool="pan"
      onCalibrate={() => {}}
      remoteSelections={[]}
      searchTerm=""
      {...extra}
    />
  );
}

const paneProps = {
  sheet: THREE_TWO,
  items: [],
  selId: null,
  onSelect: () => {},
  layers: { ...LAYERS, systems: allOn },
  onLayersChange: () => {},
  tool: "pan",
  onToolChange: () => {},
  canvasQuery: "",
  onCanvasQuery: () => {},
  showFind: false,
  onToggleFind: () => {},
  menu: "layers",
  onToggleMenu: () => {},
  remoteSelections: [],
  onCalibrate: () => {},
};

describe("the system toggle row", () => {
  it("offers a switch for every system, on by default", () => {
    render(<CanvasPane {...paneProps} />);
    for (const s of SYSTEMS) expect(screen.getByLabelText(s)).toBeChecked();
  });

  it("stops drawing a system that is switched off", () => {
    const items = [recept({ id: "a", system: "Power" }), recept({ id: "b", system: "Lighting", x: 400 })];
    const layers = { ...LAYERS, systems: { ...allOn, Power: false } };
    const { container } = canvas(THREE_TWO, items, { layers });
    expect(container.querySelectorAll('[data-item-id="a"]').length).toBe(0);
    expect(container.querySelectorAll('[data-item-id="b"]').length).toBeGreaterThan(0);
  });

  it("buckets an unrecognised system under Unknown", () => {
    const items = [recept({ system: "Mechanical" })];
    const layers = { ...LAYERS, systems: { ...allOn, Unknown: false } };
    const { container } = canvas(THREE_TWO, items, { layers });
    expect(container.querySelectorAll('[data-item-id="i1"]').length).toBe(0);
  });

  it("treats a missing systems map as everything on", () => {
    const { container } = canvas(THREE_TWO, [recept({})], { layers: LAYERS });
    expect(container.querySelectorAll('[data-item-id="i1"]').length).toBeGreaterThan(0);
  });
});
