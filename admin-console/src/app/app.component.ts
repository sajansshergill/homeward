import { Component } from '@angular/core';
import { RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';

@Component({
  selector: 'app-root',
  standalone: true,
  imports: [RouterOutlet, RouterLink, RouterLinkActive],
  template: `
    <header class="topbar">
      <a routerLink="/migration-status" class="brand">Homeward</a>
      <nav>
        <a routerLink="/migration-status" routerLinkActive="active">Migration status</a>
      </nav>
      <span class="tagline">Nothing goes live until the numbers prove nothing was lost.</span>
    </header>
    <main>
      <router-outlet></router-outlet>
    </main>
  `,
  styles: [`
    .topbar {
      display: flex;
      align-items: center;
      gap: 1.5rem;
      padding: 0.9rem 1.5rem;
      background: #0f172a;
      color: #fff;
    }
    .brand { color: #fff; font-weight: 700; font-size: 1.2rem; text-decoration: none; }
    nav a { color: #cbd5e1; text-decoration: none; }
    nav a.active { color: #fff; }
    .tagline { margin-left: auto; color: #94a3b8; font-size: 0.85rem; }
    main { padding: 1.5rem; max-width: 1200px; margin: 0 auto; }
  `],
})
export class AppComponent {}
