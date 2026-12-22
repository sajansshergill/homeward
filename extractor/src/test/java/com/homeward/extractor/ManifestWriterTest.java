package com.homeward.extractor;

import static org.assertj.core.api.Assertions.assertThat;

import java.io.BufferedWriter;
import java.io.OutputStreamWriter;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.util.HexFormat;
import java.util.List;
import java.util.Map;
import java.util.zip.GZIPOutputStream;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.batch.item.Chunk;
import org.springframework.batch.item.ExecutionContext;
import org.springframework.jdbc.datasource.DriverManagerDataSource;

import com.homeward.extractor.config.ExtractionProperties.TableSpec;
import com.homeward.extractor.job.JsonChunkWriter;
import com.homeward.extractor.job.LandingLayout;
import com.homeward.extractor.manifest.ExtractManifest;
import com.homeward.extractor.manifest.ManifestWriter;

class ManifestWriterTest {

    @TempDir
    Path temp;

    private final ManifestWriter writer = new ManifestWriter();

    private static void gzip(Path file, String... lines) throws Exception {
        try (BufferedWriter out = new BufferedWriter(new OutputStreamWriter(
                new GZIPOutputStream(Files.newOutputStream(file)), StandardCharsets.UTF_8))) {
            for (String line : lines) {
                out.write(line);
                out.newLine();
            }
        }
    }

    @Test
    void recordsRowCountsAndChecksumsForEveryFile() throws Exception {
        Path dir = Files.createDirectories(temp.resolve("raw"));
        gzip(dir.resolve("part-00001.jsonl.gz"), "{\"a\":\"3\"}", "{\"a\":\"4\"}");
        gzip(dir.resolve("part-00000.jsonl.gz"), "{\"a\":\"1\"}", "{\"a\":\"2\"}", "{\"a\":\"x\"}");
        Files.writeString(dir.resolve("part-00002.jsonl.gz.tmp"), "ignored");

        List<ExtractManifest.FileEntry> entries = writer.describe(dir, "part-", ".jsonl.gz");

        assertThat(entries).extracting(ExtractManifest.FileEntry::getFile)
                .containsExactly("part-00000.jsonl.gz", "part-00001.jsonl.gz");
        assertThat(entries).extracting(ExtractManifest.FileEntry::getRowCount).containsExactly(3L, 2L);
        String expected = HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256")
                .digest(Files.readAllBytes(dir.resolve("part-00000.jsonl.gz"))));
        assertThat(entries.get(0).getSha256()).isEqualTo(expected);
        assertThat(entries.get(0).getSizeBytes()).isEqualTo(Files.size(dir.resolve("part-00000.jsonl.gz")));
    }

    @Test
    void manifestMatchesWhatTheChunkWriterLanded() throws Exception {
        LandingLayout layout = new LandingLayout(temp);
        String runId = "run-test";
        TableSpec spec = new TableSpec("TRIPS", "TRIP_ID", 2, null,
                "SELECT 'ALL' AS grp, 'rows' AS metric, COUNT(*) AS val, COUNT(*) AS cnt FROM TRIPS");

        DriverManagerDataSource ds = new DriverManagerDataSource(
                "jdbc:h2:mem:manifest" + System.nanoTime() + ";DB_CLOSE_DELAY=-1", "sa", "");
        var jdbc = new org.springframework.jdbc.core.JdbcTemplate(ds);
        jdbc.execute("CREATE TABLE TRIPS (TRIP_ID INT PRIMARY KEY, TITLE VARCHAR(50))");
        for (int i = 1; i <= 5; i++) {
            jdbc.update("INSERT INTO TRIPS VALUES (?, ?)", i, "Trip " + i);
        }

        JsonChunkWriter chunks = new JsonChunkWriter(
                layout.dataDir("oracle", "trips", runId),
                layout.fingerprintDir("oracle", "trips", runId),
                "TRIP_ID");
        chunks.open(new ExecutionContext());
        chunks.write(new Chunk<>(List.of(Map.of("TRIP_ID", 1, "TITLE", "Trip 1"), Map.of("TRIP_ID", 2, "TITLE", "Trip 2"))));
        chunks.write(new Chunk<>(List.of(Map.of("TRIP_ID", 3, "TITLE", "Trip 3"), Map.of("TRIP_ID", 4, "TITLE", "Trip 4"))));
        chunks.write(new Chunk<>(List.of(Map.<String, Object>of("TRIP_ID", 5, "TITLE", "Trip 5"))));
        chunks.close();

        ExtractManifest manifest = writer.build(layout, "oracle", spec, runId, ds,
                ExtractManifest.STATUS_COMPLETED, null, null);
        Path file = writer.write(layout.manifestFile("oracle", "trips", runId), manifest);

        ExtractManifest read = writer.read(file);
        assertThat(read.getRunId()).isEqualTo(runId);
        assertThat(read.getTable()).isEqualTo("trips");
        assertThat(read.getKeyColumn()).isEqualTo("trip_id");
        assertThat(read.getStatus()).isEqualTo("COMPLETED");
        assertThat(read.getRowCount()).isEqualTo(5);
        assertThat(read.getSourceRowCount()).isEqualTo(5);
        assertThat(read.getFiles()).hasSize(3);
        assertThat(read.getFingerprints()).hasSize(3);
        assertThat(read.getFingerprints().stream().mapToLong(ExtractManifest.FileEntry::getRowCount).sum())
                .isEqualTo(5);
        assertThat(read.getControlTotals()).singleElement().satisfies(total -> {
            assertThat(total.getGrp()).isEqualTo("ALL");
            assertThat(total.getVal()).isEqualTo("5");
            assertThat(total.getCnt()).isEqualTo(5);
        });
        assertThat(file).isEqualTo(temp.resolve("manifests/oracle/trips/run-test.json"));
    }

    @Test
    void rewritingTheSameChunkDoesNotDuplicateRows() throws Exception {
        Path data = temp.resolve("data");
        Path fp = temp.resolve("fp");
        JsonChunkWriter chunks = new JsonChunkWriter(data, fp, "id");
        ExecutionContext ctx = new ExecutionContext();
        chunks.open(ctx);
        chunks.write(new Chunk<>(List.of(Map.<String, Object>of("id", 1), Map.<String, Object>of("id", 2))));

        // Simulate a crash before the chunk committed: the context still points at chunk 0.
        JsonChunkWriter restarted = new JsonChunkWriter(data, fp, "id");
        restarted.open(new ExecutionContext());
        restarted.write(new Chunk<>(List.of(Map.<String, Object>of("id", 1), Map.<String, Object>of("id", 2))));

        List<ExtractManifest.FileEntry> entries = writer.describe(data, "part-", ".jsonl.gz");
        assertThat(entries).hasSize(1);
        assertThat(entries.get(0).getRowCount()).isEqualTo(2);
    }
}
