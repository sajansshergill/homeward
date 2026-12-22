package com.homeward.extractor.job;

import java.nio.file.Path;

/**
 * Where files land. Databricks Auto Loader reads raw/, the reconciliation loader
 * reads manifests/ and fingerprints/.
 *
 * <pre>
 * landing/
 *   raw/{source}/{table}/run_id={runId}/part-00000.jsonl.gz
 *   fingerprints/{source}/{table}/run_id={runId}/fp-00000.jsonl.gz
 *   manifests/{source}/{table}/{runId}.json
 * </pre>
 */
public record LandingLayout(Path root) {

    public static LandingLayout of(String landingDir) {
        return new LandingLayout(Path.of(landingDir).toAbsolutePath().normalize());
    }

    public Path dataDir(String source, String table, String runId) {
        return root.resolve("raw").resolve(source).resolve(table).resolve("run_id=" + runId);
    }

    public Path fingerprintDir(String source, String table, String runId) {
        return root.resolve("fingerprints").resolve(source).resolve(table).resolve("run_id=" + runId);
    }

    public Path manifestFile(String source, String table, String runId) {
        return root.resolve("manifests").resolve(source).resolve(table).resolve(runId + ".json");
    }

    public static String partName(int index) {
        return String.format("part-%05d.jsonl.gz", index);
    }

    public static String fingerprintName(int index) {
        return String.format("fp-%05d.jsonl.gz", index);
    }
}