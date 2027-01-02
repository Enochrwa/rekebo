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

const sprint8Path = (kind: string, p: Record<string, unknown>): string | null => {
  if (kind === 'dispute.opened_for_shop' || kind === 'dispute.update_for_shop') return `/biz/${String(p['business_id'])}/dispute?did=${String(p['dispute_id'])}`;
  if (kind === 'dispute.opened_for_customer' || kind === 'dispute.update_for_customer') return `/dispute?id=${String(p['dispute_id'])}`;
  if (kind === 'shop.weekly_summary') return `/biz/${String(p['business_id'])}/summary`;
  if (kind === 'privacy.export_ready') return '/privacy';
  if (kind.startsWith('partorder.')) return `/biz/${String(p['business_id'])}/part-orders`;
  if (kind.startsWith('partreq.')) return `/biz/${String(p['business_id'])}/part-asks`;
  if (kind.startsWith('supplier.') || kind.startsWith('parts.')) return `/biz/${String(p['business_id'])}/supplier`;
  if (kind.startsWith('commission.')) return `/biz/${String(p['business_id'])}/repair?ticketId=${String(p['ticket_id'])}`;
  if (kind.startsWith('hold.shop_')) return `/biz/${String(p['business_id'])}/repair?ticketId=${String(p['ticket_id'])}`;
  if (kind.startsWith('hold.')) return `/requests/${String(p['request_id'])}`;
  if (kind.startsWith('billing.')) return `/biz/${String(p['business_id'])}/billing`;
  if (kind.startsWith('reminder.')) return `/devices/${String(p['device_id'])}`;
  return null;
};

const fleetPath = (kind: string, p: Record<string, unknown>): string | null => {
  if (!kind.startsWith('fleet.')) return null;
  if (kind === 'fleet.invited') return '/fleet';
  if (kind.startsWith('fleet.shop_')) return `/biz/${String(p['business_id'])}/fleet/${String(p['request_id'])}`;
  return `/fleet/${String(p['organization_id'])}/requests/${String(p['request_id'])}`;
};

const chekiPath = (kind: string, p: Record<string, unknown>): string | null => {
  if (!kind.startsWith('cheki.')) return null;
  return kind.startsWith('cheki.inspector_') ? '/cheki/inspector' : `/cheki/${String(p['inspection_id'])}`;
};

export const noticePath = (kind: string, params: Record<string, unknown>): string =>
  fleetPath(kind, params) ??
  chekiPath(kind, params) ??
  (kind.startsWith('tradein.shop_') ? `/biz/${String(params['business_id'])}/trade-ins` : null) ??
  (kind.startsWith('tradein.') ? `/trade-ins/${String(params['trade_in_id'])}` : null) ??
  (kind.startsWith('listing.') ? `/biz/${String(params['business_id'])}/sell` : null) ??
  (kind === 'community.question_for_shop' || kind === 'community.story_published_for_shop' ? `/biz/${String(params['business_id'])}/community` : null) ??
  (kind.startsWith('community.') ? (kind === 'community.story_request' || kind === 'community.answer' ? '/community' : '/notices') : null) ??
  (kind.startsWith('arrival.') ? `/arrivals/${String(params['arrival_id'])}` : null) ??
  sprint8Path(kind, params) ??
  messagePath(kind, params) ??
  ticketNoticePath(kind, params) ??
  (kind.startsWith('quote.') && kind !== 'quote.received' && kind !== 'quote.approved_for_customer' && params['business_id']
    ? `/biz/${String(params['business_id'])}/quotes`
    : kind === 'request.new'
    ? `/biz/${String(params['business_id'])}/requests/${String(params['request_id'])}`
    : `/requests/${String(params['request_id'])}`);
