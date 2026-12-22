package com.homeward.extractor.api;

import java.io.IOException;
import java.io.UncheckedIOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Instant;
import java.time.LocalDateTime;
import java.time.ZoneOffset;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Optional;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;

import org.slf4j.MDC;
import org.springframework.batch.core.BatchStatus;
import org.springframework.batch.core.Job;
import org.springframework.batch.core.JobExecution;
import org.springframework.batch.core.JobInstance;
import org.springframework.batch.core.JobParameters;
import org.springframework.batch.core.JobParametersBuilder;
import org.springframework.batch.core.StepExecution;
import org.springframework.batch.core.explore.JobExplorer;
import org.springframework.batch.core.launch.JobLauncher;
import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.stereotype.Service;

import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.homeward.extractor.api.dto.RunStatusDto;
import com.homeward.extractor.api.dto.RunStatusDto.TableStatus;
import com.homeward.extractor.config.ExtractionProperties;
import com.homeward.extractor.config.ExtractionProperties.TableSpec;
import com.homeward.extractor.job.JsonChunkWriter;
import com.homeward.extractor.job.LandingLayout;
import com.homeward.extractor.job.TableExtractionJob;
import com.homeward.extractor.logging.StructuredLogger;

/**
 * Starts extraction runs and reports their status.
 *
 * <p>A run extracts one or more tables of one source. Each table is its own Spring
 * Batch job whose identifying parameters are the run id, source and table. Launching
 * the same run id again restarts any table that failed, from its last committed
 * chunk, and skips tables that already completed.
 *
 * <p>The list of tables in each run is stored under {@code landing/runs/} so the
 * status endpoint still works after the extractor restarts.
 */
@Service
public class ExtractionRunService {

    private static final StructuredLogger LOG = StructuredLogger.of(ExtractionRunService.class);
    private static final ObjectMapper MAPPER = new ObjectMapper();

    private final JobLauncher launcher;
    private final JobExplorer jobExplorer;
    private final TableExtractionJob jobs;
    private final ExtractionProperties properties;
    private final Map<String, RunRecord> runs = new ConcurrentHashMap<>();

    public ExtractionRunService(@Qualifier("asyncJobLauncher") JobLauncher launcher, JobExplorer jobExplorer,
                                TableExtractionJob jobs, ExtractionProperties properties) {
        this.launcher = launcher;
        this.jobExplorer = jobExplorer;
        this.jobs = jobs;
        this.properties = properties;
    }

    public record RunRecord(String runId, String source, List<String> tables, String createdAt) {
    }

    public synchronized RunStatusDto start(String source, List<String> requestedTables, String requestedRunId) {
        if (source == null || source.isBlank()) {
            throw new IllegalArgumentException("source is required");
        }
        String src = source.trim().toLowerCase(Locale.ROOT);
        List<TableSpec> configured = properties.sources().get(src);
        if (configured == null) {
            throw new IllegalArgumentException("Unknown source: " + source
                    + ". Expected one of " + properties.sources().keySet());
        }

        String runId = requestedRunId == null || requestedRunId.isBlank()
                ? newRunId()
                : requestedRunId.trim();
        if (!runId.matches("[A-Za-z0-9._-]{1,100}")) {
            throw new IllegalArgumentException("runId may contain only letters, digits, '.', '_' and '-'");
        }

        Optional<RunRecord> existing = findRecord(runId);
        List<TableSpec> specs = new ArrayList<>();
        if (existing.isPresent()) {
            RunRecord record = existing.get();
            if (!record.source().equals(src)) {
                throw new IllegalArgumentException("Run " + runId + " belongs to source " + record.source());
            }
            for (String table : record.tables()) {
                specs.add(properties.table(src, table));
            }
        } else if (requestedTables == null || requestedTables.isEmpty()) {
            specs.addAll(configured);
        } else {
            for (String table : requestedTables) {
                TableSpec spec = properties.table(src, table);
                if (!specs.contains(spec)) {
                    specs.add(spec);
                }
            }
        }

        RunRecord record = existing.orElseGet(() -> new RunRecord(
                runId, src, specs.stream().map(TableSpec::landingName).toList(), Instant.now().toString()));
        saveRecord(record);

        MDC.put(StructuredLogger.RUN_ID, runId);
        try {
            for (TableSpec spec : specs) {
                launchOrResume(runId, src, spec);
            }
        } finally {
            MDC.remove(StructuredLogger.RUN_ID);
        }
        return status(runId).orElseThrow();
    }

