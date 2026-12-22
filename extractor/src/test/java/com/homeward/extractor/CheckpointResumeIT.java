package com.homeward.extractor;

import static org.assertj.core.api.Assertions.assertThat;

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.stream.Stream;
import java.util.zip.GZIPInputStream;

import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.batch.core.BatchStatus;
import org.springframework.batch.core.Job;
import org.springframework.batch.core.JobExecution;
import org.springframework.batch.core.JobParameters;
import org.springframework.batch.core.JobParametersBuilder;
import org.springframework.batch.core.launch.JobLauncher;
import org.springframework.batch.core.launch.support.TaskExecutorJobLauncher;
import org.springframework.batch.core.repository.JobRepository;
import org.springframework.batch.test.context.SpringBatchTest;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.core.task.SyncTaskExecutor;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.DriverManagerDataSource;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.testcontainers.DockerClientFactory;
import org.testcontainers.containers.PostgreSQLContainer;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.homeward.extractor.config.ExtractionProperties;
import com.homeward.extractor.config.ExtractionProperties.TableSpec;
import com.homeward.extractor.job.FailureInjector;
import com.homeward.extractor.job.LandingLayout;
import com.homeward.extractor.job.TableExtractionJob;
import com.homeward.extractor.manifest.ExtractManifest;
import com.homeward.extractor.manifest.ManifestWriter;

/**
 * Kills an extraction in the middle of a run and restarts it. The resumed run must
 * continue from the last committed chunk, and the landing zone must contain every
 * source row exactly once.
 *
 * <p>The source is a PostgreSQL container (Testcontainers) when Docker is available,
 * and an in-memory H2 database otherwise, so the test also runs where Docker is absent.
 */
@SpringBootTest
@SpringBatchTest
class CheckpointResumeIT {

    private static final int ROWS = 95;
    private static final String SOURCE_URL;

    static final PostgreSQLContainer<?> POSTGRES;

    static {
        if (dockerAvailable()) {
            POSTGRES = new PostgreSQLContainer<>("postgres:16");
            POSTGRES.start();
            SOURCE_URL = POSTGRES.getJdbcUrl();
        } else {
            POSTGRES = null;
            SOURCE_URL = "jdbc:h2:mem:resume;DB_CLOSE_DELAY=-1;MODE=PostgreSQL";
        }
    }

    private static boolean dockerAvailable() {
        try {
            return DockerClientFactory.instance().isDockerAvailable();
        } catch (Throwable t) {
            return false;
        }
    }

    @TempDir
    static Path landing;

    @TempDir
    static Path batchMeta;

    @DynamicPropertySource
    static void properties(DynamicPropertyRegistry registry) {
        registry.add("homeward.extraction.landing-dir", () -> landing.toString());
        registry.add("homeward.batch-meta.datasource.url",
                () -> "jdbc:h2:file:" + batchMeta.resolve("batch-meta") + ";AUTO_SERVER=TRUE");
        registry.add("homeward.connections.postgres.url", () -> SOURCE_URL);
        registry.add("homeward.connections.postgres.username", () -> POSTGRES == null ? "sa" : POSTGRES.getUsername());
        registry.add("homeward.connections.postgres.password", () -> POSTGRES == null ? "" : POSTGRES.getPassword());
        registry.add("homeward.connections.oracle.url", () -> "jdbc:h2:mem:unused-oracle");
        registry.add("homeward.connections.sqlserver.url", () -> "jdbc:h2:mem:unused-mssql");
    }

    @Autowired
    JobRepository jobRepository;

    @Autowired
    TableExtractionJob jobs;

    @Autowired
    ExtractionProperties properties;

    @Autowired
    ManifestWriter manifestWriter;

    @AfterEach
    void disarm() {
        FailureInjector.disarm();
    }

    private JobLauncher syncLauncher() throws Exception {
        TaskExecutorJobLauncher launcher = new TaskExecutorJobLauncher();
        launcher.setJobRepository(jobRepository);
        launcher.setTaskExecutor(new SyncTaskExecutor());
        launcher.afterPropertiesSet();
        return launcher;
    }

