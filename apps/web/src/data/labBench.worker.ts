import { benchNote, buildLabIndex, runLabBench } from "./searchLab";

export interface LabBenchResult {
  notes: number;
  buildMs: number;
  hybrid: number[];
  keywords: number[];
}

// Runs off the main thread, so 1,000 notes never freeze the page and scrolling never skews a timing
self.addEventListener("message", (event: MessageEvent<number>) => {
  const notes = event.data;
  const start = performance.now();
  const index = buildLabIndex(Array.from({ length: notes }, (_, i) => benchNote(i, notes)));
  const buildMs = performance.now() - start;
  const result: LabBenchResult = {
    notes,
    buildMs,
    hybrid: runLabBench(index, true),
    keywords: runLabBench(index, false),
  };
  self.postMessage(result);
});
