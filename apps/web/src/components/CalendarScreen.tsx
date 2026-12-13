import { useMemo, useState } from 'react';
import {
  ChevronLeft,
  ChevronRight,
  Plus,
  CheckCircle2,
  RotateCcw,
  AlertTriangle,
  Clock,
  ExternalLink,
  Pencil,
  Trash2,
  X,
  CircleHelp,
} from 'lucide-react';
import type { CalendarViewMode, ClinicTimeSlot, TimeSlotStatus } from '../types/mira';
import {
  MONTH_NAMES,
  WEEKDAY_INITIALS,
  WEEKDAY_SHORT,
  addDaysIso,
  buildMonthMatrix,
  formatHour24,
  getWeekDateIsos,
  parseIsoDate,
  resolveDoctorSelectValue,
  stripDoctorSpecialty,
  toIsoDate,
  type SlotEditInput,
} from '../utils/calendarLogic';
import { CLINIC_DOCTORS, TODAY_ISO } from '../data/calendarData';

interface CalendarScreenProps {
  slots: ClinicTimeSlot[];
  selectedDateIso: string;
  onSelectedDateChange: (dateIso: string) => void;
  onAddSlot: (slot: ClinicTimeSlot) => Promise<ClinicTimeSlot>;
  onUpdateSlot: (slotId: string, patch: SlotEditInput) => Promise<ClinicTimeSlot>;
  onReleaseSlot: (slotId: string) => Promise<ClinicTimeSlot>;
  onInspectCall: (callId: string) => void;
}

const CLINIC_HOURS = [8, 9, 10, 11, 12, 13, 14, 15, 16, 17];
const DURATION_OPTIONS = [30, 45, 60];

const STATUS_LABELS: Record<Exclude<TimeSlotStatus, 'open'>, string> = {
  verified: 'Verified',
  recovered: 'Recovered',
  failed: 'Failed / held',
  unknown: 'Outcome unknown',
};

