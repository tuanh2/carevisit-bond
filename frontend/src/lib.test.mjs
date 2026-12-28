import test from "node:test";
import assert from "node:assert/strict";
import { canonicalJson, normalizeTxId, isHttpsUrl, formatGen } from "./lib.js";
test("canonicalJson sorts keys like the contract commitment", () => {
  assert.equal(canonicalJson({ b: 1, a: [{ d: 4, c: 3 }] }), '{"a":[{"c":3,"d":4}],"b":1}');
});
test("normalizeTxId handles string and object shapes", () => {
  assert.equal(normalizeTxId("0xabc"), "0xabc");
  assert.equal(normalizeTxId({ txId: "0xdef" }), "0xdef");
  assert.throws(() => normalizeTxId({ nope: 1 }));
});
test("isHttpsUrl rejects non-https", () => {
  assert.equal(isHttpsUrl("https://explorer-studio.genlayer.com"), true);
  assert.equal(isHttpsUrl("javascript:alert(1)"), false);
});
test("formatGen", () => {
  assert.equal(formatGen("1500000000000000000"), "1.5000 GEN");
});
