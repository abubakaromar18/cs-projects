// Runs the regex engine off the main thread. A pathological pattern such as
// /^(a+)+$/ against "aaaa…!" can backtrack for minutes; inside a worker the
// UI stays responsive and the runner can simply terminate us.
import { runJob } from './matcher.js';

self.onmessage = ({ data }) => {
  const { id, ...job } = data;
  const started = performance.now();
  const result = runJob(job);
  self.postMessage({ id, result, elapsed: performance.now() - started });
};
