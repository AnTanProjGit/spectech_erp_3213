import { useEffect, useRef, useState } from 'react';
import { fastApiClient } from '../services/apiClient';

export function ShiftMeterOcr({ equipmentId, shiftDate, onUse }: {
  equipmentId: string;
  shiftDate: string;
  onUse: (target: 'start' | 'stop', value: number, id: string) => void;
}) {
  const [target, setTarget] = useState<'start' | 'stop'>('stop');
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [candidate, setCandidate] = useState<{ value: number; confidence: number; id: string; savedAt: string | null } | null>(null);
  const [manual, setManual] = useState(false);
  const request = useRef(0);
  useEffect(() => () => { request.current += 1; }, []);

  const recognize = async () => {
    setCandidate(null);
    setManual(false);
    if (!file || file.size > 8 * 1024 * 1024) {
      setManual(true);
      return;
    }
    const id = ++request.current;
    setBusy(true);
    try {
      const image = await new Promise<string>((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(String(reader.result));
        reader.onerror = reject;
        reader.readAsDataURL(file);
      });
      const result = await fastApiClient.ocrShift(image, target, equipmentId, shiftDate);
      if (request.current !== id) return;
      const data = result.extractedData;
      const value = target === 'start' ? data?.detectedStartHours : data?.detectedEndHours;
      if (data && value != null && result.readingId) {
        setCandidate({ value, confidence: data.hourMeterPhotoConfidence, id: result.readingId, savedAt: result.savedAt });
      }
      else setManual(true);
    } catch {
      if (request.current === id) setManual(true);
    } finally {
      if (request.current === id) setBusy(false);
    }
  };

  return (
    <fieldset className="space-y-2 rounded-lg border border-slate-700 p-3">
      <legend className="px-1 text-slate-200">OCR счётчика моточасов</legend>
      <div className="flex flex-wrap items-center gap-2">
        <select aria-label="Показание на фото" disabled={busy} value={target} className="bg-slate-800 p-1"
          onChange={e => { setTarget(e.target.value === 'start' ? 'start' : 'stop'); setCandidate(null); setManual(false); }}>
          <option value="start">Старт смены</option>
          <option value="stop">Стоп смены</option>
        </select>
        <input aria-label="Фото счётчика" type="file" accept="image/jpeg,image/png" disabled={busy}
          onChange={e => { setFile(e.target.files?.[0] ?? null); setCandidate(null); setManual(false); }} />
        <button type="button" disabled={busy} onClick={recognize} className="rounded bg-amber-500/20 px-3 py-1 text-amber-300">
          {busy ? 'Распознаём…' : 'Распознать'}
        </button>
      </div>
      {manual && <p role="status" className="text-slate-400">Продолжите ручной ввод. Для OCR нужен крупный план цифр в JPEG или PNG до 8 МБ и активная модель.</p>}
      {candidate && <div role="status" className="flex flex-wrap items-center gap-2">
        <span>Распознано {candidate.value} ч ({Math.round(candidate.confidence * 100)}%). Сверьте с фото.</span>
        {candidate.savedAt && <time dateTime={candidate.savedAt}>Записано {new Date(candidate.savedAt).toLocaleString('ru-RU')}</time>}
        <button type="button" className="rounded bg-emerald-800 px-2 py-1"
          onClick={() => { onUse(target, candidate.value, candidate.id); setCandidate(null); }}>Подставить</button>
      </div>}
    </fieldset>
  );
}
