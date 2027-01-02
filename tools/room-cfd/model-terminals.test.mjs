// SPDX-License-Identifier: Apache-2.0
import { test } from "node:test";
import assert from "node:assert/strict";
import { DEFAULT_SETTINGS } from "@permitzip/bim-kernel";
import { mechanicalStarterTypes } from "../../packages/bim-pack-mechanical/src/library/mechanical.ts";
import { roomTerminals, roomTerminalsRead } from "../../packages/bim-pack-mechanical/src/airflow/room-terminals.ts";
import { roomSnapshot, reviewedExchange } from "./reviewed-exchange.mjs";
import { patches,thermalRoom } from "./thermal-foam.mjs";

const spec = {spaceId:"study",caseId:"winter",maxCellM:0.25,intervals:1,start:0,substeps:250,
  withTerminals:true,withModelTerminals:true};
const plan = {status:"review",spec,revision:1,originM:[10,-3,3.5],dimensionsM:[3,3,2.5],
  counts:[24,24,22],cells:12672,review:[]};

function fixture() {
  const levelId = "l2";
  const outline = [[0,0],[3000,0],[3000,3000],[0,3000]].map(([x,y]) => ({x:10000+x,y:y-3000}));
  const elements = [
    {kind:"level",id:levelId,name:"Level",elevationMm:3500},
    {kind:"space",id:"study",name:"Study",number:"A",levelId,origin:{kind:"drawn"},
      bounds:{kind:"outline",outline},ceilingHeightMm:2500,slabToSlabMm:2500},
    {kind:"ceiling",id:"lid",levelId,outline,form:"flat",heightMm:2500},
    ...outline.map((start,i) => {
      const end = outline[(i+1)%4];
      return {kind:"wall",id:"side"+i,partition:{level:"Level",zone:"Z",discipline:"architecture"},
        placement:{kind:"line",levelId,start,end,startOffsetMm:0,endOffsetMm:0,lateral:"center",vertical:"bottom"},
        start,end,height:2500,thickness:200,wallType:"Exterior"};
    }),
  ];
  const library = mechanicalStarterTypes("test");
  for (const [id,name,airflow,x] of [["S","supply-diffuser-24",20,745],["R","return-grille-24",12,2245],["E","exhaust-grille-12",8,1495]]) {
    const typeId = "builtin:"+name+"@1";
    elements.push({kind:"part_type",id:typeId,definition:library.find(p=>p.id===typeId).definition});
    elements.push({kind:"part",id,typeId,levelId,position:{x:10000+x,y:-1505},rotationDeg:90,offsetMm:2500,values:{airflow}});
  }
  const model = {modelId:"synthetic",revision:1,settings:DEFAULT_SETTINGS,connections:[],
    elements:Object.fromEntries(elements.map(e => [e.id,{version:1,authoredRev:{},...e}]))};
  return {model,spaceId:"study",caseId:"winter",epJSON:{Zone:{Study:{}}},
    modelTerminals:[{id:"R",clearSizeM:[0.25,0.25]},{id:"S",clearSizeM:[0.25,0.25],temperatureK:293},{id:"E",clearSizeM:[0.25,0.25]}]};
}

test("map all three placed services and keep the protected clear areas separate from the model plates",()=>{
  const data = fixture();
  const before = JSON.stringify(data);
  const {model} = data;
  assert.match(roomTerminalsRead.run(model,spec,{complete:false}).refused,/complete/);
  const preflight = roomTerminalsRead.run(model,{spaceId:spec.spaceId},{complete:true});
  const receipt = roomSnapshot(plan,()=>data);
  assert.deepEqual(preflight.mapping.faces,receipt.modelTerminalFaces);
  assert.equal(JSON.stringify(data),before);
  const ports = receipt.terminals;
  assert.deepEqual(ports.map(p=>[p.id,p.kind,p.patch]),[["E","exhaust","zMax"],["R","return","zMax"],["S","supply","zMax"]]);
  assert.ok(Math.abs(ports[2].flowM3s-20*0.028316846592/60)<1e-12);
  assert.ok(Math.abs(ports[2].fromM[0]-0.62)<1e-10 && Math.abs(ports[2].toM[1]-1.62)<1e-10);
  assert.equal(ports[2].temperatureK,293);
  assert.ok(Math.abs(receipt.modelTerminalFaces[2].fromM[0]-0.4402)<1e-9);
});

