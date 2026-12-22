package com.homeward.extractor.job;

import java.util.Map;

import javax.sql.DataSource;

import org.springframework.batch.core.Job;
import org.springframework.batch.core.Step;
import org.springframework.batch.core.job.builder.JobBuilder;
import org.springframework.batch.core.repository.JobRepository;
import org.springframework.batch.core.step.builder.StepBuilder;
import org.springframework.batch.item.ItemStreamReader;
import org.springframework.stereotype.Component;
import org.springframework.transaction.PlatformTransactionManager;

import com.homeward.extractor.config.DataSourceConfig.SourceDataSources;
import com.homeward.extractor.config.ExtractionProperties;
import com.homeward.extractor.config.ExtractionProperties.TableSpec;
import com.homeward.extractor.manifest.ManifestWriter;

/**
 * Builds one Spring Batch job per legacy table: a chunk-oriented step that reads
 * the table in key order, writes each committed chunk to the landing zone, and
 * records the checkpoint so a failed run resumes after the last committed chunk.
 */
@Component
public class TableExtractionJob {

    public static final String PARAM_RUN_ID = "runId";
    public static final String PARAM_SOURCE = "source";
    public static final String PARAM_TABLE = "table";

    private final JobRepository jobRepository;
    private final PlatformTransactionManager transactionManager;
    private final JdbcChunkReader reader;
    private final SourceDataSources sources;
    private final ExtractionProperties properties;
    private final ManifestWriter manifestWriter;

    public TableExtractionJob(JobRepository jobRepository, PlatformTransactionManager transactionManager,
                              JdbcChunkReader reader, SourceDataSources sources,
                              ExtractionProperties properties, ManifestWriter manifestWriter) {
        this.jobRepository = jobRepository;
        this.transactionManager = transactionManager;
        this.reader = reader;
        this.sources = sources;
        this.properties = properties;
        this.manifestWriter = manifestWriter;
    }

    public static String jobName(String source, TableSpec spec) {
        return "extract-" + source + "-" + spec.landingName();
    }

    public Job build(String source, TableSpec spec, String runId) throws Exception {
        int chunkSize = properties.chunkSizeFor(spec);
        DataSource sourceDb = sources.get(source);
        LandingLayout layout = LandingLayout.of(properties.landingDir());
        String table = spec.landingName();

        ItemStreamReader<Map<String, Object>> itemReader = reader.build(sourceDb, spec, chunkSize);
        JsonChunkWriter writer = new JsonChunkWriter(
                layout.dataDir(source, table, runId),
                layout.fingerprintDir(source, table, runId),
                spec.key());
        CheckpointListener listener = new CheckpointListener(runId, source, spec, layout, sourceDb, manifestWriter);

        Step step = new StepBuilder(jobName(source, spec) + "-step", jobRepository)
                .<Map<String, Object>, Map<String, Object>>chunk(chunkSize, transactionManager)
                .reader(itemReader)
                .writer(writer)
                .listener((org.springframework.batch.core.StepExecutionListener) listener)
                .listener((org.springframework.batch.core.ChunkListener) listener)
                .build();

        return new JobBuilder(jobName(source, spec), jobRepository)
                .start(step)
                .build();
    }
}
