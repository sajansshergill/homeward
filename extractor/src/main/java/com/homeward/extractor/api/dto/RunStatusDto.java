package com.homeward.extractor.api.dto;

import java.util.List;

/**
 * Status of an extraction run, as returned by {@code GET /runs/{runId}}.
 *
 * @param runId     identifier shared with the Python pipeline logs
 * @param source    legacy source: oracle, sqlserver or postgres
 * @param status    STARTING, STARTED, COMPLETED, FAILED, STOPPED or UNKNOWN
 * @param startedAt ISO-8601 instant of the first table start
 * @param endedAt   ISO-8601 instant when the last table finished, null while running
 * @param tables    per-table progress
 */
public record RunStatusDto(
        String runId,
        String source,
        String status,
        String startedAt,
        String endedAt,
        List<TableStatus> tables) {

    /**
     * @param table          table name in lower case
     * @param status         Spring Batch status of the latest execution
     * @param rowsWritten    rows written by the latest execution
     * @param committedChunks chunks committed so far (the restart checkpoint)
     * @param jobExecutionId Spring Batch execution id
     * @param manifest       path of the manifest file once written
     * @param error          failure message, if the table failed
     */
    public record TableStatus(
            String table,
            String status,
            long rowsWritten,
            int committedChunks,
            Long jobExecutionId,
            String manifest,
            String error) {
    }

    /** Body accepted by {@code POST /runs}. */
    public record RunRequest(String source, List<String> tables, String runId) {
    }
}
