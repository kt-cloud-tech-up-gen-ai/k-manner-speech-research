import { createHash } from "node:crypto";
import { createReadStream } from "node:fs";
import {
  mkdir,
  open,
  readFile,
  rename,
  rm,
  stat,
  unlink,
} from "node:fs/promises";

const sourceUrl =
  "https://zenodo.org/api/records/6989810/files/hi_kia_1.0.zip/content";
const targetPath = "datasets/downloads/hi_kia_1.0.zip";
const partsDirectory = `${targetPath}.parts`;
const lockPath = `${targetPath}.download.lock`;
const expectedSize = 751_185_028;
const expectedMd5 = "a1c0cde2d0212e930b8eea2fe40e6090";
const chunkSize = 4 * 1024 * 1024;
const concurrency = 4;
const maxAttempts = 30;

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

async function pathExists(path) {
  try {
    await stat(path);
    return true;
  } catch (error) {
    if (error.code === "ENOENT") return false;
    throw error;
  }
}

async function md5(path) {
  const hash = createHash("md5");
  for await (const bytes of createReadStream(path)) hash.update(bytes);
  return hash.digest("hex");
}

async function targetIsValid() {
  if (!(await pathExists(targetPath))) return false;
  if ((await stat(targetPath)).size !== expectedSize) return false;
  return (await md5(targetPath)) === expectedMd5;
}

async function acquireLock() {
  for (let attempt = 1; attempt <= 2; attempt += 1) {
    try {
      const handle = await open(lockPath, "wx");
      await handle.writeFile(
        JSON.stringify({ pid: process.pid, startedAt: new Date().toISOString() }),
      );
      await handle.close();
      return;
    } catch (error) {
      if (error.code !== "EEXIST") throw error;

      let ownerPid = 0;
      try {
        ownerPid = JSON.parse(await readFile(lockPath, "utf8")).pid;
        process.kill(ownerPid, 0);
      } catch (ownerError) {
        if (ownerError.code !== "ESRCH" && ownerPid) throw ownerError;
        await unlink(lockPath).catch(() => {});
        continue;
      }
      throw new Error(`another downloader is already running (PID ${ownerPid})`);
    }
  }
  throw new Error(`could not acquire download lock: ${lockPath}`);
}

function chunkPath(start, endExclusive) {
  const name = `${String(start).padStart(12, "0")}-${String(
    endExclusive - 1,
  ).padStart(12, "0")}.part`;
  return `${partsDirectory}/${name}`;
}

function expectedChunks() {
  const chunks = [];
  for (let start = 0; start < expectedSize; start += chunkSize) {
    chunks.push([start, Math.min(start + chunkSize, expectedSize)]);
  }
  return chunks;
}

async function validPart(path, expectedBytes) {
  try {
    return (await stat(path)).size === expectedBytes;
  } catch (error) {
    if (error.code === "ENOENT") return false;
    throw error;
  }
}

async function fetchRange(start, endExclusive) {
  const endInclusive = endExclusive - 1;
  const expectedBytes = endExclusive - start;

  for (let attempt = 1; attempt <= maxAttempts; attempt += 1) {
    try {
      const response = await fetch(sourceUrl, {
        headers: { Range: `bytes=${start}-${endInclusive}` },
        signal: AbortSignal.timeout(60_000),
      });
      if (response.status === 429) {
        const retryAfter = Number(response.headers.get("retry-after") || 5);
        await sleep(Math.min(Math.max(retryAfter, 2), 60) * 1000);
        continue;
      }
      if (response.status !== 206) {
        throw new Error(`HTTP ${response.status}; expected 206`);
      }

      const expectedRange = `bytes ${start}-${endInclusive}/${expectedSize}`;
      const actualRange = response.headers.get("content-range");
      if (actualRange !== expectedRange) {
        throw new Error(
          `Content-Range mismatch: ${actualRange}; expected ${expectedRange}`,
        );
      }

      const bytes = Buffer.from(await response.arrayBuffer());
      if (bytes.length !== expectedBytes) {
        throw new Error(`short range: ${bytes.length}/${expectedBytes}`);
      }
      return bytes;
    } catch (error) {
      if (attempt === maxAttempts) throw error;
      await sleep(Math.min(attempt * 1500, 20_000));
    }
  }
  throw new Error("range retry exhausted");
}

