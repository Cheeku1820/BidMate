/* One mark per counted placement, not one per cluster.

   An item stands for a cluster — forty-seven receptacles are one row in
   the table — and a single marker at the cluster's centroid tells the
   estimator nothing about where the devices are. The coordinates were
   always in `Item.placements`; this is them reaching the page.

   The three channels stay separate: fill = device system, ring = review
   status, badge = warning. Status gains a stroke treatment per label so
   it survives a grayscale print now that the fill carries a hue of its
   own.

   docs/specs/detections-on-the-drawing.md §6.3, §6.5. */

import { describe, expect, it, vi } from "vitest";
import { render } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import BlueprintCanvas from "./BlueprintCanvas.jsx";
import { STATUS, STATUS_RING, systemHue } from "../lib/vocabulary.js";

class StubResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}
vi.stubGlobal("ResizeObserver", StubResizeObserver);

const LAYERS = { detected: true, approved: true, rejected: true, measurements: true, warnings: true, legend: false };

const THREE_TWO = {
  id: "s1", number: "E2.1", title: "", widthPt: 2592, heightPt: 1728,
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

describe("every counted placement on the page", () => {
  it("draws one mark per placement, not one per item", () => {
    const items = [recept({ placements: [[100, 100], [200, 100], [300, 100]] })];
    const { container } = canvas(THREE_TWO, items);
    expect(container.querySelectorAll('[data-item-id="i1"]').length).toBe(3);
  });

  it("fills by system and rings by review status", () => {
    const { container } = canvas(THREE_TWO, [recept({ system: "Power", status: "attention" })]);
    const mark = container.querySelector('[data-item-id="i1"]');
    expect(mark.getAttribute("fill")).toBe(systemHue("Power"));
    expect(mark.getAttribute("stroke")).toBe(STATUS.attention.color);
    expect(mark.getAttribute("stroke-width")).toBe(String(STATUS_RING.attention.width));
  });

  it("dashes a missing-information ring and doubles an approved one", () => {
    const { container } = canvas(THREE_TWO, [
      recept({ id: "a", status: "missing" }),
      recept({ id: "b", status: "approved", x: 400 }),
    ]);
    expect(container.querySelector('[data-item-id="a"]').getAttribute("stroke-dasharray")).toBe("5 3.5");
    expect(container.querySelectorAll('[data-item-id="b"]').length).toBe(2); // ring + inner ring
  });

  it("keeps one tab stop per item however many placements it has", () => {
    const items = [recept({ placements: Array.from({ length: 12 }, (_, i) => [50 + i * 20, 100]) })];
    const { container } = canvas(THREE_TWO, items);
    expect(container.querySelectorAll("[tabindex]").length).toBe(1);
  });

  it("draws one warning badge per item, not one per placement", () => {
    const items = [recept({ status: "attention", warnings: [{ title: "t" }], placements: [[100, 100], [200, 100]] })];
    const { container } = canvas(THREE_TWO, items);
    expect(container.querySelectorAll(".marker__badge").length).toBe(1);
  });

  it("selects the item from any of its placements", async () => {
    const onSelect = vi.fn();
    const items = [recept({ placements: [[100, 100], [200, 100]] })];
    const { container } = canvas(THREE_TWO, items, { onSelect });
    await userEvent.click(container.querySelectorAll('[data-item-id="i1"]')[1]);
    expect(onSelect).toHaveBeenCalledWith("i1");
  });

  it("draws nothing for a companion allowance with no position", () => {
    const { container } = canvas(THREE_TWO, [recept({ x: null, y: null, placements: null })]);
    expect(container.querySelectorAll('[data-item-id="i1"]').length).toBe(0);
  });

  it("highlights every placement of the selected item, so 'which forty-seven' is answerable", () => {
    const items = [recept({ placements: [[100, 100], [200, 100], [300, 100]] })];
    const { container } = canvas(THREE_TWO, items, { selectedId: "i1" });
    expect(container.querySelectorAll(".marker--selected").length).toBe(3);
  });

  it("rings every placement in the colleague's colour for a remote selection", () => {
    const items = [recept({ placements: [[100, 100], [200, 100]] })];
    const remote = [{ itemId: "i1", color: "#aa3377" }];
    const { container } = canvas(THREE_TWO, items, { remoteSelections: remote });
    expect(container.querySelectorAll('[stroke="#aa3377"]').length).toBe(2);
  });
});