    @Test
    void killedRunResumesFromLastCommittedChunkWithoutDuplicates() throws Exception {
        DriverManagerDataSource source = new DriverManagerDataSource(SOURCE_URL,
                POSTGRES == null ? "sa" : POSTGRES.getUsername(),
                POSTGRES == null ? "" : POSTGRES.getPassword());
        JdbcTemplate jdbc = new JdbcTemplate(source);
        jdbc.execute("DROP TABLE IF EXISTS guest_surveys");
        jdbc.execute("CREATE TABLE guest_surveys (survey_id INT PRIMARY KEY, booking_ref VARCHAR(20), "
                + "email VARCHAR(120), response VARCHAR(400))");
        for (int i = 1; i <= ROWS; i++) {
            jdbc.update("INSERT INTO guest_surveys VALUES (?, ?, ?, ?)",
                    i, "BK" + i, i % 7 == 0 ? null : "guest" + i + "@example.com",
                    "{\"rating\": " + (1 + i % 5) + "}");
        }

        TableSpec spec = new TableSpec("guest_surveys", "survey_id", 10, null, null);
        String runId = "resume-" + System.nanoTime();
        JobParameters params = new JobParametersBuilder()
                .addString(TableExtractionJob.PARAM_RUN_ID, runId)
                .addString(TableExtractionJob.PARAM_SOURCE, "postgres")
                .addString(TableExtractionJob.PARAM_TABLE, "guest_surveys")
                .toJobParameters();

        // Crash after the third chunk has been written to disk but before it commits.
        FailureInjector.armAfterChunks(3);
        JobExecution failed = syncLauncher().run(jobs.build("postgres", spec, runId), params);
        assertThat(failed.getStatus()).isEqualTo(BatchStatus.FAILED);

        LandingLayout layout = LandingLayout.of(landing.toString());
        ExtractManifest failedManifest = manifestWriter.read(layout.manifestFile("postgres", "guest_surveys", runId));
        assertThat(failedManifest.getStatus()).isEqualTo(ExtractManifest.STATUS_FAILED);

        Job resumedJob = jobs.build("postgres", spec, runId);
        JobExecution resumed = syncLauncher().run(resumedJob, params);
        assertThat(resumed.getStatus()).isEqualTo(BatchStatus.COMPLETED);

        Path dataDir = layout.dataDir("postgres", "guest_surveys", runId);
        List<String> keys = new ArrayList<>();
        ObjectMapper mapper = new ObjectMapper();
        List<Path> parts;
        try (Stream<Path> stream = Files.list(dataDir)) {
            parts = stream.filter(p -> p.getFileName().toString().endsWith(".jsonl.gz")).sorted().toList();
        }
        for (Path part : parts) {
            try (BufferedReader reader = new BufferedReader(new InputStreamReader(
                    new GZIPInputStream(Files.newInputStream(part)), StandardCharsets.UTF_8))) {
                String line;
                while ((line = reader.readLine()) != null) {
                    JsonNode node = mapper.readTree(line);
                    keys.add(node.get("survey_id").asText());
                }
            }
        }

        Set<String> unique = new HashSet<>(keys);
        assertThat(keys).as("no row landed twice").hasSize(unique.size());
        assertThat(keys).as("every source row landed").hasSize(ROWS);
        List<Integer> ids = keys.stream().map(Integer::parseInt).sorted().toList();
        assertThat(ids.get(0)).isEqualTo(1);
        assertThat(ids.get(ids.size() - 1)).isEqualTo(ROWS);
        assertThat(parts).hasSize((ROWS + 9) / 10);

        ExtractManifest manifest = manifestWriter.read(layout.manifestFile("postgres", "guest_surveys", runId));
        assertThat(manifest.getStatus()).isEqualTo(ExtractManifest.STATUS_COMPLETED);
        assertThat(manifest.getRowCount()).isEqualTo(ROWS);
        assertThat(manifest.getSourceRowCount()).isEqualTo(ROWS);

        Path fpDir = layout.fingerprintDir("postgres", "guest_surveys", runId);
        long fingerprints;
        try (Stream<Path> stream = Files.list(fpDir)) {
            fingerprints = 0;
            for (Path fp : stream.filter(p -> p.getFileName().toString().endsWith(".jsonl.gz")).toList()) {
                fingerprints += ManifestWriterTestLines.count(fp);
            }
        }
        assertThat(fingerprints).isEqualTo(ROWS);
        assertThat(properties.table("postgres", "guest_surveys").key()).isEqualTo("survey_id");
    }

    /** Counts lines in a gzipped file. */
    static final class ManifestWriterTestLines {
        static long count(Path file) throws Exception {
            try (BufferedReader reader = new BufferedReader(new InputStreamReader(
                    new GZIPInputStream(Files.newInputStream(file)), StandardCharsets.UTF_8))) {
                return reader.lines().count();
            }
        }
    }
}
