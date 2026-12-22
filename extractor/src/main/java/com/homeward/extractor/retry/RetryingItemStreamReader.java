package com.homeward.extractor.retry;

import org.springframework.batch.item.ExecutionContext;
import org.springframework.batch.item.ItemStreamException;
import org.springframework.batch.item.ItemStreamReader;
import org.springframework.retry.support.RetryTemplate;

/**
 * Retries a failed read (e.g. a dropped connection while fetching the next page)
 * with exponential backoff, while still passing open/update/close through so the
 * delegate's restart state is saved.
 */
public class RetryingItemStreamReader<T> implements ItemStreamReader<T> {

    private final ItemStreamReader<T> delegate;
    private final RetryTemplate retryTemplate;

    public RetryingItemStreamReader(ItemStreamReader<T> delegate, RetryTemplate retryTemplate) {
        this.delegate = delegate;
        this.retryTemplate = retryTemplate;
    }

    @Override
    public T read() throws Exception {
        return retryTemplate.execute(ctx -> delegate.read());
    }

    @Override
    public void open(ExecutionContext executionContext) throws ItemStreamException {
        delegate.open(executionContext);
    }

    @Override
    public void update(ExecutionContext executionContext) throws ItemStreamException {
        delegate.update(executionContext);
    }

    @Override
    public void close() throws ItemStreamException {
        delegate.close();
    }
}