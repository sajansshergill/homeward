import { Routes } from '@angular/router';
import { MigrationStatusComponent } from './migration-status/migration-status.component';
import { ReconDetailComponent } from './recon-detail/recon-detail.component';

export const routes: Routes = [
  { path: '', pathMatch: 'full', redirectTo: 'migration-status' },
  { path: 'migration-status', component: MigrationStatusComponent, title: 'Migration status' },
  { path: 'recon-detail/:domain', component: ReconDetailComponent, title: 'Reconciliation detail' },
  { path: '**', redirectTo: 'migration-status' },
];
