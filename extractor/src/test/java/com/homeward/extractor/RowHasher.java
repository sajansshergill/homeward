package com.homeward.extractor;

import static org.assertj.core.api.Assertions.assertThat;

import java.math.BigDecimal;
import java.sql.Timestamp;
import java.time.LocalDateTime;
import java.util.LinkedHashMap;
import java.util.Map;

import org.junit.jupiter.api.Test;

import com.homeward.extractor.canonical.RowHasher;
import com.homeward.extractor.canonical.ValueCanonicalizer;

/**
 * Golden vectors shared with tests/unit/test_hashing.py. If either side changes
 * how it renders or hashes a row, both test suites fail.
 */
class RowHasherTest {

    @Test
    void nullsUseTheSharedToken() {
        Map<String, String> row = new LinkedHashMap<>();
        row.put("b", null);
        row.put("a", "1");
        assertThat(RowHasher.hash(row))
                .isEqualTo("a8736db1b04327ec3a30efeca696147846d3bb370d1d6267199432210edc40c4");
    }

    @Test
    void canonicalizedJdbcRowMatchesPythonVector() {
        Map<String, Object> jdbcRow = new LinkedHashMap<>();
        jdbcRow.put("BOOKING_ID", new BigDecimal("42"));
        jdbcRow.put("AMOUNT", new BigDecimal("12.50"));
        jdbcRow.put("CURRENCY", "USD");
        jdbcRow.put("NOTE", null);

        Map<String, String> canonical = ValueCanonicalizer.canonicalize(jdbcRow);

        assertThat(canonical).containsEntry("amount", "12.5").containsEntry("booking_id", "42");
        assertThat(RowHasher.hash(canonical))
                .isEqualTo("b59ab98d2e8554e02f2516c805c05d9def9572373ee4272af5dca4c7ded12510");
    }

    @Test
    void timestampsRenderWithSecondsAlways() {
        Timestamp ts = Timestamp.valueOf(LocalDateTime.of(2024, 5, 1, 10, 15, 0));
        assertThat(ValueCanonicalizer.toText(ts)).isEqualTo("2024-05-01T10:15:00");
    }

    @Test
    void decimalsAreNormalized() {
        assertThat(ValueCanonicalizer.toText(new BigDecimal("100.00"))).isEqualTo("100");
        assertThat(ValueCanonicalizer.toText(new BigDecimal("0.00"))).isEqualTo("0");
        assertThat(ValueCanonicalizer.toText(new BigDecimal("1E+3"))).isEqualTo("1000");
    }
}