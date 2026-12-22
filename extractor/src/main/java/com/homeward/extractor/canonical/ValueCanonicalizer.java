package com.homeward.extractor.canonical;

import java.io.IOException;
import java.io.Reader;
import java.io.UncheckedIOException;
import java.math.BigDecimal;
import java.sql.Clob;
import java.sql.SQLException;
import java.sql.Timestamp;
import java.time.LocalDate;
import java.time.LocalDateTime;
import java.time.OffsetDateTime;
import java.time.ZoneOffset;
import java.time.format.DateTimeFormatter;
import java.util.Base64;
import java.util.Locale;
import java.util.Map;
import java.util.TreeMap;

/**
 * Turns JDBC values into one stable text form.
 *
 * <p>Bronze stores every column as a string in exactly this form, and the row hash
 * is computed over it. The Python side ({@code homeward.common.hashing}) hashes the
 * bronze strings, so both sides must agree byte for byte.
 */
public final class ValueCanonicalizer {

    public static final DateTimeFormatter TIMESTAMP = DateTimeFormatter.ofPattern("yyyy-MM-dd'T'HH:mm:ss");

    private ValueCanonicalizer() {
    }

    /** Lower-cases column names and returns them sorted, with canonical text values. */
    public static Map<String, String> canonicalize(Map<String, Object> row) {
        Map<String, String> out = new TreeMap<>();
        row.forEach((column, value) -> out.put(column.toLowerCase(Locale.ROOT), toText(value)));
        return out;
    }

    public static String toText(Object value) {
        if (value == null) {
            return null;
        }
        if (value instanceof BigDecimal bd) {
            return decimal(bd);
        }
        if (value instanceof Double || value instanceof Float) {
            return decimal(BigDecimal.valueOf(((Number) value).doubleValue()));
        }
        if (value instanceof Number n) {
            return n.toString();
        }
        if (value instanceof Timestamp ts) {
            return ts.toLocalDateTime().format(TIMESTAMP);
        }
        if (value instanceof java.sql.Date d) {
            return d.toLocalDate().toString();
        }
        if (value instanceof java.sql.Time t) {
            return t.toLocalTime().toString();
        }
        if (value instanceof LocalDateTime ldt) {
            return ldt.format(TIMESTAMP);
        }
        if (value instanceof OffsetDateTime odt) {
            return odt.withOffsetSameInstant(ZoneOffset.UTC).toLocalDateTime().format(TIMESTAMP);
        }
        if (value instanceof LocalDate ld) {
            return ld.toString();
        }
        if (value instanceof Boolean b) {
            return b.toString();
        }
        if (value instanceof Clob clob) {
            return clobToString(clob);
        }
        if (value instanceof byte[] bytes) {
            return Base64.getEncoder().encodeToString(bytes);
        }
        return value.toString();
    }

    /** 12.50 -> "12.5", 100 -> "100", 0.00 -> "0". */
    private static String decimal(BigDecimal bd) {
        if (bd.signum() == 0) {
            return "0";
        }
        return bd.stripTrailingZeros().toPlainString();
    }

    private static String clobToString(Clob clob) {
        try (Reader reader = clob.getCharacterStream()) {
            StringBuilder sb = new StringBuilder();
            char[] buf = new char[4096];
            int n;
            while ((n = reader.read(buf)) != -1) {
                sb.append(buf, 0, n);
            }
            return sb.toString();
        } catch (IOException e) {
            throw new UncheckedIOException(e);
        } catch (SQLException e) {
            throw new IllegalStateException("Could not read CLOB", e);
        }
    }
}