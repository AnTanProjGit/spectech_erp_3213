/**
 * SpecialTech AI ERP — REST API Client for FastAPI + PostgreSQL 17 backend (/api/v1/*)
 * Keeps JWT tokens strictly in module memory (never localStorage/sessionStorage).
 */

import type {
  AccountingSubjectId,
  AnomalyAlert,
  CRMDeal,
  ChatMessage,
  ClosingDocumentRecord,
  DriverProfile,
  DriverReplacementRecord,
  Equipment,
  FleetBranch,
  KnowledgeDoc,
  LegalDocument,
  LegalHistoryEntry,
  LlmAdminSettings,
  MaxCustomerBotConfig,
  OneCIntegrationConfig,
  RentalOrder,
  PaymentCategory,
  ShiftReport,
  StatusNotificationItem,
  StatusNotificationSettings,
  SystemAdminConfig,
  SystemRoleId,
  TelemetryEquipmentBinding,
} from '../types';
import type { components, paths } from './openapi.generated';

type ApiSchemas = components['schemas'];
type FileUpload = paths['/api/v1/files/upload']['post']['requestBody']['content']['multipart/form-data'];
type ExcelImport = paths['/api/v1/exchange/excel/import']['post']['requestBody']['content']['multipart/form-data'];
type ExcelExportQuery = NonNullable<paths['/api/v1/exchange/excel/export']['get']['parameters']['query']>;

export interface AuthUser {
  id: string;
  email: string;
  fullName: string;
  role: SystemRoleId | string;
  branchId?: string | null;
}

export interface AuthSession {
  accessToken: string;
  refreshToken: string;
  expiresIn?: number;
  user: AuthUser;
}

export interface WorkspaceBootstrapPayload {
  activeBranchId: string;
  branches: FleetBranch[];
  equipmentList: Equipment[];
  deals: CRMDeal[];
  orders: RentalOrder[];
  closingDocs: ClosingDocumentRecord[];
  shiftReports: ShiftReport[];
  drivers: DriverProfile[];
  driverReplacements: Record<string, DriverReplacementRecord>;
  anomalies: AnomalyAlert[];
  chatMessages: ChatMessage[];
  legalDocuments: LegalDocument[];
  legalHistory: LegalHistoryEntry[];
  knowledgeDocs: KnowledgeDoc[];
  maxBotConfigs: Record<string, MaxCustomerBotConfig>;
  oneCConfig: OneCIntegrationConfig;
  adminConfig: SystemAdminConfig & { adminConfirmationAllowed?: boolean };
  notificationSettings: StatusNotificationSettings;
  statusNotifications: StatusNotificationItem[];
}

let inMemorySession: AuthSession | null = null;
let refreshInFlight: Promise<boolean> | null = null;
let unauthorizedHandler: (() => void) | null = null;

export function getApiBaseUrl(): string {
  const base = import.meta.env.VITE_FASTAPI_BASE_URL?.trim() || (import.meta.env.DEV ? 'http://127.0.0.1:8000/api/v1' : '/api/v1');
  return base.replace(/\/+$/, '');
}

export function setAuthSession(session: AuthSession | null): void {
  inMemorySession = session;
}

export function getAuthSession(): AuthSession | null {
  return inMemorySession;
}

export function setOnUnauthorized(cb: (() => void) | null): void {
  unauthorizedHandler = cb;
}

async function tryRefreshSession(): Promise<boolean> {
  if (!inMemorySession?.refreshToken) return false;
  if (refreshInFlight) return refreshInFlight;

  refreshInFlight = (async () => {
    try {
      const url = `${getApiBaseUrl()}/auth/refresh`;
      const res = await fetch(url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ refreshToken: inMemorySession?.refreshToken }),
      });
      if (!res.ok) {
        setAuthSession(null);
        unauthorizedHandler?.();
        return false;
      }
      const data = await res.json();
      if (data?.accessToken && inMemorySession) {
        setAuthSession({
          ...inMemorySession,
          accessToken: data.accessToken,
          refreshToken: data.refreshToken || inMemorySession.refreshToken,
        });
        return true;
      }
      setAuthSession(null);
      unauthorizedHandler?.();
      return false;
    } catch {
      return false;
    } finally {
      refreshInFlight = null;
    }
  })();

  return refreshInFlight;
}

