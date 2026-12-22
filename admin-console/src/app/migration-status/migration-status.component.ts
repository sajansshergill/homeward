import { CommonModule } from '@angular/common';
import { Component, OnDestroy, OnInit, inject } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { Subscription, interval, startWith, switchMap } from 'rxjs';
import {
  DomainStatus,
  ExtractorApiService,
  RunRequest,
  RunStatus,
  SignoffStatus,
} from '../services/extractor-api.service';

@Component({
  selector: 'app-migration-status',
  standalone: true,
  imports: [CommonModule, FormsModule, RouterLink],
  template: `
    <section>
      <div class="heading">
        <h1>Migration status</h1>
        <span class="cutover" [class.ready]="cutoverReady">
          {{ cutoverReady ? 'All domains signed off: cutover allowed' : 'Cutover blocked until every domain is signed off' }}
        </span>
      </div>

      <ol class="flow">
        <li *ngFor="let state of flow" [class]="'state-' + state.toLowerCase().replace('_', '-')">{{ state }}</li>
      </ol>

      <div class="cards">
        <article *ngFor="let d of domains" class="card" [attr.data-status]="d.status">
          <header>
            <h2>{{ d.domain | titlecase }}</h2>
            <span class="badge" [class]="'badge-' + d.status.toLowerCase().replace('_', '-')">{{ d.status }}</span>
          </header>
          <dl>
            <dt>Checks</dt>
            <dd>{{ passedChecks(d) }} / {{ checkCount(d) }} passed</dd>
            <dt>Differences</dt>
            <dd>{{ d.diffCount }}</dd>
            <dt>Approved by</dt>
            <dd>{{ d.approvedBy || '—' }}</dd>
            <dt>Last update</dt>
            <dd>{{ d.updatedAt ? (d.updatedAt | date: 'medium') : '—' }}</dd>
          </dl>
          <div class="actions">
            <a [routerLink]="['/recon-detail', d.domain]">View reconciliation</a>
            <button *ngIf="d.status === 'RECONCILED'" type="button" (click)="approve(d)" [disabled]="!approver.trim()">
              Sign off
            </button>
          </div>
        </article>
      </div>

      <label class="approver">
        Approver name
        <input [(ngModel)]="approver" name="approver" placeholder="Required to sign off" />
      </label>
      <p *ngIf="message" class="message">{{ message }}</p>
    </section>

    <section class="extraction">
      <h2>Extraction runs</h2>
      <form (ngSubmit)="startRun()" class="run-form">
        <select [(ngModel)]="source" name="source">
          <option value="oracle">Oracle</option>
          <option value="sqlserver">SQL Server</option>
          <option value="postgres">PostgreSQL</option>
        </select>
        <input [(ngModel)]="tables" name="tables" placeholder="Tables, comma separated (blank = all)" />
        <button type="submit">Start extraction</button>
      </form>

      <div *ngIf="run as r" class="run">
        <p>
          Run <code>{{ r.runId }}</code> · {{ r.source }} ·
          <strong>{{ r.status }}</strong>
          <button *ngIf="r.status === 'FAILED' || r.status === 'STOPPED'" type="button" (click)="resume(r)">
            Resume from checkpoint
          </button>
        </p>
        <table>
          <thead>
            <tr>
              <th>Table</th>
              <th>Status</th>
              <th>Rows written</th>
              <th>Committed chunks</th>
              <th>Error</th>
            </tr>
          </thead>
          <tbody>
            <tr *ngFor="let t of r.tables">
              <td>{{ t.table }}</td>
              <td>{{ t.status }}</td>
              <td>{{ t.rowsWritten | number }}</td>
              <td>{{ t.committedChunks }}</td>
              <td class="error">{{ t.error }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  `,
  styles: [`
    .heading { display: flex; align-items: baseline; gap: 1rem; flex-wrap: wrap; }
    h1 { margin: 0 0 1rem; }
    .cutover { color: var(--failed); font-weight: 600; }
    .cutover.ready { color: var(--signed-off); }
    .flow { display: flex; gap: .5rem; list-style: none; padding: 0; margin: 0 0 1.25rem; flex-wrap: wrap; }
    .flow li { padding: .25rem .75rem; border-radius: 999px; color: #fff; font-size: .8rem; background: var(--pending); }
    .cards { display: grid; grid-template-columns: repeat(auto-fill, minmax(240px, 1fr)); gap: 1rem; }
    .card { background: var(--card); border: 1px solid var(--border); border-top: 4px solid var(--pending); border-radius: 8px; padding: 1rem; }
    .card[data-status='EXTRACTED'] { border-top-color: var(--extracted); }
    .card[data-status='RECONCILING'] { border-top-color: var(--reconciling); }
    .card[data-status='RECONCILED'] { border-top-color: var(--reconciled); }
    .card[data-status='SIGNED_OFF'] { border-top-color: var(--signed-off); }
    .card[data-status='FAILED'] { border-top-color: var(--failed); }
    .card header { display: flex; justify-content: space-between; align-items: center; }
    .card h2 { margin: 0; font-size: 1.1rem; }
    .badge { font-size: .75rem; font-weight: 700; padding: .2rem .5rem; border-radius: 4px; color: #fff; background: var(--pending); }
    .badge-extracted { background: var(--extracted); }
    .badge-reconciling { background: var(--reconciling); }
    .badge-reconciled { background: var(--reconciled); }
    .badge-signed-off { background: var(--signed-off); }
    .badge-failed { background: var(--failed); }
    dl { display: grid; grid-template-columns: auto 1fr; gap: .25rem .75rem; font-size: .9rem; }
    dt { color: var(--muted); }
    dd { margin: 0; }
    .actions { display: flex; justify-content: space-between; align-items: center; }
    button { background: var(--accent); color: #fff; border: 0; border-radius: 4px; padding: .4rem .8rem; cursor: pointer; }
    button:disabled { opacity: .5; cursor: not-allowed; }
    .approver { display: flex; flex-direction: column; gap: .25rem; max-width: 320px; margin: 1rem 0; font-size: .9rem; }
    input, select { padding: .45rem .6rem; border: 1px solid var(--border); border-radius: 4px; }
    .extraction { margin-top: 2rem; background: var(--card); border: 1px solid var(--border); border-radius: 8px; padding: 1rem; }
    .run-form { display: flex; gap: .5rem; flex-wrap: wrap; }
    .run-form input { flex: 1; min-width: 220px; }
    .error { color: var(--failed); }
    .message { color: var(--muted); }
  `],
})
export class MigrationStatusComponent implements OnInit, OnDestroy {
  private readonly api = inject(ExtractorApiService);
  private readonly subscriptions = new Subscription();

