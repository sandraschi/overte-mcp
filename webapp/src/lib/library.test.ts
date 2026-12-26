import { expect, test } from "bun:test";
import { uniqueId } from "./library";

test("id comes from the name", () => {
  expect(uniqueId("Café  Wien!", [])).toBe("cafe-wien");
  expect(uniqueId("--The_Gaming-Den--", [])).toBe("the-gaming-den");
});

test("a taken id gets a number", () => {
  expect(uniqueId("Hub", ["hub", "hub-2"])).toBe("hub-3");
});

test("names without usable letters and Windows device names still give a valid id", () => {
  expect(uniqueId("ウィーン", [])).toBe("place");
  expect(uniqueId("CON", [])).toBe("place-con");
});

test("long names stay within 64 characters, number included", () => {
  const id = uniqueId("a".repeat(100), ["a".repeat(60)]);
  expect(id).toBe(`${"a".repeat(60)}-2`);
  expect(id.length).toBeLessThanOrEqual(64);
});
