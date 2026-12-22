package com.homeward.extractor.config;

import java.util.HashMap;
import java.util.Map;

import javax.sql.DataSource;

import org.springframework.boot.autoconfigure.jdbc.DataSourceProperties;
import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.boot.jdbc.DataSourceBuilder;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.context.annotation.Primary;

/**
 * Two kinds of data sources:
 * <ul>
 *   <li>the primary one (H2 file) holds Spring Batch metadata, i.e. the checkpoints;</li>
 *   <li>one pool per legacy system, created lazily (no connection until first use).</li>
 * </ul>
 */
@Configuration
public class DataSourceConfig {

    @Bean
    @Primary
    @ConfigurationProperties("homeward.batch-meta.datasource")
    public DataSourceProperties batchMetaDataSourceProperties() {
        return new DataSourceProperties();
    }

    @Bean
    @Primary
    public DataSource dataSource(DataSourceProperties batchMetaDataSourceProperties) {
        return batchMetaDataSourceProperties.initializeDataSourceBuilder().build();
    }

    @Bean
    public SourceDataSources sourceDataSources(ConnectionProperties connections) {
        Map<String, DataSource> pools = new HashMap<>();
        connections.connections().forEach((name, c) -> pools.put(name,
                DataSourceBuilder.create()
                        .url(c.url())
                        .username(c.username())
                        .password(c.password())
                        .build()));
        return new SourceDataSources(pools);
    }

    @ConfigurationProperties(prefix = "homeward")
    public record ConnectionProperties(Map<String, Connection> connections) {
        public record Connection(String url, String username, String password) {
        }
    }

    /** Wrapper so Spring does not try to autowire every DataSource bean into a Map. */
    public static final class SourceDataSources {
        private final Map<String, DataSource> pools;

        public SourceDataSources(Map<String, DataSource> pools) {
            this.pools = Map.copyOf(pools);
        }

        public DataSource get(String source) {
            DataSource ds = pools.get(source);
            if (ds == null) {
                throw new IllegalArgumentException("No connection configured for source " + source);
            }
            return ds;
        }
    }
}