  readonly flow: SignoffStatus[] = ['PENDING', 'EXTRACTED', 'RECONCILING', 'RECONCILED', 'SIGNED_OFF'];
  domains: DomainStatus[] = [];
  approver = '';
  message = '';

  source: RunRequest['source'] = 'oracle';
  tables = '';
  run: RunStatus | null = null;

  get cutoverReady(): boolean {
    return this.domains.length > 0 && this.domains.every((d) => d.status === 'SIGNED_OFF' && !!d.approvedBy);
  }

  ngOnInit(): void {
    this.subscriptions.add(
      interval(10000)
        .pipe(startWith(0), switchMap(() => this.api.getDomainStatuses()))
        .subscribe({
          next: (domains) => (this.domains = domains),
          error: () => (this.message = 'Could not load migration status.'),
        }),
    );
  }

  ngOnDestroy(): void {
    this.subscriptions.unsubscribe();
  }

  checkCount(d: DomainStatus): number {
    return Object.keys(d.checks ?? {}).length;
  }

  passedChecks(d: DomainStatus): number {
    return Object.values(d.checks ?? {}).filter((s) => s === 'PASS').length;
  }

  approve(d: DomainStatus): void {
    this.api.signOff(d.domain, this.approver.trim()).subscribe({
      next: (updated) => {
        this.domains = this.domains.map((item) => (item.domain === updated.domain ? updated : item));
        this.message = `${updated.domain} signed off by ${updated.approvedBy}.`;
      },
      error: (err) => (this.message = err?.error?.error ?? 'Sign-off was refused.'),
    });
  }

  startRun(): void {
    const tables = this.tables.split(',').map((t) => t.trim()).filter(Boolean);
    this.api.startRun({ source: this.source, tables: tables.length ? tables : undefined }).subscribe({
      next: (run) => {
        this.run = run;
        this.pollRun(run.runId);
      },
      error: (err) => (this.message = err?.error?.error ?? 'Could not start the extraction.'),
    });
  }

  resume(run: RunStatus): void {
    this.api.resumeRun(run).subscribe((resumed) => {
      this.run = resumed;
      this.pollRun(resumed.runId);
    });
  }

  private pollRun(runId: string): void {
    const poll = interval(2000)
      .pipe(switchMap(() => this.api.getRun(runId)))
      .subscribe((run) => {
        this.run = run;
        if (!['STARTING', 'STARTED'].includes(run.status)) {
          poll.unsubscribe();
        }
      });
    this.subscriptions.add(poll);
  }
}
