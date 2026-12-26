import { useEffect, useState } from 'react';
import { fastApiClient } from '../services/apiClient';
import type { ChatAttachment } from '../types';

function isStoredAttachment(attachment: ChatAttachment) {
  return attachment.previewUrl === '/api/v1/files/' + attachment.id;
}

export function AttachmentPreview({ attachment, className }: {
  attachment: ChatAttachment;
  className: string;
}) {
  const [source, setSource] = useState('');
  const managed = isStoredAttachment(attachment);
  useEffect(() => {
    setSource('');
    if (!managed || !attachment.mimeType.startsWith('image/')) return;
    let active = true;
    let url: string | undefined;
    fastApiClient.downloadFile(attachment.id).then(blob => {
      if (!active) return;
      url = URL.createObjectURL(blob);
      setSource(url);
    }).catch(() => {});
    return () => {
      active = false;
      if (url) URL.revokeObjectURL(url);
    };
  }, [managed, attachment.id, attachment.mimeType]);
  const legacySource = /^data:image\/(png|jpeg|webp);base64,/i.test(attachment.previewUrl ?? '') ? attachment.previewUrl : undefined;
  const preview = managed ? source : legacySource;
  return preview ? <img src={preview} alt={attachment.name} className={className} /> : null;
}

export function AttachmentDownload({ attachment, className }: { attachment: ChatAttachment; className: string }) {
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  if (!isStoredAttachment(attachment)) {
    return attachment.previewUrl && /^data:[a-z0-9.+-]+\/[a-z0-9.+-]+;base64,/i.test(attachment.previewUrl)
      ? <a href={attachment.previewUrl} download={attachment.name} className={className}>Скачать</a> : null;
  }
  const download = async () => {
    setBusy(true);
    setError('');
    try {
      const blob = await fastApiClient.downloadFile(attachment.id);
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = attachment.name;
      link.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (error) {
      setError(error instanceof Error ? error.message : 'Файл недоступен');
    } finally {
      setBusy(false);
    }
  };
  return <div>
    <button type="button" className={className} disabled={busy} onClick={() => void download()}>{busy ? 'Загрузка…' : 'Скачать'}</button>
    {error && <p role="alert" className="text-xs text-red-300">{error}</p>}
  </div>;
}
