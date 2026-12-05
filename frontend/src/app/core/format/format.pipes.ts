import { Pipe, PipeTransform, inject } from '@angular/core';

import { LanguageService } from '../i18n/language';
import {
  formatAge,
  formatClockTime,
  formatCount,
  formatDateTime,
  formatDuration,
  formatMilliseconds,
  formatPercent,
} from './formatters';

// The pipes are impure so that they re-render when the language changes.

@Pipe({ name: 'duration', pure: false })
export class DurationPipe implements PipeTransform {
  private readonly languages = inject(LanguageService);

  transform(seconds: number | null | undefined): string {
    return formatDuration(seconds, this.languages.locale());
  }
}

@Pipe({ name: 'age', pure: false })
export class AgePipe implements PipeTransform {
  private readonly languages = inject(LanguageService);

  transform(seconds: number | null | undefined): string {
    return formatAge(seconds, this.languages.locale());
  }
}

@Pipe({ name: 'dateTime', pure: false })
export class DateTimePipe implements PipeTransform {
  private readonly languages = inject(LanguageService);

  transform(iso: string | null | undefined): string {
    return formatDateTime(iso, this.languages.locale());
  }
}

@Pipe({ name: 'clockTime', pure: false })
export class ClockTimePipe implements PipeTransform {
  private readonly languages = inject(LanguageService);

  transform(date: Date | null | undefined): string {
    return date ? formatClockTime(date, this.languages.locale()) : '—';
  }
}

@Pipe({ name: 'milliseconds', pure: false })
export class MillisecondsPipe implements PipeTransform {
  private readonly languages = inject(LanguageService);

  transform(value: number | null | undefined): string {
    return formatMilliseconds(value, this.languages.locale());
  }
}

@Pipe({ name: 'percent', pure: false })
export class PercentPipe implements PipeTransform {
  private readonly languages = inject(LanguageService);

  transform(value: number | null | undefined): string {
    return formatPercent(value, this.languages.locale());
  }
}

@Pipe({ name: 'count', pure: false })
export class CountPipe implements PipeTransform {
  private readonly languages = inject(LanguageService);

  transform(value: number | null | undefined): string {
    return formatCount(value, this.languages.locale());
  }
}
