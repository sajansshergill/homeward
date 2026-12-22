package com.homeward.extractor.api;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Instant;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.ObjectMapper;

/**
 * Read-only view of local reconciliation output for the admin console, plus the
 * sign-off action.
 *
 * <p>The Python pipeline writes JSON Lines tables under the warehouse directory:
 * {@code recon/migration_signoff}, {@code recon/recon_results} and
 * {@code recon/recon_diffs}. On Databricks the same data is read from Unity Catalog
 * through a SQL warehouse; this controller serves local runs.
 */
@RestController
@RequestMapping("/api/recon")
public class ReconciliationController {

    static final List<String> DOMAINS = List.of("travelers", "bookings", "payments", "feedback");
    private static final ObjectMapper MAPPER = new ObjectMapper();
    private static final TypeReference<Map<String, Object>> MAP = new TypeReference<>() {
    };

    private final Path warehouse;

    public ReconciliationController(@Value("${homeward.warehouse-dir:${HOMEWARD_WAREHOUSE_DIR:./warehouse}}") String dir) {
        this.warehouse = Path.of(dir).toAbsolutePath().normalize();
    }

    @GetMapping("/signoff")
    public List<Map<String, Object>> signoff() throws IOException {
        Map<String, Map<String, Object>> byDomain = new LinkedHashMap<>();
        for (Map<String, Object> row : read("migration_signoff")) {
            byDomain.put(String.valueOf(row.get("domain")), row);
        }
        Map<String, Integer> diffs = new LinkedHashMap<>();
        List<Map<String, Object>> latest = latestResults(null);
        for (Map<String, Object> result : latest) {
            String domain = String.valueOf(result.get("domain"));
            Object count = result.get("diff_count");
            diffs.merge(domain, count instanceof Number n ? n.intValue() : 0, Integer::sum);
        }

        List<Map<String, Object>> out = new ArrayList<>();
        for (String domain : DOMAINS) {
            Map<String, Object> row = byDomain.getOrDefault(domain, Map.of());
            Map<String, Object> dto = new LinkedHashMap<>();
            dto.put("domain", domain);
            dto.put("status", row.getOrDefault("status", "PENDING"));
            dto.put("approvedBy", row.get("approved_by"));
            dto.put("approvedAt", row.get("approved_at"));
            dto.put("updatedAt", row.get("updated_at"));
            dto.put("runId", row.get("run_id"));
            dto.put("checks", parseChecks(row.get("checks")));
            dto.put("diffCount", diffs.getOrDefault(domain, 0));
            out.add(dto);
        }
        return out;
    }

    @GetMapping("/results")
    public List<Map<String, Object>> results(@RequestParam(required = false) String domain) throws IOException {
        List<Map<String, Object>> out = new ArrayList<>();
        for (Map<String, Object> row : latestResults(domain)) {
            Map<String, Object> dto = new LinkedHashMap<>();
            dto.put("runId", row.get("run_id"));
            dto.put("domain", row.get("domain"));
            dto.put("check", row.get("check"));
            dto.put("status", row.get("status"));
            dto.put("legacyValue", row.get("legacy_value"));
            dto.put("targetValue", row.get("target_value"));
            dto.put("difference", row.get("difference"));
            dto.put("diffCount", row.getOrDefault("diff_count", 0));
            dto.put("checkedAt", row.get("checked_at"));
            out.add(dto);
        }
        return out;
    }

    @GetMapping("/diffs")
    public List<Map<String, Object>> diffs(@RequestParam String domain,
                                           @RequestParam(required = false) String check) throws IOException {
        Set<String> latestRuns = latestResults(domain).stream()
                .map(r -> String.valueOf(r.get("run_id"))).collect(java.util.stream.Collectors.toSet());
        List<Map<String, Object>> out = new ArrayList<>();
        for (Map<String, Object> row : read("recon_diffs")) {
            if (!domain.equals(row.get("domain"))) {
                continue;
            }
            if (!latestRuns.isEmpty() && !latestRuns.contains(String.valueOf(row.get("run_id")))) {
                continue;
            }
            if (check != null && !check.isBlank() && !check.equals(row.get("check"))) {
                continue;
            }
            Map<String, Object> dto = new LinkedHashMap<>();
            dto.put("runId", row.get("run_id"));
            dto.put("domain", row.get("domain"));
            dto.put("check", row.get("check"));
            dto.put("diffType", row.get("diff_type"));
            dto.put("key", row.get("key"));
            dto.put("legacyValue", row.get("legacy_value"));
            dto.put("targetValue", row.get("target_value"));
            dto.put("columns", row.get("columns"));
            out.add(dto);
        }
        return out;
    }

