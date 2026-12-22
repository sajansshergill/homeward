package com.homeward.extractor.api;

import java.util.Map;

import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import com.homeward.extractor.api.dto.RunStatusDto;
import com.homeward.extractor.api.dto.RunStatusDto.RunRequest;

/**
 * REST API for extraction runs.
 *
 * <pre>
 * POST /runs            {"source":"oracle","tables":["BOOKINGS","TRAVELERS"]}  -> 202 + status
 * POST /runs            {"source":"oracle","runId":"<failed run>"}              -> resumes that run
 * GET  /runs/{runId}                                                         -> current status
 * </pre>
 */
@RestController
@RequestMapping("/runs")
public class ExtractionController {

    private final ExtractionRunService runs;

    public ExtractionController(ExtractionRunService runs) {
        this.runs = runs;
    }

    @PostMapping
    public ResponseEntity<RunStatusDto> start(@RequestBody RunRequest request) {
        RunStatusDto status = runs.start(request.source(), request.tables(), request.runId());
        return ResponseEntity.status(HttpStatus.ACCEPTED).body(status);
    }

    @GetMapping("/{runId}")
    public ResponseEntity<RunStatusDto> status(@PathVariable String runId) {
        return runs.status(runId)
                .map(ResponseEntity::ok)
                .orElseGet(() -> ResponseEntity.notFound().build());
    }

    @ExceptionHandler(IllegalArgumentException.class)
    public ResponseEntity<Map<String, String>> badRequest(IllegalArgumentException e) {
        return ResponseEntity.badRequest().body(Map.of("error", String.valueOf(e.getMessage())));
    }

    @ExceptionHandler(IllegalStateException.class)
    public ResponseEntity<Map<String, String>> launchFailed(IllegalStateException e) {
        return ResponseEntity.status(HttpStatus.INTERNAL_SERVER_ERROR)
                .body(Map.of("error", String.valueOf(e.getMessage())));
    }
}
