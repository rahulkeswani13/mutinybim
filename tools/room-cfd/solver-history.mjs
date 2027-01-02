// SPDX-License-Identifier: Apache-2.0
// OpenFOAM writes decimal/scientific values. JS also accepts empty strings and hex.
const decimal = /^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$/;
export function solverNumber(text) {
  const value = Number(text);
  return decimal.test(text) && Number.isFinite(value) ? value : NaN;
}

/** An unrelated log row has no time. A broken step marker must never be skipped. */
export function solverTime(line, previous, history) {
  const marker = /^Time[ \t]*=[ \t]*(.*)$/.exec(line);
  if (!marker) return undefined;
  const value = marker[1].endsWith("s") ? marker[1].slice(0, -1).trimEnd() : marker[1];
  const time = solverNumber(value);
  if (!Number.isFinite(time) || (previous !== undefined && time <= previous)) {
    throw Error(`Invalid or non-increasing ${history} time.`);
  }
  return time;
}

function skipString(text, start, error) {
  let i = start + 1;
  while (i < text.length) {
    if (text[i] === "\\") {
      if (i + 1 >= text.length) throw Error(error);
      i += 2;
      continue;
    }
    if (text[i] === '"') return i + 1;
    i++;
  }
  throw Error(error);
}

function skipComment(text, start, error) {
  if (text[start + 1] === "/") {
    let i = start + 2;
    while (i < text.length && text[i] !== "\n" && text[i] !== "\r") i++;
    return i;
  }
  const end = text.indexOf("*/", start + 2);
  if (end === -1) throw Error(error);
  return end + 2;
}

const isWordBreak = ch => ch === undefined || /\s/.test(ch) || "{}();\"=".includes(ch);
const isCommentStart = (text, i) => text[i] === "/" && (text[i + 1] === "/" || text[i + 1] === "*");

function readWord(text, start) {
  let i = start;
  while (i < text.length && !isWordBreak(text[i]) && !isCommentStart(text, i)) i++;
  return i;
}

/** Require one unambiguous top-level ASCII internalField statement. */
export function internalFieldDeclaration(text, error) {
  let declaration;
  let depth = 0;
  let parens = 0;
  let keyExpected = true;
  let i = 0;
  while (i < text.length) {
    const ch = text[i];
    if (isCommentStart(text, i)) {
      i = skipComment(text, i, error);
      continue;
    }
    if (ch === '"') {
      // Top-level quoted keys can be patterns matching internalField. We read
      // solver output, not dictionary patterns. Quoted values, including notes,
      // and nested boundary patch patterns cannot define the field.
      if (!depth && !parens && keyExpected) throw Error(error);
      i = skipString(text, i, error);
      continue;
    }
    if (ch === "{") {
      depth++;
      i++;
      continue;
    }
    if (ch === "}") {
      if (depth === 0) throw Error(error);
      depth--;
      if (!depth && !parens) keyExpected = true;
      i++;
      continue;
    }
    if (depth > 0) {
      i++;
      continue;
    }
    if (ch === "(") {
      parens++;
      i++;
      continue;
    }
    if (ch === ")") {
      if (parens === 0) throw Error(error);
      parens--;
      i++;
      continue;
    }
    if (!parens && ch === ";") keyExpected = true;
    if (parens > 0 || isWordBreak(ch)) {
      i++;
      continue;
    }
    const end = readWord(text, i);
    const word = text.slice(i, end);
    i = end;
    if (!keyExpected) continue;
    // A dictionary splice or preprocessor directive could supply another
    // field or swallow its key. The checkpoint must be self-contained.
    if (word.startsWith("#") || word.startsWith("$")) throw Error(error);
    keyExpected = false;
    if (word !== "internalField") continue;
    if (declaration !== undefined) throw Error(error);
    const parts = [];
    let chunk = i;
    let terminated = false;
    while (i < text.length) {
      const next = text[i];
      if (isCommentStart(text, i)) {
        parts.push(text.slice(chunk, i), " ");
        i = skipComment(text, i, error);
        chunk = i;
        continue;
      }
      if (next === '"') {
        i = skipString(text, i, error);
        continue;
      }
      if (next === "{" || next === "}") throw Error(error);
      if (next === ";") {
        parts.push(text.slice(chunk, i));
        i++;
        terminated = true;
        break;
      }
      if (!isWordBreak(next)) {
        const wordEnd = readWord(text, i);
        if (text.slice(i, wordEnd) === "internalField") throw Error(error);
        i = wordEnd;
        continue;
      }
      i++;
    }
    if (!terminated) throw Error(error);
    declaration = parts.join("").trim();
    keyExpected = true;
  }
  if (depth !== 0 || parens !== 0 || declaration === undefined) throw Error(error);
  return declaration;
}
