/* Findings from the whole-branch review of the per-placement render.

   Each of these reproduces something the rewrite broke or left out.
   They are kept in their own file because they are regressions with
   named causes rather than statements of the design — the design's own
   tests are in BlueprintCanvas.markers.test.jsx.

   docs/specs/detections-on-the-drawing.md §6.4, §6.4.1, §6.5, §6.6. */

import { describe, expect, it, vi } from "vitest";
import { act, render } from "@testing-library/react";
import BlueprintCanvas from "./BlueprintCanvas.jsx";
import { MARK_BUDGET } from "./canvas/detailTier.js";

class StubResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}
vi.stubGlobal("ResizeObserver", StubResizeObserver);

const LAYERS = { detected: true, approved: true, rejected: true, measurements: true, warnings: true, legend: true };

const THREE_TWO = {
  id: "s1", number: "E2.1", title: "", widthPt: 2592, heightPt: 1728,
  renderStatus: "pending", renderError: "", maxZoom: null, scale: "",
};

const recept = (over = {}) => ({
  id: "i1", sheetId: "s1", x: 100, y: 100, status: "ready", system: "Power",
  symbol: "receptacle", name: "r", quantity: 1, unit: "ea", description: "", ...over,
});

function canvas(items, extra = {}) {
  return render(
    <BlueprintCanvas
      sheet={THREE_TWO}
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

const stageTransform = (c) => c.querySelector(".stage").getAttribute("style");

/* A mark used to be a rarity on the page; now there is one per counted
   placement, each widened to a 10-unit pointer target. If a mark
   swallows pointerdown, a drag that begins anywhere in a populated bay
   never starts a pan -- and lands as a selection on pointer-up. */

describe("panning still works where the marks are", () => {
  it("starts a pan from a drag that begins on a mark", () => {
    const { container } = canvas([recept({ placements: [[100, 100], [200, 100]] })]);
    const before = stageTransform(container);
    const mark = container.querySelector('[data-item-id="i1"]');

    act(() => {
      mark.dispatchEvent(new MouseEvent("pointerdown", { bubbles: true, clientX: 100, clientY: 100 }));
      mark.dispatchEvent(new MouseEvent("pointermove", { bubbles: true, clientX: 180, clientY: 140 }));
    });
    expect(stageTransform(container)).not.toBe(before);
  });

  it("does not select the item when the pointer was dragged rather than clicked", () => {
    const onSelect = vi.fn();
    const { container } = canvas([recept({ placements: [[100, 100]] })], { onSelect });
    const mark = container.querySelector('[data-item-id="i1"]');

    act(() => {
      mark.dispatchEvent(new MouseEvent("pointerdown", { bubbles: true, clientX: 100, clientY: 100 }));
      mark.dispatchEvent(new MouseEvent("pointermove", { bubbles: true, clientX: 190, clientY: 160 }));
      mark.dispatchEvent(new MouseEvent("pointerup", { bubbles: true, clientX: 190, clientY: 160 }));
      mark.dispatchEvent(new MouseEvent("click", { bubbles: true, clientX: 190, clientY: 160 }));
    });
    expect(onSelect).not.toHaveBeenCalled();
  });

  it("still selects on a click that did not travel", () => {
    const onSelect = vi.fn();
    const { container } = canvas([recept({ placements: [[100, 100]] })], { onSelect });
    const mark = container.querySelector('[data-item-id="i1"]');

    act(() => {
      mark.dispatchEvent(new MouseEvent("pointerdown", { bubbles: true, clientX: 100, clientY: 100 }));
      mark.dispatchEvent(new MouseEvent("pointerup", { bubbles: true, clientX: 101, clientY: 100 }));
      mark.dispatchEvent(new MouseEvent("click", { bubbles: true, clientX: 101, clientY: 100 }));
    });
    expect(onSelect).toHaveBeenCalledWith("i1");
  });
});

/* The collapsed tier exists to reduce density. For an item with one
   placement it was doing the opposite: growing the mark by seven units
   and painting a bold "1" inside it. Three hundred such items made the
   collapsed view denser than the view it replaced. */

describe("the collapsed tier does not shout about a single device", () => {
  const dense = () => recept({ id: "many", placements: Array.from({ length: MARK_BUDGET + 5 }, () => [500, 375]) });
  const lone = () => recept({ id: "one", x: 200, y: 200, placements: [[200, 200]] });

  it("draws no count on an item that stands for one placement", () => {
    const { container } = canvas([dense(), lone()]);
    const mark = container.querySelector('[data-item-id="one"]');
    expect(mark.parentElement.textContent).not.toContain("1");
  });

  it("does not inflate a single-placement mark when the sheet collapses", () => {
    const { container } = canvas([dense(), lone()]);
    const collapsed = Number(container.querySelector('[data-item-id="one"]').getAttribute("r"));
    const { container: open } = canvas([lone()]);
    expect(collapsed).toBe(Number(open.querySelector('[data-item-id="one"]').getAttribute("r")));
  });
});

/* Spec §6.4.1: without a tier indicator an estimator cannot tell a
   filtered-away device from one folded inside a collapsed mark. */

describe("the canvas says which detail tier is showing", () => {
  it("names the collapsed tier", () => {
    const { container } = canvas([recept({ placements: Array.from({ length: MARK_BUDGET + 5 }, () => [500, 375]) })]);
    expect(container.querySelector(".tierbadge").textContent.toLowerCase()).toContain("grouped");
  });

  it("names the per-placement tier", () => {
    const { container } = canvas([recept({ placements: [[100, 100], [200, 100]] })]);
    expect(container.querySelector(".tierbadge").textContent.toLowerCase()).toContain("every placement");
  });
});

/* Spec §6.5: the tooltip anchors to the placement under the cursor.
   Anchored to the item, it appears over the FIRST placement -- which on
   a corridor run can be most of a sheet away from the cursor. */

describe("the hover tooltip follows the cursor's placement", () => {
  it("anchors to the hovered placement, not to the item's first one", () => {
    const { container } = canvas([recept({ placements: [[100, 100], [800, 600]] })]);
    const marks = container.querySelectorAll('[data-item-id="i1"]');

    act(() => {
      marks[1].dispatchEvent(new MouseEvent("mouseover", { bubbles: true }));
    });
    const tip = container.querySelector(".tooltip");
    expect(tip).not.toBeNull();
    const left = parseFloat(tip.style.left);

    act(() => {
      marks[1].dispatchEvent(new MouseEvent("mouseout", { bubbles: true }));
      marks[0].dispatchEvent(new MouseEvent("mouseover", { bubbles: true }));
    });
    expect(parseFloat(container.querySelector(".tooltip").style.left)).toBeLessThan(left);
  });
});

/* Spec §6.6 claims the collapse is the element-count ceiling. It was
   not: zooming in drops the in-view count below the budget, so every
   placement of every visible item rendered -- including the thousands
   off screen. */

describe("marks off the screen are not drawn", () => {
  it("draws only the placements near the viewport", () => {
    /* The near pair sits where the viewport centre is, so zooming in
       keeps them on screen while everything else leaves it. */
    const near = [[500, 375], [505, 378]];
    const far = Array.from({ length: 40 }, (_, i) => [20 + i, 720]);
    const { container } = canvas([recept({ placements: [...near, ...far] })]);

    act(() => {
      for (let i = 0; i < 6; i += 1) {
        window.dispatchEvent(new CustomEvent("canvas-cmd", { detail: { type: "in" } }));
      }
    });
    const drawn = container.querySelectorAll('[data-item-id="i1"]').length;
    expect(drawn).toBeGreaterThan(0);
    expect(drawn).toBeLessThan(near.length + far.length);
  });
});

/* The selection halo was white, on paper that is #fdfcf9 and on tiles
   that are mostly white. Selection is the centre of the review loop and
   it has to be visible on both. */

describe("selection reads on white paper", () => {
  it("draws a halo that is not white", () => {
    const { container } = canvas([recept({ placements: [[100, 100]] })], { selectedId: "i1" });
    const halos = [...container.querySelectorAll(".marker__halo")].map((h) => h.getAttribute("stroke"));
    expect(halos.length).toBeGreaterThan(0);
    expect(halos.every((s) => s === "#fff" || s === "#ffffff" || s === "white")).toBe(false);
  });
});

/* The legend explains the channels. Status is now carried by a ring
   treatment as well as a hue, and that redundancy is the whole reason
   colouring the fill by system was defensible -- a legend showing solid
   blocks describes a rendering that no longer exists. */

describe("the legend matches how a mark is actually drawn", () => {
  it("shows each status as the ring an estimator will see", () => {
    const { container } = canvas([recept({})]);
    const rings = container.querySelectorAll(".legend circle[data-status]");
    expect(rings.length).toBe(4);
    expect(container.querySelector('.legend circle[data-status="missing"]').getAttribute("stroke-dasharray")).toBe("5 3.5");
  });

  it("says that the disc's fill is the device system", () => {
    const { container } = canvas([recept({})]);
    expect(container.querySelector(".legend").textContent.toLowerCase()).toContain("system");
  });
});
