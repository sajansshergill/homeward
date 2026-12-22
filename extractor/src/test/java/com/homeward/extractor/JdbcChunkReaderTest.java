package com.homeward.extractor;

import static org.assertj.core.api.Assertions.assertThat;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;

import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.batch.item.ExecutionContext;
import org.springframework.batch.item.ItemStreamReader;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.DriverManagerDataSource;

import com.homeward.extractor.config.ExtractionProperties.TableSpec;
import com.homeward.extractor.job.JdbcChunkReader;

class JdbcChunkReaderTest {

    private DriverManagerDataSource ds;

    @BeforeEach
    void setUp() {
        ds = new DriverManagerDataSource("jdbc:h2:mem:reader" + System.nanoTime() + ";DB_CLOSE_DELAY=-1", "sa", "");
        JdbcTemplate jdbc = new JdbcTemplate(ds);
        jdbc.execute("CREATE TABLE TRIPS (TRIP_ID INT PRIMARY KEY, TITLE VARCHAR(50))");
        for (int i = 1; i <= 25; i++) {
            jdbc.update("INSERT INTO TRIPS VALUES (?, ?)", i, "Trip " + i);
        }
    }

    @Test
    void readsEveryRowInKeyOrderAcrossPages() throws Exception {
        ItemStreamReader<Map<String, Object>> reader =
                new JdbcChunkReader().build(ds, new TableSpec("TRIPS", "TRIP_ID", 10, null, null), 10);
        reader.open(new ExecutionContext());

        List<Integer> ids = new ArrayList<>();
        Map<String, Object> row;
        while ((row = reader.read()) != null) {
            ids.add(((Number) row.get("TRIP_ID")).intValue());
        }
        reader.close();

        assertThat(ids).hasSize(25).isSorted().startsWith(1).endsWith(25);
    }

    @Test
    void restartsAfterTheLastSavedKey() throws Exception {
        TableSpec spec = new TableSpec("TRIPS", "TRIP_ID", 10, null, null);
        ExecutionContext ctx = new ExecutionContext();

        ItemStreamReader<Map<String, Object>> first = new JdbcChunkReader().build(ds, spec, 10);
        first.open(ctx);
        for (int i = 0; i < 10; i++) {
            first.read();
        }
        first.update(ctx);   // what Spring Batch does at a chunk commit
        first.close();

        ItemStreamReader<Map<String, Object>> second = new JdbcChunkReader().build(ds, spec, 10);
        second.open(ctx);
        Map<String, Object> next = second.read();
        second.close();

        assertThat(((Number) next.get("TRIP_ID")).intValue()).isEqualTo(11);
    }

    @Test
    void appliesTheOptionalWhereClause() throws Exception {
        ItemStreamReader<Map<String, Object>> reader =
                new JdbcChunkReader().build(ds, new TableSpec("TRIPS", "TRIP_ID", 10, "TRIP_ID <= 5", null), 10);
        reader.open(new ExecutionContext());
        int count = 0;
        while (reader.read() != null) {
            count++;
        }
        reader.close();
        assertThat(count).isEqualTo(5);
    }
}