test("reject ambiguous, unbalanced or incomplete project bindings and unsupported geometry",()=>{
  for (const change of [
    d=>d.modelTerminals.pop(), d=>d.modelTerminals[0].id="S", d=>d.modelTerminals[0].temperatureK=296,
    d=>d.modelTerminals[0].clearSizeM[1]=1,d=>d.modelTerminals[0].flowM3s=1,d=>d.terminals=[],
    d=>d.model.elements.R.rotationDeg=30,d=>d.model.elements.S.offsetMm=2400,d=>d.model.elements.R.values.airflow=0,
    d=>d.model.elements.S.values.airflow=19,d=>d.model.elements.S.position=d.model.elements.R.position,
    d=>d.model.elements.S.position.x=10005,d=>d.model.elements.S.deleted=true,
    d=>d.model.elements.another={...d.model.elements.study,id:"another"},
    d=>d.model.elements.point={kind:"terminal",id:"point",position:{x:11600,y:-1700},systemClass:"return"},
  ]) {
    const data=fixture();
    change(data);
    assert.throws(()=>roomSnapshot(plan,()=>data),String(change));
  }
  assert.throws(()=>roomSnapshot({...plan,spec:{...spec,withModelTerminals:false}},fixture));
  assert.throws(()=>reviewedExchange({...plan,modelTerminals:fixture().modelTerminals},{current:fixture}));
  const data = fixture();
  data.model.elements.next={...data.model.elements.S,id:"next",position:{x:20000,y:-1505}};
  assert.equal(roomTerminals(data.model,"study").mapping.faces.length,3);
});

test("changes to a type, a device or its clear area withdraw approval",async()=>{
  for (const change of [
    d=>d.model.elements.S.version++,d=>d.model.elements["builtin:return-grille-24@1"].version++,
    d=>d.model.elements.S.position.x+=5,d=>d.modelTerminals[1].temperatureK++,
    d=>d.modelTerminals[0].clearSizeM[0]-=0.01,
  ]) {
    const data=fixture();
    const job=reviewedExchange(plan,{current:()=>data,review:receipt=>{change(data);return receipt.fingerprint;}});
    assert.deepEqual(await job.done,{status:"stale"});
  }
});

function clonedSupplies(count) {
  const data = fixture();
  const e = data.model.elements;
  delete e.R;
  delete e.E;
  for (let i = 1; i < count; i++) {
    const id = "S" + i;
    e[id] = { ...e.S, id };
  }
  return data;
}

