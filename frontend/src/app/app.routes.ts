import { Routes } from '@angular/router';

export const routes: Routes = [
  { path: '', redirectTo: 'locations', pathMatch: 'full' },
  { path: 'locations', children: [] },
  { path: 'berth-steps', children: [] },
  { path: 'movements', children: [] },
  { path: 'transitions', children: [] },
  { path: '**', redirectTo: 'locations' },
];
