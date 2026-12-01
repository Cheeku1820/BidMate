/* The mark size ladder. Not the device's true footprint — at 1/8" = 1'
   on a 34" sheet one sheet unit is about three inches of building, so a
   real receptacle would be a single unit across and invisible. Three
   symbolic steps instead, which read as scale without claiming to be
   scale. docs/specs/detections-on-the-drawing.md §6.2. */

import { describe, expect, it } from "vitest";
import { markRadius } from "./Symbols.jsx";

describe("markRadius", () => {
  it("sizes gear above fixtures above devices", () => {
    expect(markRadius("panel")).toBeGreaterThan(markRadius("highbay"));
    expect(markRadius("highbay")).toBeGreaterThan(markRadius("receptacle"));
  });

  it("gives an unrecognised symbol the middle step rather than zero", () => {
    expect(markRadius("sdjkfh")).toBe(markRadius("unknown"));
    expect(markRadius(undefined)).toBeGreaterThan(0);
  });
});
