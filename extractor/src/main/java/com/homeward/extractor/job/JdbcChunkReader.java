package com.homeward.extractor.job;

import java.util.Map;

import javax.sql.DataSource;

import org.springframework.batch.item.ItemStreamReader;
import org.springframework.batch.item.database.JdbcPagingItemReader;
import org.springframework.batch.item.database.Order;
import org.springframework.batch.item.database.builder.JdbcPagingItemReaderBuilder;
import org.springframework.jdbc.core.ColumnMapRowMapper;
import org.springframework.stereotype.Component;

import com.homeward.extractor.config.ExtractionProperties.TableSpec;
import com.homeward.extractor.retry.BackoffRetryPolicy;
import com.homeward.extractor.retry.RetryingItemStreamReader;

/**
 * Builds a keyset-paged reader for one legacy table.
 *
 * <p>Keyset paging ({@code WHERE key > last_key ORDER BY key}) is used instead of
 * OFFSET so each page costs the same, and so the reader can restart exactly after
 * the last committed key: Spring Batch saves that key in the step's ExecutionContext.
 */
@Component
public class JdbcChunkReader {

    public JdbcPagingItemReader<Map<String, Object>> paged(DataSource dataSource, TableSpec spec, int pageSize)
            throws Exception {
        JdbcPagingItemReaderBuilder<Map<String, Object>> builder = new JdbcPagingItemReaderBuilder<Map<String, Object>>()
                .name("reader-" + spec.landingName())
                .dataSource(dataSource)
                .selectClause("SELECT *")
                .fromClause("FROM " + spec.name())
                .sortKeys(Map.of(spec.key(), Order.ASCENDING))
                .pageSize(pageSize)
                .fetchSize(pageSize)
                .rowMapper(new ColumnMapRowMapper())
                .saveState(true);
        if (spec.where() != null && !spec.where().isBlank()) {
            builder.whereClause(spec.where());
        }
        JdbcPagingItemReader<Map<String, Object>> reader = builder.build();
        reader.afterPropertiesSet();
        return reader;
    }

    /** Paged reader wrapped with exponential-backoff retries for transient failures. */
    public ItemStreamReader<Map<String, Object>> build(DataSource dataSource, TableSpec spec, int pageSize)
            throws Exception {
        return new RetryingItemStreamReader<>(paged(dataSource, spec, pageSize), BackoffRetryPolicy.template());
    }
}