function normalizeEndpointPath(rawPath: string): string {
  const trimmed = rawPath.trim();
  const apiV1Prefix = '/api/v1';
  if (trimmed.startsWith(apiV1Prefix)) {
    return trimmed.slice(apiV1Prefix.length) || '/';
  }
  return trimmed.startsWith('/') ? trimmed : `/${trimmed}`;
}

export async function apiRequest<T = unknown>(
  path: string,
  options: {
    method?: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE';
    body?: unknown;
    headers?: Record<string, string>;
    rawResponse?: boolean;
    skipAuthRetry?: boolean;
  } = {},
): Promise<T> {
  const normalizedPath = normalizeEndpointPath(path);
  const url = `${getApiBaseUrl()}${normalizedPath}`;

  const makeHeaders = () => {
    const h: Record<string, string> = {
      ...(options.headers || {}),
    };
    if (inMemorySession?.accessToken) {
      h.Authorization = `Bearer ${inMemorySession.accessToken}`;
    }
    return h;
  };

  let fetchBody: BodyInit | undefined;
  const headers = makeHeaders();
  if (options.body instanceof FormData) {
    fetchBody = options.body;
  } else if (options.body !== undefined) {
    headers['Content-Type'] = 'application/json';
    fetchBody = JSON.stringify(options.body);
  }

  let res = await fetch(url, {
    method: options.method || 'GET',
    headers,
    body: fetchBody,
  });

  const isAuthBypassPath =
    normalizedPath.startsWith('/auth/login') ||
    normalizedPath.startsWith('/auth/refresh') ||
    normalizedPath.startsWith('/auth/bootstrap-');

  if (res.status === 401 && !options.skipAuthRetry && !isAuthBypassPath) {
    const refreshed = await tryRefreshSession();
    if (refreshed) {
      const retryHeaders = makeHeaders();
      if (!(options.body instanceof FormData) && options.body !== undefined) {
        retryHeaders['Content-Type'] = 'application/json';
      }
      res = await fetch(url, {
        method: options.method || 'GET',
        headers: retryHeaders,
        body: fetchBody,
      });
    }
  }

  if (!res.ok) {
    if (res.status === 401 && !isAuthBypassPath) {
      setAuthSession(null);
      unauthorizedHandler?.();
    }
    let message = `HTTP ${res.status}`;
    try {
      const errData = await res.json();
      if (typeof errData?.detail === 'string') {
        message = errData.detail;
      } else if (Array.isArray(errData?.detail)) {
        message = errData.detail.map((e: { msg?: string }) => e?.msg || JSON.stringify(e)).join('; ');
      } else if (errData?.error) {
        message = errData.error;
      }
    } catch {
      // ignore non-JSON error body
    }
    throw new Error(message);
  }

  if (res.status === 204) return undefined as T;

  if (options.rawResponse) {
    return (await res.blob()) as unknown as T;
  }
  return (await res.json()) as T;
}

export interface OcrSettings {
  database: string;
  model: string | null;
  minConfidence: number;
  models: string[];
  engineAvailable: boolean;
  savedAt: string | null;
  modelUploadedAt: Record<string, string>;
}

export type ShiftMeterBaseline = ApiSchemas['ShiftMeterBaseline'];

export type ExcelImportResult = ApiSchemas['ExcelImportResult'];

