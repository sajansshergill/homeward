package com.homeward.extractor.job;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.TreeSet;

import org.apache.avro.Schema;
import org.apache.avro.SchemaBuilder;
import org.apache.avro.generic.GenericData;
import org.apache.avro.generic.GenericRecord;
import org.apache.hadoop.conf.Configuration;
import org.apache.parquet.avro.AvroParquetWriter;
import org.apache.parquet.hadoop.ParquetWriter;
import org.apache.parquet.hadoop.metadata.CompressionCodecName;
import org.apache.parquet.io.LocalOutputFile;
import org.springframework.batch.item.Chunk;
import org.springframework.batch.item.ExecutionContext;
import org.springframework.batch.item.ItemStreamException;
import org.springframework.batch.item.ItemStreamWriter;

import com.homeward.extractor.canonical.ValueCanonicalizer;

/**
 * Writes each committed chunk as one Parquet file whose columns are the canonical
 * text values produced by {@link ValueCanonicalizer}. Every column is a nullable
 * string, which is the same representation bronze stores, so row hashes agree.
 *
 * <p>The file name comes from the chunk index in the step's ExecutionContext, so a
 * chunk that is written again after a restart replaces its previous file.
 */
public class ParquetChunkWriter implements ItemStreamWriter<Map<String, Object>> {

    private final Path dataDir;
    private int chunkIndex;
    private long rowsWritten;
    private Schema schema;

    public ParquetChunkWriter(Path dataDir) {
        this.dataDir = dataDir;
    }

    public static String partName(int index) {
        return String.format("part-%05d.parquet", index);
    }

    @Override
    public void open(ExecutionContext ctx) throws ItemStreamException {
        chunkIndex = ctx.getInt(JsonChunkWriter.CHUNK_INDEX, 0);
        rowsWritten = ctx.getLong(JsonChunkWriter.ROWS_WRITTEN, 0L);
        try {
            Files.createDirectories(dataDir);
        } catch (IOException e) {
            throw new ItemStreamException("Cannot create landing directory " + dataDir, e);
        }
    }

    @Override
    public void update(ExecutionContext ctx) throws ItemStreamException {
        ctx.putInt(JsonChunkWriter.CHUNK_INDEX, chunkIndex);
        ctx.putLong(JsonChunkWriter.ROWS_WRITTEN, rowsWritten);
    }

    @Override
    public void write(Chunk<? extends Map<String, Object>> chunk) throws IOException {
        List<Map<String, String>> rows = new ArrayList<>(chunk.size());
        TreeSet<String> columns = new TreeSet<>();
        for (Map<String, Object> row : chunk) {
            Map<String, String> canonical = ValueCanonicalizer.canonicalize(row);
            rows.add(canonical);
            columns.addAll(canonical.keySet());
        }
        if (schema == null && !columns.isEmpty()) {
            schema = schemaFor(columns);
        }
        if (schema == null) {
            return;
        }

        Path part = dataDir.resolve(partName(chunkIndex));
        Path tmp = part.resolveSibling(part.getFileName() + ".tmp");
        Files.deleteIfExists(tmp);

        Configuration conf = new Configuration();
        try (ParquetWriter<GenericRecord> writer = AvroParquetWriter.<GenericRecord>builder(new LocalOutputFile(tmp))
                .withSchema(schema)
                .withConf(conf)
                .withCompressionCodec(CompressionCodecName.SNAPPY)
                .build()) {
            for (Map<String, String> row : rows) {
                GenericRecord record = new GenericData.Record(schema);
                for (Schema.Field field : schema.getFields()) {
                    record.put(field.name(), row.get(field.name()));
                }
                writer.write(record);
            }
        }
        try {
            Files.move(tmp, part, StandardCopyOption.REPLACE_EXISTING, StandardCopyOption.ATOMIC_MOVE);
        } catch (java.nio.file.AtomicMoveNotSupportedException e) {
            Files.move(tmp, part, StandardCopyOption.REPLACE_EXISTING);
        }

        chunkIndex++;
        rowsWritten += chunk.size();
    }

    static Schema schemaFor(Iterable<String> columns) {
        SchemaBuilder.FieldAssembler<Schema> fields = SchemaBuilder.record("row")
                .namespace("com.homeward.extractor")
                .fields();
        for (String column : columns) {
            fields = fields.name(column).type().unionOf().nullType().and().stringType().endUnion().nullDefault();
        }
        return fields.endRecord();
    }

    int chunkIndex() {
        return chunkIndex;
    }

    long rowsWritten() {
        return rowsWritten;
    }
}
