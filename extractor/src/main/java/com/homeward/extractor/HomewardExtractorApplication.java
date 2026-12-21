package com.homeward.extractor;

import java.util.TimeZone;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.boot.context.properties.ConfigurationPropertiesScan;

@SpringBootApplication
@ConfigurationPropertiesScan
public class HomewardExtractorApplication {

    public static void main(String[] args) {
        // Every timestamp is rendered in UTC so the same source row always produces
        // the same text (and therefore the same row hash) wherever the extractor runs.
        TimeZone.setDefault(TimeZone.getTimeZone("UTC"));
        SpringApplication.run(HomewardExtractorApplication.class, args);
    }
}