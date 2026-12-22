package com.homeward.extractor.api;

import java.time.Instant;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import org.springframework.boot.SpringApplication;
import org.springframework.context.ApplicationContext;
import org.springframework.stereotype.Component;

import com.homeward.extractor.logging.StructuredLogger;

/**
 * Optional command-line mode. With {@code homeward.cli.run-all=true} (or the
 * argument {@code --homeward.cli.run-all=true}) the extractor extracts every
 * configured table of every source, waits for the runs to finish, and exits
 * with status 0 on success or 1 if any table failed.
 */
@Component
public class ExtractionCliRunner implements ApplicationRunner {

    private static final StructuredLogger LOG = StructuredLogger.of(ExtractionCliRunner.class);

    private final ExtractionRunService runs;
    private final ApplicationContext context;
    private final boolean runAll;

    public ExtractionCliRunner(ExtractionRunService runs, ApplicationContext context,
                               @Value("${homeward.cli.run-all:false}") boolean runAll) {
        this.runs = runs;
        this.context = context;
        this.runAll = runAll;
    }

    @Override
    public void run(ApplicationArguments args) throws Exception {
        if (!runAll) {
            return;
        }
        String prefix = "cli-" + Instant.now().toString().replaceAll("[^0-9]", "").substring(0, 14);
        boolean ok = runs.runAllAndWait(prefix);
        LOG.info("extraction.cli.finished", java.util.Map.of("run_prefix", prefix, "success", ok));
        int code = ok ? 0 : 1;
        System.exit(SpringApplication.exit(context, () -> code));
    }
}
