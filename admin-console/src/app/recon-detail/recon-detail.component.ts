import { CommonModule } from '@angular/common';
import { Component, Input, OnChanges, inject } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { forkJoin } from 'rxjs';
import { CheckResult, DiffSample, ExtractorApiService } from '../services/extractor-api.service';

@Component({
  selector: 'app-recon-detail',
  standalone: true,
  imports: [CommonModule, FormsModule, RouterLink],
  template: `
    <a routerLink="/migration-status">&larr; Migration status</a>
    <h1>Reconciliation: {{ domain | titlecase }}</h1>

    <h2>Checks</h2>
    <table *ngIf="checks.length; else noChecks">
      <thead>
        <tr>
          <th>Check</th>
          <th>Status</th>
          <th>Legacy</th>
          <th>Target</th>
          <th>Difference</th>
          <th>Diffs</th>
          <th></th>
        </tr>
      </thead>
      <tbody>
        <tr *ngFor="let c of checks" [class.failed]="c.status === 'FAIL'">
          <td>{{ c.check }}</td>
          <td><span class="status" [class.fail]="c.status === 'FAIL'">{{ c.status }}</span></td>
          <td>{{ c.legacyValue }}</td>
          <td>{{ c.targetValue }}</td>
          <td>{{ c.difference }}</td>
          <td>{{ c.diffCount }}</td>
          <td><button type="button" (click)="filter(c.check)">Samples</button></td>
        </tr>
      </tbody>
    </table>
    <ng-template #noChecks><p class="muted">No reconciliation results for this domain yet.</p></ng-template>

    <div class="samples-heading">
      <h2>Diff samples{{ selectedCheck ? ': ' + selectedCheck : '' }}</h2>
      <select [(ngModel)]="typeFilter" name="typeFilter">
        <option value="">All types</option>
        <option *ngFor="let t of diffTypes" [value]="t">{{ t }}</option>
      </select>
      <button *ngIf="selectedCheck" type="button" (click)="filter('')">Show all checks</button>
    </div>

    <table *ngIf="visibleDiffs.length; else noDiffs">
      <thead>
        <tr>
          <th>Check</th>
          <th>Type</th>
          <th>Key</th>
          <th>Legacy</th>
          <th>Target</th>
          <th>Columns</th>
        </tr>
      </thead>
      <tbody>
        <tr *ngFor="let d of visibleDiffs">
          <td>{{ d.check }}</td>
          <td><span class="type" [attr.data-type]="d.diffType">{{ d.diffType }}</span></td>
          <td>{{ d.key }}</td>
          <td class="mono">{{ d.legacyValue }}</td>
          <td class="mono">{{ d.targetValue }}</td>
          <td>{{ d.columns }}</td>
        </tr>
      </tbody>
    </table>
    <ng-template #noDiffs><p class="muted">No differences recorded.</p></ng-template>
  `,
  styles: [`
    h1 { margin: .5rem 0 1rem; }
    table { background: var(--card); border: 1px solid var(--border); border-radius: 8px; overflow: hidden; }
    tr.failed td { background: #fef2f2; }
    .status { font-weight: 700; color: var(--signed-off); }
    .status.fail { color: var(--failed); }
    .samples-heading { display: flex; align-items: center; gap: 1rem; margin-top: 1.5rem; }
    .samples-heading h2 { margin-right: auto; }
    select { padding: .35rem .5rem; }
    button { background: var(--accent); color: #fff; border: 0; border-radius: 4px; padding: .3rem .7rem; cursor: pointer; }
    .mono { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: .8rem; word-break: break-all; }
    .type { font-size: .75rem; font-weight: 700; padding: .15rem .4rem; border-radius: 4px; background: #e2e8f0; }
    .type[data-type='MISSING'] { background: #fee2e2; }
    .type[data-type='EXTRA'], .type[data-type='DUPLICATE'] { background: #ffedd5; }
    .type[data-type='CHANGED'] { background: #fef9c3; }
    .muted { color: var(--muted); }
  `],
})
export class ReconDetailComponent implements OnChanges {
  private readonly api = inject(ExtractorApiService);

  @Input() domain = '';

  checks: CheckResult[] = [];
  diffs: DiffSample[] = [];
  selectedCheck = '';
  typeFilter = '';
  readonly diffTypes: DiffSample['diffType'][] = [
    'MISSING',
    'EXTRA',
    'CHANGED',
    'DUPLICATE',
    'SUM_MISMATCH',
    'CONTROL_TOTAL_MISMATCH',
  ];

  get visibleDiffs(): DiffSample[] {
    return this.diffs.filter(
      (d) => (!this.selectedCheck || d.check === this.selectedCheck) && (!this.typeFilter || d.diffType === this.typeFilter),
    );
  }

  ngOnChanges(): void {
    if (!this.domain) {
      return;
    }
    forkJoin({
      checks: this.api.getCheckResults(this.domain),
      diffs: this.api.getDiffSamples(this.domain),
    }).subscribe(({ checks, diffs }) => {
      this.checks = checks;
      this.diffs = diffs;
    });
  }

  filter(check: string): void {
    this.selectedCheck = check;
  }
}
