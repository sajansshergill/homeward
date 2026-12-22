import { HttpClient, HttpErrorResponse } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable, catchError, of, throwError } from 'rxjs';

export type SignoffStatus =
  | 'PENDING'
  | 'EXTRACTED'
  | 'RECONCILING'
  | 'RECONCILED'
  | 'SIGNED_OFF'
  | 'FAILED';

export interface DomainStatus {
  domain: string;
  status: SignoffStatus;
  approvedBy: string | null;
  approvedAt: string | null;
  updatedAt: string | null;
  runId: string | null;
  checks: Record<string, 'PASS' | 'FAIL'>;
  diffCount: number;
}

export interface CheckResult {
  runId: string;
  domain: string;
  check: string;
  status: 'PASS' | 'FAIL';
  legacyValue: string | null;
  targetValue: string | null;
  difference: string | null;
  diffCount: number;
  checkedAt: string | null;
}

export interface DiffSample {
  runId: string;
  domain: string;
  check: string;
  diffType: 'MISSING' | 'EXTRA' | 'CHANGED' | 'DUPLICATE' | 'SUM_MISMATCH' | 'CONTROL_TOTAL_MISMATCH';
  key: string;
  legacyValue: string | null;
  targetValue: string | null;
  columns: string | null;
}

export interface TableRunStatus {
  table: string;
  status: string;
  rowsWritten: number;
  committedChunks: number;
  jobExecutionId: number | null;
  manifest: string | null;
  error: string | null;
}

export interface RunStatus {
  runId: string;
  source: string;
  status: string;
  startedAt: string | null;
  endedAt: string | null;
  tables: TableRunStatus[];
}

export interface RunRequest {
  source: 'oracle' | 'sqlserver' | 'postgres';
  tables?: string[];
  runId?: string;
}

/**
 * Calls the Java extractor REST API (POST /runs, GET /runs/{id}) and the
 * reconciliation endpoints that expose recon.migration_signoff,
 * recon.recon_results and recon.recon_diffs.
 */
@Injectable({ providedIn: 'root' })
export class ExtractorApiService {
  private readonly http = inject(HttpClient);
  private readonly baseUrl = '';

  readonly domains = ['travelers', 'bookings', 'payments', 'feedback'] as const;

  startRun(request: RunRequest): Observable<RunStatus> {
    return this.http.post<RunStatus>(`${this.baseUrl}/runs`, request);
  }

  /** Restart a failed run from its last committed chunk. */
  resumeRun(run: RunStatus): Observable<RunStatus> {
    return this.startRun({ source: run.source as RunRequest['source'], runId: run.runId });
  }

  getRun(runId: string): Observable<RunStatus> {
    return this.http.get<RunStatus>(`${this.baseUrl}/runs/${encodeURIComponent(runId)}`);
  }

  getDomainStatuses(): Observable<DomainStatus[]> {
    return this.http.get<DomainStatus[]>(`${this.baseUrl}/api/recon/signoff`).pipe(
      catchError((error: HttpErrorResponse) =>
        error.status === 404 || error.status === 0 ? of(this.pendingStatuses()) : throwError(() => error),
      ),
    );
  }

  getCheckResults(domain: string): Observable<CheckResult[]> {
    return this.http
      .get<CheckResult[]>(`${this.baseUrl}/api/recon/results`, { params: { domain } })
      .pipe(catchError(() => of([])));
  }

  getDiffSamples(domain: string, check?: string): Observable<DiffSample[]> {
    const params: Record<string, string> = { domain };
    if (check) {
      params['check'] = check;
    }
    return this.http
      .get<DiffSample[]>(`${this.baseUrl}/api/recon/diffs`, { params })
      .pipe(catchError(() => of([])));
  }

  signOff(domain: string, approver: string): Observable<DomainStatus> {
    return this.http.post<DomainStatus>(
      `${this.baseUrl}/api/recon/signoff/${encodeURIComponent(domain)}`,
      { approver },
    );
  }

  private pendingStatuses(): DomainStatus[] {
    return this.domains.map((domain) => ({
      domain,
      status: 'PENDING',
      approvedBy: null,
      approvedAt: null,
      updatedAt: null,
      runId: null,
      checks: {},
      diffCount: 0,
    }));
  }
}
