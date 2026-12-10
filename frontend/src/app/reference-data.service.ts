import { HttpClient, HttpParams, HttpResponse } from '@angular/common/http';
import { inject, Injectable } from '@angular/core';
import { Observable } from 'rxjs';

export interface Site {
  name: string | null;
  ticketing_id: number;
  passenger_id: string | null;
  international_id: string | null;
  timetable_id: string | null;
}

export interface Location {
  sites: Site[];
}

export type Locations = Record<string, Location>;

export interface ReportingPoint {
  step_type: string;
  from_berth: string | null;
  to_berth: string | null;
  location_id: string;
  event: string | null;
  platform: string | null;
  to_line: string | null;
  berth_offset: string;
  route: string | null;
  from_line: string | null;
  train_describer: string | null;
  comment: string;
  station_name: string | null;
}

export interface BerthStep {
  reporting_points: ReportingPoint[];
}

export type BerthSteps = Record<string, BerthStep>;

export interface Movement {
  train_id: string;
  timestamp_ms: number;
  location_stanox: string;
  event_type: string;
  planned_timestamp_ms: number;
  next_location_stanox: string | null;
  platform: string | null;
  direction: string | null;
  line: string | null;
  route: string | null;
  toc_id: string | null;
  train_service_code: string | null;
  division_code: string | null;
  variation_minutes: number | null;
  variation_status: string | null;
  train_terminated: boolean;
  delay_monitoring_point: boolean;
  received_at: string;
  feed: string;
}

export type Movements = Record<string, Movement>;

export type Transitions = Record<string, Record<string, number>>;

@Injectable({ providedIn: 'root' })
export class ReferenceDataService {
  private readonly http = inject(HttpClient);

  getLocations(): Observable<Locations> {
    return this.http.get<Locations>('/api/locations');
  }

  putLocations(): Observable<Locations> {
    return this.http.put<Locations>('/api/locations', null);
  }

  getBerthSteps(): Observable<BerthSteps> {
    return this.http.get<BerthSteps>('/api/berth-steps');
  }

  putBerthSteps(): Observable<BerthSteps> {
    return this.http.put<BerthSteps>('/api/berth-steps', null);
  }

  getMovements(startAfter: string | null): Observable<HttpResponse<Movements>> {
    const params = startAfter === null
      ? new HttpParams()
      : new HttpParams().set('start_after', startAfter);
    return this.http.get<Movements>('/api/movements', { params, observe: 'response' });
  }

  getTransitions(): Observable<Transitions> {
    return this.http.get<Transitions>('/api/transitions');
  }
}