    private void launchOrResume(String runId, String source, TableSpec spec) {
        String jobName = TableExtractionJob.jobName(source, spec);
        JobParameters params = new JobParametersBuilder()
                .addString(TableExtractionJob.PARAM_RUN_ID, runId)
                .addString(TableExtractionJob.PARAM_SOURCE, source)
                .addString(TableExtractionJob.PARAM_TABLE, spec.landingName())
                .toJobParameters();

        Map<String, Object> fields = new LinkedHashMap<>();
        fields.put("source", source);
        fields.put("table", spec.landingName());
        try {
            JobInstance instance = jobExplorer.getJobInstance(jobName, params);
            JobExecution latest = instance == null ? null : jobExplorer.getLastJobExecution(instance);
            if (latest != null && latest.getStatus() == BatchStatus.COMPLETED) {
                LOG.info("extraction.table.already_completed", fields);
                return;
            }
            if (latest != null && latest.isRunning()) {
                LOG.info("extraction.table.already_running", fields);
                return;
            }
            Job job = jobs.build(source, spec, runId);
            if (latest != null && (latest.getStatus() == BatchStatus.FAILED
                    || latest.getStatus() == BatchStatus.STOPPED)) {
                // Launching the same identifying parameters continues the failed execution
                // from the checkpoint stored in its step ExecutionContext.
                fields.put("previous_execution", latest.getId());
                LOG.info("extraction.table.resuming", fields);
            }
            JobExecution execution = launcher.run(job, params);
            fields.put("execution", execution.getId());
            LOG.info("extraction.table.launched", fields);
        } catch (Exception e) {
            fields.put("error", e.getMessage());
            LOG.error("extraction.table.launch_failed", fields, e);
            throw new IllegalStateException("Could not start extraction of " + source + "." + spec.name()
                    + ": " + e.getMessage(), e);
        }
    }

    public Optional<RunStatusDto> status(String runId) {
        Optional<RunRecord> found = findRecord(runId);
        if (found.isEmpty()) {
            return Optional.empty();
        }
        RunRecord record = found.get();
        LandingLayout layout = LandingLayout.of(properties.landingDir());

        List<TableStatus> tables = new ArrayList<>();
        List<BatchStatus> statuses = new ArrayList<>();
        LocalDateTime started = null;
        LocalDateTime ended = null;
        boolean allEnded = true;

        for (String table : record.tables()) {
            TableSpec spec = properties.table(record.source(), table);
            String jobName = TableExtractionJob.jobName(record.source(), spec);
            JobParameters params = new JobParametersBuilder()
                    .addString(TableExtractionJob.PARAM_RUN_ID, runId)
                    .addString(TableExtractionJob.PARAM_SOURCE, record.source())
                    .addString(TableExtractionJob.PARAM_TABLE, spec.landingName())
                    .toJobParameters();
            JobInstance instance = jobExplorer.getJobInstance(jobName, params);
            JobExecution execution = instance == null ? null : jobExplorer.getLastJobExecution(instance);

            Path manifest = layout.manifestFile(record.source(), spec.landingName(), runId);
            String manifestPath = Files.exists(manifest) ? manifest.toString() : null;

            if (execution == null) {
                statuses.add(BatchStatus.UNKNOWN);
                allEnded = false;
                tables.add(new TableStatus(spec.landingName(), "UNKNOWN", 0, 0, null, manifestPath, null));
                continue;
            }
            statuses.add(execution.getStatus());
            long rows = 0;
            int chunks = 0;
            for (StepExecution step : execution.getStepExecutions()) {
                rows += step.getWriteCount();
                chunks = Math.max(chunks, step.getExecutionContext().getInt(JsonChunkWriter.CHUNK_INDEX, 0));
            }
            String error = execution.getAllFailureExceptions().stream()
                    .findFirst()
                    .map(t -> t.getClass().getSimpleName() + ": " + t.getMessage())
                    .orElse(null);
            if (execution.getStartTime() != null && (started == null || execution.getStartTime().isBefore(started))) {
                started = execution.getStartTime();
            }
            if (execution.getEndTime() == null) {
                allEnded = false;
            } else if (ended == null || execution.getEndTime().isAfter(ended)) {
                ended = execution.getEndTime();
            }
            tables.add(new TableStatus(spec.landingName(), execution.getStatus().name(), rows, chunks,
                    execution.getId(), manifestPath, error));
        }

        return Optional.of(new RunStatusDto(
                runId,
                record.source(),
                aggregate(statuses),
                started == null ? record.createdAt() : toInstant(started),
                allEnded && ended != null ? toInstant(ended) : null,
                tables));
    }

