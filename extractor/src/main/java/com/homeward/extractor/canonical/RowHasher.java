package com.homeward.extractor.canonical;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.HexFormat;
import java.util.Map;
import java.util.StringJoiner;
import java.util.TreeMap;

/**
 * SHA-256 over "col=value|col=value|..." with columns sorted by name and
 * nulls written as U+2205. Mirrors {@code homeward.common.hashing.python_row_hash}.
 */
public final class RowHasher {

    public static final String NULL_TOKEN = "\u2205";

    private RowHasher() {
    }

    public static String hash(Map<String, String> canonicalRow) {
        Map<String, String> sorted = canonicalRow instanceof TreeMap ? canonicalRow : new TreeMap<>(canonicalRow);
        StringJoiner joiner = new StringJoiner("|");
        sorted.forEach((column, value) -> joiner.add(column + "=" + (value == null ? NULL_TOKEN : value)));
        return sha256Hex(joiner.toString());
    }

    public static String sha256Hex(String text) {
        return sha256Hex(text.getBytes(StandardCharsets.UTF_8));
    }

    public static String sha256Hex(byte[] bytes) {
        try {
            MessageDigest md = MessageDigest.getInstance("SHA-256");
            return HexFormat.of().formatHex(md.digest(bytes));
        } catch (NoSuchAlgorithmException e) {
            throw new IllegalStateException("SHA-256 not available", e);
        }
    }
}