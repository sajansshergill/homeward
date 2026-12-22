-- Landing volumes. The Java extractor writes gzipped JSON Lines with manifests
-- and fingerprints; partner systems drop files.
--
-- /Volumes/${catalog}/landing/files/
--   raw/{source}/{table}/run_id={runId}/part-00000.jsonl.gz
--   fingerprints/{source}/{table}/run_id={runId}/fp-00000.jsonl.gz
--   manifests/{source}/{table}/{runId}.json
--   partner/bus_holds/*.csv
--   partner/hotel_confirmations/*.json
--   partner/booking_events/*.json

CREATE VOLUME IF NOT EXISTS ${catalog}.landing.files
  COMMENT 'Extractor output, manifests, fingerprints and partner file drops';

CREATE VOLUME IF NOT EXISTS ${catalog}.landing.checkpoints
  COMMENT 'Auto Loader and Structured Streaming checkpoints';

CREATE VOLUME IF NOT EXISTS ${catalog}.ops.artifacts
  COMMENT 'Deployment artifacts such as the homeward wheel';
