import { Component, DestroyRef, ElementRef, afterNextRender, effect, inject, input, untracked, viewChild } from '@angular/core';
import type { ECharts, EChartsCoreOption } from 'echarts/core';

/**
 * Reusable ECharts host. ECharts is loaded on first render, so it stays out of the initial bundle.
 * The chart follows its container size and is disposed with the component.
 */
@Component({
  selector: 'app-echart',
  template: `<div #host class="chart" role="img" [attr.aria-label]="label()"></div>`,
  styles: `
    :host {
      display: block;
      min-width: 0;
    }

    .chart {
      width: 100%;
      height: 260px;
    }
  `,
})
export class EChart {
  readonly option = input.required<EChartsCoreOption>();
  readonly label = input.required<string>();

  private readonly host = viewChild.required<ElementRef<HTMLElement>>('host');
  private readonly destroyRef = inject(DestroyRef);
  private chart: ECharts | null = null;
  private resizeObserver: ResizeObserver | null = null;
  private destroyed = false;

  constructor() {
    afterNextRender(() => {
      void this.mount();
    });
    effect(() => {
      const option = this.option();
      untracked(() => this.chart?.setOption(option, { notMerge: true }));
    });
    this.destroyRef.onDestroy(() => {
      this.destroyed = true;
      this.resizeObserver?.disconnect();
      this.chart?.dispose();
      this.chart = null;
    });
  }

  private async mount(): Promise<void> {
    const { echarts } = await import('./echarts-modules');
    if (this.destroyed) {
      return;
    }
    const element = this.host().nativeElement;
    this.chart = echarts.init(element, undefined, { renderer: 'canvas' });
    this.chart.setOption(this.option(), { notMerge: true });
    this.resizeObserver = new ResizeObserver(() => this.chart?.resize());
    this.resizeObserver.observe(element);
  }
}
