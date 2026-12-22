package com.homeward.extractor.config;

import org.springframework.boot.context.properties.ConfigurationProperties;

@ConfigurationProperties(prefix = "homeward.databricks")
public record DatabricksProperties(String host, String token, String warehouseId, String catalog) {

    public boolean configured() {
        return notBlank(host) && notBlank(token) && notBlank(warehouseId);
    }

    private static boolean notBlank(String s) {
        return s != null && !s.isBlank();
    }
}