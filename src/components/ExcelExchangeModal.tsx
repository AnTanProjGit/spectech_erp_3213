import React, { useEffect, useState } from 'react';
import { Download, FileSpreadsheet, UploadCloud, X } from 'lucide-react';
import type { FleetBranch } from '../types';
import { fastApiClient, type ExcelImportResult } from '../services/apiClient';

const scopes = [
  { id: 'all', label: 'Парк, смены и заказы' },
  { id: 'fleet', label: 'Парк техники' },
  { id: 'shifts', label: 'Смены ЭСМ-7' },
  { id: 'orders', label: 'Заказы-наряды' },
] as const;

interface ExcelExchangeModalProps {
  isOpen: boolean;
  onClose: () => void;
  branches: FleetBranch[];
  activeBranch: FleetBranch | null;
  onImportData: (file: File, branchId: string) => Promise<ExcelImportResult>;
}

export function ExcelExchangeModal({ isOpen, onClose, branches, activeBranch, onImportData }: ExcelExchangeModalProps) {
  const [tab, setTab] = useState<'export' | 'import'>('export');
  const [scope, setScope] = useState<(typeof scopes)[number]['id']>('all');
  const [selection, setSelection] = useState('');
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [result, setResult] = useState<ExcelImportResult | null>(null);
  const branchId = activeBranch?.id || branches.find(branch => branch.id === selection)?.id || branches[0]?.id || '';

  useEffect(() => {
    if (isOpen) {
      setFile(null);
      setResult(null);
      setError('');
    }
  }, [isOpen]);

  if (!isOpen) return null;

  const chooseFile = (next: File | null) => {
    setError('');
    setResult(null);
    setFile(next);
  };

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!branchId || busy || (tab === 'import' && !file)) return;
    setBusy(true);
    setError('');
    setResult(null);
    try {
      if (tab === 'import' && file) {
        const imported = await onImportData(file, branchId);
        setResult(imported);
      } else {
        const blob = await fastApiClient.exportBranchExcel(scope, branchId);
        const url = URL.createObjectURL(blob);
        const link = document.createElement('a');
        link.href = url;
        link.download = 'exchange_' + branchId + '_' + scope + '.xlsx';
        link.click();
        window.setTimeout(() => URL.revokeObjectURL(url), 1000);
      }
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : String(cause));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 grid place-items-center bg-slate-950/80 p-4">
      <section role="dialog" aria-modal="true" aria-labelledby="excel-title"
        className="w-full max-w-2xl space-y-4 rounded-2xl border border-slate-700 bg-slate-900 p-5 text-slate-100">
        <header className="flex items-center justify-between gap-3">
          <h2 id="excel-title" className="flex items-center gap-2 text-lg font-semibold">
            <FileSpreadsheet className="text-emerald-400" /> Обмен Excel
          </h2>
          <button type="button" aria-label="Закрыть" onClick={onClose} disabled={busy}><X /></button>
        </header>
        <div className="flex gap-2">
          {(['export', 'import'] as const).map(value => (
            <button key={value} type="button" disabled={busy} aria-pressed={tab === value}
              onClick={() => { setTab(value); setError(''); setResult(null); }}
              className={tab === value ? 'rounded bg-emerald-800 px-3 py-2' : 'rounded bg-slate-800 px-3 py-2'}>
              {value === 'export' ? 'Выгрузка' : 'Импорт'}
            </button>
          ))}
        </div>
        <form className="space-y-3" onSubmit={submit}>
          <label className="grid gap-1">Участок
            <select className="rounded bg-slate-800 p-2" value={branchId} disabled={busy || !!activeBranch}
              onChange={event => { setSelection(event.target.value); chooseFile(null); }}>
              {branches.map(branch => <option key={branch.id} value={branch.id}>{branch.code} · {branch.name}</option>)}
            </select>
          </label>
          {tab === 'export' ? (
            <label className="grid gap-1">Состав книги
              <select className="rounded bg-slate-800 p-2" value={scope} disabled={busy}
                onChange={event => setScope(event.target.value as typeof scope)}>
                {scopes.map(item => <option key={item.id} value={item.id}>{item.label}</option>)}
              </select>
            </label>
          ) : (
            <div className="space-y-2">
              <label className="grid gap-1">Книга XLSX
                <input key={branchId} type="file" accept=".xlsx" disabled={busy} onChange={event => chooseFile(event.target.files?.[0] ?? null)} />
              </label>
              <p className="text-sm text-slate-400">Выгрузите книгу выбранного участка, внесите правки и загрузите её обратно. Импорт обновляет существующую технику, объекты и исполнителей смен, заказчиков и объекты заказов.</p>
            </div>
          )}
          <button type="submit" disabled={busy || !branchId || (tab === 'import' && !file)}
            className="inline-flex items-center gap-2 rounded bg-emerald-600 px-4 py-2 font-semibold disabled:opacity-50">
            {tab === 'export' ? <Download size={16} /> : <UploadCloud size={16} />}
            {busy ? 'Выполняется…' : tab === 'export' ? 'Скачать XLSX' : 'Сохранить в PostgreSQL'}
          </button>
        </form>
        {error && <p role="alert" className="text-sm text-rose-300">{error}</p>}
        {result && <p role="status" className="text-sm text-emerald-300">
          Сохранено в PostgreSQL. Техника: {result.importedUnits}, смены: {result.importedShifts}, заказы: {result.importedOrders}.
        </p>}
      </section>
    </div>
  );
}
