package com.homeward.extractor.manifest;

import java.util.ArrayList;
import java.util.List;

/**
 * Control record written next to every extracted table. Reconciliation compares
 * these counts and checksums with what it loads into bronze, so a file that was
 * lost or truncated between extraction and ingestion is detected.
 */
public class ExtractManifest {

    public static final String STATUS_COMPLETED = "COMPLETED";
    public static final String STATUS_FAILED = "FAILED";

    private String runId;
    private String source;
    private String table;
    private String keyColumn;
    private String status;
    private long rowCount;
    private Long sourceRowCount;
    private String startedAt;
    private String completedAt;
    private String error;
    private List<FileEntry> files = new ArrayList<>();
    private List<FileEntry> fingerprints = new ArrayList<>();
    private List<ControlTotal> controlTotals = new ArrayList<>();

    public String getRunId() {
        return runId;
    }

    public void setRunId(String runId) {
        this.runId = runId;
    }

    public String getSource() {
        return source;
    }

    public void setSource(String source) {
        this.source = source;
    }

    public String getTable() {
        return table;
    }

    public void setTable(String table) {
        this.table = table;
    }

    public String getKeyColumn() {
        return keyColumn;
    }

    public void setKeyColumn(String keyColumn) {
        this.keyColumn = keyColumn;
    }

    public String getStatus() {
        return status;
    }

    public void setStatus(String status) {
        this.status = status;
    }

    public long getRowCount() {
        return rowCount;
    }

    public void setRowCount(long rowCount) {
        this.rowCount = rowCount;
    }

    public Long getSourceRowCount() {
        return sourceRowCount;
    }

    public void setSourceRowCount(Long sourceRowCount) {
        this.sourceRowCount = sourceRowCount;
    }

    public String getStartedAt() {
        return startedAt;
    }

    public void setStartedAt(String startedAt) {
        this.startedAt = startedAt;
    }

    public String getCompletedAt() {
        return completedAt;
    }

    public void setCompletedAt(String completedAt) {
        this.completedAt = completedAt;
    }

    public String getError() {
        return error;
    }

    public void setError(String error) {
        this.error = error;
    }

    public List<FileEntry> getFiles() {
        return files;
    }

    public void setFiles(List<FileEntry> files) {
        this.files = files;
    }

    public List<FileEntry> getFingerprints() {
        return fingerprints;
    }

    public void setFingerprints(List<FileEntry> fingerprints) {
        this.fingerprints = fingerprints;
    }

    public List<ControlTotal> getControlTotals() {
        return controlTotals;
    }

    public void setControlTotals(List<ControlTotal> controlTotals) {
        this.controlTotals = controlTotals;
    }

    /** One landed file, with the SHA-256 of its bytes and the number of records it holds. */
    public static class FileEntry {
        private String file;
        private long rowCount;
        private long sizeBytes;
        private String sha256;

        public FileEntry() {
        }

        public FileEntry(String file, long rowCount, long sizeBytes, String sha256) {
            this.file = file;
            this.rowCount = rowCount;
            this.sizeBytes = sizeBytes;
            this.sha256 = sha256;
        }

        public String getFile() {
            return file;
        }

        public void setFile(String file) {
            this.file = file;
        }

        public long getRowCount() {
            return rowCount;
        }

        public void setRowCount(long rowCount) {
            this.rowCount = rowCount;
        }

        public long getSizeBytes() {
            return sizeBytes;
        }

        public void setSizeBytes(long sizeBytes) {
            this.sizeBytes = sizeBytes;
        }

        public String getSha256() {
            return sha256;
        }

        public void setSha256(String sha256) {
            this.sha256 = sha256;
        }
    }

    /** A control total computed at the source by the table's control-sql (grp, metric, val, cnt). */
    public static class ControlTotal {
        private String grp;
        private String metric;
        private String val;
        private long cnt;

        public ControlTotal() {
        }

        public ControlTotal(String grp, String metric, String val, long cnt) {
            this.grp = grp;
            this.metric = metric;
            this.val = val;
            this.cnt = cnt;
        }

        public String getGrp() {
            return grp;
        }

        public void setGrp(String grp) {
            this.grp = grp;
        }

        public String getMetric() {
            return metric;
        }

        public void setMetric(String metric) {
            this.metric = metric;
        }

        public String getVal() {
            return val;
        }

        public void setVal(String val) {
            this.val = val;
        }

        public long getCnt() {
            return cnt;
        }

        public void setCnt(long cnt) {
            this.cnt = cnt;
        }
    }
}
