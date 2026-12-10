import { HttpErrorResponse } from '@angular/common/http';
import { DatePipe, DecimalPipe } from '@angular/common';
import { Component, DestroyRef, OnInit, computed, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { NavigationEnd, PRIMARY_OUTLET, Router, RouterLink } from '@angular/router';
import { Observable, filter } from 'rxjs';
import {
  BerthSteps,
  Locations,
  Movements,
  ReferenceDataService,
  Transitions,
} from './reference-data.service';

type DataSet = 'locations' | 'berth-steps' | 'movements' | 'transitions';

@Component({
  selector: 'app-root',
  imports: [DatePipe, DecimalPipe, RouterLink],
  styleUrl: './app.css',
  templateUrl: './app.html',
})
export class App implements OnInit {
  private readonly referenceDataService = inject(ReferenceDataService);
  private readonly router = inject(Router);
  private readonly destroyRef = inject(DestroyRef);
  private movementBatches: { movements: Movements; nextCursor: string | null }[] = [];

  protected readonly activeDataSet = signal<DataSet>('locations');
  protected readonly locations = signal<Locations | null>(null);
  protected readonly berthSteps = signal<BerthSteps | null>(null);
  protected readonly movements = signal<Movements | null>(null);
  protected readonly transitions = signal<Transitions | null>(null);
  protected readonly locationsLoading = signal(false);
  protected readonly berthStepsLoading = signal(false);
  protected readonly movementsLoading = signal(false);
  protected readonly transitionsLoading = signal(false);
  protected readonly locationsError = signal<string | null>(null);
  protected readonly berthStepsError = signal<string | null>(null);
  protected readonly movementsError = signal<string | null>(null);
  protected readonly transitionsError = signal<string | null>(null);
  protected readonly movementPage = signal(0);
  protected readonly nextMovementCursor = signal<string | null>(null);
  protected readonly movementGroups = computed(() => Object.entries(this.movements() ?? {}));
  protected readonly searchTerm = signal('');
  protected readonly pageOffset = signal(0);
  protected readonly filteredMovementGroups = computed(() => {
    const query = this.searchTerm().trim().toLowerCase();
    return this.movementGroups().filter(([, movement]) =>
      [movement.location_stanox, movement.next_location_stanox].some((id) =>
        (id ?? '').toLowerCase().includes(query),
      ),
    );
  });
  protected readonly visibleMovementGroups = computed(() =>
    this.filteredMovementGroups().slice(this.pageOffset(), this.pageOffset() + 50),
  );

  protected readonly locationGroups = computed(() =>
    Object.entries(this.locations() ?? {}),
  );
  protected readonly filteredLocationGroups = computed(() => {
    const query = this.searchTerm().trim().toLowerCase();
    return this.locationGroups().filter(([id, location]) =>
      [id, ...location.sites.flatMap((site) => Object.values(site))].some((value) =>
        String(value ?? '').toLowerCase().includes(query),
      ),
    );
  });
  protected readonly visibleLocationGroups = computed(() =>
    this.filteredLocationGroups().slice(this.pageOffset(), this.pageOffset() + 50),
  );
  protected readonly siteCount = computed(() =>
    this.locationGroups().reduce((count, [, location]) => count + location.sites.length, 0),
  );
  protected readonly berthStepGroups = computed(() =>
    Object.entries(this.berthSteps() ?? {}),
  );
  protected readonly filteredBerthStepGroups = computed(() => {
    const query = this.searchTerm().trim().toLowerCase();
    return this.berthStepGroups().filter(([id, berthStep]) =>
      [id, ...berthStep.reporting_points.flatMap((point) => Object.values(point))].some(
        (value) => String(value ?? '').toLowerCase().includes(query),
      ),
    );
  });
  protected readonly visibleBerthStepGroups = computed(() =>
    this.filteredBerthStepGroups().slice(this.pageOffset(), this.pageOffset() + 50),
  );
  protected readonly transitionGroups = computed(() =>
    Object.entries(this.transitions() ?? {}).map(([id, destinations]) => ({
      id,
      destinations: Object.entries(destinations).sort(
        (a, b) => b[1] - a[1] || (a[0] < b[0] ? -1 : a[0] > b[0] ? 1 : 0),
      ),
    })),
  );
  protected readonly filteredTransitionGroups = computed(() => {
    const query = this.searchTerm().trim().toLowerCase();
    return this.transitionGroups().filter((group) =>
      group.id.toLowerCase().includes(query) ||
      this.locationNames(group.id).toLowerCase().includes(query) ||
      group.destinations.some(([id]) =>
        id.toLowerCase().includes(query) || this.locationNames(id).toLowerCase().includes(query),
      ),
    );
  });
  protected locationNames(id: string): string {
    return [...new Set(
      (this.locations()?.[id]?.sites ?? [])
        .map((site) => site.name?.trim())
        .filter((name): name is string => !!name),
    )].join(', ');
  }
  protected readonly visibleTransitionGroups = computed(() =>
    this.filteredTransitionGroups().slice(this.pageOffset(), this.pageOffset() + 50),
  );
  protected readonly currentPageTotal = computed(() =>
    this.activeDataSet() === 'locations'
      ? this.filteredLocationGroups().length
      : this.activeDataSet() === 'transitions'
        ? this.filteredTransitionGroups().length
        : this.activeDataSet() === 'movements'
          ? this.filteredMovementGroups().length
          : this.filteredBerthStepGroups().length,
  );
  protected readonly currentPageRange = computed(() => {
    const total = this.currentPageTotal();
    return total === 0
      ? '0-0'
      : `${this.pageOffset() + 1}-${Math.min(this.pageOffset() + 50, total)}`;
  });
  protected readonly hasPreviousPage = computed(() =>
    this.pageOffset() > 0 || (this.activeDataSet() === 'movements' && this.movementPage() > 0),
  );
  protected readonly hasNextPage = computed(() =>
    this.pageOffset() + 50 < this.currentPageTotal() ||
    (this.activeDataSet() === 'movements' && this.nextMovementCursor() !== null),
  );
  protected readonly reportingPointCount = computed(() =>
    this.berthStepGroups().reduce(
      (count, [, berthStep]) => count + berthStep.reporting_points.length,
      0,
    ),
  );

  ngOnInit(): void {
    this.loadLocations();
    this.loadBerthSteps();
    this.loadMovements();
    this.loadTransitions();
    this.router.events.pipe(
      filter((event): event is NavigationEnd => event instanceof NavigationEnd),
      takeUntilDestroyed(this.destroyRef),
    ).subscribe((event) => this.selectRoute(event.urlAfterRedirects));
    this.selectRoute(this.router.url);
  }

  private selectRoute(url: string): void {
    const dataSet = this.router.parseUrl(url).root.children[PRIMARY_OUTLET]?.segments[0]?.path;
    if (dataSet === 'locations' || dataSet === 'berth-steps' || dataSet === 'movements' || dataSet === 'transitions') {
      this.selectDataSet(dataSet);
    }
  }

  private selectDataSet(dataSet: DataSet): void {
    this.activeDataSet.set(dataSet);
    this.searchTerm.set('');
    this.pageOffset.set(0);

    if (dataSet === 'locations' && !this.locations() && !this.locationsLoading()) {
      this.loadLocations();
    } else if (dataSet === 'berth-steps' && !this.berthSteps() && !this.berthStepsLoading()) {
      this.loadBerthSteps();
    } else if (dataSet === 'movements' && !this.movements() && !this.movementsLoading()) {
      this.loadMovements();
    } else if (dataSet === 'transitions' && !this.transitions() && !this.transitionsLoading()) {
      this.loadTransitions();
    }
  }

  protected loadTransitions(): void {
    if (this.transitionsLoading()) {
      return;
    }

    this.transitionsLoading.set(true);
    this.transitionsError.set(null);
    this.referenceDataService.getTransitions().subscribe({
      next: (transitions) => {
        this.transitions.set(transitions);
        if (this.activeDataSet() === 'transitions') {
          this.pageOffset.set(0);
        }
        this.transitionsLoading.set(false);
      },
      error: (error: HttpErrorResponse) => {
        this.transitionsError.set(error.message || 'The transitions request failed.');
        this.transitionsLoading.set(false);
      },
    });
  }

  protected loadMovements(startAfter: string | null = null, page = 0): void {
    if (this.movementsLoading()) {
      return;
    }

    this.movementsLoading.set(true);
    this.movementsError.set(null);
    this.referenceDataService.getMovements(startAfter).subscribe({
      next: (response) => {
        if (response.body === null) {
          this.movementsError.set('The movements response was empty.');
        } else {
          const batch = {
            movements: response.body,
            nextCursor: response.headers.get('X-Next-Movement-Id'),
          };
          this.movementBatches = [...this.movementBatches.slice(0, page), batch];
          this.showMovementBatch(page);
        }
        this.movementsLoading.set(false);
      },
      error: (error: HttpErrorResponse) => {
        this.movementsError.set(error.message || 'The movements request failed.');
        this.movementsLoading.set(false);
      },
    });
  }

  private showMovementBatch(page: number, lastPage = false): void {
    const batch = this.movementBatches[page];
    this.movements.set(batch.movements);
    this.movementPage.set(page);
    this.nextMovementCursor.set(batch.nextCursor);
    if (this.activeDataSet() === 'movements') {
      const count = this.filteredMovementGroups().length;
      this.pageOffset.set(lastPage && count > 0 ? Math.floor((count - 1) / 50) * 50 : 0);
    }
  }

  protected loadLocations(): void {
    this.requestLocations(this.referenceDataService.getLocations(), true);
  }

  protected refreshLocations(): void {
    this.requestLocations(this.referenceDataService.putLocations());
  }

  protected loadBerthSteps(): void {
    this.requestBerthSteps(this.referenceDataService.getBerthSteps(), true);
  }

  protected refreshBerthSteps(): void {
    this.requestBerthSteps(this.referenceDataService.putBerthSteps());
  }

  private requestLocations(request: Observable<Locations>, refreshOnError = false): void {
    if (this.locationsLoading()) {
      return;
    }

    this.locationsLoading.set(true);
    this.locationsError.set(null);
    request.subscribe({
      next: (locations) => {
        this.locations.set(locations);
        if (this.activeDataSet() === 'locations') {
          this.pageOffset.set(0);
        }
        this.locationsLoading.set(false);
      },
      error: (error: HttpErrorResponse) => {
        if (refreshOnError) {
          this.locationsLoading.set(false);
          this.refreshLocations();
          return;
        }

        this.locationsError.set(error.message || 'The locations request failed.');
        this.locationsLoading.set(false);
      },
    });
  }

  private requestBerthSteps(request: Observable<BerthSteps>, refreshOnError = false): void {
    if (this.berthStepsLoading()) {
      return;
    }

    this.berthStepsLoading.set(true);
    this.berthStepsError.set(null);
    request.subscribe({
      next: (berthSteps) => {
        this.berthSteps.set(berthSteps);
        if (this.activeDataSet() === 'berth-steps') {
          this.pageOffset.set(0);
        }
        this.berthStepsLoading.set(false);
      },
      error: (error: HttpErrorResponse) => {
        if (refreshOnError) {
          this.berthStepsLoading.set(false);
          this.refreshBerthSteps();
          return;
        }

        this.berthStepsError.set(error.message || 'The berth steps request failed.');
        this.berthStepsLoading.set(false);
      },
    });
  }

  protected updateSearch(event: Event): void {
    if (event.target instanceof HTMLInputElement) {
      this.searchTerm.set(event.target.value);
      this.pageOffset.set(0);
    }
  }

  protected clearSearch(): void {
    this.searchTerm.set('');
    this.pageOffset.set(0);
  }

  protected previousPage(): void {
    if (this.pageOffset() > 0) {
      this.pageOffset.update((offset) => Math.max(0, offset - 50));
    } else if (this.activeDataSet() === 'movements' && this.movementPage() > 0) {
      this.showMovementBatch(this.movementPage() - 1, true);
    }
  }

  protected nextPage(): void {
    if (this.pageOffset() + 50 < this.currentPageTotal()) {
      this.pageOffset.update((offset) => offset + 50);
    } else if (this.activeDataSet() === 'movements') {
      const cursor = this.nextMovementCursor();
      const page = this.movementPage() + 1;
      if (page < this.movementBatches.length) {
        this.showMovementBatch(page);
      } else if (cursor !== null) {
        this.loadMovements(cursor, page);
      }
    }
  }
}