async function downloadPart(start, endExclusive) {
  const finalPath = chunkPath(start, endExclusive);
  const expectedBytes = endExclusive - start;
  if (await validPart(finalPath, expectedBytes)) return false;

  const temporaryPath = `${finalPath}.tmp-${process.pid}`;
  await unlink(temporaryPath).catch(() => {});
  try {
    const bytes = await fetchRange(start, endExclusive);
    const handle = await open(temporaryPath, "wx");
    try {
      await handle.writeFile(bytes);
      await handle.sync();
    } finally {
      await handle.close();
    }
    await rename(temporaryPath, finalPath);
    return true;
  } catch (error) {
    await unlink(temporaryPath).catch(() => {});
    throw error;
  }
}

async function assemble(chunks) {
  const temporaryPath = `${targetPath}.assembling-${process.pid}`;
  await unlink(temporaryPath).catch(() => {});
  const output = await open(temporaryPath, "wx");
  try {
    for (const [start, end] of chunks) {
      const bytes = await readFile(chunkPath(start, end));
      await output.write(bytes);
    }
    await output.sync();
  } finally {
    await output.close();
  }

  const size = (await stat(temporaryPath)).size;
  const digest = await md5(temporaryPath);
  if (size !== expectedSize || digest !== expectedMd5) {
    throw new Error(
      `assembled file failed verification: size=${size}/${expectedSize}, ` +
        `md5=${digest}/${expectedMd5}; retained at ${temporaryPath}`,
    );
  }

  if (await pathExists(targetPath)) {
    const backupPath = `${targetPath}.invalid-${Date.now()}`;
    await rename(targetPath, backupPath);
    console.log(`Preserved previous invalid file at ${backupPath}`);
  }
  await rename(temporaryPath, targetPath);
  return digest;
}

async function main() {
  if (await targetIsValid()) {
    console.log(`Already verified MD5 ${expectedMd5}`);
    return;
  }

  await acquireLock();
  try {
    if (await targetIsValid()) {
      console.log(`Already verified MD5 ${expectedMd5}`);
      return;
    }

    await mkdir(partsDirectory, { recursive: true });
    if (await pathExists(targetPath)) {
      const size = (await stat(targetPath)).size;
      console.log(
        `Existing file is not trusted (size ${size}); preserving it until a ` +
          "replacement passes size and MD5 verification.",
      );
    }

    const chunks = expectedChunks();
    const pending = [];
    let completedBytes = 0;
    for (const [start, end] of chunks) {
      const bytes = end - start;
      if (await validPart(chunkPath(start, end), bytes)) {
        completedBytes += bytes;
      } else {
        pending.push([start, end]);
      }
    }

    console.log(
      `Verified parts: ${chunks.length - pending.length}/${chunks.length}; ` +
        `remaining ${((expectedSize - completedBytes) / 1024 / 1024).toFixed(1)} MiB`,
    );

    let nextPart = 0;
    let newlyDownloaded = 0;
    async function worker() {
      while (true) {
        const index = nextPart;
        nextPart += 1;
        if (index >= pending.length) return;

        const [start, end] = pending[index];
        if (await downloadPart(start, end)) {
          completedBytes += end - start;
          newlyDownloaded += 1;
          if (
            newlyDownloaded % concurrency === 0 ||
            newlyDownloaded === pending.length
          ) {
            console.log(
              `${((completedBytes / expectedSize) * 100).toFixed(1)}% ` +
                `(${newlyDownloaded}/${pending.length} new parts)`,
            );
          }
        }
      }
    }

    await Promise.all(Array.from({ length: concurrency }, () => worker()));
    const digest = await assemble(chunks);
    await rm(partsDirectory, { recursive: true });
    console.log(`Verified MD5 ${digest}`);
  } finally {
    await unlink(lockPath).catch(() => {});
  }
}

await main();
