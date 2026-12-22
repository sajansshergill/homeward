package com.homeward.extractor.manifest;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.UncheckedIOException;
import java.math.BigDecimal;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.sql.ResultSet;
import java.time.Instant;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.HexFormat;
import java.util.List;
import java.util.Locale;
import java.util.stream.Stream;
import java.util.zip.GZIPInputStream;

import javax.sql.DataSource;

import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Component;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.SerializationFeature;
import com.homeward.extractor.canonical.ValueCanonicalizer;
import com.homeward.extractor.config.ExtractionProperties.TableSpec;
import com.homeward.extractor.job.LandingLayout;

/**
 * Builds {@code manifests/{source}/{table}/{runId}.json}: row counts and SHA-256
 * checksums for every data and fingerprint file, the row count read directly from
 * the source, and the source-side control totals finance signs off on.
 */
@Component
public class ManifestWriter {

    private static final ObjectMapper MAPPER = new ObjectMapper().enable(SerializationFeature.INDENT_OUTPUT);

    public ExtractManifest build(LandingLayout layout, String source, TableSpec spec, String runId,
                                 DataSource sourceDb, String status, Instant startedAt, String error)
            throws IOException {
        String table = spec.landingName();
        ExtractManifest manifest = new ExtractManifest();
        manifest.setRunId(runId);
        manifest.setSource(source);
        manifest.setTable(table);
        manifest.setKeyColumn(spec.key().toLowerCase(Locale.ROOT));
        manifest.setStatus(status);
        manifest.setStartedAt(startedAt == null ? null : startedAt.toString());
        manifest.setCompletedAt(Instant.now().toString());
        manifest.setError(error);

        List<ExtractManifest.FileEntry> files =
                describe(layout.dataDir(source, table, runId), "part-", ".jsonl.gz");
        List<ExtractManifest.FileEntry> fingerprints =
                describe(layout.fingerprintDir(source, table, runId), "fp-", ".jsonl.gz");
        manifest.setFiles(files);
        manifest.setFingerprints(fingerprints);
        manifest.setRowCount(files.stream().mapToLong(ExtractManifest.FileEntry::getRowCount).sum());

        if (sourceDb != null) {
            manifest.setSourceRowCount(countSource(sourceDb, spec));
            if (spec.controlSql() != null && !spec.controlSql().isBlank()) {
                manifest.setControlTotals(controlTotals(sourceDb, spec.controlSql()));
            }
        }
        return manifest;
    }

    public Path write(Path target, ExtractManifest manifest) throws IOException {
        Files.createDirectories(target.getParent());
        Path tmp = target.resolveSibling(target.getFileName() + ".tmp");
        MAPPER.writeValue(tmp.toFile(), manifest);
        try {
            Files.move(tmp, target, StandardCopyOption.REPLACE_EXISTING, StandardCopyOption.ATOMIC_MOVE);
        } catch (java.nio.file.AtomicMoveNotSupportedException e) {
            Files.move(tmp, target, StandardCopyOption.REPLACE_EXISTING);
        }
        return target;
    }

    public ExtractManifest read(Path file) throws IOException {
        return MAPPER.readValue(file.toFile(), ExtractManifest.class);
    }

    /** Describes every matching file in a directory, ordered by name. */
    public List<ExtractManifest.FileEntry> describe(Path dir, String prefix, String suffix) throws IOException {
        List<ExtractManifest.FileEntry> entries = new ArrayList<>();
        if (!Files.isDirectory(dir)) {
            return entries;
        }
        List<Path> paths;
        try (Stream<Path> stream = Files.list(dir)) {
            paths = stream
                    .filter(Files::isRegularFile)
                    .filter(p -> {
                        String name = p.getFileName().toString();
                        return name.startsWith(prefix) && name.endsWith(suffix);
                    })
                    .sorted(Comparator.comparing(p -> p.getFileName().toString()))
                    .toList();
        }
        for (Path path : paths) {
            entries.add(new ExtractManifest.FileEntry(
                    path.getFileName().toString(), countLines(path), Files.size(path), sha256(path)));
        }
        return entries;
    }

    public static String sha256(Path file) throws IOException {
        try {
            MessageDigest digest = MessageDigest.getInstance("SHA-256");
            try (InputStream in = Files.newInputStream(file)) {
                byte[] buf = new byte[64 * 1024];
                int n;
                while ((n = in.read(buf)) != -1) {
                    digest.update(buf, 0, n);
                }
            }
            return HexFormat.of().formatHex(digest.digest());
        } catch (NoSuchAlgorithmException e) {
            throw new IllegalStateException("SHA-256 not available", e);
        }
    }

    static long countLines(Path gzipFile) throws IOException {
        long lines = 0;
        try (BufferedReader reader = new BufferedReader(new InputStreamReader(
                new GZIPInputStream(Files.newInputStream(gzipFile)), StandardCharsets.UTF_8))) {
            while (reader.readLine() != null) {
                lines++;
            }
        }
        return lines;
    }

    private static long countSource(DataSource sourceDb, TableSpec spec) {
        String sql = "SELECT COUNT(*) FROM " + spec.name();
        if (spec.where() != null && !spec.where().isBlank()) {
            sql += " WHERE " + spec.where();
        }
        Long count = new JdbcTemplate(sourceDb).queryForObject(sql, Long.class);
        return count == null ? 0L : count;
    }

    static List<ExtractManifest.ControlTotal> controlTotals(DataSource sourceDb, String sql) {
        return new JdbcTemplate(sourceDb).query(sql, (ResultSet rs) -> {
            List<ExtractManifest.ControlTotal> totals = new ArrayList<>();
            while (rs.next()) {
                BigDecimal val = rs.getBigDecimal("val");
                totals.add(new ExtractManifest.ControlTotal(
                        rs.getString("grp"),
                        rs.getString("metric"),
                        ValueCanonicalizer.toText(val),
                        rs.getLong("cnt")));
            }
            totals.sort(Comparator.comparing(t -> String.valueOf(t.getGrp()) + "|" + t.getMetric()));
            return totals;
        });
    }

    static UncheckedIOException unchecked(IOException e) {
        return new UncheckedIOException(e);
    }
}
