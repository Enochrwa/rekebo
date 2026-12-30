/**
 * Platform-role → permission matrix. A UI mirror of backend/app/modules/admin/permissions.py, used
 * only to hide controls: the API is the authority and answers 403 `auth.role_required`.
 */
export type Permission =
  | 'verification.review' | 'verification.grant' | 'verification.revoke' | 'verification.trusted'
  | 'business.moderate' | 'audit.read' | 'roles.manage' | 'qr_kits.manage' | 'stats.read' | 'agent.onboard' | 'models.curate' | 'billing.manage' | 'suppliers.manage' | 'inspectors.manage' | 'inspectors.payments' | 'ops.manage' | 'agent_payouts.manage';

const ADMIN: Permission[] = [
  'verification.review', 'verification.grant', 'verification.revoke', 'verification.trusted',
  'business.moderate', 'audit.read', 'roles.manage', 'qr_kits.manage', 'stats.read', 'models.curate', 'billing.manage', 'suppliers.manage', 'inspectors.manage', 'inspectors.payments', 'ops.manage', 'agent_payouts.manage',
];
const MODERATOR: Permission[] = ['verification.review', 'verification.grant', 'verification.revoke', 'business.moderate', 'stats.read', 'models.curate', 'suppliers.manage', 'inspectors.manage'];

export const PERMISSIONS: Record<string, readonly Permission[]> = { admin: ADMIN, moderator: MODERATOR, agent: ['agent.onboard'] };

export function can(roles: readonly string[] | null | undefined, permission: Permission): boolean {
  return (roles ?? []).some((r) => PERMISSIONS[r]?.includes(permission));
}
export const isStaff = (roles: readonly string[] | null | undefined) => (roles ?? []).some((r) => r in PERMISSIONS && r !== 'agent');
export const isAgent = (roles: readonly string[] | null | undefined) => (roles ?? []).includes('agent');