export function CalendarScreen({
  slots,
  selectedDateIso,
  onSelectedDateChange,
  onAddSlot,
  onUpdateSlot,
  onReleaseSlot,
  onInspectCall,
}: CalendarScreenProps) {
  const [viewMode, setViewMode] = useState<CalendarViewMode>('week');
  const [selectedDoctorFilter, setSelectedDoctorFilter] = useState<string>('all');
  const [activeSlotId, setActiveSlotId] = useState<string | null>(null);

  const activeSlot = useMemo(
    () => slots.find((s) => s.id === activeSlotId) ?? null,
    [slots, activeSlotId]
  );

  // Booking / editing modal state
  const [isBookOpen, setIsBookOpen] = useState(false);
  const [editingSlotId, setEditingSlotId] = useState<string | null>(null);
  const [bookDateIso, setBookDateIso] = useState<string>(TODAY_ISO);
  const [bookHour, setBookHour] = useState<number>(12);
  const [bookDurationMin, setBookDurationMin] = useState<number>(60);
  const [bookDoctor, setBookDoctor] = useState<string>(CLINIC_DOCTORS[1]);
  const [bookPatient, setBookPatient] = useState<string>('');
  const [bookIntent, setBookIntent] = useState<string>('Follow-up consultation');
  const [bookStatus, setBookStatus] = useState<Exclude<TimeSlotStatus, 'open'>>('verified');
  const [bookError, setBookError] = useState<string | null>(null);

  const editingSlot = useMemo(
    () => (editingSlotId ? slots.find((s) => s.id === editingSlotId) ?? null : null),
    [slots, editingSlotId]
  );

  const setSelectedDateIso = (next: string | ((prev: string) => string)) => {
    if (typeof next === 'function') {
      onSelectedDateChange(next(selectedDateIso));
    } else {
      onSelectedDateChange(next);
    }
  };

  const { year, monthIndex, day } = parseIsoDate(selectedDateIso);
  const weekDateIsos = useMemo(() => getWeekDateIsos(selectedDateIso), [selectedDateIso]);
  const monthMatrix = useMemo(
    () => buildMonthMatrix(year, monthIndex),
    [year, monthIndex]
  );

  const visibleSlots = useMemo(() => {
    if (selectedDoctorFilter === 'all') return slots;
    return slots.filter((s) => s.doctor.includes(selectedDoctorFilter));
  }, [slots, selectedDoctorFilter]);

  const handleStep = (direction: -1 | 1) => {
    if (viewMode === 'day') {
      setSelectedDateIso((d) => addDaysIso(d, direction));
    } else if (viewMode === 'week') {
      setSelectedDateIso((d) => addDaysIso(d, direction * 7));
    } else if (viewMode === 'month') {
      const nextDt = new Date(Date.UTC(year, monthIndex + direction, 1));
      setSelectedDateIso(
        toIsoDate(nextDt.getUTCFullYear(), nextDt.getUTCMonth(), 1)
      );
    } else {
      setSelectedDateIso(toIsoDate(year + direction, monthIndex, 1));
    }
  };

  const periodTitle = useMemo(() => {
    if (viewMode === 'year') return `${year}`;
    if (viewMode === 'month') return `${MONTH_NAMES[monthIndex]} ${year}`;
    if (viewMode === 'day') {
      const dt = new Date(Date.UTC(year, monthIndex, day));
      return `${WEEKDAY_SHORT[dt.getUTCDay()]}, ${MONTH_NAMES[monthIndex]} ${day}, ${year}`;
    }
    const start = parseIsoDate(weekDateIsos[0]);
    const end = parseIsoDate(weekDateIsos[6]);
    if (start.monthIndex === end.monthIndex) {
      return `${MONTH_NAMES[start.monthIndex]} ${start.day} – ${end.day}, ${start.year}`;
    }
    return `${MONTH_NAMES[start.monthIndex].slice(0, 3)} ${start.day} – ${MONTH_NAMES[end.monthIndex].slice(0, 3)} ${end.day}, ${end.year}`;
  }, [viewMode, year, monthIndex, day, weekDateIsos]);

  const openBookModal = (dateIso: string, hour: number, doctorHint?: string) => {
    setEditingSlotId(null);
    setBookDateIso(dateIso);
    setBookHour(hour);
    setBookDurationMin(60);
    setBookDoctor(
      doctorHint ? resolveDoctorSelectValue(doctorHint, CLINIC_DOCTORS) : CLINIC_DOCTORS[1]
    );
    setBookPatient('');
    setBookIntent('Follow-up consultation');
    setBookStatus('verified');
    setBookError(null);
    setIsBookOpen(true);
  };

  const openEditModal = (slot: ClinicTimeSlot) => {
    setEditingSlotId(slot.id);
    setBookDateIso(slot.dateIso);
    setBookHour(slot.startHour);
    setBookDurationMin(slot.durationMin);
    setBookDoctor(resolveDoctorSelectValue(slot.doctor, CLINIC_DOCTORS));
    setBookPatient(slot.patientName);
    setBookIntent(slot.intent);
    setBookStatus(slot.status === 'open' ? 'verified' : slot.status);
    setBookError(null);
    setIsBookOpen(true);
  };

  const handleBookSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const patient = bookPatient.trim();
    if (!patient) {
      setBookError('Enter the patient name before saving the slot.');
      return;
    }

    if (editingSlotId) {
      try {
        const savedSlot = await onUpdateSlot(editingSlotId, {
          dateIso: bookDateIso,
          startHour: bookHour,
          durationMin: bookDurationMin,
          doctor: bookDoctor,
          patientName: patient,
          intent: bookIntent.trim() || 'Clinic consultation',
          status: bookStatus,
        });
        setActiveSlotId(savedSlot.id);
        setSelectedDateIso(bookDateIso);
        setIsBookOpen(false);
      } catch (error) {
        setBookError(
          error instanceof Error ? error.message : 'Unable to save the appointment.'
        );
      }
      return;
    }

    const isUrdu = /[\u0600-\u06FF]/.test(patient);
    const newSlot: ClinicTimeSlot = {
      id: `CUSTOM-${Date.now()}`,
      dateIso: bookDateIso,
      startHour: bookHour,
      startTimeLabel: formatHour24(bookHour),
      durationMin: bookDurationMin,
      doctor: stripDoctorSpecialty(bookDoctor),
      patientName: patient,
      patientNameIsUrdu: isUrdu,
      intent: bookIntent.trim() || 'Clinic consultation',
      status: 'verified',
    };
    try {
      const savedSlot = await onAddSlot(newSlot);
      setActiveSlotId(savedSlot.id);
      setSelectedDateIso(bookDateIso);
      setIsBookOpen(false);
    } catch (error) {
      setBookError(
        error instanceof Error ? error.message : 'Unable to create the appointment.'
      );
    }
  };

  const handleReleaseEditingSlot = async () => {
    if (!editingSlotId) return;
    try {
      await onReleaseSlot(editingSlotId);
      setActiveSlotId(null);
      setIsBookOpen(false);
      setEditingSlotId(null);
    } catch (error) {
      setBookError(
        error instanceof Error ? error.message : 'Unable to release the appointment.'
      );
    }
  };

  const availableHours = useMemo(() => {
    if (CLINIC_HOURS.includes(bookHour)) return CLINIC_HOURS;
    return [...CLINIC_HOURS, bookHour].sort((a, b) => a - b);
  }, [bookHour]);

  const availableDoctors = useMemo(() => {
    if (CLINIC_DOCTORS.includes(bookDoctor)) return CLINIC_DOCTORS;
    return [bookDoctor, ...CLINIC_DOCTORS];
  }, [bookDoctor]);

  const renderSlotChip = (slot: ClinicTimeSlot, compact = false) => {
    let style =
      'bg-[var(--mira-accent-tint)] border-[var(--mira-accent-border)] text-[var(--mira-accent)] hover:border-[var(--mira-accent)]';
    let Icon = CheckCircle2;
    if (slot.status === 'recovered') {
      style =
        'bg-[var(--mira-warning-tint)] border-[var(--mira-warning-border)] text-[var(--mira-warning)] hover:border-[var(--mira-warning-fill)]';
      Icon = RotateCcw;
    } else if (slot.status === 'failed') {
      style =
        'bg-[var(--mira-danger-tint)] border-[var(--mira-danger-border)] text-[var(--mira-danger)] hover:border-[var(--mira-danger-fill)]';
      Icon = AlertTriangle;
    } else if (slot.status === 'unknown') {
      style =
        'bg-[var(--mira-surface-muted)] border-[var(--mira-border)] text-[var(--mira-text-muted)] hover:border-[var(--mira-border-strong)]';
      Icon = CircleHelp;
    } else if (slot.status === 'open') {
      style =
        'hatch-pending border-dashed border-[var(--mira-border-subtle)] text-[var(--mira-text-muted)] hover:border-[var(--mira-accent)] hover:text-[var(--mira-text)]';
      Icon = Plus;
    }

    const isSelectedSlot = activeSlotId === slot.id;
    const selectedRing = isSelectedSlot
      ? 'ring-2 ring-[var(--mira-accent)] ring-offset-1 ring-offset-[var(--mira-surface)]'
      : '';

    if (!compact && slot.status !== 'open') {
      return (
        <div
          key={slot.id}
          className={`w-full rounded-[10px] border transition-colors px-3 py-2 flex items-center justify-between gap-3 ${style} ${selectedRing}`}
        >
          <button
            type="button"
            onClick={() => setActiveSlotId(slot.id)}
            className="min-w-0 flex-1 text-left"
          >
            <div className="flex items-center gap-1.5">
              <Icon className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} />
              <span className="text-[11px] font-medium tabular-nums whitespace-nowrap">
                {slot.startTimeLabel} · {slot.durationMin}m
              </span>
            </div>
            <div
              className={`mt-0.5 text-[12px] font-medium truncate ${
                slot.patientNameIsUrdu ? 'font-urdu leading-[1.9] text-right' : ''
              }`}
              dir={slot.patientNameIsUrdu ? 'rtl' : 'ltr'}
              title={slot.patientName}
            >
              {slot.patientName}
            </div>
            <div className="text-[11px] opacity-85 truncate">
              {slot.doctor} · {slot.intent}
            </div>
          </button>
          <button
            type="button"
            onClick={() => openEditModal(slot)}
            className="inline-flex items-center gap-1 h-7 px-2.5 rounded-full bg-[var(--mira-surface)]/90 border border-current/20 hover:bg-[var(--mira-surface)] text-[11px] font-medium shrink-0 transition-colors"
            aria-label={`Edit slot for ${slot.patientName}`}
          >
            <Pencil className="w-3 h-3" strokeWidth={1.75} />
            <span>Edit</span>
          </button>
        </div>
      );
    }

    return (
      <button
        key={slot.id}
        type="button"
        onClick={() => {
          if (slot.status === 'open') {
            openBookModal(slot.dateIso, slot.startHour, slot.doctor);
          } else {
            setActiveSlotId(slot.id);
          }
        }}
        title={
          slot.status === 'open'
            ? `Book ${slot.startTimeLabel}`
            : `${slot.patientName} — click to inspect or edit`
        }
        className={`w-full text-left rounded-[10px] border transition-colors ${
          compact ? 'px-2 py-1.5' : 'px-3 py-2'
        } ${style} ${selectedRing}`}
      >
        <div className="flex items-center justify-between gap-1.5">
          <span className="text-[11px] font-medium tabular-nums whitespace-nowrap">
            {slot.startTimeLabel}
          </span>
          <Icon className="w-3.5 h-3.5 shrink-0" strokeWidth={1.75} />
        </div>
        <div
          className={`mt-0.5 text-[12px] font-medium truncate ${
            slot.patientNameIsUrdu ? 'font-urdu leading-[1.9] text-right' : ''
          }`}
          dir={slot.patientNameIsUrdu ? 'rtl' : 'ltr'}
          title={slot.patientName}
        >
          {slot.patientName}
        </div>
        {!compact && (
          <div className="text-[11px] opacity-85 truncate">
            {slot.doctor} · {slot.intent}
          </div>
        )}
      </button>
    );
  };

  return (
    <div className="space-y-4">
      {/* Google Calendar-style Top Toolbar */}
      <section
        className="bg-[var(--mira-surface)] rounded-[20px] border border-[var(--mira-border)] p-4 flex flex-col lg:flex-row lg:items-center justify-between gap-3"
        aria-label="Calendar controls"
      >
        <div className="flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            onClick={() => openBookModal(selectedDateIso, 12)}
            className="inline-flex items-center gap-1.5 h-9 px-4 rounded-full bg-[var(--mira-accent)] hover:bg-[var(--mira-accent-hover)] text-[var(--mira-accent-fg)] text-[13px] font-medium transition-colors whitespace-nowrap"
          >
            <Plus className="w-4 h-4" strokeWidth={1.75} />
            <span>Book slot</span>
          </button>

          <button
            type="button"
            onClick={() => setSelectedDateIso(TODAY_ISO)}
            className="h-9 px-4 rounded-full border border-[var(--mira-border)] bg-[var(--mira-surface)] hover:bg-[var(--mira-surface-muted)] text-[13px] font-medium text-[var(--mira-text)] transition-colors whitespace-nowrap"
          >
            Today
          </button>

          <div className="inline-flex items-center gap-1">
            <button
              type="button"
              onClick={() => handleStep(-1)}
              className="w-8 h-8 rounded-full border border-[var(--mira-border)] bg-[var(--mira-shell)] hover:bg-[var(--mira-surface-hover)] flex items-center justify-center text-[var(--mira-text)]"
              aria-label="Previous period"
            >
              <ChevronLeft className="w-4 h-4" strokeWidth={1.5} />
            </button>
            <button
              type="button"
              onClick={() => handleStep(1)}
              className="w-8 h-8 rounded-full border border-[var(--mira-border)] bg-[var(--mira-shell)] hover:bg-[var(--mira-surface-hover)] flex items-center justify-center text-[var(--mira-text)]"
              aria-label="Next period"
            >
              <ChevronRight className="w-4 h-4" strokeWidth={1.5} />
            </button>
          </div>

          <h2 className="text-[17px] font-medium text-[var(--mira-text)] ml-1 tabular-nums">
            {periodTitle}
          </h2>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div
            className="inline-flex items-center p-1 rounded-[12px] bg-[var(--mira-surface-muted)] border border-[var(--mira-border)]"
            role="group"
            aria-label="Calendar view mode"
          >
            {(
              [
                { id: 'day', label: 'Day' },
                { id: 'week', label: 'Week' },
                { id: 'month', label: 'Month' },
                { id: 'year', label: 'Year' },
              ] as const
            ).map((mode) => (
              <button
                key={mode.id}
                type="button"
                onClick={() => setViewMode(mode.id)}
                className={`px-3 py-1.5 rounded-[9px] text-[12px] font-medium transition-colors whitespace-nowrap ${
                  viewMode === mode.id
                    ? 'bg-[var(--mira-surface)] text-[var(--mira-text)] shadow-xs'
                    : 'text-[var(--mira-text-muted)] hover:text-[var(--mira-text)]'
                }`}
              >
                {mode.label}
              </button>
            ))}
          </div>
        </div>
      </section>

      {/* Main Calendar Grid: Left Mini-Month + Doctor Filter, Right Active Calendar View */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4 items-start">
        {/* Left Sidebar inside Calendar (like Google Calendar mini-month + calendars) */}
        <aside className="xl:col-span-3 space-y-4">
          <div className="bg-[var(--mira-surface)] rounded-[20px] border border-[var(--mira-border)] p-4">
            <div className="flex items-center justify-between mb-3">
              <span className="text-[13px] font-medium text-[var(--mira-text)]">
                {MONTH_NAMES[monthIndex]} {year}
              </span>
              <div className="flex items-center gap-1">
                <button
                  type="button"
                  onClick={() => {
                    const prev = new Date(Date.UTC(year, monthIndex - 1, 1));
                    setSelectedDateIso(
                      toIsoDate(prev.getUTCFullYear(), prev.getUTCMonth(), 1)
                    );
                  }}
                  className="w-6 h-6 rounded-full hover:bg-[var(--mira-surface-muted)] flex items-center justify-center text-[var(--mira-text-muted)]"
                  aria-label="Previous month"
                >
                  <ChevronLeft className="w-3.5 h-3.5" strokeWidth={1.5} />
                </button>
                <button
                  type="button"
                  onClick={() => {
                    const next = new Date(Date.UTC(year, monthIndex + 1, 1));
                    setSelectedDateIso(
                      toIsoDate(next.getUTCFullYear(), next.getUTCMonth(), 1)
                    );
                  }}
                  className="w-6 h-6 rounded-full hover:bg-[var(--mira-surface-muted)] flex items-center justify-center text-[var(--mira-text-muted)]"
                  aria-label="Next month"
                >
                  <ChevronRight className="w-3.5 h-3.5" strokeWidth={1.5} />
                </button>
              </div>
            </div>

            <div className="grid grid-cols-7 gap-y-1 text-center text-[11px] text-[var(--mira-text-muted)] mb-1">
              {WEEKDAY_INITIALS.map((d, idx) => (
                <span key={idx}>{d}</span>
              ))}
            </div>

            <div className="grid grid-cols-7 gap-y-1 text-center">
              {monthMatrix.map((cell) => {
                const isSelected = cell.dateIso === selectedDateIso;
                const isToday = cell.dateIso === TODAY_ISO;
                const hasSlots = visibleSlots.some((s) => s.dateIso === cell.dateIso);

                return (
                  <button
                    key={cell.dateIso}
                    type="button"
                    onClick={() => {
                      setSelectedDateIso(cell.dateIso);
                      if (viewMode === 'year') setViewMode('day');
                    }}
                    className={`relative h-7 w-7 mx-auto rounded-full text-[12px] tabular-nums flex items-center justify-center transition-colors ${
                      isSelected
                        ? 'bg-[var(--mira-accent)] text-[var(--mira-accent-fg)] font-medium'
                        : isToday
                          ? 'bg-[var(--mira-accent-tint)] text-[var(--mira-accent)] font-semibold'
                          : cell.inCurrentMonth
                            ? 'text-[var(--mira-text)] hover:bg-[var(--mira-surface-muted)]'
                            : 'text-[var(--mira-text-muted)]/50 hover:bg-[var(--mira-surface-muted)]'
                    }`}
                  >
                    {cell.dayNumber}
                    {hasSlots && !isSelected && (
                      <span
                        className="absolute bottom-0.5 w-1 h-1 rounded-full bg-[var(--mira-accent)]"
                        aria-hidden="true"
                      />
                    )}
                  </button>
                );
              })}
            </div>
          </div>

          {/* Selected Slot Quick Inspector (positioned right below mini-calendar so it stays visible above the fold) */}
          {activeSlot && (
            <div
              className="bg-[var(--mira-surface)] rounded-[20px] border border-[var(--mira-accent-border)] p-4 space-y-2.5 shadow-[0_2px_10px_rgba(var(--mira-accent-rgb),0.08)]"
              role="region"
              aria-label="Selected timing slot"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="text-[12px] font-medium text-[var(--mira-text-muted)]">
                  Selected timing slot
                </span>
                <div className="flex items-center gap-1.5">
                  {activeSlot.status !== 'open' && (
                    <span
                      className={`text-[10.5px] font-medium px-2 py-0.5 rounded-full ${
                        activeSlot.status === 'verified'
                          ? 'bg-[var(--mira-accent-tint)] text-[var(--mira-accent)]'
                          : activeSlot.status === 'recovered'
                            ? 'bg-[var(--mira-warning-tint)] text-[var(--mira-warning)]'
                            : activeSlot.status === 'failed'
                              ? 'bg-[var(--mira-danger-tint)] text-[var(--mira-danger)]'
                              : 'bg-[var(--mira-surface-muted)] text-[var(--mira-text-muted)]'
                      }`}
                    >
                      {STATUS_LABELS[activeSlot.status]}
                    </span>
                  )}
                  <button
                    type="button"
                    onClick={() => setActiveSlotId(null)}
                    className="w-6 h-6 rounded-full hover:bg-[var(--mira-surface-muted)] flex items-center justify-center text-[var(--mira-text-muted)]"
                    aria-label="Close slot inspector"
                  >
                    <X className="w-3.5 h-3.5" strokeWidth={1.5} />
                  </button>
                </div>
              </div>
              <div
                className={`text-[15px] font-medium text-[var(--mira-text)] ${
                  activeSlot.patientNameIsUrdu ? 'font-urdu leading-[2.0] text-right' : ''
                }`}
                dir={activeSlot.patientNameIsUrdu ? 'rtl' : 'ltr'}
              >
                {activeSlot.patientName}
              </div>
              <div className="text-[12px] text-[var(--mira-text-muted)] tabular-nums">
                {activeSlot.dateIso} · {activeSlot.startTimeLabel} ({activeSlot.durationMin}m)
              </div>
              <div className="text-[12px] text-[var(--mira-text)]">
                {activeSlot.doctor} — {activeSlot.intent}
              </div>
              <div className="pt-1 flex flex-wrap items-center gap-2">
                {activeSlot.status !== 'open' && (
                  <button
                    type="button"
                    onClick={() => openEditModal(activeSlot)}
                    className={`inline-flex items-center justify-center gap-1.5 h-8 px-3 rounded-full text-[12px] font-medium whitespace-nowrap transition-colors ${
                      activeSlot.callId
                        ? 'shrink-0 border border-[var(--mira-border)] bg-[var(--mira-shell)] hover:bg-[var(--mira-surface-muted)] text-[var(--mira-text)]'
                        : 'flex-1 bg-[var(--mira-accent)] hover:bg-[var(--mira-accent-hover)] text-[var(--mira-accent-fg)]'
                    }`}
                  >
                    <Pencil className="w-3.5 h-3.5 shrink-0" strokeWidth={1.5} />
                    <span>Edit slot</span>
                  </button>
                )}
                {activeSlot.callId && (
                  <button
                    type="button"
                    onClick={() => onInspectCall(activeSlot.callId!)}
                    className="flex-1 min-w-fit inline-flex items-center justify-center gap-1.5 h-8 px-3 rounded-full bg-[var(--mira-accent)] hover:bg-[var(--mira-accent-hover)] text-[var(--mira-accent-fg)] text-[12px] font-medium whitespace-nowrap transition-colors"
                  >
                    <span>Inspect {activeSlot.callId}</span>
                    <ExternalLink className="w-3.5 h-3.5 shrink-0" strokeWidth={1.5} />
                  </button>
                )}
              </div>
            </div>
          )}

          {/* Clinic Doctor Filter */}
          <div className="bg-[var(--mira-surface)] rounded-[20px] border border-[var(--mira-border)] p-4">
            <div className="text-[13px] font-medium text-[var(--mira-text)] mb-2.5">
              Clinic schedules
            </div>
            <div className="space-y-1">
              <button
                type="button"
                onClick={() => setSelectedDoctorFilter('all')}
                className={`w-full text-left px-3 py-1.5 rounded-[10px] text-[12px] font-medium transition-colors ${
                  selectedDoctorFilter === 'all'
                    ? 'bg-[var(--mira-accent-tint)] text-[var(--mira-accent)]'
                    : 'text-[var(--mira-text-muted)] hover:bg-[var(--mira-surface-muted)] hover:text-[var(--mira-text)]'
                }`}
              >
                All clinic doctors
              </button>
              {CLINIC_DOCTORS.map((doc) => {
                const shortName = stripDoctorSpecialty(doc);
                const active = selectedDoctorFilter === shortName;
                return (
                  <button
                    key={doc}
                    type="button"
                    onClick={() => setSelectedDoctorFilter(shortName)}
                    className={`w-full text-left px-3 py-1.5 rounded-[10px] text-[12px] transition-colors truncate ${
                      active
                        ? 'bg-[var(--mira-accent-tint)] text-[var(--mira-accent)] font-medium'
                        : 'text-[var(--mira-text-muted)] hover:bg-[var(--mira-surface-muted)] hover:text-[var(--mira-text)]'
                    }`}
                  >
                    {doc}
                  </button>
                );
              })}
            </div>
          </div>
        </aside>

        {/* Main Calendar Canvas: Day / Week Timing Slots, Month Grid, or Google Calendar 12-Month Year Grid */}
        <section
          className="xl:col-span-9 bg-[var(--mira-surface)] rounded-[20px] border border-[var(--mira-border)] p-4 sm:p-5 overflow-hidden"
          aria-label="Clinic timing slots calendar"
        >
          {/* YEAR VIEW (12-month grid modeled directly on Google Calendar reference) */}
          {viewMode === 'year' && (
            <div>
              <div className="flex items-center justify-between mb-4">
                <p className="text-[13px] text-[var(--mira-text-muted)]">
                  Click any date in {year} to inspect its hourly timing slots and verification trace
                </p>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
                {MONTH_NAMES.map((mName, mIdx) => {
                  const cells = buildMonthMatrix(year, mIdx);
                  return (
                    <div
                      key={mName}
                      className="rounded-[14px] border border-[var(--mira-border)] bg-[var(--mira-shell)]/60 p-3"
                    >
                      <button
                        type="button"
                        onClick={() => {
                          setSelectedDateIso(toIsoDate(year, mIdx, 1));
                          setViewMode('month');
                        }}
                        className="text-[13px] font-medium text-[var(--mira-text)] hover:text-[var(--mira-accent)] mb-2 block"
                      >
                        {mName}
                      </button>
                      <div className="grid grid-cols-7 gap-y-1 text-center text-[10px] text-[var(--mira-text-muted)] mb-1">
                        {WEEKDAY_INITIALS.map((d, i) => (
                          <span key={i}>{d}</span>
                        ))}
                      </div>
                      <div className="grid grid-cols-7 gap-y-0.5 text-center">
                        {cells.map((c) => {
                          const isToday = c.dateIso === TODAY_ISO;
                          const isSelected = c.dateIso === selectedDateIso;
                          const hasSlot = visibleSlots.some(
                            (s) => s.dateIso === c.dateIso
                          );
                          return (
                            <button
                              key={c.dateIso}
                              type="button"
                              onClick={() => {
                                setSelectedDateIso(c.dateIso);
                                setViewMode('day');
                              }}
                              className={`relative h-6 w-6 mx-auto rounded-full text-[11px] tabular-nums flex items-center justify-center transition-colors ${
                                isToday
                                  ? 'bg-[var(--mira-accent)] text-[var(--mira-accent-fg)] font-semibold'
                                  : isSelected
                                    ? 'bg-[var(--mira-accent-tint)] text-[var(--mira-accent)] font-medium'
                                    : c.inCurrentMonth
                                      ? 'text-[var(--mira-text)] hover:bg-[var(--mira-surface)]'
                                      : 'text-[var(--mira-text-muted)]/40'
                              }`}
                            >
                              {c.dayNumber}
                              {hasSlot && !isToday && (
                                <span
                                  className="absolute bottom-0.5 w-1 h-1 rounded-full bg-[var(--mira-accent)]"
                                  aria-hidden="true"
                                />
                              )}
                            </button>
                          );
                        })}
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          {/* MONTH VIEW */}
          {viewMode === 'month' && (
            <div>
              <div className="grid grid-cols-7 border-b border-[var(--mira-border)] pb-2 mb-2 text-center text-[12px] font-medium text-[var(--mira-text-muted)]">
                {WEEKDAY_SHORT.map((d) => (
                  <div key={d}>{d}</div>
                ))}
              </div>
              <div className="grid grid-cols-7 gap-1.5">
                {monthMatrix.map((cell) => {
                  const daySlots = visibleSlots.filter(
                    (s) => s.dateIso === cell.dateIso
                  );
                  const isToday = cell.dateIso === TODAY_ISO;
                  const isSelected = cell.dateIso === selectedDateIso;
                  return (
                    <div
                      key={cell.dateIso}
                      onClick={() => {
                        setSelectedDateIso(cell.dateIso);
                      }}
                      className={`min-h-[96px] rounded-[12px] border p-1.5 transition-colors cursor-pointer ${
                        isSelected
                          ? 'border-[var(--mira-accent)] bg-[var(--mira-accent-tint)]/20'
                          : cell.inCurrentMonth
                            ? 'border-[var(--mira-border)] bg-[var(--mira-surface)] hover:bg-[var(--mira-shell)]'
                            : 'border-[var(--mira-border)]/60 bg-[var(--mira-shell)]/50'
                      }`}
                    >
                      <div className="flex items-center justify-between mb-1">
                        <span
                          className={`w-6 h-6 rounded-full text-[11px] tabular-nums flex items-center justify-center ${
                            isToday
                              ? 'bg-[var(--mira-accent)] text-[var(--mira-accent-fg)] font-semibold'
                              : cell.inCurrentMonth
                                ? 'text-[var(--mira-text)] font-medium'
                                : 'text-[var(--mira-text-muted)]/60'
                          }`}
                        >
                          {cell.dayNumber}
                        </span>
                        <button
                          type="button"
                          onClick={(e) => {
                            e.stopPropagation();
                            setSelectedDateIso(cell.dateIso);
                            setViewMode('day');
                          }}
                          className="text-[10px] text-[var(--mira-text-muted)] hover:text-[var(--mira-accent)]"
                        >
                          Slots
                        </button>
                      </div>
                      <div className="space-y-1">
                        {daySlots.slice(0, 2).map((s) => renderSlotChip(s, true))}
                        {daySlots.length > 2 && (
                          <div className="text-[10px] text-[var(--mira-text-muted)] pl-1 tabular-nums">
                            +{daySlots.length - 2} more
                          </div>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          {/* WEEK TIMING SLOTS VIEW */}
          {viewMode === 'week' && (
            <div className="overflow-x-auto">
              <div className="min-w-[660px]">
                {/* Day headers */}
                <div className="grid grid-cols-[76px_repeat(7,minmax(0,1fr))] border-b border-[var(--mira-border)] pb-2.5 mb-2">
                  <div className="text-[10px] font-medium text-[var(--mira-text-muted)] flex items-end justify-end pr-2.5 pl-1 pb-1 whitespace-nowrap">
                    PKT (UTC+5)
                  </div>
                  {weekDateIsos.map((dIso, idx) => {
                    const parsed = parseIsoDate(dIso);
                    const isToday = dIso === TODAY_ISO;
                    const isSelected = dIso === selectedDateIso;
                    return (
                      <button
                        key={dIso}
                        type="button"
                        onClick={() => setSelectedDateIso(dIso)}
                        className={`flex flex-col items-center py-1 rounded-[12px] transition-colors ${
                          isSelected ? 'bg-[var(--mira-surface-muted)]' : 'hover:bg-[var(--mira-shell)]'
                        }`}
                      >
                        <span className="text-[11px] text-[var(--mira-text-muted)]">
                          {WEEKDAY_SHORT[idx]}
                        </span>
                        <span
                          className={`mt-1 w-7 h-7 rounded-full text-[13px] tabular-nums flex items-center justify-center ${
                            isToday
                              ? 'bg-[var(--mira-accent)] text-[var(--mira-accent-fg)] font-semibold'
                              : isSelected
                                ? 'bg-[var(--mira-text)] text-[var(--mira-surface)] font-medium'
                                : 'text-[var(--mira-text)] font-medium'
                          }`}
                        >
                          {parsed.day}
                        </span>
                      </button>
                    );
                  })}
                </div>

                {/* Hourly timing slot rows */}
                <div className="divide-y divide-[var(--mira-border)]">
                  {CLINIC_HOURS.map((hour) => (
                    <div
                      key={hour}
                      className="grid grid-cols-[76px_repeat(7,minmax(0,1fr))] min-h-[68px]"
                    >
                      <div className="pr-2.5 pt-2 text-[11px] text-[var(--mira-text-muted)] tabular-nums text-right">
                        {formatHour24(hour)}
                      </div>
                      {weekDateIsos.map((dIso) => {
                        const cellSlots = visibleSlots.filter(
                          (s) => s.dateIso === dIso && Math.floor(s.startHour) === hour
                        );
                        return (
                          <div
                            key={`${dIso}-${hour}`}
                            className="border-l border-[var(--mira-border)] p-1 flex flex-col gap-1 group"
                          >
                            {cellSlots.length > 0 ? (
                              cellSlots.map((s) => renderSlotChip(s, true))
                            ) : (
                              <button
                                type="button"
                                onClick={() => openBookModal(dIso, hour)}
                                className="w-full h-full min-h-[52px] rounded-[8px] border border-transparent group-hover:border-dashed group-hover:border-[var(--mira-border-subtle)] group-hover:bg-[var(--mira-shell)] text-transparent group-hover:text-[var(--mira-text-muted)] text-[11px] flex items-center justify-center transition-colors"
                                aria-label={`Book ${formatHour24(hour)} on ${dIso}`}
                              >
                                + Slot
                              </button>
                            )}
                          </div>
                        );
                      })}
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}

          {/* DAY TIMING SLOTS VIEW */}
          {viewMode === 'day' && (
            <div>
              <div className="flex items-center justify-between pb-3 mb-3 border-b border-[var(--mira-border)]">
                <div className="flex items-center gap-2 text-[13px] text-[var(--mira-text-muted)]">
                  <Clock className="w-4 h-4 text-[var(--mira-accent)]" strokeWidth={1.5} />
                  <span>Hourly clinic timing slots · {selectedDateIso}</span>
                </div>
                <span className="text-[12px] text-[var(--mira-text-muted)] tabular-nums">
                  {visibleSlots.filter((s) => s.dateIso === selectedDateIso).length}{' '}
                  scheduled slots
                </span>
              </div>

              <div className="divide-y divide-[var(--mira-border)]">
                {CLINIC_HOURS.map((hour) => {
                  const hourSlots = visibleSlots.filter(
                    (s) => s.dateIso === selectedDateIso && Math.floor(s.startHour) === hour
                  );
                  return (
                    <div
                      key={hour}
                      className="grid grid-cols-[84px_1fr] gap-3 py-2.5 items-stretch"
                    >
                      <div className="text-[12px] text-[var(--mira-text-muted)] tabular-nums pt-2 text-right pr-2">
                        {formatHour24(hour)}
                      </div>
                      <div className="space-y-2">
                        {hourSlots.length > 0 ? (
                          hourSlots.map((s) => renderSlotChip(s, false))
                        ) : (
                          <button
                            type="button"
                            onClick={() => openBookModal(selectedDateIso, hour)}
                            className="w-full text-left px-3 py-2.5 rounded-[10px] border border-dashed border-[var(--mira-border)] hover:border-[var(--mira-accent)] hover:bg-[var(--mira-shell)] text-[12px] text-[var(--mira-text-muted)] flex items-center justify-between transition-colors"
                          >
                            <span>Open clinic timing slot ({formatHour24(hour)})</span>
                            <span className="font-medium text-[var(--mira-accent)]">+ Book</span>
                          </button>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          {/* Slot Status Legend */}
          <div className="mt-4 pt-3.5 border-t border-[var(--mira-border)] flex flex-wrap items-center gap-4 text-[12px] text-[var(--mira-text-muted)]">
            <span className="inline-flex items-center gap-1.5">
              <span className="w-3 h-3 rounded-[4px] bg-[var(--mira-accent-tint)] border border-[var(--mira-accent)]" />
              <span>Verified booking</span>
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="w-3 h-3 rounded-[4px] bg-[var(--mira-warning-tint)] border border-[var(--mira-warning-border)]" />
              <span>Recovered slot</span>
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="w-3 h-3 rounded-[4px] bg-[var(--mira-danger-tint)] border border-[var(--mira-danger-border)]" />
              <span>Failed / held</span>
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="w-3 h-3 rounded-[4px] hatch-pending border border-[var(--mira-border-subtle)]" />
              <span>Open timing slot</span>
            </span>
          </div>
        </section>
      </div>

      {/* Book or Edit Timing Slot Modal */}
      {isBookOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-[var(--mira-text)]/25 backdrop-blur-[2px]"
          role="dialog"
          aria-modal="true"
          aria-label={editingSlot ? 'Edit booked clinic timing slot' : 'Book verified clinic timing slot'}
          onClick={() => setIsBookOpen(false)}
        >
          <div
            className="w-full max-w-[460px] rounded-[20px] border border-[var(--mira-border)] bg-[var(--mira-surface)] p-5 shadow-xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-start justify-between gap-3 mb-4">
              <div>
                <h3 className="text-[16px] font-medium text-[var(--mira-text)]">
                  {editingSlot ? 'Edit booked slot' : 'Book verified clinic slot'}
                </h3>
                {editingSlot && (
                  <p className="text-[12px] text-[var(--mira-text-muted)] mt-0.5 tabular-nums">
                    {editingSlot.id}
                    {editingSlot.callId ? ` · Linked to ${editingSlot.callId}` : ''}
                  </p>
                )}
              </div>
              <button
                type="button"
                onClick={() => setIsBookOpen(false)}
                className="w-7 h-7 rounded-full hover:bg-[var(--mira-surface-muted)] flex items-center justify-center text-[var(--mira-text-muted)]"
                aria-label="Close slot dialog"
              >
                <X className="w-4 h-4" strokeWidth={1.5} />
              </button>
            </div>

            <form onSubmit={handleBookSubmit} className="space-y-3.5">
              <div className="grid grid-cols-3 gap-2.5">
                <div className="col-span-3 sm:col-span-1">
                  <label
                    htmlFor="book-date"
                    className="block text-[12px] font-medium text-[var(--mira-text-muted)] mb-1"
                  >
                    Date
                  </label>
                  <input
                    id="book-date"
                    type="date"
                    value={bookDateIso}
                    onChange={(e) => setBookDateIso(e.target.value)}
                    className="w-full h-9 px-2.5 rounded-[10px] border border-[var(--mira-border)] bg-[var(--mira-shell)] text-[13px] text-[var(--mira-text)]"
                  />
                </div>
                <div>
                  <label
                    htmlFor="book-hour"
                    className="block text-[12px] font-medium text-[var(--mira-text-muted)] mb-1"
                  >
                    Timing slot
                  </label>
                  <select
                    id="book-hour"
                    value={bookHour}
                    onChange={(e) => setBookHour(Number(e.target.value))}
                    className="w-full h-9 px-2.5 rounded-[10px] border border-[var(--mira-border)] bg-[var(--mira-shell)] text-[13px] text-[var(--mira-text)]"
                  >
                    {availableHours.map((h) => (
                      <option key={h} value={h}>
                        {formatHour24(h)}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label
                    htmlFor="book-duration"
                    className="block text-[12px] font-medium text-[var(--mira-text-muted)] mb-1"
                  >
                    Duration
                  </label>
                  <select
                    id="book-duration"
                    value={bookDurationMin}
                    onChange={(e) => setBookDurationMin(Number(e.target.value))}
                    className="w-full h-9 px-2.5 rounded-[10px] border border-[var(--mira-border)] bg-[var(--mira-shell)] text-[13px] text-[var(--mira-text)]"
                  >
                    {DURATION_OPTIONS.map((mins) => (
                      <option key={mins} value={mins}>
                        {mins} min
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div>
                <label
                  htmlFor="book-doctor"
                  className="block text-[12px] font-medium text-[var(--mira-text-muted)] mb-1"
                >
                  Clinic doctor
                </label>
                <select
                  id="book-doctor"
                  value={bookDoctor}
                  onChange={(e) => setBookDoctor(e.target.value)}
                  className="w-full h-9 px-3 rounded-[10px] border border-[var(--mira-border)] bg-[var(--mira-shell)] text-[13px] text-[var(--mira-text)]"
                >
                  {availableDoctors.map((doc) => (
                    <option key={doc} value={doc}>
                      {doc}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label
                  htmlFor="book-patient"
                  className="block text-[12px] font-medium text-[var(--mira-text-muted)] mb-1"
                >
                  Patient name (English or Urdu)
                </label>
                <input
                  id="book-patient"
                  type="text"
                  value={bookPatient}
                  onChange={(e) => {
                    setBookPatient(e.target.value);
                    if (bookError) setBookError(null);
                  }}
                  placeholder="e.g. Amna Tariq or آمنہ طارق"
                  className="w-full h-9 px-3 rounded-[10px] border border-[var(--mira-border)] bg-[var(--mira-shell)] text-[13px] text-[var(--mira-text)] focus:bg-[var(--mira-surface)]"
                />
              </div>

              <div>
                <label
                  htmlFor="book-intent"
                  className="block text-[12px] font-medium text-[var(--mira-text-muted)] mb-1"
                >
                  Appointment reason
                </label>
                <input
                  id="book-intent"
                  type="text"
                  value={bookIntent}
                  onChange={(e) => setBookIntent(e.target.value)}
                  className="w-full h-9 px-3 rounded-[10px] border border-[var(--mira-border)] bg-[var(--mira-shell)] text-[13px] text-[var(--mira-text)] focus:bg-[var(--mira-surface)]"
                />
              </div>

              {editingSlot && (
                <div>
                  <span className="block text-[12px] font-medium text-[var(--mira-text-muted)] mb-1.5">
                    Slot verification status
                  </span>
                  <div
                    className="grid grid-cols-3 gap-1.5 p-1 rounded-[12px] bg-[var(--mira-surface-muted)] border border-[var(--mira-border)]"
                    role="group"
                    aria-label="Slot verification status"
                  >
                    {(['verified', 'recovered', 'failed'] as const).map((statusOption) => {
                      const selected = bookStatus === statusOption;
                      return (
                        <button
                          key={statusOption}
                          type="button"
                          onClick={() => setBookStatus(statusOption)}
                          aria-pressed={selected}
                          className={`h-8 rounded-[9px] text-[12px] font-medium transition-colors ${
                            selected
                              ? 'bg-[var(--mira-surface)] text-[var(--mira-text)] shadow-xs border border-[var(--mira-border)]'
                              : 'text-[var(--mira-text-muted)] hover:text-[var(--mira-text)]'
                          }`}
                        >
                          {STATUS_LABELS[statusOption]}
                        </button>
                      );
                    })}
                  </div>
                </div>
              )}

              {bookError && (
                <p className="text-[12px] text-[var(--mira-danger)]" role="alert">
                  {bookError}
                </p>
              )}

              <div className="pt-2 flex items-center justify-between gap-2">
                {editingSlot ? (
                  <button
                    type="button"
                    onClick={handleReleaseEditingSlot}
                    className="inline-flex items-center gap-1.5 h-9 px-3.5 rounded-full border border-[var(--mira-danger-border)] bg-[var(--mira-danger-tint)]/60 hover:bg-[var(--mira-danger-tint)] text-[12px] font-medium text-[var(--mira-danger)] transition-colors"
                  >
                    <Trash2 className="w-3.5 h-3.5" strokeWidth={1.5} />
                    <span>Release slot</span>
                  </button>
                ) : (
                  <span />
                )}

                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => setIsBookOpen(false)}
                    className="h-9 px-4 rounded-full border border-[var(--mira-border)] bg-[var(--mira-surface)] hover:bg-[var(--mira-surface-muted)] text-[13px] font-medium text-[var(--mira-text)]"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    className="h-9 px-4 rounded-full bg-[var(--mira-accent)] hover:bg-[var(--mira-accent-hover)] text-[var(--mira-accent-fg)] text-[13px] font-medium"
                  >
                    {editingSlot ? 'Save changes' : 'Verify & save slot'}
                  </button>
                </div>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
