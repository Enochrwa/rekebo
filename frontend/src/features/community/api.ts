import type { components } from '@rekebo/api-client';

export type Story = components['schemas']['StoryOut'];
export type OwnStory = components['schemas']['OwnStoryOut'];
export type Community = components['schemas']['SubjectCommunityOut'];
export type Thread = components['schemas']['ThreadOut'];
export type SubjectKind = components['schemas']['ThreadOut']['subject_kind'];
export type ReportReason = components['schemas']['CommunityReportIn']['reason'];
export type TargetKind = components['schemas']['CommunityReportIn']['target_kind'];

export const REPORT_REASONS: ReportReason[] = ['spam', 'scam', 'offensive', 'not_true', 'personal_data', 'other'];

/** Where a question or a saved item can be read again. Posts have no page of their own. */
export const subjectHref = (kind: SubjectKind, id: string, slug?: string): string =>
  kind === 'arrival' ? `/arrivals/${id}` : kind === 'story' ? `/stories/${id}` : slug ? `/${slug}?tab=posts#post-${id}` : '/me/community';

export const newKey = (): string => globalThis.crypto.randomUUID();
