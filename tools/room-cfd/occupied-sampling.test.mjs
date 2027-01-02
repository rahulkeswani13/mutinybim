// SPDX-License-Identifier: Apache-2.0
import assert from "node:assert/strict";
import test from "node:test";
import { occupiedPoints, occupiedCells, sampleOccupied } from "./occupied-sampling.mjs";
import { temperatureCells, thermalRoom, patches } from "./thermal-foam.mjs";
import { velocityCells } from "./openfoam.mjs";

const dims = [3,2,2];
const seat = {id:"aisle",localM:[0.25,1,1.5]};

test("generate bounded grids in room coordinates and reject ambiguous locations",() => {
  const points = occupiedPoints(undefined,dims);
  assert.equal(points.length,36);
  assert.deepEqual(points[4],{id:"grid-2-2-1",localM:[1.5,1,0.1]});
  assert.equal(occupiedPoints(undefined,[3,2,1.7]).length,27);
  const grid = {columns:2,rows:1,heightsM:[0.6]};
  assert.deepEqual(occupiedPoints(grid,dims).map(p => p.localM),[[0.75,1,0.6],[2.25,1,0.6]]);
  for (const bad of [null,{}, {...grid,columns:1.5},{...grid,heightsM:[0.6,0.6]},
    {...grid,columns:16,rows:9},{...grid,heightsM:[2]}, {seats:[]},
    {seats:[seat,{...seat,id:"other"}]}, {seats:[seat,{...seat,localM:[1,1,1]}]},
    ...[0,3,NaN,Infinity].map(x => ({seats:[{...seat,localM:[x,1,1]}]}))]) {
    assert.throws(() => occupiedPoints(bad,dims));
  }
});

test("read graded cells in X-fastest order and distinguish requested and cell coordinates",() => {
  const cells = occupiedCells([seat],[[0.125,2.75,0.125],[1,1],[1,1]],[-2,4,10],dims);
  const t = Array.from({length:12},(_,i) => 280+i).join(" ");
  const u = Array.from({length:12},(_,i) => `(${i/10} -2 2)`).join("\n");
  const air = temperatureCells(`internalField nonuniform List<scalar> 12 (${t});`,12);
  const velocity = velocityCells(`internalField nonuniform List<vector> 12 (${u});`,12);
  assert.deepEqual(sampleOccupied(cells,air,velocity),[{
    id:"aisle",cell:[1,1,1],positionM:[-1.75,5,11.5],centreM:[-0.5,5.5,11.5],
    airK:290,velocityMps:[1,-2,2],speedMps:3,
  }]);
  const still = sampleOccupied(cells,temperatureCells("internalField uniform 293;",12),
    velocityCells("internalField uniform (0 0 0);",12));
  assert.equal(still[0].airK,293);
  assert.equal(still[0].speedMps,0);
});

test("refuse incomplete or nonphysical checkpoint fields even outside the selected cells",() => {
  for (const bad of ["uniform 400","nonuniform List<scalar> 2 (300)","nonuniform List<scalar> 2 (300 NaN)"]) {
    assert.throws(() => temperatureCells("internalField "+bad+";",2));
  }
  assert.throws(() => velocityCells("internalField nonuniform List<vector> 2 ((0 0 0));",2));
  assert.throws(() => velocityCells("internalField uniform (0 NaN 0);",2));
});

test("read decimal and scientific velocity tokens and reject other number syntaxes", () => {
  assert.deepEqual(velocityCells("internalField uniform (-2.5 0 .5);", 1), [[-2.5, 0, 0.5]]);
  assert.deepEqual(velocityCells("internalField uniform (1. -2.5E-3 +4e+1);", 1), [[1, -0.0025, 40]]);
  assert.deepEqual(velocityCells("internalField nonuniform List<vector> 2 ((0 0 0) (-1e-2 2.5 +0.5));", 2),
    [[0, 0, 0], [-0.01, 2.5, 0.5]]);
  assert.throws(() => velocityCells("internalField uniform (0x10 0 0);", 1), /Invalid velocity vector\./, "hexadecimal literal");
  for (const token of ["0x10", "0X10", "0b10", "0B10", "0o10", "0O10", "1abc", "1.2.3", "1_0", "1e999", "-1e999", "NaN", "Infinity", "-Infinity", "1e", "1e+", "1e-", ".", "+", "-"]) {
    assert.throws(() => velocityCells(`internalField uniform (0 ${token} 0);`, 1), /Invalid velocity vector\./, `uniform ${token}`);
    assert.throws(() => velocityCells(`internalField nonuniform List<vector> 1 ((0 ${token} 0));`, 1), /Invalid velocity vector\./, `nonuniform ${token}`);
  }
  const middle = "(0 0 0) (0 0x10 0) (0 0 0)";
  assert.throws(() => velocityCells(`internalField nonuniform List<vector> 3 (${middle});`, 3), /Invalid velocity vector\./, "invalid middle vector");
});

