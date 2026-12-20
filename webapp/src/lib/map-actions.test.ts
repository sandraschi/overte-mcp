import { describe, expect, test } from "bun:test";
import { duplicateExtra, resolveCommit } from "./map-actions";

describe("resolveCommit", () => {
  test("an unchanged value does not commit", () => {
    expect(resolveCommit("3", 3)).toEqual({ commit: null, text: "3" });
    expect(resolveCommit("3.0", 3)).toEqual({ commit: null, text: "3" });
  });
  test("a changed value commits", () => {
    expect(resolveCommit("7.5", 3)).toEqual({ commit: 7.5, text: "7.5" });
  });
  test("garbage or empty text resets to the current value", () => {
    expect(resolveCommit("", 3)).toEqual({ commit: null, text: "3" });
    expect(resolveCommit("abc", 3)).toEqual({ commit: null, text: "3" });
  });
  const clamp = (n: number) => Math.min(500, Math.max(1, n));
  test("the clamped value commits when it differs", () => {
    expect(resolveCommit("1000", 50, clamp)).toEqual({ commit: 500, text: "500" });
  });
  test("a clamped value equal to the current one shows the clamp without committing", () => {
    expect(resolveCommit("1000", 500, clamp)).toEqual({ commit: null, text: "500" });
    expect(resolveCommit("-4", 1, clamp)).toEqual({ commit: null, text: "1" });
  });
});

describe("duplicateExtra", () => {
  test("copies ordinary properties", () => {
    expect(duplicateExtra({ shape: "Cylinder", alpha: 0.5, userData: "{}" })).toEqual({
      shape: "Cylinder",
      alpha: 0.5,
      userData: "{}",
    });
  });
  test("drops every local* key, certificate/marketplace fields and instance state", () => {
    const skipped = [
      "localPosition",
      "localRotation",
      "localDimensions",
      "localVelocity",
      "localAngularVelocity",
      "localEntity",
      "certificateType",
      "itemName",
      "itemDescription",
      "itemCategories",
      "itemArtist",
      "itemLicense",
      "limitedRun",
      "editionNumber",
      "entityInstanceNumber",
      "marketplaceID",
      "actionData",
      "scriptTimestamp",
      "parentJointIndex",
      "userDataChanged",
      "id",
      "position",
      "lifetime",
      "name",
      "type",
      "dimensions",
      "color",
      "modelURL",
    ];
    const props = Object.fromEntries([...skipped.map((k) => [k, 1]), ["keep", 2]]);
    expect(duplicateExtra(props)).toEqual({ keep: 2 });
  });
});
