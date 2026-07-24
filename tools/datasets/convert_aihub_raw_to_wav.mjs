import {
  mkdir,
  readFile,
  readdir,
  rename,
  rmdir,
  unlink,
  writeFile,
} from "node:fs/promises";
import path from "node:path";

const root =
  "datasets/raw/aihub_286_emotional_speech_tts";
const sampleRate = 16_000;
const channels = 1;
const bitsPerSample = 16;
const concurrency = 32;

async function collectRawFiles(directory, output = []) {
  for (const entry of await readdir(directory, { withFileTypes: true })) {
    const fullPath = path.join(directory, entry.name);
    if (entry.isDirectory()) {
      await collectRawFiles(fullPath, output);
    } else if (entry.isFile() && entry.name.endsWith(".raw")) {
      output.push(fullPath);
    }
  }
  return output;
}

function wavHeader(dataSize) {
  const header = Buffer.alloc(44);
  const blockAlign = (channels * bitsPerSample) / 8;
  const byteRate = sampleRate * blockAlign;

  header.write("RIFF", 0);
  header.writeUInt32LE(36 + dataSize, 4);
  header.write("WAVE", 8);
  header.write("fmt ", 12);
  header.writeUInt32LE(16, 16);
  header.writeUInt16LE(1, 20);
  header.writeUInt16LE(channels, 22);
  header.writeUInt32LE(sampleRate, 24);
  header.writeUInt32LE(byteRate, 28);
  header.writeUInt16LE(blockAlign, 32);
  header.writeUInt16LE(bitsPerSample, 34);
  header.write("data", 36);
  header.writeUInt32LE(dataSize, 40);
  return header;
}

const rawFiles = await collectRawFiles(root);
const rawDirectories = new Set(rawFiles.map((file) => path.dirname(file)));
let nextIndex = 0;
let converted = 0;

async function worker() {
  while (true) {
    const index = nextIndex;
    nextIndex += 1;
    if (index >= rawFiles.length) return;

    const rawPath = rawFiles[index];
    const rawDirectory = path.dirname(rawPath);
    if (path.basename(rawDirectory) !== "raw") {
      throw new Error(`Unexpected RAW directory: ${rawDirectory}`);
    }

    const wavDirectory = path.join(path.dirname(rawDirectory), "wav");
    const wavName = `${path.basename(rawPath, ".raw")}.wav`;
    const wavPath = path.join(wavDirectory, wavName);
    const tempPath = `${wavPath}.tmp`;
    const pcm = await readFile(rawPath);
    if (pcm.length % 2 !== 0) {
      throw new Error(`Odd PCM byte count: ${rawPath}`);
    }

    await mkdir(wavDirectory, { recursive: true });
    await writeFile(tempPath, Buffer.concat([wavHeader(pcm.length), pcm]));
    await rename(tempPath, wavPath);
    await unlink(rawPath);

    converted += 1;
    if (converted % 2_000 === 0 || converted === rawFiles.length) {
      console.log(`${converted}/${rawFiles.length}`);
    }
  }
}

await Promise.all(Array.from({ length: concurrency }, () => worker()));

for (const directory of rawDirectories) {
  await rmdir(directory).catch(() => {});
}

console.log(`Converted ${converted} RAW files to PCM16 WAV`);
