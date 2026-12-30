import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { runInNewContext } from "node:vm";

const script = readFileSync(new URL("../brief_runner/lab/play.js", import.meta.url), "utf8");
const cases = JSON.parse(readFileSync(new URL("./fixtures/action_boundaries.json", import.meta.url), "utf8"));
const { groupHeadlines, actionConstraints, financeFold } =
  runInNewContext(script + "\n({groupHeadlines, actionConstraints, financeFold})");
const constraints = title => actionConstraints(title.normalize("NFKC")
  .replace(/[\u4e00-\u9fff]/g, c => financeFold.get(c) || c).toLowerCase());

test("headline action and date vetoes agree with the shared fixtures", () => {
  for (const { name, titles, groups, conflict = groups === 2 } of cases) {
    for (const pair of [titles, [...titles].reverse()]) {
      const [a, b] = pair.map(constraints);
      assert.equal(Object.keys(a).some(k => k in b && a[k] !== b[k]), conflict, name);
      if (groups) assert.equal(groupHeadlines(pair.join("\n")).groups.length, groups, name);
    }
  }
});

test("a headline with no date cannot bridge incompatible dates", () => {
  const base = "FictionalCo delivers 200 Q9 units to Paris";
  const { groups } = groupHeadlines([base + " on December 7", base, base + " on December 28"].join("\n"));
  assert.equal(groups.length, 2);
  for (const group of groups) assert.ok(group.members.filter(m => m.title.includes("December")).length <= 1);
});
