// Pure helpers for the progress card. Kept out of Progress.jsx so editing that component hot-reloads instead of refreshing the page.
const DEFAULT_PER_CONCEPT = { plain: 150, oil: 480 };

export function estimateSeconds(timing, { oil, concepts }) {
  const bucket = timing?.[oil ? 'oil' : 'plain'];
  const per = bucket?.per_concept_s || DEFAULT_PER_CONCEPT[oil ? 'oil' : 'plain'];
  return { seconds: per * Math.max(1, Number(concepts) || 1), measured: Boolean(bucket?.per_concept_s) };
}

export function progressStage(job) {
  const log = (job.log_tail || '').toLowerCase();
  if (['run_completed', 'output_bundle_created', 'gallery_viewer_ready'].some(event => log.includes(event))) return 4;
  if (log.includes('paint_started') || log.includes('parallel_paint_started')) return 3;
  if (log.includes('generated_reference_ready') || log.includes('generated_reference_started') || log.includes('concept_brief_created')) return 2;
  if (log.includes('inspiration_references_ready') || log.includes('source_started') || log.includes('source_completed')) return 1;
  return 0;
}
