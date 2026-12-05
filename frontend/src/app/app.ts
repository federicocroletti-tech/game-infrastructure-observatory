import { Component } from '@angular/core';
import { RouterOutlet } from '@angular/router';

import { TranslatePipe } from './core/i18n/translate';
import { SiteHeader } from './layout/site-header';
import { ConnectionBanner } from './shared/ui/connection-banner';

@Component({
  selector: 'app-root',
  imports: [ConnectionBanner, RouterOutlet, SiteHeader, TranslatePipe],
  templateUrl: './app.html',
  styleUrl: './app.scss',
})
export class App {}
