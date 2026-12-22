package com.homeward.extractor.job;

import java.util.concurrent.atomic.AtomicInteger;

/**
 * Test hook: makes the writer fail once after N chunks have been written.
 * Used by CheckpointResumeIT to prove a killed run resumes without duplicates.
 * Disarmed (no effect) unless a test arms it.
 */
public final class FailureInjector {

    private static final AtomicInteger FAIL_AFTER_CHUNKS = new AtomicInteger(-1);

    private FailureInjector() {
    }

    public static void armAfterChunks(int chunks) {
        FAIL_AFTER_CHUNKS.set(chunks);
    }

    public static void disarm() {
        FAIL_AFTER_CHUNKS.set(-1);
    }

    /** Throws (once) when the armed chunk count is reached. */
    static void maybeFail(int chunksWritten) {
        int target = FAIL_AFTER_CHUNKS.get();
        if (target > 0 && chunksWritten >= target && FAIL_AFTER_CHUNKS.compareAndSet(target, -1)) {
            throw new IllegalStateException("Simulated crash after " + chunksWritten + " chunks");
        }
    }
}