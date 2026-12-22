package com.homeward.extractor.job;

import java.io.IOException;
import java.io.UncheckedIOException;
import java.nio.file.Path;
import java.time.Instant;
import java.time.LocalDateTime;
import java.time.ZoneOffset;
import java.util.LinkedHashMap;
import java.util.Map;

import javax.sql.DataSource;

import org.slf4j.MDC;
import org.springframework.batch.core.BatchStatus;
import org.springframework.batch.core.ChunkListener;
import org.springframework.batch.core.ExitStatus;
import org.springframework.batch.core.StepExecution;
import org.springframework.batch.core.StepExecutionListener;
import org.springframework.batch.core.scope.context.ChunkContext;

import com.homeward.extractor.config.ExtractionProperties.TableSpec;
import com.homeward.extractor.logging.StructuredLogger;
import com.homeward.extractor.manifest.ExtractManifest;
import com.homeward.extractor.manifest.ManifestWriter;

/**
 * Logs every committed chunk (the checkpoint a restart resumes from) and writes
 * the table manifest when the step ends, whether it completed or failed.
 */
public class CheckpointListener implements ChunkListener, StepExecutionListener {

    private static final StructuredLogger LOG = StructuredLogger.of(CheckpointListener.class);

    private final String runId;
    private final String source;
    private final TableSpec spec;
    private final LandingLayout layout;
    private final DataSource sourceDb;
    private final ManifestWriter manifestWriter;

    public CheckpointListener(String runId, String source, TableSpec spec, LandingLayout layout,
                              DataSource sourceDb, ManifestWriter manifestWriter) {
        this.runId = runId;
        this.source = source;
        this.spec = spec;
        this.layout = layout;
        this.sourceDb = sourceDb;
        this.manifestWriter = manifestWriter;
    }

    @Override
    public void beforeStep(StepExecution stepExecution) {
        MDC.put(StructuredLogger.RUN_ID, runId);
        Map<String, Object> fields = base();
        fields.put("restart", stepExecution.getExecutionContext().containsKey(JsonChunkWriter.CHUNK_INDEX));
        fields.put("committed_chunks", stepExecution.getExecutionContext().getInt(JsonChunkWriter.CHUNK_INDEX, 0));
        fields.put("rows_already_written", stepExecution.getExecutionContext().getLong(JsonChunkWriter.ROWS_WRITTEN, 0L));
        LOG.info("extraction.step.started", fields);
    }

    @Override
    public void afterChunk(ChunkContext context) {
        StepExecution step = context.getStepContext().getStepExecution();
        Map<String, Object> fields = base();
        fields.put("committed_chunks", step.getExecutionContext().getInt(JsonChunkWriter.CHUNK_INDEX, 0));
        fields.put("rows_written", step.getWriteCount());
        fields.put("commit_count", step.getCommitCount());
        LOG.info("extraction.chunk.committed", fields);
    }

    @Override
    public void afterChunkError(ChunkContext context) {
        Map<String, Object> fields = base();
        fields.put("committed_chunks",
                context.getStepContext().getStepExecution().getExecutionContext()
                        .getInt(JsonChunkWriter.CHUNK_INDEX, 0));
        LOG.warn("extraction.chunk.failed", fields);
    }

    @Override
    public ExitStatus afterStep(StepExecution stepExecution) {
        boolean completed = stepExecution.getStatus() == BatchStatus.COMPLETED;
        String error = null;
        if (!completed && !stepExecution.getFailureExceptions().isEmpty()) {
            Throwable failure = stepExecution.getFailureExceptions().get(0);
            error = failure.getClass().getSimpleName() + ": " + failure.getMessage();
        } else if (!completed) {
            error = stepExecution.getExitStatus().getExitDescription();
        }

        try {
            ExtractManifest manifest = manifestWriter.build(
                    layout, source, spec, runId, completed ? sourceDb : null,
                    completed ? ExtractManifest.STATUS_COMPLETED : ExtractManifest.STATUS_FAILED,
                    toInstant(stepExecution.getStartTime()), error);
            Path file = manifestWriter.write(
                    layout.manifestFile(source, spec.landingName(), runId), manifest);

            Map<String, Object> fields = base();
            fields.put("status", manifest.getStatus());
            fields.put("row_count", manifest.getRowCount());
            fields.put("source_row_count", manifest.getSourceRowCount());
            fields.put("files", manifest.getFiles().size());
            fields.put("manifest", file.toString());
            if (completed) {
                LOG.info("extraction.step.completed", fields);
                if (manifest.getSourceRowCount() != null
                        && manifest.getSourceRowCount() != manifest.getRowCount()) {
                    LOG.warn("extraction.count.mismatch", fields);
                }
            } else {
                fields.put("error", error);
                LOG.warn("extraction.step.failed", fields);
            }
        } catch (IOException e) {
            throw new UncheckedIOException("Could not write manifest for " + source + "." + spec.name(), e);
        } finally {
            MDC.remove(StructuredLogger.RUN_ID);
        }
        return stepExecution.getExitStatus();
    }

    private Map<String, Object> base() {
        Map<String, Object> fields = new LinkedHashMap<>();
        fields.put("source", source);
        fields.put("table", spec.landingName());
        return fields;
    }

    private static Instant toInstant(LocalDateTime time) {
        return time == null ? Instant.now() : time.toInstant(ZoneOffset.UTC);
    }
}
