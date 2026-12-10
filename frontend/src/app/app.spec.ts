import { TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { App } from './app';

describe('App', () => {
  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [App],
      providers: [provideHttpClient(), provideHttpClientTesting()],
    })
      .compileComponents();
  });

  afterEach(() => {
    TestBed.inject(HttpTestingController).verify();
  });

  it('should create the app', () => {
    const fixture = TestBed.createComponent(App);
    const app = fixture.componentInstance;
    expect(app).toBeTruthy();
  });

  it('should show the default home page without requesting data', () => {
    const fixture = TestBed.createComponent(App);
    fixture.detectChanges();
    const compiled = fixture.nativeElement as HTMLElement;
    const heading = compiled.querySelector('h1')?.textContent ?? '';
    expect(heading).toContain('Understand the');
    expect(heading).toContain('connections on the network');
    expect(TestBed.inject(HttpTestingController).match(() => true)).toHaveLength(0);
  });

  it('should request and display the latest berth-step locations when the tab is opened', () => {
    const fixture = TestBed.createComponent(App);
    fixture.detectChanges();
    const compiled = fixture.nativeElement as HTMLElement;
    compiled.querySelector<HTMLButtonElement>('[role="tab"]:nth-child(2)')?.click();
    fixture.detectChanges();

    const request = TestBed.inject(HttpTestingController).expectOne(
      '/api/v1/berth-step/locations',
    );
    expect(request.request.method).toBe('GET');
    request.flush({
      count: 1,
      items: {
        'ABC-01-02': [
          {
            berth_step: { stanox: '12345', platform: '2' },
            locations: [{ tiploc: 'TEST', alpha: 'TST', name: 'Test Station' }],
          },
        ],
      },
    });
    fixture.detectChanges();

    expect(compiled.textContent).toContain('ABC-01-02');
    expect(compiled.textContent).toContain('Test Station');
  });

  it('should search across group keys, STANOX, platform, and location fields', () => {
    const fixture = TestBed.createComponent(App);
    fixture.detectChanges();
    const compiled = fixture.nativeElement as HTMLElement;
    compiled.querySelector<HTMLButtonElement>('[role="tab"]:nth-child(2)')?.click();
    fixture.detectChanges();

    TestBed.inject(HttpTestingController)
      .expectOne('/api/v1/berth-step/locations')
      .flush({
        count: 2,
        items: {
          'TD77-01-02': [
            {
              berth_step: { stanox: 'STAN-AAA', platform: 'PLAT-BBB' },
              locations: [
                { name: 'LOCATION-CCC', alpha: 'ALPHA-DDD', tiploc: 'TIPLOC-EEE' },
              ],
            },
          ],
          'TD88-03-04': [
            {
              berth_step: { stanox: 'OTHER-STAN', platform: 'OTHER-PLAT' },
              locations: [{ name: 'Other location', alpha: 'OTHER-ALPHA', tiploc: 'OTHER-TIPLOC' }],
            },
          ],
        },
      });
    fixture.detectChanges();

    const search = compiled.querySelector<HTMLInputElement>('[aria-label="Search berth-step locations"]');
    expect(search).not.toBeNull();

    for (const term of ['TD77', 'STAN-AAA', 'PLAT-BBB', 'location-ccc', 'ALPHA-DDD', 'TIPLOC-EEE']) {
      search!.value = term;
      search!.dispatchEvent(new Event('input', { bubbles: true }));
      fixture.detectChanges();
      expect(compiled.textContent).toContain('TD77-01-02');
      expect(compiled.textContent).not.toContain('TD88-03-04');
    }

    search!.value = 'no matching data';
    search!.dispatchEvent(new Event('input', { bubbles: true }));
    fixture.detectChanges();
    expect(compiled.textContent).toContain('No berth-step locations match');

    compiled.querySelector<HTMLButtonElement>('.no-results button')?.click();
    fixture.detectChanges();
    expect(compiled.textContent).toContain('TD88-03-04');
  });

  it('should show an error when the berth-step request fails', () => {
    const fixture = TestBed.createComponent(App);
    fixture.detectChanges();
    const compiled = fixture.nativeElement as HTMLElement;
    compiled.querySelector<HTMLButtonElement>('[role="tab"]:nth-child(2)')?.click();
    fixture.detectChanges();

    TestBed.inject(HttpTestingController)
      .expectOne('/api/v1/berth-step/locations')
      .flush('Service unavailable', { status: 503, statusText: 'Service Unavailable' });
    fixture.detectChanges();

    expect(compiled.textContent).toContain('Couldn’t load berth-step locations');
  });
});
