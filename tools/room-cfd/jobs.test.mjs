// SPDX-License-Identifier: Apache-2.0
import assert from "node:assert/strict";
import test from "node:test";
import { createBoxQueue } from "./jobs.mjs";

const prepare = revision => ({ inputFingerprint: revision, input: { spaceId: "r", iterations: 80 }, counts: [1,1,1] });
const answer = {
  spaceId: "r", counts: [1,1,1], vectors: [[1,0,0]], warning: "Sample", iterations: 80,
  initialResiduals: { Ux: 0, Uy: 0, Uz: 0, p: 0 },
};
function deferred() {
  let resolve;
  const promise = new Promise(res => { resolve = res; });
  return { promise, resolve };
}
test("admit only approved inputs and discard late or outdated results", async () => {
  let revision = "a";
  const current = () => revision;
  const submit = createBoxQueue(async () => answer,prepare);
  assert.throws(() => submit(current,{},"b"), /Review/);
  const job = submit(current,{},"a");
  assert.equal(job.read().status,"queued");
  assert.equal((await job.done).status,"succeeded");
  revision = "b";
  assert.equal(job.read().status,"stale");
  assert.equal(job.read().metrics,undefined);
  const late = createBoxQueue(async () => { revision = "c"; return answer; }, prepare)(current,{},"b");
  assert.equal((await late.done).status,"stale");
  assert.equal(late.read().metrics,undefined);
});
test("cancel queued work and refuse bad output without blocking the next case", async () => {
  const submit = createBoxQueue(async () => ({ ...answer, vectors: [] }),prepare);
  const first = submit(() => "a",{},"a");
  first.cancel();
  const second = submit(() => "a",{},"a");
  assert.equal((await first.done).error,"Cancelled");
  assert.match((await second.done).error,/mismatched/);
});

test("refuse missing cells and incomplete velocity triples", async () => {
  for (const vectors of [new Array(1), [new Array(3)]]) {
    const submit = createBoxQueue(async () => ({ ...answer, vectors }), prepare);
    assert.equal((await submit(() => "a", {}, "a").done).status, "failed");
  }
});

test("accept only matching iterations and finite, non-negative residuals", async () => {
  const submit = result => createBoxQueue(async () => result, prepare)(() => "a", {}, "a");
  const good = await submit(answer).done;
  assert.equal(good.status, "succeeded");
  assert.deepEqual(good.metrics, answer);
  const residuals = answer.initialResiduals;
  const without = key => Object.fromEntries(Object.entries(residuals).filter(([name]) => name !== key));
  for (const patch of [
    { iterations: 79 },
    { initialResiduals: undefined },
    { initialResiduals: null },
    { initialResiduals: { ...residuals, p: NaN } },
    { initialResiduals: { ...residuals, Ux: -1 } },
    { initialResiduals: { ...residuals, Uy: Infinity } },
    ...["Ux", "Uy", "Uz", "p"].map(key => ({ initialResiduals: without(key) })),
  ]) {
    const result = await submit({ ...answer, ...patch }).done;
    assert.equal(result.status, "failed", JSON.stringify(patch));
    assert.equal(result.metrics, undefined);
  }
});

test("retain only the reviewed snapshot of a returned field", async () => {
  const result = structuredClone(answer);
  const job = createBoxQueue(async () => result, prepare)(() => "a", {}, "a");
  assert.equal((await job.done).status, "succeeded");
  result.vectors[0][0] = 99;
  assert.deepEqual(job.read().metrics.vectors, [[1, 0, 0]]);
});

test("do not attach a shifted velocity field to the approved room", async () => {
  const originM = [0, 2, 1];
  const dimensionsM = [2, 3, 4];
  const plan = () => ({ ...prepare("a"), input: { spaceId: "r", originM, dimensionsM, iterations: 80 } });
  const solve = async () => ({ ...answer, originM: [2, 2, 1], dimensionsM });
  const job = createBoxQueue(solve, plan)(() => "a", {}, "a");
  assert.equal((await job.done).status, "failed");
});

