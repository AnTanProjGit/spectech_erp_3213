import React, { useEffect, useState } from 'react';
import {
  Wrench,
  Lock,
  Mail,
  LogIn,
  Server,
  Database,
  RefreshCw,
  AlertCircle,
  CheckCircle2,
  KeyRound,
  ChevronDown,
  ChevronUp,
} from 'lucide-react';
import { AuthSession, fastApiClient } from '../services/apiClient';

interface LoginModalProps {
  onLoginSuccess: (session: AuthSession) => void;
  initialError?: string | null;
}

const ROLE_EMAIL_PRESETS: Array<{ label: string; email: string }> = [
  { label: 'Админ', email: 'admin@specialtech.ru' },
  { label: 'Директор', email: 'director@specialtech.ru' },
  { label: 'FM Москва', email: 'fm.msk@specialtech.ru' },
  { label: 'FM Казань', email: 'fm.kzn@specialtech.ru' },
  { label: 'Юрист', email: 'lawyer@specialtech.ru' },
  { label: 'Бухгалтер', email: 'accountant@specialtech.ru' },
  { label: 'Машинист', email: 'sokolov.driver@specialtech.ru' },
];

export const LoginModal: React.FC<LoginModalProps> = ({
  onLoginSuccess,
  initialError = null,
}) => {
  const [email, setEmail] = useState('admin@specialtech.ru');
  const [password, setPassword] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(initialError);

  const [healthState, setHealthState] = useState<{
    checking: boolean;
    status: string;
    database: string;
    version?: string;
    detail?: string;
  }>({
    checking: true,
    status: 'checking',
    database: 'checking',
  });

  const [bootstrapOpen, setBootstrapOpen] = useState(false);
  const [bootstrapEnabled, setBootstrapEnabled] = useState(false);
  const [usersCount, setUsersCount] = useState<number | null>(null);
  const [setupToken, setSetupToken] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [bootstrapMsg, setBootstrapMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [isBootstrappingPwd, setIsBootstrappingPwd] = useState(false);

  const checkBackendHealth = async () => {
    setHealthState(prev => ({ ...prev, checking: true, detail: undefined }));
    try {
      const [h, bs] = await Promise.all([
        fastApiClient.health(),
        fastApiClient.bootstrapStatus().catch(() => ({ bootstrapEnabled: false, usersCount: 0 })),
      ]);
      setHealthState({
        checking: false,
        status: h.status || 'ok',
        database: h.database || 'connected',
        version: h.version,
      });
      setBootstrapEnabled(Boolean(bs.bootstrapEnabled));
      setUsersCount(typeof bs.usersCount === 'number' ? bs.usersCount : null);
    } catch (err: any) {
      setHealthState({
        checking: false,
        status: 'unreachable',
        database: 'unreachable',
        detail:
          err?.message ||
          'FastAPI-сервер не отвечает. Запустите uvicorn app.main:app --port 8000 и PostgreSQL 17.',
      });
    }
  };

  useEffect(() => {
    checkBackendHealth();
  }, []);

  useEffect(() => {
    if (initialError) setError(initialError);
  }, [initialError]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!email.trim() || !password) {
      setError('Укажите email и пароль учётной записи ERP.');
      return;
    }
    setIsSubmitting(true);
    setError(null);
    try {
      const session = await fastApiClient.login(email.trim(), password);
      onLoginSuccess(session);
    } catch (err: any) {
      setError(err?.message || 'Ошибка авторизации на сервере FastAPI.');
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleBootstrapPassword = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!email.trim() || !setupToken.trim() || newPassword.length < 8) {
      setBootstrapMsg({
        ok: false,
        text: 'Укажите email, токен BOOTSTRAP_SETUP_TOKEN и новый пароль (минимум 8 символов).',
      });
      return;
    }
    setIsBootstrappingPwd(true);
    setBootstrapMsg(null);
    try {
      const res = await fastApiClient.bootstrapPassword({
        email: email.trim(),
        newPassword,
        setupToken: setupToken.trim(),
      });
      if (res.success) {
        setPassword(newPassword);
        setSetupToken('');
        setNewPassword('');
        setBootstrapMsg({
          ok: true,
          text: `Пароль для ${res.email} обновлён в PostgreSQL 17. Теперь нажмите «Войти в ERP».`,
        });
      }
    } catch (err: any) {
      setBootstrapMsg({
        ok: false,
        text: err?.message || 'Не удалось установить пароль первичной настройки.',
      });
    } finally {
      setIsBootstrappingPwd(false);
    }
  };

  const isHealthy = healthState.status === 'ok' && healthState.database === 'connected';

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex items-center justify-center p-4">
      <div className="w-full max-w-lg bg-slate-900 border border-slate-800 rounded-2xl shadow-2xl overflow-hidden">
        {/* Header */}
        <div className="px-6 py-5 border-b border-slate-800 bg-slate-900/90 flex items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="h-11 w-11 rounded-xl bg-amber-500/15 border border-amber-500/30 flex items-center justify-center text-amber-400">
              <Wrench className="w-5 h-5" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <span className="font-bold text-lg text-white tracking-tight">SpecialTech</span>
                <span className="text-xs uppercase font-mono px-2 py-0.5 rounded bg-amber-500/15 text-amber-400 border border-amber-500/30 font-semibold">
                  ERP · FastAPI + PG 17
                </span>
              </div>
              <p className="text-xs text-slate-400 mt-0.5">
                Авторизация в корпоративном контуре (без локального кэша)
              </p>
            </div>
          </div>
        </div>

        {/* Live FastAPI + PostgreSQL 17 Status Strip */}
        <div className="px-6 py-3 bg-slate-950/70 border-b border-slate-800 flex flex-wrap items-center justify-between gap-2 text-xs">
          <div className="flex items-center gap-3 flex-wrap">
            <span className="inline-flex items-center gap-1.5 text-slate-300">
              <Server className="w-3.5 h-3.5 text-amber-400" />
              <span>FastAPI:</span>
              <span
                className={`font-mono font-semibold ${
                  healthState.checking
                    ? 'text-slate-400'
                    : healthState.status === 'ok'
                    ? 'text-emerald-400'
                    : 'text-rose-400'
                }`}
              >
                {healthState.checking ? 'проверка...' : healthState.status}
              </span>
            </span>

            <span className="text-slate-700">|</span>

            <span className="inline-flex items-center gap-1.5 text-slate-300">
              <Database className="w-3.5 h-3.5 text-sky-400" />
              <span>PostgreSQL 17:</span>
              <span
                className={`font-mono font-semibold ${
                  healthState.checking
                    ? 'text-slate-400'
                    : healthState.database === 'connected'
                    ? 'text-emerald-400'
                    : 'text-rose-400'
                }`}
              >
                {healthState.checking ? 'проверка...' : healthState.database}
              </span>
            </span>

            {usersCount !== null && (
              <>
                <span className="text-slate-700">|</span>
                <span className="text-slate-400 font-mono">Пользователей: {usersCount}</span>
              </>
            )}
          </div>

          <button
            type="button"
            onClick={checkBackendHealth}
            disabled={healthState.checking}
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700 transition cursor-pointer disabled:opacity-50"
          >
            <RefreshCw className={`w-3 h-3 ${healthState.checking ? 'animate-spin' : ''}`} />
            <span>Проверить связь</span>
          </button>
        </div>

        {!healthState.checking && !isHealthy && (
          <div className="mx-6 mt-4 p-3 rounded-lg bg-rose-500/10 border border-rose-500/30 text-xs text-rose-200 flex items-start gap-2">
            <AlertCircle className="w-4 h-4 text-rose-400 shrink-0 mt-0.5" />
            <div>
              <p className="font-semibold text-rose-300">Бэкенд или БД недоступны</p>
              <p className="mt-0.5 text-rose-200/90">
                {healthState.detail ||
                  'Убедитесь, что PostgreSQL 17 (buildingmachinedb) и FastAPI (порт 8000) запущены.'}
              </p>
            </div>
          </div>
        )}

        {/* Login Form */}
        <form onSubmit={handleSubmit} className="p-6 space-y-4">
          {error && (
            <div className="p-3 rounded-lg bg-rose-500/10 border border-rose-500/30 text-xs text-rose-200 flex items-start gap-2">
              <AlertCircle className="w-4 h-4 text-rose-400 shrink-0 mt-0.5" />
              <span>{error}</span>
            </div>
          )}

          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1.5">
              Корпоративный Email
            </label>
            <div className="relative">
              <Mail className="w-4 h-4 text-slate-500 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="email"
                value={email}
                onChange={e => setEmail(e.target.value)}
                placeholder="admin@specialtech.ru"
                autoComplete="username"
                className="w-full bg-slate-950 border border-slate-700 rounded-lg pl-9 pr-3 py-2 text-sm text-white placeholder-slate-500 focus:outline-none focus:border-amber-500"
                required
              />
            </div>
            <div className="flex flex-wrap gap-1.5 mt-2">
              {ROLE_EMAIL_PRESETS.map(preset => (
                <button
                  key={preset.email}
                  type="button"
                  onClick={() => setEmail(preset.email)}
                  className={`px-2 py-0.5 rounded text-[11px] font-medium border transition cursor-pointer ${
                    email === preset.email
                      ? 'bg-amber-500/20 text-amber-300 border-amber-500/40'
                      : 'bg-slate-800/80 text-slate-300 border-slate-700 hover:bg-slate-700'
                  }`}
                >
                  {preset.label}
                </button>
              ))}
            </div>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1.5">
              Пароль
            </label>
            <div className="relative">
              <Lock className="w-4 h-4 text-slate-500 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="password"
                value={password}
                onChange={e => setPassword(e.target.value)}
                placeholder="Введите пароль учётной записи"
                autoComplete="current-password"
                className="w-full bg-slate-950 border border-slate-700 rounded-lg pl-9 pr-3 py-2 text-sm text-white placeholder-slate-500 focus:outline-none focus:border-amber-500"
                required
              />
            </div>
          </div>

          <button
            type="submit"
            disabled={isSubmitting}
            className="w-full flex items-center justify-center gap-2 py-2.5 px-4 rounded-lg bg-gradient-to-r from-amber-500 to-amber-600 hover:from-amber-400 hover:to-amber-500 text-slate-950 font-bold text-sm shadow-lg shadow-amber-500/20 transition cursor-pointer disabled:opacity-50"
          >
            <LogIn className="w-4 h-4" />
            <span>{isSubmitting ? 'Авторизация...' : 'Войти в ERP'}</span>
          </button>
        </form>

        {/* Collapsible First-Time Password Bootstrap */}
        <div className="border-t border-slate-800 px-6 py-3 bg-slate-950/40">
          <button
            type="button"
            onClick={() => setBootstrapOpen(prev => !prev)}
            className="w-full flex items-center justify-between text-xs text-slate-400 hover:text-amber-300 transition cursor-pointer"
          >
            <span className="inline-flex items-center gap-1.5 font-medium">
              <KeyRound className="w-3.5 h-3.5 text-amber-400" />
              Первичная установка пароля (Bootstrap локальной БД)
            </span>
            {bootstrapOpen ? (
              <ChevronUp className="w-4 h-4" />
            ) : (
              <ChevronDown className="w-4 h-4" />
            )}
          </button>

          {bootstrapOpen && (
            <form onSubmit={handleBootstrapPassword} className="mt-3 space-y-2.5 text-xs">
              {!bootstrapEnabled && (
                <p className="text-slate-400 leading-relaxed">
                  Для смены начального пароля задайте{' '}
                  <code className="text-amber-300 font-mono">BOOTSTRAP_SETUP_TOKEN</code> в{' '}
                  <code className="text-slate-200 font-mono">backend/.env</code> и перезапустите FastAPI,
                  либо выполните скрипт инициализации на сервере.
                </p>
              )}

              {bootstrapMsg && (
                <div
                  className={`p-2.5 rounded border flex items-start gap-2 ${
                    bootstrapMsg.ok
                      ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-200'
                      : 'bg-rose-500/10 border-rose-500/30 text-rose-200'
                  }`}
                >
                  {bootstrapMsg.ok ? (
                    <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0" />
                  ) : (
                    <AlertCircle className="w-4 h-4 text-rose-400 shrink-0" />
                  )}
                  <span>{bootstrapMsg.text}</span>
                </div>
              )}

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                <input
                  type="password"
                  value={setupToken}
                  onChange={e => setSetupToken(e.target.value)}
                  placeholder="Токен BOOTSTRAP_SETUP_TOKEN"
                  className="bg-slate-900 border border-slate-700 rounded px-2.5 py-1.5 text-slate-100 placeholder-slate-500 focus:outline-none focus:border-amber-500"
                />
                <input
                  type="password"
                  value={newPassword}
                  onChange={e => setNewPassword(e.target.value)}
                  placeholder="Новый пароль (>= 8 символов)"
                  className="bg-slate-900 border border-slate-700 rounded px-2.5 py-1.5 text-slate-100 placeholder-slate-500 focus:outline-none focus:border-amber-500"
                />
              </div>

              <button
                type="submit"
                disabled={isBootstrappingPwd}
                className="px-3 py-1.5 rounded bg-slate-800 hover:bg-slate-700 text-amber-300 border border-amber-500/30 font-medium transition cursor-pointer disabled:opacity-50"
              >
                {isBootstrappingPwd ? 'Сохранение...' : `Установить пароль для ${email}`}
              </button>
            </form>
          )}
        </div>
      </div>
    </div>
  );
};
