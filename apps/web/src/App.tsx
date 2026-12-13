import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import type { ClinicTimeSlot, DateRangeSelection } from './types/mira';
import type { CallRecord, LiveSession } from './types/mira';
import { CLINIC_TIME_SLOTS, TODAY_ISO } from './data/calendarData';
import { CALL_RECORDS, INITIAL_LIVE_SESSIONS } from './data/miraData';
import type { SlotEditInput } from './utils/calendarLogic';
import { getPresetRange } from './utils/dateRangeLogic';
import { DashboardV1 } from './components/DashboardV1';
import {
  DashboardApiError,
  createDashboardSlot,
  fetchDashboardState,
  releaseDashboardSlot,
  updateDashboardSlot,
} from './services/miraApi';
import { mergeCallRecords } from './utils/miraLogic';

export default function App() {
  const [clinicSlots, setClinicSlots] = useState<ClinicTimeSlot[]>([]);
  const [liveCalls, setLiveCalls] = useState<CallRecord[]>([]);
  const [liveSessions, setLiveSessions] = useState<LiveSession[]>([]);
  const [selectedCallId, setSelectedCallId] = useState<string>('CALL-8492');
  const [selectedCalendarDate, setSelectedCalendarDate] = useState<string>(TODAY_ISO);
  const [isCommandOpen, setIsCommandOpen] = useState<boolean>(false);
  const refreshErrorReported = useRef(false);
  const hasLiveState = useRef(false);
  const knownLiveCallIds = useRef(new Set<string>());
  const calls = useMemo(() => mergeCallRecords(CALL_RECORDS, liveCalls), [liveCalls]);

  const [dateSelection, setDateSelection] = useState<DateRangeSelection>(() => {
    const initial = getPresetRange('7d', TODAY_ISO);
    return {
      preset: '7d',
      startIso: initial.startIso,
      endIso: initial.endIso,
      compareEnabled: true,
    };
  });

  useEffect(() => {
    document.documentElement.classList.remove('dark');
  }, []);

  useEffect(() => {
    const newCalls = liveCalls.filter((call) => !knownLiveCallIds.current.has(call.id));
    knownLiveCallIds.current = new Set(liveCalls.map((call) => call.id));
    if (newCalls.length === 0) return;

    const selectedCall = calls.find((call) => call.id === selectedCallId);
    if (selectedCall?.source === 'live') return;

    const newestCall = newCalls.reduce((latest, candidate) =>
      candidate.sortTimestamp > latest.sortTimestamp ? candidate : latest
    );
    setSelectedCallId(newestCall.id);
  }, [calls, liveCalls, selectedCallId]);

  useEffect(() => {
    let active = true;
    let refreshInFlight = false;

    const refresh = async () => {
      if (refreshInFlight) return;
      refreshInFlight = true;
      try {
        const state = await fetchDashboardState();
        if (!active) return;
        setLiveCalls(state.calls.map((call) => ({ ...call, source: 'live' })));
        setLiveSessions(
          state.liveSessions.map((session) => ({ ...session, source: 'live' }))
        );
        setClinicSlots(state.clinicSlots);
        hasLiveState.current = true;
        refreshErrorReported.current = false;
      } catch (error) {
        const backendUnavailable =
          error instanceof TypeError ||
          (error instanceof DashboardApiError &&
            error.status === 502 &&
            error.responseBody.length === 0);
        if (!refreshErrorReported.current) {
          console.error('Unable to load live MIRA dashboard state.', error);
          refreshErrorReported.current = true;
        }
        if (backendUnavailable && !hasLiveState.current && active) {
          setLiveSessions(
            INITIAL_LIVE_SESSIONS.map((session) => ({ ...session, source: 'demo' }))
          );
          setClinicSlots(CLINIC_TIME_SLOTS);
        }
      } finally {
        refreshInFlight = false;
      }
    };

    void refresh();
    const intervalId = window.setInterval(() => void refresh(), 2500);
    return () => {
      active = false;
      window.clearInterval(intervalId);
    };
  }, []);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setIsCommandOpen((prev) => !prev);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, []);

  const handleAddSlot = useCallback(async (newSlot: ClinicTimeSlot) => {
    const savedSlot = await createDashboardSlot(newSlot);
    setClinicSlots((previous) => [
      ...previous.filter((slot) => slot.id !== savedSlot.id),
      savedSlot,
    ]);
    return savedSlot;
  }, []);

  const handleUpdateSlot = useCallback(
    async (slotId: string, patch: SlotEditInput) => {
      const savedSlot = await updateDashboardSlot(slotId, patch);
      setClinicSlots((previous) =>
        previous.map((slot) => (slot.id === slotId ? savedSlot : slot))
      );
      return savedSlot;
    },
    []
  );

  const handleReleaseSlot = useCallback(async (slotId: string) => {
    const savedSlot = await releaseDashboardSlot(slotId);
    setClinicSlots((previous) =>
      previous.map((slot) => (slot.id === slotId ? savedSlot : slot))
    );
    return savedSlot;
  }, []);

  return (
    <DashboardV1
      calls={calls}
      liveSessions={liveSessions}
      clinicSlots={clinicSlots}
      onAddSlot={handleAddSlot}
      onUpdateSlot={handleUpdateSlot}
      onReleaseSlot={handleReleaseSlot}
      selectedCallId={selectedCallId}
      onSelectCallId={setSelectedCallId}
      dateSelection={dateSelection}
      onDateSelectionChange={setDateSelection}
      selectedCalendarDate={selectedCalendarDate}
      onSelectedCalendarDateChange={setSelectedCalendarDate}
      isCommandOpen={isCommandOpen}
      onOpenCommandChange={setIsCommandOpen}
    />
  );
}
