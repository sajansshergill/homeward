package com.homeward.extractor.job;

import java.io.BufferedWriter;
import java.io.IOException;
import java.io.OutputStreamWriter;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.util.LinkedHashMap;
import java.util.Locale;
import java.util.Map;
import java.util.zip.GZIPOutputStream;

import org.springframework.batch.item.Chunk;
import org.springframework.batch.item.ExecutionContext;
import org.springframework.batch.item.ItemStreamException;
import org.springframework.batch.item.ItemStreamWriter;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.homeward.extractor.canonical.RowHasher;
import com.homeward.extractor.canonical.ValueCanonicalizer;

/**
 * Writes each committed chunk as one gzipped JSON Lines file, plus a matching
 * fingerprint file of (key, row_hash).
 *
 * <p>Idempotency: the file name comes from the chunk index stored in the step's
 * ExecutionContext. If the job dies after writing a file but before the chunk
 * commits, the restart re-reads the same rows and overwrites the same file
 * name, so no row is ever landed twice.
 */
public class JsonChunkWriter implements ItemStreamWriter<Map<String, Object>> {

    public static final String CHUNK_INDEX = "homeward.chunk.index";
    public static final String ROWS_WRITTEN = "homeward.rows.written";

    private static final ObjectMapper MAPPER = new ObjectMapper();

    private final Path dataDir;
    private final Path fingerprintDir;
    private final String keyColumn;

    private int chunkIndex;
    private long rowsWritten;

    public JsonChunkWriter(Path dataDir, Path fingerprintDir, String keyColumn) {
        this.dataDir = dataDir;
        this.fingerprintDir = fingerprintDir;
        this.keyColumn = keyColumn.toLowerCase(Locale.ROOT);
    }

    @Override
    public void open(ExecutionContext ctx) throws ItemStreamException {
        chunkIndex = ctx.getInt(CHUNK_INDEX, 0);
        rowsWritten = ctx.getLong(ROWS_WRITTEN, 0L);
        try {
            Files.createDirectories(dataDir);
            Files.createDirectories(fingerprintDir);
        } catch (IOException e) {
            throw new ItemStreamException("Cannot create landing directories", e);
        }
    }

    @Override
    public void update(ExecutionContext ctx) throws ItemStreamException {
        ctx.putInt(CHUNK_INDEX, chunkIndex);
        ctx.putLong(ROWS_WRITTEN, rowsWritten);
    }

    @Override
    public void write(Chunk<? extends Map<String, Object>> chunk) throws IOException {
        Path part = dataDir.resolve(LandingLayout.partName(chunkIndex));
        Path fp = fingerprintDir.resolve(LandingLayout.fingerprintName(chunkIndex));
        Path partTmp = part.resolveSibling(part.getFileName() + ".tmp");
        Path fpTmp = fp.resolveSibling(fp.getFileName() + ".tmp");

        try (BufferedWriter data = gzipWriter(partTmp); BufferedWriter prints = gzipWriter(fpTmp)) {
            for (Map<String, Object> row : chunk) {
                Map<String, String> canonical = ValueCanonicalizer.canonicalize(row);
                data.write(MAPPER.writeValueAsString(canonical));
                data.newLine();

                Map<String, String> print = new LinkedHashMap<>();
                print.put("key", canonical.get(keyColumn));
                print.put("row_hash", RowHasher.hash(canonical));
                prints.write(MAPPER.writeValueAsString(print));
                prints.newLine();
            }
        }
        move(partTmp, part);
        move(fpTmp, fp);

        // A crash here (files moved, chunk not committed) must be survivable: see class javadoc.
        FailureInjector.maybeFail(chunkIndex + 1);

        chunkIndex++;
        rowsWritten += chunk.size();
    }

    private static BufferedWriter gzipWriter(Path path) throws IOException {
        return new BufferedWriter(new OutputStreamWriter(
                new GZIPOutputStream(Files.newOutputStream(path)), StandardCharsets.UTF_8));
    }

    private static void move(Path from, Path to) throws IOException {
        try {
            Files.move(from, to, StandardCopyOption.REPLACE_EXISTING, StandardCopyOption.ATOMIC_MOVE);
        } catch (java.nio.file.AtomicMoveNotSupportedException e) {
            Files.move(from, to, StandardCopyOption.REPLACE_EXISTING);
        }
    }

    int chunkIndex() {
        return chunkIndex;
    }

    long rowsWritten() {
        return rowsWritten;
    }
}