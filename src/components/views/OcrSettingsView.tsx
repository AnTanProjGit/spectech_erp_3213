import { useEffect, useState } from 'react';
import { fastApiClient, type OcrSettings } from '../../services/apiClient';
import { OcrPhotoEditor } from './OcrPhotoEditor';

const storageTables = [
  ['Веса моделей', 'meta.meter_ocr_models'],
  ['Настройки OCR', 'meta.meter_ocr_config'],
  ['Фото и показания OCR', 'forms.meter_ocr_readings'],
  ['Таблица смен', 'forms.shift_reports'],
] as const;

export function OcrSettingsView({ onOpenTimesheets }: { onOpenTimesheets: () => void }) {
  const [config, setConfig] = useState<OcrSettings | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    fastApiClient.getOcrSettings().then(setConfig).catch(error => setNotice(error.message));
  }, []);

  const update = async (action: () => Promise<OcrSettings>, message: string) => {
    setBusy(true);
    setNotice('');
    try {
      setConfig(await action());
      setNotice(message);
    } catch (error) {
      setNotice(error instanceof Error ? error.message : 'Не удалось обновить настройки OCR');
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="space-y-3 rounded-xl border border-slate-800 bg-slate-900 p-4">
      <h2 className="text-lg font-semibold">OCR счётчика моточасов</h2>
      {config && <>
        <p className="text-sm text-slate-400">{config.engineAvailable ? 'Tesseract найден на сервере.' : 'Tesseract пока недоступен. Формы смен работают в ручном режиме.'}</p>
        <p className="text-sm text-slate-400">Хранилище — PostgreSQL. {config.savedAt ? 'Настройки сохранены ' + new Date(config.savedAt).toLocaleString('ru-RU') : 'Настройки ещё не сохранены.'}</p>
        <form className="flex flex-wrap items-end gap-3" onSubmit={event => {
          event.preventDefault();
          void update(() => fastApiClient.saveOcrSettings({ model: config.model, minConfidence: config.minConfidence }), 'Настройки сохранены');
        }}>
          <label className="grid gap-1">Модель
            <select className="rounded bg-slate-800 p-2" value={config.model ?? ''} disabled={busy}
              onChange={e => setConfig({ ...config, model: e.target.value || null })}>
              <option value="">Ручной режим</option>
              {config.models.map(model => <option key={model} value={model}>{model}</option>)}
            </select>
          </label>
          <label className="grid gap-1">Минимальная уверенность (0–1)
            <input className="w-28 rounded bg-slate-800 p-2" type="number" min="0" max="1" step="0.01"
              disabled={busy} value={config.minConfidence}
              onChange={e => setConfig({ ...config, minConfidence: e.target.valueAsNumber || 0 })} />
          </label>
          <button type="submit" disabled={busy} className="rounded bg-amber-500/20 px-3 py-2 text-amber-300">Сохранить настройки</button>
        </form>
        {config.models.length > 0 && <ul className="space-y-1 text-sm text-slate-300">
          {config.models.map(model => <li key={model}>
            <strong>{model}</strong>{config.model === model ? ' · выбрана' : ''}
            {config.modelUploadedAt[model] && <> · загружена {new Date(config.modelUploadedAt[model]).toLocaleString('ru-RU')}</>}
          </li>)}
        </ul>}
        <div className="flex flex-wrap items-end gap-3">
          <label className="grid gap-1">Файл весов Tesseract (.traineddata, до 64 МБ)
            <input type="file" accept=".traineddata" disabled={busy}
              onChange={e => setFile(e.target.files?.[0] ?? null)} />
          </label>
          <button type="button" disabled={busy || !file} className="rounded bg-slate-800 px-3 py-2"
            onClick={() => file && update(() => fastApiClient.uploadOcrModel(file), 'Веса загружены. Выберите модель и сохраните настройки.')}>Загрузить веса</button>
        </div>
      </>}
      {notice && <p role="status">{notice}</p>}
      <OcrPhotoEditor />
      <fieldset className="grid gap-3 rounded-lg border border-slate-700 p-3 sm:grid-cols-2">
        <legend className="px-1 font-medium text-slate-200">Адреса хранения в PostgreSQL</legend>
        <label className="grid gap-1 text-sm text-slate-300">База данных
          <input className="rounded bg-slate-950 px-2 py-1 font-mono" readOnly value={config?.database ?? '—'} />
        </label>
        {storageTables.map(([label, table]) => (
          <label key={table} className="grid gap-1 text-sm text-slate-300">{label}
            <input className="rounded bg-slate-950 px-2 py-1 font-mono" readOnly value={table} />
          </label>
        ))}
      </fieldset>
      <div className="rounded-lg border border-slate-700 bg-slate-950 p-3">
        <p className="font-medium text-slate-200">Журнал показаний OCR</p>
        <p className="mt-1 text-sm text-slate-400">Подтверждённые показания хранятся в PostgreSQL и отображаются в таблице смен вместе с моделью, уверенностью и временем сохранения.</p>
        <button type="button" onClick={onOpenTimesheets} className="mt-2 rounded bg-amber-500/20 px-3 py-2 text-amber-300">
          Открыть таблицу смен
        </button>
      </div>
    </section>
  );
}
