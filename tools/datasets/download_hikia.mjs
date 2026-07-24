import { createHash } from "node:crypto";
import {
  open,
  readFile,
  rename,
  stat,
  unlink,
  writeFile,
} from "node:fs/promises";
import { createReadStream } from "node:fs";

const sourceUrl =
  "https://zenodo.org/api/records/6989810/files/hi_kia_1.0.zip/content";
const targetPath = "datasets/downloads/hi_kia_1.0.zip";
const statePath = `${targetPath}.state.json`;
const expectedSize = 751_185_028;
const expectedMd5 = "a1c0cde2d0212e930b8eea2fe40e6090";
const chunkSize = 4 * 1024 * 1024;
const concurrency = 8;
const initialPrefixSize = 173_805_568;
const partials = [
  [173_805_568, "/private/tmp/hikia_part1"],
  [270_035_478, "/private/tmp/hikia_part2"],
  [366_265_388, "/private/tmp/hikia_part3"],
  [462_495_298, "/private/tmp/hikia_part4"],
  [558_725_208, "/private/tmp/hikia_part5"],
  [654_955_118, "/private/tmp/hikia_part6"],
];

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

function mergeIntervals(intervals) {
  const sorted = intervals
    .filter(([start, end]) => end > start)
    .sort((a, b) => a[0] - b[0]);
  const merged = [];
  for (const interval of sorted) {
    const last = merged.at(-1);
    if (!last || interval[0] > last[1]) {
      merged.push([...interval]);
    } else {
      last[1] = Math.max(last[1], interval[1]);
    }
  }
  return merged;
}

function missingChunks(intervals) {
  const merged = mergeIntervals(intervals);
  const gaps = [];
  let cursor = 0;
  for (const [start, end] of merged) {
    if (cursor < start) gaps.push([cursor, start]);
    cursor = Math.max(cursor, end);
  }
  if (cursor < expectedSize) gaps.push([cursor, expectedSize]);

  const chunks = [];
  for (const [start, end] of gaps) {
    for (let offset = start; offset < end; offset += chunkSize) {
      chunks.push([offset, Math.min(offset + chunkSize, end)]);
    }
  }
  return chunks;
}

async function md5(path) {
  const hash = createHash("md5");
  for await (const chunk of createReadStream(path)) hash.update(chunk);
  return hash.digest("hex");
}

async function fetchRange(start, endExclusive) {
  const endInclusive = endExclusive - 1;
  for (let attempt = 1; attempt <= 20; attempt += 1) {
    try {
      const response = await fetch(sourceUrl, {
        headers: { Range: `bytes=${start}-${endInclusive}` },
      });
      if (response.status === 429) {
        const retryAfter = Number(response.headers.get("retry-after") || 5);
        await sleep(Math.min(Math.max(retryAfter, 2), 55) * 1000);
        continue;
      }
      if (response.status !== 206) {
        throw new Error(`HTTP ${response.status}`);
      }
      const bytes = Buffer.from(await response.arrayBuffer());
      const expected = endExclusive - start;
      if (bytes.length !== expected) {
        throw new Error(`short range: ${bytes.length}/${expected}`);
      }
      return bytes;
    } catch (error) {
      if (attempt === 20) throw error;
      await sleep(Math.min(attempt * 1500, 15_000));
    }
  }
  throw new Error("range retry exhausted");
}

let completed;
let target;
try {
  const state = JSON.parse(await readFile(statePath, "utf8"));
  if (state.totalSize !== expectedSize) throw new Error("state size mismatch");
  completed = state.completed;
  target = await open(targetPath, "r+");
  await target.truncate(expectedSize);
  console.log(`Resuming with ${mergeIntervals(completed).length} completed ranges`);
} catch {
  const current = await stat(targetPath);
  if (current.size < initialPrefixSize) {
    throw new Error(
      `Initial download is too short: ${current.size}/${initialPrefixSize}`,
    );
  }
  target = await open(targetPath, "r+");
  await target.truncate(expectedSize);
  completed = [[0, initialPrefixSize]];

  for (const [start, path] of partials) {
    const bytes = await readFile(path);
    await target.write(bytes, 0, bytes.length, start);
    completed.push([start, start + bytes.length]);
  }
  await writeFile(
    statePath,
    JSON.stringify({ totalSize: expectedSize, completed }, null, 2),
  );
  console.log("Seeded target with the existing partial downloads");
}

const chunks = missingChunks(completed);
const initiallyComplete = mergeIntervals(completed).reduce(
  (sum, [start, end]) => sum + end - start,
  0,
);
let downloaded = 0;
let finishedChunks = 0;
let saveSerial = Promise.resolve();

function queueStateSave() {
  const snapshot = JSON.stringify(
    { totalSize: expectedSize, completed: [...completed] },
    null,
    2,
  );
  const tempPath = `${statePath}.tmp`;
  saveSerial = saveSerial.then(async () => {
    await writeFile(tempPath, snapshot);
    await rename(tempPath, statePath);
  });
  return saveSerial;
}

console.log(
  `Downloading ${chunks.length} missing chunks (${(
    (expectedSize - initiallyComplete) /
    1024 /
    1024
  ).toFixed(1)} MiB)`,
);

let nextChunk = 0;
async function worker() {
  while (true) {
    const index = nextChunk;
    nextChunk += 1;
    if (index >= chunks.length) return;

    const [start, end] = chunks[index];
    const bytes = await fetchRange(start, end);
    await target.write(bytes, 0, bytes.length, start);
    completed.push([start, end]);
    downloaded += bytes.length;
    finishedChunks += 1;

    if (finishedChunks % 8 === 0 || finishedChunks === chunks.length) {
      await queueStateSave();
      const totalDone = initiallyComplete + downloaded;
      console.log(
        `${((totalDone / expectedSize) * 100).toFixed(1)}% ` +
          `(${finishedChunks}/${chunks.length} new chunks)`,
      );
    }
  }
}

await Promise.all(Array.from({ length: concurrency }, () => worker()));
await saveSerial;
await target.close();

const actualMd5 = await md5(targetPath);
if (actualMd5 !== expectedMd5) {
  throw new Error(`MD5 mismatch: ${actualMd5} != ${expectedMd5}`);
}
await unlink(statePath);
console.log(`Verified MD5 ${actualMd5}`);
