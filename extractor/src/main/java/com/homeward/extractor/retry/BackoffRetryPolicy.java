package com.homeward.extractor.retry;

import java.io.IOException;
import java.sql.SQLTransientException;
import java.util.Map;

import org.springframework.dao.TransientDataAccessException;
import org.springframework.retry.backoff.ExponentialBackOffPolicy;
import org.springframework.retry.policy.SimpleRetryPolicy;
import org.springframework.retry.support.RetryTemplate;

/**
 * One place that defines what "transient" means and how long to wait:
 * 1s, 2s, 4s ... capped at 30s, five attempts.
 */
public final class BackoffRetryPolicy {

    public static final int MAX_ATTEMPTS = 5;

    public static final Map<Class<? extends Throwable>, Boolean> RETRYABLE = Map.of(
            TransientDataAccessException.class, true,
            SQLTransientException.class, true,
            IOException.class, true);

    private BackoffRetryPolicy() {
    }

    public static ExponentialBackOffPolicy backOff() {
        ExponentialBackOffPolicy backOff = new ExponentialBackOffPolicy();
        backOff.setInitialInterval(1_000);
        backOff.setMultiplier(2.0);
        backOff.setMaxInterval(30_000);
        return backOff;
    }

    public static RetryTemplate template() {
        RetryTemplate template = new RetryTemplate();
        template.setRetryPolicy(new SimpleRetryPolicy(MAX_ATTEMPTS, RETRYABLE, true));
        template.setBackOffPolicy(backOff());
        return template;
    }
}