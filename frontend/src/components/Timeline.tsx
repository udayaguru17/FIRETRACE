import { CalendarDays, ChevronLeft, ChevronRight, Clock3, Pause, Play } from "lucide-react";

interface TimelineProps {
  date: string;
  hour: number;
  years: number[];
  playing: boolean;
  dateFrom?: string;
  dateTo?: string;
  onDateChange: (date: string) => void;
  onYearChange: (year: number) => void;
  onHourChange: (hour: number) => void;
  onStep: (direction: -1 | 1) => void;
  onPlay: () => void;
  onPause: () => void;
}

export default function Timeline(p: TimelineProps) {
  const year = Number(p.date.slice(0, 4));
  const selectedUtc = new Date(`${p.date}T${String(p.hour).padStart(2, "0")}:00:00Z`);
  const selectedLocal = new Intl.DateTimeFormat(undefined, {
    year: "numeric",
    month: "short",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    timeZoneName: "short",
  }).format(selectedUtc);
  const yearOptions = p.years.length
    ? p.years
    : Array.from({ length: Math.max(0, new Date().getUTCFullYear() - 2005) }, (_, index) => 2006 + index);

  return (
    <div className="timeline" data-testid="timeline">
      <div className="timeline-top">
        <div className="play-group">
          <button className="play-btn" aria-label="Previous hour" title="Previous hour" data-testid="timeline-previous" onClick={() => p.onStep(-1)}>
            <ChevronLeft size={15} />
          </button>
          <button className="play-btn" aria-label={p.playing ? "Pause playback" : "Play playback"} title={p.playing ? "Pause" : "Play"} data-testid="timeline-play-toggle" onClick={p.playing ? p.onPause : p.onPlay}>
            {p.playing ? <Pause size={14} /> : <Play size={14} />}
          </button>
          <button className="play-btn" aria-label="Next hour" title="Next hour" data-testid="timeline-next" onClick={() => p.onStep(1)}>
            <ChevronRight size={15} />
          </button>
        </div>
        <div className="timeline-current">
          <div className="timeline-time-labels">
            <span className="current-label mono" data-testid="timeline-current-period">
              {p.date} · {String(p.hour).padStart(2, "0")}:00 UTC
            </span>
            <span className="timeline-local" data-testid="timeline-local-time">Local · {selectedLocal}</span>
          </div>
          {p.playing && <span className="playing-tag">Playing</span>}
        </div>
        <div className="timeline-right">
          <label className="timeline-field">
            <span><CalendarDays size={13} /> Year</span>
            <select
              className="select sm mono"
              aria-label="Timeline year"
              value={year}
              data-testid="timeline-year-select"
              onChange={(event) => p.onYearChange(Number(event.target.value))}
            >
              {yearOptions.map((availableYear) => (
                <option key={availableYear} value={availableYear}>{availableYear}</option>
              ))}
            </select>
          </label>
          <label className="timeline-field">
            <span><Clock3 size={13} /> Hour</span>
            <select
              className="select sm mono"
              aria-label="Timeline hour"
              value={p.hour}
              data-testid="timeline-hour-select"
              onChange={(event) => p.onHourChange(Number(event.target.value))}
            >
              {Array.from({ length: 24 }, (_, hour) => (
                <option key={hour} value={hour}>{String(hour).padStart(2, "0")}:00</option>
              ))}
            </select>
          </label>
        </div>
      </div>
      <div className="timeline-date-row">
        <label htmlFor="timeline-date">Acquisition date</label>
        <input
          id="timeline-date"
          className="timeline-date-input mono"
          type="date"
          value={p.date}
          min={p.dateFrom}
          max={p.dateTo}
          aria-label="Timeline date"
          data-testid="timeline-date-select"
          onChange={(event) => {
            if (event.target.value) p.onDateChange(event.target.value);
          }}
        />
        <span className="timeline-unavailable-note">UTC time controls astronomical lighting · observations are queried by acquisition date.</span>
      </div>
    </div>
  );
}