    static String aggregate(List<BatchStatus> statuses) {
        if (statuses.isEmpty()) {
            return "UNKNOWN";
        }
        if (statuses.stream().anyMatch(s -> s == BatchStatus.FAILED || s == BatchStatus.ABANDONED)) {
            return "FAILED";
        }
        if (statuses.stream().anyMatch(BatchStatus::isRunning)) {
            return statuses.stream().allMatch(s -> s == BatchStatus.STARTING) ? "STARTING" : "STARTED";
        }
        if (statuses.stream().anyMatch(s -> s == BatchStatus.STOPPED || s == BatchStatus.STOPPING)) {
            return "STOPPED";
        }
        if (statuses.stream().allMatch(s -> s == BatchStatus.COMPLETED)) {
            return "COMPLETED";
        }
        return "UNKNOWN";
    }

    /** Extracts every configured table of every source and waits for completion. */
    public boolean runAllAndWait(String runIdPrefix) throws InterruptedException {
        boolean ok = true;
        List<String> sources = new ArrayList<>(properties.sources().keySet());
        sources.sort(Comparator.naturalOrder());
        for (String source : sources) {
            String runId = runIdPrefix + "-" + source;
            start(source, List.of(), runId);
            RunStatusDto status;
            long deadline = System.currentTimeMillis() + 6 * 60 * 60 * 1000L;
            do {
                Thread.sleep(1_000);
                status = status(runId).orElseThrow();
            } while (("STARTING".equals(status.status()) || "STARTED".equals(status.status()))
                    && System.currentTimeMillis() < deadline);
            if (!"COMPLETED".equals(status.status())) {
                ok = false;
            }
        }
        return ok;
    }

    private Optional<RunRecord> findRecord(String runId) {
        if (runId == null || !runId.matches("[A-Za-z0-9._-]{1,100}")) {
            return Optional.empty();
        }
        RunRecord cached = runs.get(runId);
        if (cached != null) {
            return Optional.of(cached);
        }
        Path file = recordFile(runId);
        if (!Files.exists(file)) {
            return Optional.empty();
        }
        try {
            RunRecord record = MAPPER.readValue(file.toFile(), new TypeReference<RunRecord>() {
            });
            runs.put(runId, record);
            return Optional.of(record);
        } catch (IOException e) {
            throw new UncheckedIOException("Could not read run record " + file, e);
        }
    }

    private void saveRecord(RunRecord record) {
        runs.put(record.runId(), record);
        Path file = recordFile(record.runId());
        try {
            Files.createDirectories(file.getParent());
            MAPPER.writerWithDefaultPrettyPrinter().writeValue(file.toFile(), record);
        } catch (IOException e) {
            throw new UncheckedIOException("Could not write run record " + file, e);
        }
    }

    private Path recordFile(String runId) {
        if (!runId.matches("[A-Za-z0-9._-]{1,100}")) {
            return LandingLayout.of(properties.landingDir()).root().resolve("runs").resolve("invalid.json");
        }
        return LandingLayout.of(properties.landingDir()).root().resolve("runs").resolve(runId + ".json");
    }

    private static String newRunId() {
        return "run-" + Instant.now().toString().replaceAll("[^0-9]", "").substring(0, 14)
                + "-" + UUID.randomUUID().toString().substring(0, 8);
    }

    private static String toInstant(LocalDateTime time) {
        return time.toInstant(ZoneOffset.UTC).toString();
    }
}