test("require one unambiguous top-level velocity internalField declaration", () => {
  const u1 = "internalField uniform (1 0 0);";
  const u2 = "internalField uniform (2 0 0);";
  const l1 = "internalField nonuniform List<vector> 1 ((1 0 0));";
  const l2 = "internalField nonuniform List<vector> 1 ((2 0 0));";
  for (const [label, fieldText] of [
    ["quoted key first", `"internalField" uniform (9 0 0); ${u1}`],
    ["quoted key last", `${u1} /* another */ "internalField" uniform (9 0 0);`],
    ["pattern key after header", `FoamFile { object U; } "internal.*" uniform (9 0 0); ${u1}`],
    ["internalField used only as a value", `note ${u1}`],
    ["include hiding another field", `${u1} #include "defaults"\n${u2}`],
    ["dictionary substitution", `${u1} $otherFields;`],
    ["duplicate uniform", `${u1} ${u2}`],
    ["identical duplicate uniform", `${u1}${u1}`],
    ["duplicate list", `${l1}\n${l2}`],
    ["uniform then nonuniform", `${u1}\n${l2}`],
    ["nonuniform then uniform", `${l1}\n${u2}`],
    ["missing", "FoamFile { object U; }\ndimensions [0 1 -1 0 0 0 0];\nboundaryField { xMin { value $internalField; } }"],
    ["commented out only", `// ${u1}\n/* ${l1} */`],
    ["similar names only", `myInternalField uniform (1 0 0); internalFieldFoo uniform (1 0 0); backup $internalField;`],
    ["malformed then valid uniform", `internalField bad; ${u1}`],
    ["malformed vector then valid uniform", `internalField uniform (nan 0 0); ${u1}`],
    ["empty statement then valid uniform", `internalField; ${u1}`],
    ["equals statement then valid uniform", `internalField=1; ${u1}`],
    ["block then valid uniform", `internalField { x 1; } ${u1}`],
    ["missing semicolon before second", `internalField uniform (1 0 0)\n${u2}`],
    ["missing semicolon at eof", "internalField uniform (1 0 0)"],
    ["truncated list", "internalField nonuniform List<vector> 1 ((1 0 0)"],
    ["trailing tokens after uniform", "internalField uniform (1 0 0) extra;"],
    ["unclosed block comment", `${u1} /* unclosed`],
    ["unclosed string", `${u1} note "unclosed`],
    ["unmatched closing brace", `${u1} }`],
    ["unclosed brace", `${u1} boundaryField {`],
  ]) {
    assert.throws(() => velocityCells(fieldText, 1), /Invalid velocity field\./, label);
  }
  const full = [
    "/* Header comment: internalField uniform (9 9 9); */",
    "FoamFile { version 2.0; format ascii; class volVectorField; object internalField; }",
    "// internalField uniform (8 8 8);",
    'note "internalField uniform (7 7 7); /* { } \\" \\\\";',
    "myInternalField uniform (6 6 6); internalFieldFoo uniform (5 5 5); my_internalField=1; backup $internalField;",
    "tags (internalField);",
    "dimensions [0 1 -1 0 0 0 0];",
    "internalField/*gap*/uniform (1 0 0);",
    "boundaryField {",
    '  #include "patches"',
    "  xMin { type fixedValue; value $internalField; }",
    "  internalField { type zeroGradient; }",
    '  "(yMin|yMax)" { /* internalField uniform (4 4 4); */ type noSlip; }',
    '  "patch{1}" { type noSlip; }',
    "}",
  ].join("\n");
  assert.deepEqual(velocityCells(full, 1), [[1, 0, 0]]);
  const commentedList = [
    "dimensions [0 1 -1 0 0 0 0];",
    "internalField//gap\nnonuniform List<vector> 2 (",
    "  (1 0 0) // cell 0",
    "  (0 2 0) /* cell 1 */",
    ");",
  ].join("\n");
  assert.deepEqual(velocityCells(commentedList, 2), [[1, 0, 0], [0, 2, 0]]);
});

test("sample the native checkpoint after retrying a nonuniform thermal trial",
  {skip:process.env.WM_PROJECT_VERSION !== "14"},async t => {
    const occupied = [{id:"warm",localM:[0.01,1,1]}, {id:"cool",localM:[2.99,1,1]}];
    const room = await thermalRoom({dimensionsM:dims,maxCellM:0.5,layers:4,initialK:293,occupied});
    t.after(() => room.dispose());
    const input = {temperatureK:Object.fromEntries(patches.map(p => [p,293])),internalW:0,durationS:2,steps:40};
    const still = await room.trial(input);
    assert.ok(still.occupied.every(s => Math.abs(s.airK-293) < 1e-8 && s.speedMps < 1e-8));
    const heat = {...input,temperatureK:{...input.temperatureK,xMin:295,xMax:291}};
    const warm = await room.trial(heat);
    const [left,right] = warm.occupied;
    assert.ok(left.airK > 293 && right.airK < 293);
    assert.ok(left.velocityMps[2] > 0 && right.velocityMps[2] < 0);
    assert.throws(() => room.accept(still));
    assert.deepEqual((await room.trial(heat)).occupied,warm.occupied);
  });
