// SPDX-License-Identifier: Apache-2.0
import test from "node:test";
import { mkdtemp, readdir, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import assert from "node:assert/strict";
import { thermalRoom, integrateHeat, patches, pressureSolvers, verifyClippedPressure, peakCourant, temperatureCells } from "./thermal-foam.mjs";
import { cavityBenchmark } from "./cavity.mjs";

const faces = v => Object.fromEntries(patches.map(p => [p,v]));
test("read the same decimal solver numbers in uniform and listed temperature fields", () => {
  for (const value of ["0x12c", "0b100101100", "0o454"]) {
    assert.throws(() => temperatureCells(`internalField uniform ${value};`, 2), /Invalid air field/);
    assert.throws(() => temperatureCells(`internalField nonuniform List<scalar> 2 (293 ${value});`, 2), /Invalid air field/);
  }
  assert.deepEqual(temperatureCells("internalField uniform 3e+2;", 2), [300, 300]);
  assert.deepEqual(temperatureCells("internalField nonuniform List<scalar> 2 (293.5 3e2);", 2), [293.5, 300]);
});

test("keep absolute pressure convergence on every final pass and all orthogonal solves", () => {
  const orthogonal = pressureSolvers(false);
  assert.match(orthogonal,/"p_rgh\.\*" .*tolerance 1e-10; relTol 0;/);
  const clipped = pressureSolvers(true);
  assert.match(clipped,/p_rgh \{ .*tolerance 1e-10; maxIter 1000; relTol 0\.1;/);
  assert.match(clipped,/p_rghFinal \{ \$p_rgh; relTol 0; \}/);
});

test("reject missing, invalid and unconverged clipped-cell pressure solves within each step",()=>{
  const pass = residual=>"DICPCG:  Solving for p_rgh, Initial residual = 0.1, Final residual = "+residual+", No Iterations 12\n";
  const loop = pass("0.01").repeat(5)+pass("9.99e-11");
  const log = "Time = 30s\n"+loop.repeat(2)+"Time = 60s\n"+loop.repeat(2);
  verifyClippedPressure(log,2);
  for (const bad of [log.replace("9.99e-11","1.01e-10"),log.replace("0.01","nan"),
    log.replace("Iterations 12","Iterations 1000"),log.replace(loop,""),
    log.replace("Time = 60s\n"+loop,loop+"Time = 60s\n")]) {
    assert.throws(()=>verifyClippedPressure(bad,2),/pressure/);
  }
});

test("require finite and strictly increasing clipped-cell pressure times",()=>{
  const pass = "DICPCG:  Solving for p_rgh, Initial residual = 0.1, Final residual = 1e-11, No Iterations 12\n";
  const step = time => "Time = "+time+"\n"+pass.repeat(12);
  verifyClippedPressure(step("30s")+step("60s"),2);
  verifyClippedPressure(step("0.25s")+step("1.5e1s"),2);
  verifyClippedPressure(step(" .5 s").replace("Time = ", "  Time=\t")+step("1E+0s"),2);
  for (const extra of ["Time =NaN", "  Time = 0 s", "Time=1e999", "Time =", "DICPCG: Solving for p_rgh, failed"]) {
    assert.throws(()=>verifyClippedPressure(step("1s")+extra,1),/pressure/);
  }
  assert.throws(()=>verifyClippedPressure(step("1s").replace("0.1","0xF"),1),/pressure/);
  for (const bad of [step("30s")+step("NaN"),step("30s")+step("30s"),
    step("30s")+step("20s"),step("30s")+step(""),step("30s")+step("Infinity"),
    step("30s")+step("60x")]) {
    assert.throws(()=>verifyClippedPressure(bad,2),/pressure/);
  }
});

test("include the final flux peak and reject incomplete Courant evidence",()=>{
  const history = [0,0,0.3].map(n=>"Courant Number mean: 0 max: "+n+"\n").join("");
  const endpoint = "internalField nonuniform List<scalar> 2 (0.1 0.51);";
  assert.equal(peakCourant(history,2,endpoint,2),0.51);
  assert.equal(peakCourant(history,2,"internalField uniform 0.2;",2),0.3);
  assert.throws(()=>peakCourant(history,3,endpoint,2),/Courant/);
  assert.throws(()=>peakCourant(history,2,endpoint,3),/Courant/);
  for (const bad of ["nan","-0.1",""]) {
    assert.throws(()=>peakCourant(history,2,endpoint.replace("0.51",bad),2),/Courant/);
  }
});

test("require one unambiguous top-level Courant endpoint internalField declaration", () => {
  const history = [0,0,0.3].map(n=>"Courant Number mean: 0 max: "+n+"\n").join("");
  const u1 = "internalField uniform 0.1;";
  const u2 = "internalField uniform 0.2;";
  const l1 = "internalField nonuniform List<scalar> 2 (0.1 0.2);";
  const l2 = "internalField nonuniform List<scalar> 2 (0.1 0.51);";
  for (const [label, badEndpoint] of [
    ["quoted key first", `"internalField" uniform 0.9; ${u1}`],
    ["quoted key last", `${u1} /* another */ "internalField" uniform 0.9;`],
    ["pattern key after header", `FoamFile { object U; } "internal.*" uniform 0.9; ${u1}`],
    ["internalField used only as a value", `note ${u1}`],
    ["include hiding another field", `${u1} #include "defaults"\n${u2}`],
    ["dictionary substitution", `${u1} $otherFields;`],
    ["duplicate uniform", `${u1} ${u2}`],
    ["duplicate list", `${l1}\n${l2}`],
    ["uniform then nonuniform", `${u1}\n${l2}`],
    ["nonuniform then uniform", `${l1}\n${u2}`],
    ["missing", "FoamFile { object endpointCo; }\nboundaryField { xMin { value $internalField; } }"],
    ["malformed then valid uniform", `internalField bad; ${u2}`],
    ["invalid scalar then valid list", `internalField uniform NaN; ${l2}`],
    ["equals statement then valid uniform", `internalField=1; ${u2}`],
    ["missing semicolon", "internalField uniform 0.2"],
  ]) {
    assert.throws(() => peakCourant(history, 2, badEndpoint, 2), /Courant/, label);
  }
  const commentedEndpoint = [
    "/* internalField uniform 0.9; */",
    "FoamFile { version 2.0; format ascii; class volScalarField; object internalField; }",
    "// internalField nonuniform List<scalar> 2 (0.9 0.9);",
    'note "internalField uniform 0.8;";',
    "myInternalField uniform 0.7; internalFieldFoo uniform 0.6; my_internalField=1; backup $internalField;",
    "dimensions [0 0 0 0 0 0 0];",
    "internalField uniform 0.4;",
    "boundaryField { xMin { type calculated; value $internalField; } internalField { type zeroGradient; } }",
  ].join("\n");
  assert.equal(peakCourant(history, 2, commentedEndpoint, 2), 0.4);
});

test("require one unambiguous top-level temperature internalField declaration", () => {
  const u1 = "internalField uniform 293;";
  const u2 = "internalField uniform 315;";
  const l1 = "internalField nonuniform List<scalar> 2 (293 294);";
  const l2 = "internalField nonuniform List<scalar> 2 (315 316);";
  for (const [label, fieldText] of [
    ["quoted key first", `"internalField" uniform 305; ${u1}`],
    ["quoted key last", `${u1} /* another */ "internalField" uniform 305;`],
    ["pattern key after header", `FoamFile { object U; } "internal.*" uniform 305; ${u1}`],
    ["internalField used only as a value", `note ${u1}`],
    ["include hiding another field", `${u1} #include "defaults"\n${u2}`],
    ["dictionary substitution", `${u1} $otherFields;`],
    ["duplicate uniform", `${u1} ${u2}`],
    ["identical duplicate uniform", `${u1}${u1}`],
    ["duplicate list", `${l1}\n${l2}`],
    ["uniform then nonuniform", `${u1}\n${l2}`],
    ["nonuniform then uniform", `${l1}\n${u2}`],
    ["missing", "FoamFile { object T; }\ndimensions [0 0 0 1 0 0 0];\nboundaryField { xMin { value $internalField; } }"],
    ["commented out only", `// ${u1}\n/* ${l1} */`],
    ["similar names only", `myInternalField uniform 293; internalFieldFoo uniform 293; backup $internalField;`],
    ["malformed then valid uniform", `internalField bad; ${u1}`],
    ["invalid scalar then valid uniform", `internalField uniform NaN; ${u1}`],
    ["invalid scalar then valid list", `internalField uniform NaN; ${l1}`],
    ["empty statement then valid uniform", `internalField; ${u1}`],
    ["equals statement then valid uniform", `internalField=1; ${u1}`],
    ["block then valid uniform", `internalField { x 1; } ${u1}`],
    ["missing semicolon before second", `internalField uniform 293\n${u2}`],
    ["missing semicolon at eof", "internalField uniform 293"],
    ["trailing tokens after uniform", "internalField uniform 293 extra;"],
    ["unclosed block comment", `${u1} /* unclosed`],
    ["unclosed string", `${u1} note "unclosed`],
    ["unmatched closing brace", `${u1} }`],
    ["unclosed brace", `${u1} boundaryField {`],
  ]) {
    assert.throws(() => temperatureCells(fieldText, 2), /Invalid air field\./, label);
  }
  const full = [
    "/* Header comment: internalField uniform 330; */",
    "FoamFile { version 2.0; format ascii; class volScalarField; object internalField; }",
    "// internalField uniform 325;",
    'note "internalField uniform 320; /* { } \\" \\\\";',
    "myInternalField uniform 315; internalFieldFoo uniform 310; my_internalField=1; backup $internalField;",
    "tags (internalField);",
    "dimensions [0 0 0 1 0 0 0];",
    "internalField/*gap*/uniform 293;",
    "boundaryField {",
    '  #include "patches"',
    "  xMin { type fixedValue; value $internalField; }",
    "  internalField { type zeroGradient; }",
    '  "wall{1}" { /* internalField uniform 305; */ type zeroGradient; }',
    "}",
  ].join("\n");
  assert.deepEqual(temperatureCells(full, 2), [293, 293]);
  const commentedList = [
    "dimensions [0 0 0 1 0 0 0];",
    "internalField//gap\nnonuniform List<scalar> 2 (",
    "  293 // cell 0",
    "  294 /* cell 1 */",
    ");",
  ].join("\n");
  assert.deepEqual(temperatureCells(commentedList, 2), [293, 294]);
});

test("integrate area-weighted rates at substep ends, never count the restart sample twice", () => {
  const text = [20,22,24].flatMap(t => patches.map(p => [t,p,1,12,2*(t-19),t-19].join(" "))).join("\n");
  assert.deepEqual(integrateHeat(text,faces(2),20,2,2),faces(32));
  for (const bad of [text.slice(text.indexOf("\n")),text+"\n22 xMin 1 12 6 3",text.replace("24 ","25 "),
    text.replace("22 xMax","22 missing"),text.replace("6 3","8 3"),text.replace("6 3","NaN 3")]) {
    assert.throws(() => integrateHeat(bad,faces(2),20,2,2));
  }
});

const native = { skip:process.env.WM_PROJECT_VERSION !== "14" };
test("a fitted room includes buoyancy at the first endpoint and restarts on the new clock",native,async ()=>{
  const domain = {footprintM:[[0,0],[3,0],[3,2],[2,3],[0,3]],cutsM:[[0,2,3],[0,2,3],[0,2.5]],obstructions:[]};
  const mapping = {faces:{shell:{areaM2:17+(10+Math.SQRT2)*2.5}},locate:()=>"shell"};
  const room = await thermalRoom({domain,mapping,dimensionsM:[3,3,2.5],initialK:293,maxCellM:0.5});
  const warm = {temperatureK:{shell:295},internalW:0,durationS:1,steps:1};
  try {
    const first = await room.trial(warm);
    // Before the single step there was no flux. The final field has flow.
    assert.ok(first.maxCo>0);
    room.accept(first);
    const next = await room.trial({...warm,steps:4});
    assert.equal(next.start,1);
    assert.ok(next.maxCo>0);
  } finally {
    await room.dispose();
  }
});

test("no artificial startup heat, same checkpoint for every trial, single advance",native,async () => {
  const room = await thermalRoom({dimensionsM:[3,3,2.5],initialK:293,maxCellM:0.5});
  try {
    const input = {temperatureK:faces(293),internalW:0,durationS:60,steps:60};
    const neutral = await room.trial(input);
    assert.ok(Math.abs(neutral.storageJ) < 1e-5);
    const warm = {...input,internalW:60,temperatureK:{...input.temperatureK,xMin:294}};
    const first = await room.trial(warm);
    const second = await room.trial(warm);
    assert.deepEqual(first,second);
    assert.ok(first.energyJ.xMin > 0 && first.energyJ.xMax < 0);
    assert.ok(Math.abs(first.residualJ) < 4);
    assert.throws(() => room.accept(first));
    room.accept(second);
    assert.throws(() => room.accept(second));
    const next = await room.trial(warm);
    assert.equal(next.start,60);
    assert.ok(next.meanK > second.meanK);
  } finally {
    await room.dispose();
  }
});

test("two meshes and two time steps resolve the reference cavity", native,async () => {
  const results = await cavityBenchmark();
  assert.equal(results.length,3);
  console.log(results);
});

test("wall layers preserve still air, volume and the total cell budget",native,async () => {
  await assert.rejects(thermalRoom({dimensionsM:[3,3,3],maxCellM:0.1,initialK:293,layers:6}),/50,000/);
  for (const layers of [4,6]) {
    const room = await thermalRoom({dimensionsM:[3,3,2.5],initialK:293,maxCellM:1,layers});
    try {
      assert.deepEqual(room.counts,Array(3).fill(3+2*layers));
      const trial = await room.trial({temperatureK:faces(293),internalW:0,durationS:1,steps:10});
      assert.ok(Math.abs(trial.storageJ) < 1e-5);
      assert.ok(trial.maxCo < 1e-6);
    } finally {
      await room.dispose();
    }
  }
});

test("fractional timesteps restart at the physical boundary despite directory round-off",native,async () => {
  const room = await thermalRoom({dimensionsM:[2,2,2],initialK:300,maxCellM:1});
  try {
    for (const start of [0,60,120]) {
      const result = await room.trial({temperatureK:faces(300),internalW:0,durationS:60,steps:600});
      assert.equal(result.start,start);
      assert.ok(Math.abs(result.meanK-300)<1e-8);
      room.accept(result);
    }
  } finally {
    await room.dispose();
  }
});

test("changing air-step counts preserves every intermediate field and the next restart",native,async ()=>{
  const room = await thermalRoom({dimensionsM:[2,2,2],initialK:293,maxCellM:1,captureFrames:4});
  try {
    // The cumulative index after 92 steps is not divisible by 60/4.
    for (const [i,steps] of [92,60,104].entries()) {
      const trial = await room.trial({temperatureK:faces(293),internalW:0,durationS:60,steps});
      const frames = await room.capture(trial);
      assert.deepEqual(frames.map(f=>f.endS),[15,30,45,60].map(t=>60*i+t));
      assert.ok(frames.every(f=>f.temperaturesK.length===8 && f.velocitiesMps.length===8));
      room.accept(trial);
    }
  } finally {
    await room.dispose();
  }
});

test("integrate every wall step without storing an extra field at each step",native,async t=>{
  const home = await mkdtemp(join(tmpdir(),"wall-heat-test-"));
  const previous = process.env.TMPDIR;
  t.after(async()=>{
    if (previous===undefined) delete process.env.TMPDIR;
    else process.env.TMPDIR = previous;
    await rm(home,{force:true,recursive:true});
  });
  process.env.TMPDIR = home;
  const room = await thermalRoom({dimensionsM:[2,2,2],initialK:293,maxCellM:1,captureFrames:2});
  try {
    const trial = await room.trial({temperatureK:faces(294),internalW:0,durationS:20,steps:20});
    assert.ok(patches.every(p=>trial.energyJ[p]>0));
    assert.deepEqual((await room.capture(trial)).map(f=>f.endS),[10,20]);
    const [dir] = (await readdir(home)).filter(name=>name.startsWith("mutiny-thermal-"));
    const times = (await readdir(join(home,dir))).map(Number).filter(Number.isFinite);
    assert.deepEqual(times.sort((a,b)=>a-b),[0,10,20]);
  } finally {
    await room.dispose();
  }
});
