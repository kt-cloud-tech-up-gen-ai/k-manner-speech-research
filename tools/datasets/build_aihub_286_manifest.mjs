import { readdir, readFile, stat, writeFile } from "node:fs/promises";
import path from "node:path";

const root = "datasets/raw/aihub_286_emotional_speech_tts";
const output = "datasets/manifests/aihub_286_emotional_speech_tts.tsv";
const emotionByPrefix = {
  ang: "anger",
  dis: "disgust",
  fea: "fear",
  hap: "happiness",
  neu: "neutral",
  sad: "sadness",
  sur: "surprise",
};

const rows = [
  [
    "id",
    "emotion",
    "duration_sec",
    "wav_path",
    "text_path",
    "text",
  ],
];

for (const directory of (await readdir(root)).sort()) {
  const prefix = directory.slice(0, 3);
  const emotion = emotionByPrefix[prefix];
  if (!emotion) continue;

  const wavDirectory = path.join(root, directory, "wav");
  const textDirectory = path.join(root, directory, "txt");
  const wavNames = (await readdir(wavDirectory))
    .filter((name) => name.endsWith(".wav"))
    .sort();

  for (const wavName of wavNames) {
    const id = path.basename(wavName, ".wav");
    const textName = `${id}.txt`;
    const wavPath = path.join(wavDirectory, wavName);
    const textPath = path.join(textDirectory, textName);
    const [{ size }, text] = await Promise.all([
      stat(wavPath),
      readFile(textPath, "utf8"),
    ]);
    const duration = (size - 44) / 2 / 16_000;

    rows.push([
      id,
      emotion,
      duration.toFixed(6),
      path.relative(root, wavPath),
      path.relative(root, textPath),
      text.replaceAll("\t", " ").replaceAll(/\r?\n/g, " ").trim(),
    ]);
  }
}

await writeFile(output, `${rows.map((row) => row.join("\t")).join("\n")}\n`);
console.log(`Wrote ${rows.length - 1} rows to ${output}`);