test("count each air terminal once toward the 24-device limit",()=>{
  const control = fixture();
  const balanced = roomTerminals(control.model,"study");
  assert.deepEqual(balanced.mapping.issues,[]);
  assert.equal(balanced.mapping.faces.length,3);
  assert.doesNotThrow(()=>roomSnapshot(plan,()=>control));

  for (const count of [13,24]) {
    const data = clonedSupplies(count);
    const result = roomTerminals(data.model,"study");
    assert.equal(result.refused,undefined);
    assert.equal(result.mapping.faces.length,count);
    assert.equal(result.mapping.issues.filter(issue=>issue.includes(" overlaps ")).length,count-1);
    assert.throws(()=>roomSnapshot(plan,()=>data),/ overlaps /);
  }

  {
    const data = clonedSupplies(25);
    assert.equal(roomTerminals(data.model,"study").refused,"Review at most 24 air terminals in one room.");
    assert.throws(()=>roomSnapshot(plan,()=>data),/at most 24 air terminals/);
  }

  {
    const withPoint = count => {
      const data = clonedSupplies(23);
      data.model.elements.point = {kind:"terminal",id:"point",version:1,authoredRev:{},
        position:{x:11600,y:-1700},systemClass:"return"};
      if (count > 24) data.model.elements.S23 = {...data.model.elements.S,id:"S23"};
      return data;
    };
    const atLimit = roomTerminals(withPoint(24).model,"study");
    assert.equal(atLimit.refused,undefined);
    assert.equal(atLimit.mapping.faces.length,23);
    assert.equal(atLimit.mapping.issues.filter(issue=>issue.includes(" overlaps ")).length,22);
    assert.ok(atLimit.mapping.issues.some(issue=>issue.startsWith("point has no physical face")));
    assert.equal(roomTerminals(withPoint(25).model,"study").refused,"Review at most 24 air terminals in one room.");
  }

  {
    const data = clonedSupplies(23);
    const e = data.model.elements;
    e.point = {kind:"terminal",id:"point",version:1,authoredRev:{},
      position:{x:11600,y:-1700},systemClass:"return"};
    e.upstairs = {...e.S,id:"upstairs",levelId:"l3"};
    e.annex = {...e.study,id:"annex",number:"B",
      bounds:{kind:"outline",outline:e.study.bounds.outline.map(({x,y})=>({x:x+5000,y}))}};
    e.S_annex = {...e.S,id:"S_annex",position:{x:15000+745,y:-1505}};
    const result = roomTerminals(data.model,"study");
    assert.equal(result.refused,undefined);
    assert.equal(result.mapping.faces.length,23);
    assert.equal(result.mapping.issues.filter(issue=>issue.includes(" overlaps ")).length,22);
    assert.ok(result.mapping.issues.some(issue=>issue.startsWith("point has no physical face")));
  }
});

function stackedFixture(revision = 1, upperFlows = [500, 300, 200]) {
  const base = fixture();
  const e = base.model.elements;
  const upperLevelId = "l3";
  const upperLevelName = "Level 3";
  const meta = { version: 1, authoredRev: {} };
  e[upperLevelId] = { ...meta, kind: "level", id: upperLevelId, name: upperLevelName, elevationMm: 7000 };
  e.study2 = { ...e.study, id: "study2", name: "Study Upper", number: "B", levelId: upperLevelId };
  e.lid2 = { ...e.lid, id: "lid2", levelId: upperLevelId };
  for (let i = 0; i < 4; i++) {
    const wall = e["side" + i];
    const id = "side2_" + i;
    e[id] = {
      ...wall,
      id,
      partition: { ...wall.partition, level: upperLevelName },
      placement: { ...wall.placement, levelId: upperLevelId },
    };
  }
  const [supplyCfm, returnCfm, exhaustCfm] = upperFlows;
  for (const [baseId, id, airflow] of [["S", "S2", supplyCfm], ["R", "R2", returnCfm], ["E", "E2", exhaustCfm]]) {
    const src = e[baseId];
    e[id] = { ...src, id, levelId: upperLevelId, values: { ...src.values, airflow } };
  }
  const model = { ...base.model, revision };
  const downstairs = { ...base, model };
  const upstairs = {
    model,
    spaceId: "study2",
    caseId: "winter",
    epJSON: { Zone: { "Study Upper": {} } },
    modelTerminals: [
      { id: "R2", clearSizeM: [0.25, 0.25] },
      { id: "S2", clearSizeM: [0.25, 0.25], temperatureK: 293 },
      { id: "E2", clearSizeM: [0.25, 0.25] },
    ],
  };
  const downPlan = { ...plan, revision };
  const upPlan = { ...plan, spec: { ...spec, spaceId: "study2" }, revision, originM: [10, -3, 7] };
  return { model, downstairs, upstairs, downPlan, upPlan };
}

