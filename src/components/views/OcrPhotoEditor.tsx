import { useEffect, useRef, useState } from 'react';
import { fastApiClient, type OcrPhoto } from '../../services/apiClient';

const pageSize = 20;
const buttonClass = 'rounded bg-slate-800 px-3 py-2 text-sm disabled:opacity-50';

export function OcrPhotoEditor() {
  const [offset, setOffset] = useState(0);
  const [photos, setPhotos] = useState<OcrPhoto[]>([]);
  const [selected, setSelected] = useState('');
  const [revision, setRevision] = useState(0);
  const [original, setOriginal] = useState(false);
  const [source, setSource] = useState('');
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [notice, setNotice] = useState('');
  const [angle, setAngle] = useState(0);
  const [replacement, setReplacement] = useState<File | null>(null);
  const image = useRef<HTMLImageElement>(null);
  const photo = photos.find(item => item.id === selected);

  useEffect(() => {
    let active = true;
    setLoading(true);
    fastApiClient.listOcrPhotos(offset).then(items => {
      if (active) setPhotos(items);
    }).catch(error => {
      if (active) setNotice(error.message);
    }).finally(() => {
      if (active) setLoading(false);
    });
    return () => { active = false; };
  }, [offset, revision]);

  useEffect(() => {
    let active = true;
    let url = '';
    setSource('');
    if (selected && !replacement) {
      fastApiClient.getOcrPhoto(selected, original).then(blob => {
        if (!active) return;
        url = URL.createObjectURL(blob);
        setSource(url);
      }).catch(error => {
        if (active) setNotice(error.message);
      });
    }
    if (selected && replacement) {
      url = URL.createObjectURL(replacement);
      setSource(url);
    }
    return () => {
      active = false;
      if (url) URL.revokeObjectURL(url);
    };
  }, [selected, original, revision, replacement]);

  const save = async (restore: boolean) => {
    setBusy(true);
    setNotice('');
    try {
      if (restore) {
        await fastApiClient.restoreOcrPhoto(selected);
      } else {
        let edited: Blob | null = replacement;
        if (angle) {
          const preview = image.current;
          if (!preview?.naturalWidth) throw new Error('Дождитесь загрузки фото.');
          const canvas = document.createElement('canvas');
          const sideways = angle % 180 !== 0;
          canvas.width = sideways ? preview.naturalHeight : preview.naturalWidth;
          canvas.height = sideways ? preview.naturalWidth : preview.naturalHeight;
          const context = canvas.getContext('2d');
          if (!context) throw new Error('Браузер не поддерживает поворот фото.');
          context.translate(canvas.width / 2, canvas.height / 2);
          context.rotate(angle * Math.PI / 180);
          context.drawImage(preview, -preview.naturalWidth / 2, -preview.naturalHeight / 2);
          edited = await new Promise(resolve => canvas.toBlob(resolve, 'image/jpeg', 0.92));
        }
        if (!edited) throw new Error('Не удалось подготовить фото.');
        if (edited.size > 8 * 1024 * 1024) throw new Error('Размер фото превышает 8 МБ.');
        await fastApiClient.replaceOcrPhoto(selected, edited);
      }
      setAngle(0);
      setOriginal(false);
      setReplacement(null);
      setRevision(value => value + 1);
      setNotice(restore ? 'Исходное фото восстановлено.' : 'Изменения сохранены.');
    } catch (error) {
      setNotice(error instanceof Error ? error.message : 'Не удалось сохранить фото.');
    } finally {
      setBusy(false);
    }
  };

  const selectPhoto = (id: string) => {
    setSelected(id);
    setAngle(0);
    setOriginal(false);
    setReplacement(null);
    setNotice('');
  };

  return (
    <section className="space-y-3 rounded-lg border border-slate-700 bg-slate-950 p-3">
      <h3 className="font-medium text-slate-200">Редактирование фото OCR</h3>
      {loading && <p role="status">Загрузка фотографий…</p>}
      {!loading && !photos.length && !notice && <p className="text-sm text-slate-400">Сохранённых фото на этой странице пока нет.</p>}
      {photos.length > 0 && <label className="grid gap-1 text-sm">Фото из базы
        <select className="rounded bg-slate-800 p-2" value={selected} disabled={busy || loading}
          onChange={event => selectPhoto(event.target.value)}>
          <option value="">Выберите фото</option>
          {photos.slice(0, pageSize).map(item => (
            <option key={item.id} value={item.id}>
              {item.target === 'start' ? 'Старт' : 'Стоп'} · {item.shiftNumber || item.equipmentId || 'Без привязки'} · {new Date(item.savedAt).toLocaleString('ru-RU')}
            </option>
          ))}
        </select>
      </label>}
      {(offset > 0 || photos.length > pageSize) && <div className="flex gap-2">
        <button type="button" className={buttonClass} disabled={busy || loading || offset === 0}
          onClick={() => { selectPhoto(''); setOffset(value => value - pageSize); }}>Назад</button>
        <button type="button" className={buttonClass} disabled={busy || loading || photos.length <= pageSize}
          onClick={() => { selectPhoto(''); setOffset(value => value + pageSize); }}>Далее</button>
      </div>}
      {photo && <div className="space-y-2">
        {photo.imageEditedAt && <p className="text-sm text-slate-400">Последнее изменение {new Date(photo.imageEditedAt).toLocaleString('ru-RU')}</p>}
        {source && <div className="grid h-72 place-items-center overflow-hidden rounded bg-slate-900">
          <img ref={image} src={source} alt="Фото счётчика моточасов" className="max-h-48 max-w-[65%] object-contain"
            style={{ transform: 'rotate(' + angle + 'deg)' }} onError={() => setNotice('Не удалось открыть фото.')} />
        </div>}
        <div className="flex flex-wrap items-center gap-2">
          <button type="button" className={buttonClass} disabled={busy || !source}
            onClick={() => setAngle(value => (value + 270) % 360)}>Повернуть влево</button>
          <button type="button" className={buttonClass} disabled={busy || !source}
            onClick={() => setAngle(value => (value + 90) % 360)}>Повернуть вправо</button>
          <label className="grid gap-1 text-sm">Загрузить другое фото
            <input key={selected + revision} type="file" accept="image/png,image/jpeg" disabled={busy}
              onChange={event => { setReplacement(event.target.files?.[0] ?? null); setAngle(0); }} />
          </label>
          <button type="button" className={buttonClass} disabled={busy || (!angle && !replacement)}
            onClick={() => void save(false)}>Сохранить фото</button>
        </div>
        {photo.hasEdit && <div className="flex flex-wrap gap-2">
          <button type="button" className={buttonClass} disabled={busy || !!replacement}
            onClick={() => { setOriginal(value => !value); setAngle(0); }}>
            {original ? 'Показать правку' : 'Показать оригинал'}
          </button>
          <button type="button" className={buttonClass} disabled={busy} onClick={() => void save(true)}>Вернуть оригинал</button>
        </div>}
      </div>}
      {notice && <p role="status" className="text-sm text-slate-200">{notice}</p>}
    </section>
  );
}