    @PostMapping("/signoff/{domain}")
    public ResponseEntity<?> signOff(@PathVariable String domain, @RequestBody Map<String, String> body)
            throws IOException {
        if (!DOMAINS.contains(domain)) {
            return ResponseEntity.badRequest().body(Map.of("error", "Unknown domain " + domain));
        }
        String approver = body.getOrDefault("approver", "").trim();
        if (approver.isEmpty()) {
            return ResponseEntity.badRequest().body(Map.of("error", "A named approver is required to sign off a domain"));
        }
        List<Map<String, Object>> rows = new ArrayList<>(read("migration_signoff"));
        Map<String, Object> current = rows.stream()
                .filter(r -> domain.equals(r.get("domain")))
                .findFirst()
                .orElse(null);
        if (current == null || !"RECONCILED".equals(current.get("status"))) {
            return ResponseEntity.status(HttpStatus.CONFLICT).body(Map.of("error",
                    domain + " is " + (current == null ? "PENDING" : current.get("status"))
                            + "; only RECONCILED domains can be signed off"));
        }
        Object checks = parseChecks(current.get("checks"));
        if (!(checks instanceof Map<?, ?> map) || map.isEmpty()
                || map.values().stream().anyMatch(v -> !"PASS".equals(v))) {
            return ResponseEntity.status(HttpStatus.CONFLICT)
                    .body(Map.of("error", domain + " has checks that did not pass"));
        }
        String now = Instant.now().toString();
        current.put("status", "SIGNED_OFF");
        current.put("approved_by", approver);
        current.put("approved_at", now);
        current.put("updated_at", now);
        write("migration_signoff", rows);

        return signoff().stream()
                .filter(r -> domain.equals(r.get("domain")))
                .findFirst()
                .<ResponseEntity<?>>map(ResponseEntity::ok)
                .orElseGet(() -> ResponseEntity.notFound().build());
    }

    private List<Map<String, Object>> latestResults(String domain) throws IOException {
        List<Map<String, Object>> rows = read("recon_results").stream()
                .filter(r -> domain == null || domain.equals(r.get("domain")))
                .toList();
        Map<String, String> latestByDomain = new LinkedHashMap<>();
        for (Map<String, Object> row : rows) {
            String d = String.valueOf(row.get("domain"));
            String at = String.valueOf(row.getOrDefault("checked_at", ""));
            latestByDomain.merge(d, at, (a, b) -> a.compareTo(b) >= 0 ? a : b);
        }
        return rows.stream()
                .filter(r -> String.valueOf(r.getOrDefault("checked_at", ""))
                        .equals(latestByDomain.get(String.valueOf(r.get("domain")))))
                .sorted(Comparator.comparing((Map<String, Object> r) -> String.valueOf(r.get("domain")))
                        .thenComparing(r -> String.valueOf(r.get("check"))))
                .toList();
    }

    private Object parseChecks(Object checks) {
        if (checks instanceof Map<?, ?>) {
            return checks;
        }
        if (checks instanceof String text && !text.isBlank()) {
            try {
                return MAPPER.readValue(text, MAP);
            } catch (IOException e) {
                return Map.of();
            }
        }
        return Map.of();
    }

    private Path file(String table) {
        return warehouse.resolve("recon").resolve(table).resolve("data.jsonl");
    }

    private List<Map<String, Object>> read(String table) throws IOException {
        Path path = file(table);
        if (!Files.exists(path)) {
            return List.of();
        }
        List<Map<String, Object>> rows = new ArrayList<>();
        for (String line : Files.readAllLines(path)) {
            if (!line.isBlank()) {
                rows.add(MAPPER.readValue(line, MAP));
            }
        }
        return rows;
    }

    private void write(String table, List<Map<String, Object>> rows) throws IOException {
        Path path = file(table);
        Files.createDirectories(path.getParent());
        Path tmp = path.resolveSibling("data.jsonl.tmp");
        List<String> lines = new ArrayList<>();
        for (Map<String, Object> row : rows) {
            lines.add(MAPPER.writeValueAsString(row));
        }
        Files.write(tmp, lines);
        Files.move(tmp, path, java.nio.file.StandardCopyOption.REPLACE_EXISTING);
    }
}