test("keep vertically stacked rooms and diffusers isolated across revisions", () => {
  const cfmToM3s = cfm => cfm * 0.028316846592 / 60;

  // Orphan clone at 7,000 mm with 500 CFM does not enter the downstairs snapshot.
  {
    const orphan = fixture();
    const e = orphan.model.elements;
    e.l3 = { version: 1, authoredRev: {}, kind: "level", id: "l3", name: "Level 3", elevationMm: 7000 };
    e.S2 = { ...e.S, id: "S2", levelId: "l3", values: { airflow: 500 } };
    const snap = roomSnapshot(plan, () => orphan);
    assert.deepEqual(snap.terminals.map(t => t.id), ["E", "R", "S"]);
    assert.ok(Math.abs(snap.terminals[2].flowM3s - cfmToM3s(20)) < 1e-12);
  }

  // Two complete vertically stacked rooms map independently with matching local patches.
  const rev1 = stackedFixture(1, [500, 300, 200]);
  const down1 = roomTerminals(rev1.model, "study");
  const up1 = roomTerminals(rev1.model, "study2");
  assert.deepEqual(down1.mapping.issues, []);
  assert.deepEqual(up1.mapping.issues, []);
  assert.deepEqual(down1.mapping.faces.map(f => f.id), ["E", "R", "S"]);
  assert.deepEqual(up1.mapping.faces.map(f => f.id), ["E2", "R2", "S2"]);
  assert.deepEqual(
    roomTerminalsRead.run(rev1.model, { spaceId: "study2" }, { complete: true }).mapping.faces,
    up1.mapping.faces,
  );
  assert.ok(Math.abs(down1.mapping.supplyM3s - cfmToM3s(20)) < 1e-12);
  assert.ok(Math.abs(down1.mapping.outletM3s - cfmToM3s(20)) < 1e-12);
  assert.ok(Math.abs(up1.mapping.supplyM3s - cfmToM3s(500)) < 1e-12);
  assert.ok(Math.abs(up1.mapping.outletM3s - cfmToM3s(500)) < 1e-12);
  const expectedFaces = [
    ["E", "exhaust", "zMax", [1.3426, 1.3426], [1.6474, 1.6474]],
    ["R", "return", "zMax", [1.9402, 1.1902], [2.5498, 1.7998]],
    ["S", "supply", "zMax", [0.4402, 1.1902], [1.0498, 1.7998]],
  ];
  const expectedTerminals = [
    ["E", "exhaust", "zMax", [1.37, 1.37], [1.62, 1.62]],
    ["R", "return", "zMax", [2.12, 1.37], [2.37, 1.62]],
    ["S", "supply", "zMax", [0.62, 1.37], [0.87, 1.62]],
  ];
  const closePair = (actual, expected, tol) =>
    Math.abs(actual[0] - expected[0]) < tol && Math.abs(actual[1] - expected[1]) < tol;
  for (let i = 0; i < 3; i++) {
    const [baseId, kind, patch, fromM, toM] = expectedFaces[i];
    for (const [face, id] of [[down1.mapping.faces[i], baseId], [up1.mapping.faces[i], baseId + "2"]]) {
      assert.equal(face.id, id);
      assert.equal(face.kind, kind);
      assert.equal(face.patch, patch);
      assert.ok(closePair(face.fromM, fromM, 1e-9), `${id} fromM ${face.fromM}`);
      assert.ok(closePair(face.toM, toM, 1e-9), `${id} toM ${face.toM}`);
    }
    assert.deepEqual(up1.mapping.faces[i].fromM, down1.mapping.faces[i].fromM);
    assert.deepEqual(up1.mapping.faces[i].toM, down1.mapping.faces[i].toM);
  }
  const downSnap1 = roomSnapshot(rev1.downPlan, () => rev1.downstairs);
  const upSnap1 = roomSnapshot(rev1.upPlan, () => rev1.upstairs);
  assert.deepEqual(downSnap1.terminals.map(t => t.id), ["E", "R", "S"]);
  assert.deepEqual(upSnap1.terminals.map(t => t.id), ["E2", "R2", "S2"]);
  for (let i = 0; i < 3; i++) {
    const [baseId, kind, patch, fromM, toM] = expectedTerminals[i];
    for (const [terminal, id] of [[downSnap1.terminals[i], baseId], [upSnap1.terminals[i], baseId + "2"]]) {
      assert.equal(terminal.id, id);
      assert.equal(terminal.kind, kind);
      assert.equal(terminal.patch, patch);
      assert.ok(closePair(terminal.fromM, fromM, 1e-10), `${id} terminal fromM ${terminal.fromM}`);
      assert.ok(closePair(terminal.toM, toM, 1e-10), `${id} terminal toM ${terminal.toM}`);
    }
  }
  assert.deepEqual(downSnap1.originM, [10, -3, 3.5]);
  assert.deepEqual(upSnap1.originM, [10, -3, 7]);
  assert.ok(Math.abs(upSnap1.terminals[2].flowM3s - cfmToM3s(500)) < 1e-12);

  // Upstairs-only unbalanced edit (revision 2) leaves downstairs usable and physically unchanged.
  const rev2 = stackedFixture(2, [600, 300, 200]);
  rev2.model.elements.S2.version++;
  const down2 = roomTerminals(rev2.model, "study");
  const up2 = roomTerminals(rev2.model, "study2");
  assert.deepEqual(down2.mapping.issues, []);
  assert.deepEqual(down2.mapping.faces, down1.mapping.faces);
  assert.equal(down2.mapping.supplyM3s, down1.mapping.supplyM3s);
  assert.equal(down2.mapping.outletM3s, down1.mapping.outletM3s);
  assert.ok(up2.mapping.issues.some(issue => /Balance supply against return and exhaust/.test(issue)), String(up2.mapping.issues));
  assert.throws(() => roomSnapshot(rev2.upPlan, () => rev2.upstairs), /Balance supply against return and exhaust/);
  const downSnap2 = roomSnapshot(rev2.downPlan, () => rev2.downstairs);
  assert.deepEqual(downSnap2.modelTerminalFaces, downSnap1.modelTerminalFaces);
  assert.deepEqual(downSnap2.terminals, downSnap1.terminals);
  assert.notEqual(downSnap2.fingerprint, downSnap1.fingerprint);

  // Upstairs-only balanced edit (revision 3) updates upstairs while keeping downstairs fixed.
  const rev3 = stackedFixture(3, [600, 400, 200]);
  rev3.model.elements.S2.version++;
  rev3.model.elements.R2.version++;
  const down3 = roomTerminals(rev3.model, "study");
  const up3 = roomTerminals(rev3.model, "study2");
  assert.deepEqual(down3.mapping.issues, []);
  assert.deepEqual(up3.mapping.issues, []);
  assert.deepEqual(down3.mapping.faces, down1.mapping.faces);
  assert.ok(Math.abs(up3.mapping.supplyM3s - cfmToM3s(600)) < 1e-12);
  assert.ok(Math.abs(up3.mapping.outletM3s - cfmToM3s(600)) < 1e-12);
  const downSnap3 = roomSnapshot(rev3.downPlan, () => rev3.downstairs);
  const upSnap3 = roomSnapshot(rev3.upPlan, () => rev3.upstairs);
  assert.deepEqual(downSnap3.terminals, downSnap1.terminals);
  assert.ok(Math.abs(upSnap3.terminals[2].flowM3s - cfmToM3s(600)) < 1e-12);

  // Same-level overlapping space remains refused as a control.
  const overlap = fixture();
  overlap.model.elements.another = { ...overlap.model.elements.study, id: "another" };
  const overlapIssues = roomTerminals(overlap.model, "study").mapping.issues;
  assert.ok(overlapIssues.some(issue => issue.includes("more than one room")));
  assert.throws(() => roomSnapshot(plan, () => overlap), /more than one room/);
});

test("OpenFOAM measures flow through all three model-derived patches",{skip:process.env.WM_PROJECT_VERSION!=="14"},async()=>{
  const {terminals,dimensionsM}=roomSnapshot(plan,fixture);
  const room=await thermalRoom({terminals,dimensionsM,initialK:293,layers:6,fitTerminals:true,maxCellM:spec.maxCellM});
  try {
    const {ventilation}=await room.trial({durationS:1,steps:40,internalW:0,
      temperatureK:Object.fromEntries(patches.map(p=>[p,293]))});
    for (const [i,cfm] of [8,12,-20].entries()) {
      const record=ventilation.records[i];
      assert.equal(record.id,terminals[i].id);
      assert.ok(Math.abs(record.massKg-1.2*cfm*0.028316846592/60)<1e-8);
    }
  } finally {await room.dispose();}
});