test("saturate eight approved jobs, cancel a queued case and admit after draining", async t => {
  const started = deferred(), release = deferred();
  t.after(() => release.resolve());
  let calls = 0, active = 0, peak = 0;
  const solve = async () => {
    calls++;
    active++;
    peak = Math.max(peak, active);
    try {
      if (calls === 1) { started.resolve(); await release.promise; }
      return answer;
    } finally { active--; }
  };
  const current = () => "a";
  const submit = createBoxQueue(solve, prepare);
  const jobs = [submit(current, {}, "a")];
  await started.promise;
  assert.equal(jobs[0].read().status, "running");
  for (let i = 1; i < 8; i++) jobs.push(submit(current, {}, "a"));
  assert.equal(jobs[7].read().status, "queued");
  assert.throws(() => submit(current, {}, "a"), /Wait for an active case to finish/);
  jobs[4].cancel();
  assert.throws(() => submit(current, {}, "a"), /Wait for an active case to finish/);
  release.resolve();
  const results = await Promise.all(jobs.map(job => job.done));
  assert.equal(results.filter(result => result.status === "succeeded").length, 7);
  assert.equal(results.filter(result => result.status === "failed").length, 1);
  assert.equal(results[4].error, "Cancelled");
  assert.equal(results[4].metrics, undefined);
  assert.equal(calls, 7);
  assert.equal(peak, 1);
  const admitted = submit(current, {}, "a");
  assert.equal((await admitted.done).status, "succeeded");
  assert.equal(calls, 8);
});

test("restore full capacity in a second batch after a solver rejection", async t => {
  const started = deferred(), release = deferred();
  t.after(() => release.resolve());
  let calls = 0, active = 0, peak = 0;
  const solve = async () => {
    calls++;
    active++;
    peak = Math.max(peak, active);
    try {
      if (calls === 1) throw Error("Solver rejected");
      if (calls === 2) started.resolve();
      await release.promise;
      return answer;
    } finally { active--; }
  };
  const current = () => "a";
  const submit = createBoxQueue(solve, prepare);
  const rejected = await submit(current, {}, "a").done;
  assert.equal(rejected.status, "failed");
  assert.match(rejected.error, /Solver rejected/);
  assert.equal(rejected.metrics, undefined);
  const jobs = [submit(current, {}, "a")];
  await started.promise;
  for (let i = 1; i < 8; i++) jobs.push(submit(current, {}, "a"));
  assert.throws(() => submit(current, {}, "a"), /Wait for an active case to finish/);
  release.resolve();
  const results = await Promise.all(jobs.map(job => job.done));
  assert.ok(results.every(result => result.status === "succeeded"));
  assert.equal(calls, 9);
  assert.equal(peak, 1);
});

test("restore full capacity in a second batch after a stale revision", async t => {
  const started = deferred(), release = deferred();
  t.after(() => release.resolve());
  let revision = "a";
  let calls = 0, active = 0, peak = 0;
  const solve = async () => {
    calls++;
    active++;
    peak = Math.max(peak, active);
    try {
      if (calls === 1) { revision = "b"; return answer; }
      if (calls === 2) started.resolve();
      await release.promise;
      return answer;
    } finally { active--; }
  };
  const current = () => revision;
  const submit = createBoxQueue(solve, prepare);
  const stale = await submit(current, {}, "a").done;
  assert.equal(stale.status, "stale");
  assert.equal(stale.metrics, undefined);
  const jobs = [submit(current, {}, "b")];
  await started.promise;
  for (let i = 1; i < 8; i++) jobs.push(submit(current, {}, "b"));
  assert.throws(() => submit(current, {}, "b"), /Wait for an active case to finish/);
  release.resolve();
  const results = await Promise.all(jobs.map(job => job.done));
  assert.ok(results.every(result => result.status === "succeeded"));
  assert.equal(calls, 9);
  assert.equal(peak, 1);
});
