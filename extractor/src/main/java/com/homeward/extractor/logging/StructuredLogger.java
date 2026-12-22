package com.homeward.extractor.logging;

import java.time.Instant;
import java.util.LinkedHashMap;
import java.util.Map;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.slf4j.MDC;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.ObjectMapper;

/**
 * Writes one JSON object per event. The run_id is shared with the Python side,
 * so a single run can be traced from extraction through reconciliation.
 */
public final class StructuredLogger {

    public static final String RUN_ID = "run_id";
    private static final ObjectMapper MAPPER = new ObjectMapper();

    private final Logger delegate;

    private StructuredLogger(Class<?> owner) {
        this.delegate = LoggerFactory.getLogger(owner);
    }

    public static StructuredLogger of(Class<?> owner) {
        return new StructuredLogger(owner);
    }

    public void info(String event, Map<String, ?> fields) {
        if (delegate.isInfoEnabled()) {
            delegate.info(render("INFO", event, fields));
        }
    }

    public void warn(String event, Map<String, ?> fields) {
        delegate.warn(render("WARN", event, fields));
    }

    public void error(String event, Map<String, ?> fields, Throwable error) {
        delegate.error(render("ERROR", event, fields), error);
    }

    private static String render(String level, String event, Map<String, ?> fields) {
        Map<String, Object> payload = new LinkedHashMap<>();
        payload.put("ts", Instant.now().toString());
        payload.put("level", level);
        payload.put("event", event);
        payload.put(RUN_ID, MDC.get(RUN_ID));
        payload.putAll(fields);
        try {
            return MAPPER.writeValueAsString(payload);
        } catch (JsonProcessingException e) {
            return payload.toString();
        }
    }
}