package com.homeward.extractor.config;

import java.util.List;
import java.util.Map;

import org.springframework.boot.context.properties.ConfigurationProperties;

/**
 * Binds {@code homeward.extraction.*} from extraction-tables.yml.
 */
@ConfigurationProperties(prefix = "homeward.extraction")
public record ExtractionProperties(
        String landingDir,
        int defaultChunkSize,
        Map<String, List<TableSpec>> sources) {

    /**
     * One table to extract.
     *
     * @param name       table name as the source database spells it
     * @param key        business key, also the paging sort key
     * @param chunkSize  rows per committed chunk (null = default)
     * @param where      optional filter, e.g. for a pilot slice
     * @param controlSql source-side control totals query (grp, metric, val, cnt)
     */
    public record TableSpec(String name, String key, Integer chunkSize, String where, String controlSql) {

        public String landingName() {
            return name.toLowerCase();
        }
    }

    public TableSpec table(String source, String table) {
        List<TableSpec> specs = sources.get(source);
        if (specs == null) {
            throw new IllegalArgumentException("Unknown source: " + source);
        }
        return specs.stream()
                .filter(s -> s.name().equalsIgnoreCase(table))
                .findFirst()
                .orElseThrow(() -> new IllegalArgumentException(
                        "Table " + table + " is not configured for source " + source));
    }

    public int chunkSizeFor(TableSpec spec) {
        return spec.chunkSize() != null ? spec.chunkSize() : defaultChunkSize;
    }
}