export interface DriverReconciliationResponse {
  driverId: string;
  branchId: string;
  driverName: string;
  month: string;
  cardLast4: string | null;
  monthlyLimitRub: number;
  spentRub: number;
  remainingBalanceRub: number;
  reallocatedFuelRub: number;
  fuelDeviationRub: number;
  transactionsCount: number;
  auditAlertsCount: number;
  transactions: Array<{
    id: string;
    date: string;
    category: PaymentCategory;
    sourceEquipmentId: string;
    targetEquipmentId: string | null;
    liters: number;
    amountRub: number;
    reallocatedToTarget: boolean;
    siteName: string;
    comment: string;
  }>;
}

type ContextRow = Record<string, string | number | boolean | null | undefined | string[]>;

function multipartBody(fields: Record<string, string | File>): FormData {
  const body = new FormData();
  for (const [name, value] of Object.entries(fields)) {
    body.append(name, value);
  }
  return body;
}

export interface OcrPhoto {
  id: string;
  equipmentId: string | null;
  shiftNumber: string | null;
  shiftDate: string | null;
  target: 'start' | 'stop';
  savedAt: string;
  imageEditedAt: string | null;
  hasEdit: boolean;
}

export const fastApiClient = {
  listOcrPhotos: (offset: number) => apiRequest<OcrPhoto[]>('/admin/ocr/photos?offset=' + offset),
  getOcrPhoto: (id: string, original: boolean) =>
    apiRequest<Blob>('/admin/ocr/photos/' + encodeURIComponent(id) + '?original=' + original, { rawResponse: true }),
  replaceOcrPhoto: (id: string, photo: Blob) => {
    const body = new FormData();
    body.append('file', photo, 'meter.png');
    return apiRequest<void>('/admin/ocr/photos/' + encodeURIComponent(id), { method: 'PUT', body });
  },
  restoreOcrPhoto: (id: string) =>
    apiRequest<void>('/admin/ocr/photos/' + encodeURIComponent(id) + '/edit', { method: 'DELETE' }),
  getOcrSettings: () => apiRequest<OcrSettings>('/admin/ocr'),
  saveOcrSettings: (config: Pick<OcrSettings, 'model' | 'minConfidence'>) =>
    apiRequest<OcrSettings>('/admin/ocr', { method: 'PUT', body: config }),
  uploadOcrModel: (file: File) => {
    const body = new FormData();
    body.append('file', file);
    return apiRequest<OcrSettings>('/admin/ocr/models', { method: 'POST', body });
  },
  ocrShift: (imageBase64: string, target: ApiSchemas['OcrMeterRequest']['target'], equipmentId: string, shiftDate: string) =>
    apiRequest<ApiSchemas['OcrMeterResponse']>('/timesheets/ocr-shift', {
      method: 'POST',
      body: { imageBase64, target, equipmentId, shiftDate } satisfies Omit<ApiSchemas['OcrMeterRequest'], 'equipmentType'>,
    }),
  getShiftMeterBaseline: (equipmentId: string, date: string) =>
    apiRequest<ShiftMeterBaseline>(
      '/timesheets/meter-baseline/' + encodeURIComponent(equipmentId) + '?through=' + encodeURIComponent(date),
    ),
  // Health & Auth
  health: () =>
    apiRequest<ApiSchemas['HealthResponse']>('/health', {
      skipAuthRetry: true,
    }),

  bootstrapStatus: () =>
    apiRequest<ApiSchemas['BootstrapStatusResponse']>('/auth/bootstrap-status', {
      skipAuthRetry: true,
    }),

  bootstrapPassword: (payload: { email: string; newPassword: string; setupToken: string }) =>
    apiRequest<{ success: boolean; email: string }>('/auth/bootstrap-password', {
      method: 'POST',
      body: payload,
      skipAuthRetry: true,
    }),

  login: async (username: string, password: string): Promise<AuthSession> => {
    const data = await apiRequest<{
      accessToken: string;
      refreshToken: string;
      expiresIn?: number;
      user: AuthUser;
    }>('/auth/login', {
      method: 'POST',
      body: { username, password },
      skipAuthRetry: true,
    });
    const session: AuthSession = {
      accessToken: data.accessToken,
      refreshToken: data.refreshToken,
      expiresIn: data.expiresIn,
      user: data.user,
    };
    setAuthSession(session);
    return session;
  },

  me: () => apiRequest<ApiSchemas['CurrentUserResponse']>('/auth/me'),

  logout: () => {
    setAuthSession(null);
  },

  // Workspace Hydration
  bootstrapWorkspace: (branchId?: string) =>
    apiRequest<WorkspaceBootstrapPayload>(
      `/workspace/bootstrap${branchId ? `?branch_id=${encodeURIComponent(branchId)}` : ''}`,
    ),

  setActiveBranch: (branchId: string) =>
    apiRequest<{ activeBranchId: string }>('/workspace/active-branch', {
      method: 'PUT',
      body: { branchId },
    }),

  // Branches & Overheads
  listBranches: () => apiRequest<FleetBranch[]>('/branches'),

  createBranch: (payload: Omit<FleetBranch, 'id'> & { id?: string }) =>
    apiRequest<FleetBranch>('/branches', { method: 'POST', body: payload }),

  updateBranch: (branchId: string, payload: Partial<FleetBranch>) =>
    apiRequest<FleetBranch>(`/branches/${encodeURIComponent(branchId)}`, {
      method: 'PATCH',
      body: payload,
    }),

  // Fleet Equipment
  updateEquipmentStatus: (
    equipmentId: string,
    payload: { status: Equipment['status']; assignedSite?: string; reason?: string },
  ) =>
    apiRequest<Equipment>(`/fleet/equipment/${encodeURIComponent(equipmentId)}/status`, {
      method: 'PATCH',
      body: payload,
    }),

  updateEquipment: (equipmentId: string, payload: Partial<Equipment>) =>
    apiRequest<Equipment>(`/fleet/equipment/${encodeURIComponent(equipmentId)}`, {
      method: 'PATCH',
      body: payload,
    }),

  bulkUpdateEquipmentCosts: (
    patches: Array<{
      equipmentId: string;
      fuelCostMonth: number;
      driverSalaryMonth: number;
      repairCostMonth: number;
      transportCostMonth: number;
      hourlyRate?: number;
      fuelRateHour?: number;
      subcontractCostMonth?: number;
      overheadsAllocated?: number;
    }>,
  ) =>
    apiRequest<{ updated: number }>('/fleet/equipment/bulk-costs', {
      method: 'PUT',
      body: patches,
    }),

  // Timesheets & Shifts
  submitShift: (payload: ApiSchemas['ShiftReportCreate']) =>
    apiRequest<ApiSchemas['ShiftReportResponse']>('/timesheets/shifts/submit', { method: 'POST', body: payload }),

  approveShift: (shiftId: string) =>
    apiRequest<ApiSchemas['ShiftReportResponse']>(`/timesheets/shifts/${encodeURIComponent(shiftId)}/approve`, {
      method: 'POST',
    }),

  moderateShift: (shiftId: string, payload: ApiSchemas['ShiftModerateRequest']) =>
    apiRequest<ApiSchemas['ShiftReportResponse']>(`/timesheets/shifts/${encodeURIComponent(shiftId)}/moderate`, {
      method: 'PATCH',
      body: payload,
    }),

  // CRM Deals
  createDeal: (payload: ApiSchemas['CRMDealCreate']) =>
    apiRequest<ApiSchemas['CRMDealResponse']>('/crm/deals', { method: 'POST', body: payload }),

  updateDeal: (dealId: string, payload: ApiSchemas['CRMDealUpdate']) =>
    apiRequest<ApiSchemas['CRMDealResponse']>(`/crm/deals/${encodeURIComponent(dealId)}`, {
      method: 'PATCH',
      body: payload,
    }),

  moveDealStage: (dealId: string, stage: ApiSchemas['CRMDealStagePatch']['stage']) =>
    apiRequest<ApiSchemas['CRMDealResponse']>(`/crm/deals/${encodeURIComponent(dealId)}/stage`, {
      method: 'PATCH',
      body: { stage } satisfies ApiSchemas['CRMDealStagePatch'],
    }),

  closeDealShift: (dealId: string, payload: ApiSchemas['CloseDealShiftRequest']) =>
    apiRequest<ApiSchemas['CloseDealShiftResponse']>(`/crm/deals/${encodeURIComponent(dealId)}/close-shift`, {
      method: 'POST',
      body: payload,
    }),

  closeDealVolume: (dealId: string, volumeHours: ApiSchemas['CloseDealVolumeRequest']['volumeHours']) =>
    apiRequest<ApiSchemas['CloseDealVolumeResponse']>(`/crm/deals/${encodeURIComponent(dealId)}/close-volume`, {
      method: 'POST',
      body: { volumeHours } satisfies ApiSchemas['CloseDealVolumeRequest'],
    }),

  archiveExpiredDeals: () =>
    apiRequest<ApiSchemas['ArchiveExpiredDealsResponse']>('/crm/deals/archive-expired', { method: 'POST' }),

  // Rental Orders & Closing Docs
  createOrder: (payload: ApiSchemas['RentalOrderCreate']) =>
    apiRequest<ApiSchemas['RentalOrderResponse']>('/rentals/orders', { method: 'POST', body: payload }),

  toggleOrderAct: (orderId: string) =>
    apiRequest<ApiSchemas['ToggleOrderActResponse']>(`/rentals/orders/${encodeURIComponent(orderId)}/toggle-act`, { method: 'PATCH' }),

  saveClosingDoc: (payload: ApiSchemas['ClosingDocumentRecord']) =>
    apiRequest<ApiSchemas['SaveClosingDocumentResponse']>(
      '/closing-docs',
      { method: 'POST', body: payload },
    ),

  closeVolumeAndSign: (payload: ApiSchemas['CloseVolumeRequest']) =>
    apiRequest<ApiSchemas['CloseVolumeResponse']>('/closing-docs/close-volume', { method: 'POST', body: payload }),

  issueInvoice: (payload: ApiSchemas['IssueInvoiceRequest']) =>
    apiRequest<ApiSchemas['IssueInvoiceResponse']>(
      '/closing-docs/invoices/issue',
      { method: 'POST', body: payload },
    ),

  updateInvoiceStatus: (
    sourceType: ApiSchemas['UpdateInvoiceStatusResponse']['sourceType'],
    sourceId: string,
    payload: ApiSchemas['UpdateInvoiceStatusRequest'],
  ) =>
    apiRequest<ApiSchemas['UpdateInvoiceStatusResponse']>(
      `/closing-docs/invoices/${encodeURIComponent(sourceType)}/${encodeURIComponent(sourceId)}/status`,
      { method: 'PATCH', body: payload },
    ),

  // Drivers & Replacements & Driver Bot
  createDriver: (payload: Omit<DriverProfile, 'id'>) =>
    apiRequest<DriverProfile>('/drivers', { method: 'POST', body: payload }),

  updateDriver: (driverId: string, payload: Partial<DriverProfile>) =>
    apiRequest<DriverProfile>(`/drivers/${encodeURIComponent(driverId)}`, {
      method: 'PATCH',
      body: payload,
    }),

  setDriverReplacement: (equipmentId: string, payload: DriverReplacementRecord) =>
    apiRequest<DriverReplacementRecord>(
      `/drivers/replacements/${encodeURIComponent(equipmentId)}`,
      { method: 'PUT', body: { driverId: payload.driverId, reason: payload.reason } },
    ),

  clearDriverReplacement: (equipmentId: string) =>
    apiRequest(`/drivers/replacements/${encodeURIComponent(equipmentId)}`, {
      method: 'DELETE',
    }),

  submitDriverCardExpense: (payload: ApiSchemas['DriverCardExpenseCreate']) =>
    apiRequest<ApiSchemas['DriverCardExpenseResponse']>('/driver-bot/card-expenses', { method: 'POST', body: payload }),

  getDriverReconciliation: (driverId: string, month?: string) =>
    apiRequest<DriverReconciliationResponse>(
      `/driver-bot/monthly-reconciliation/${encodeURIComponent(driverId)}${
        month ? `?month=${encodeURIComponent(month)}` : ''
      }`,
    ),

  // Operational Chat, Files & MAX Bot
  postChatMessage: (payload: Omit<ChatMessage, 'id' | 'timestamp'>) =>
    apiRequest<ChatMessage>('/chat/messages', { method: 'POST', body: payload }),

  uploadFile: (file: File, branchId: string, category: NonNullable<FileUpload['category']> = 'other') => {
    const fields = { file, category, branch_id: branchId } satisfies Omit<FileUpload, 'file'> & { file: File };
    return apiRequest<ApiSchemas['FileUploadResponse']>('/files/upload', { method: 'POST', body: multipartBody(fields) });
  },
  downloadFile: (id: string) =>
    apiRequest<Blob>('/files/' + encodeURIComponent(id), { rawResponse: true }),

  confirmWorkInChat: (payload: {
    branchId: string;
    type: 'hours' | 'shift_close' | 'volume_trips';
    value: string;
    shiftId?: string;
    equipmentId?: string;
    dealId?: string;
    requestLabel?: string;
    comment?: string;
  }) =>
    apiRequest<{ success: boolean; chatMessage: ChatMessage }>('/chat/confirm-work', {
      method: 'POST',
      body: payload,
    }),

  queryChatAgent: (payload: {
    query: string;
    history?: Array<{ role: 'user' | 'assistant'; text: string }>;
    branchId?: string;
    branchName?: string;
    chatMessages?: ContextRow[];
    knowledgeBase?: ContextRow[];
    crmDeals?: ContextRow[];
    rentalOrders?: ContextRow[];
    fleetUnits?: ContextRow[];
    drivers?: ContextRow[];
    legalDocuments?: ContextRow[];
    closingDocs?: ContextRow[];
    shiftReports?: ContextRow[];
    llmConfig?: { model?: string; systemInstructionSuffix?: string };
  }) =>
    apiRequest<{
      success: boolean;
      model: string;
      data: {
        answer: string;
        chatSummary?: string;
        suggestedReply?: string;
        matchedSources?: Array<{ sourceType: string; title: string; detail: string }>;
      };
    }>('/chat/agent', { method: 'POST', body: payload }),

  updateMaxBotConfig: (branchId: string, config: MaxCustomerBotConfig) =>
    apiRequest<MaxCustomerBotConfig>(`/max-bot/config/${encodeURIComponent(branchId)}`, {
      method: 'PUT',
      body: config,
    }),

  // Legal Registry & Knowledge Base
  createLegalDocument: (payload: Partial<LegalDocument>) =>
    apiRequest<LegalDocument>('/legal/documents', { method: 'POST', body: payload }),

  updateLegalDocument: (
    docId: string,
    payload: Partial<LegalDocument> & { actionDetails?: string },
  ) =>
    apiRequest<LegalDocument>(`/legal/documents/${encodeURIComponent(docId)}`, {
      method: 'PATCH',
      body: payload,
    }),

  importLegalDocuments: (items: Partial<LegalDocument>[]) =>
    apiRequest<LegalDocument[]>('/legal/documents/import', { method: 'POST', body: items }),

  autoCustomerContract: (payload: {
    branchId: string;
    clientName: string;
    subjectId: AccountingSubjectId;
    hasContract: boolean;
    orderNumber?: string;
  }) =>
    apiRequest<LegalDocument>('/legal/documents/auto-from-customer', {
      method: 'POST',
      body: payload,
    }),

  publishLegalToKb: (
    docId: string,
    payload: { mode: 'anonymized' | 'full'; targetCategory: KnowledgeDoc['category'] },
  ) =>
    apiRequest<KnowledgeDoc>(`/legal/documents/${encodeURIComponent(docId)}/publish-to-kb`, {
      method: 'POST',
      body: payload,
    }),

  logLegalExport: (documentId: string | null, details: string) =>
    apiRequest<{ logged: boolean }>('/legal/export-log', {
      method: 'POST',
      body: { documentId, details },
    }),

  reindexKnowledgeBase: (indexedCategories?: KnowledgeDoc['category'][]) =>
    apiRequest('/knowledge/reindex', {
      method: 'POST',
      body: indexedCategories ? { indexedCategories } : {},
    }),

  // Notifications, 1C, Admin, Telemetry, AI, Anomalies
  updateNotificationSettings: (payload: StatusNotificationSettings) =>
    apiRequest<StatusNotificationSettings>('/notifications/settings', {
      method: 'PUT',
      body: payload,
    }),

  markNotificationsRead: (branchId?: string) =>
    apiRequest<{ success: boolean }>('/notifications/mark-read', {
      method: 'POST',
      body: branchId ? { branchId } : {},
    }),

  save1CConfig: (payload: OneCIntegrationConfig) =>
    apiRequest<OneCIntegrationConfig>('/integrations/1c/config', {
      method: 'PUT',
      body: payload,
    }),

  test1CConnection: (payload: {
    subjectId: AccountingSubjectId;
    entityName?: string;
    odataUrl: string;
    apiLogin?: string;
    exchangeFormat?: string;
  }) =>
    apiRequest<{ connected: boolean; checkedAt: string; message: string }>(
      '/integrations/1c/test-connection',
      { method: 'POST', body: payload },
    ),

  saveAdminConfig: (payload: SystemAdminConfig & { adminConfirmationAllowed?: boolean }) =>
    apiRequest<SystemAdminConfig & { adminConfirmationAllowed?: boolean }>('/admin/config', {
      method: 'PUT',
      body: payload,
    }),

  patchConfirmationGate: (adminConfirmationAllowed: boolean) =>
    apiRequest<{ adminConfirmationAllowed: boolean }>('/admin/confirmation-gate', {
      method: 'PATCH',
      body: { adminConfirmationAllowed },
    }),

  testTelemetryConnection: (payload: {
    provider: string;
    protocol: string;
    endpointUrl: string;
    serverPort: number;
    pollIntervalSec: number;
  }) =>
    apiRequest<{ connected: boolean; checkedAt: string; message: string }>(
      '/telemetry/test-connection',
      { method: 'POST', body: payload },
    ),

  updateTelemetryBinding: (equipmentId: string, payload: TelemetryEquipmentBinding) =>
    apiRequest(`/telemetry/bindings/${encodeURIComponent(equipmentId)}`, {
      method: 'PUT',
      body: payload,
    }),

  queryAiAnalyst: (
    payload: {
      query: string;
      agentType: string;
      contextData?: Record<string, unknown>;
      llmConfig?: Partial<LlmAdminSettings>;
    },
  ) =>
    apiRequest<{ success: boolean; source: string; data: Record<string, unknown> }>(
      '/ai/query',
      { method: 'POST', body: payload },
    ),

  resolveAnomaly: (anomalyId: string) =>
    apiRequest<{ id: string; resolved: boolean }>(
      `/ai/anomalies/${encodeURIComponent(anomalyId)}/resolve`,
      { method: 'PATCH' },
    ),

  // Excel (.xlsx) Exchange
  exportBranchExcel: (scope: NonNullable<ExcelExportQuery['scope']>, branchId: string) =>
    apiRequest<Blob>(
      `/exchange/excel/export?scope=${encodeURIComponent(scope)}&branch_id=${encodeURIComponent(branchId)}`,
      { rawResponse: true },
    ),

  importBranchExcel: (file: File, mode: NonNullable<ExcelImport['mode']>, branchId: string) => {
    const fields = { file, mode, branch_id: branchId } satisfies Omit<ExcelImport, 'file'> & { file: File };
    return apiRequest<ExcelImportResult>('/exchange/excel/import', { method: 'POST', body: multipartBody(fields) });
  },
};
