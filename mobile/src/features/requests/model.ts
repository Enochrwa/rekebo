import { ticketNoticePath } from '@/features/tickets/model';
export type Urgency = 'today' | 'this_week' | 'flexible';
export const URGENCIES: readonly Urgency[] = ['today', 'this_week', 'flexible'];
export const DECLINE_REASONS = ['busy', 'no_parts', 'not_my_service', 'too_far', 'other'] as const;
export const isClosed = (status: string): boolean => status === 'cancelled' || status === 'expired' || status === 'approved';

export interface Draft {
  categoryId: string;
  districtId: string;
  faultCode: string;
  description: string;
  urgency: Urgency;
  coords: { lat: number; lng: number } | null;
  sharePhone: boolean;
  whatsapp: boolean;
  sms: boolean;
  acceptTerms: boolean;
}

export const emptyDraft: Draft = {
  categoryId: '', districtId: '', faultCode: '', description: '', urgency: 'this_week',
  coords: null, sharePhone: false, whatsapp: false, sms: false, acceptTerms: false,
};

export const isComplete = (d: Draft): boolean =>
  !!d.categoryId && !!d.districtId && d.description.trim().length >= 10 && d.acceptTerms;

export const toBody = (d: Draft, photoIds: string[]) => ({
  category_id: d.categoryId,
  district_id: d.districtId,
  description: d.description.trim(),
  fault_code: d.faultCode || null,
  urgency: d.urgency,
  lat: d.coords?.lat ?? null,
  lng: d.coords?.lng ?? null,
  share_phone: d.sharePhone,
  notify_channels: [...(d.whatsapp ? (['whatsapp'] as const) : []), ...(d.sms ? (['sms'] as const) : [])],
  photo_media_ids: photoIds,
  accept_terms: d.acceptTerms,
});

const messagePath = (kind: string, params: Record<string, unknown>): string | null => {
  if (kind !== 'message.new') return null;
  const id = String(params['conversation_id']);
  return params['business_id'] ? `/biz/${String(params['business_id'])}/messages/${id}` : `/messages/${id}`;
};

export const noticePath = (kind: string, params: Record<string, unknown>): string =>
  messagePath(kind, params) ??
  ticketNoticePath(kind, params) ??
  (kind.startsWith('quote.') && kind !== 'quote.received' && kind !== 'quote.approved_for_customer' && params['business_id']
    ? `/biz/${String(params['business_id'])}/quotes`
    : kind === 'request.new'
    ? `/biz/${String(params['business_id'])}/requests/${String(params['request_id'])}`
    : `/requests/${String(params['request_id'])}`);
