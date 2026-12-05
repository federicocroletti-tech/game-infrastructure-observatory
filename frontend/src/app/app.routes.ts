import { Routes } from '@angular/router';

import { DashboardPage } from './features/dashboard/dashboard.page';

// Pages other than the dashboard are loaded on demand to keep the first load small.
export const routes: Routes = [
  { path: '', component: DashboardPage, data: { titleKey: 'title.dashboard' } },
  {
    path: 'platforms/:id',
    loadComponent: () =>
      import('./features/platforms/platform-detail.page').then((m) => m.PlatformDetailPage),
    data: { titleKey: 'title.platform' },
  },
  {
    path: 'incidents',
    loadComponent: () => import('./features/incidents/incidents.page').then((m) => m.IncidentsPage),
    data: { titleKey: 'title.incidents' },
  },
  {
    path: 'incidents/:id',
    loadComponent: () =>
      import('./features/incidents/incident-detail.page').then((m) => m.IncidentDetailPage),
    data: { titleKey: 'title.incident' },
  },
  {
    path: 'analysis',
    loadComponent: () => import('./features/analysis/analysis.page').then((m) => m.AnalysisPage),
    data: { titleKey: 'title.analysis' },
  },
  {
    path: 'analysis/:id',
    loadComponent: () =>
      import('./features/analysis/finding-detail.page').then((m) => m.FindingDetailPage),
    data: { titleKey: 'title.finding' },
  },
  {
    path: 'sources',
    loadComponent: () => import('./features/sources/sources.page').then((m) => m.SourcesPage),
    data: { titleKey: 'title.sources' },
  },
  { path: '**', redirectTo: '' },
];
