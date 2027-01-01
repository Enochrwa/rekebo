'use client';

import { unwrap, type components } from '@rekebo/api-client';
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useLocale, useTranslations } from 'next-intl';
import { useState } from 'react';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { useAuthManager } from '@/features/auth/auth-provider';
import { MultiPhoto, type Photo } from '@/features/common/multi-photo';
import { input, label, Problem } from '@/features/parts/common';
import { day, type T } from './api';
import { Photos } from './post-card';

type ShopPost = components['schemas']['ShopPostOut'];
type Category = components['schemas']['CategoryOut'];
const flatten = (nodes: Category[]): Category[] => nodes.flatMap((n) => [n, ...flatten(n.children ?? [])]);

function Composer({ businessId, onDone }: { businessId: string; onDone: () => void }) {
  const t = useTranslations() as unknown as T;
  const lang = useLocale();
  const auth = useAuthManager();
  const [kind, setKind] = useState<'update' | 'offer'>('update');
  const [body, setBody] = useState('');
  const [category, setCategory] = useState('');
  const [model, setModel] = useState('');
  const [photos, setPhotos] = useState<Photo[]>([]);
  // One key per draft: a retry after a dropped connection cannot publish it twice.
  const [key, setKey] = useState(() => crypto.randomUUID());
  const categories = useQuery({ queryKey: ['categories', lang], staleTime: 3_600_000, queryFn: async () => unwrap(await auth.client.GET('/v1/categories', { params: { query: { lang: lang as 'en' } } })) });
  const models = useQuery({ queryKey: ['device-models'], staleTime: 3_600_000, queryFn: async () => unwrap(await auth.client.GET('/v1/device-models')) });
  const publish = useMutation({
    mutationFn: async () =>
      unwrap(await auth.client.POST('/v1/businesses/{business_id}/posts', {
        params: { path: { business_id: businessId }, header: { 'Idempotency-Key': key }, query: { lang: lang as 'en' } },
        body: { kind, body, lang: lang as 'en', category_id: category || null, device_model_id: model || null, photo_ids: photos.map((p) => p.id) },
      })),
    onSuccess: () => {
      setBody(''); setPhotos([]); setCategory(''); setModel(''); setKey(crypto.randomUUID());
      onDone();
    },
  });
  return (
    <form className="space-y-3 rounded-lg border border-gray-200 p-3" onSubmit={(e) => { e.preventDefault(); publish.mutate(); }}>
      <h2 className="text-lg font-semibold">{t('social.posts.new')}</h2>
      <label className={label}>{t('social.posts.type')}
        <select className={input} value={kind} onChange={(e) => setKind(e.target.value as typeof kind)}>
          <option value="update">{t('social.update')}</option>
          <option value="offer">{t('social.offer')}</option>
        </select>
      </label>
      <label className={label}>{t('social.posts.body')}
        <textarea className={`${input} min-h-28 py-2`} value={body} maxLength={800} required minLength={10} onChange={(e) => { publish.reset(); setBody(e.target.value); }} />
        <span className="text-sm font-normal text-gray-600">{t('social.posts.bodyHint')}</span>
      </label>
      <label className={label}>{t('social.posts.category')}
        <select className={input} value={category} onChange={(e) => setCategory(e.target.value)}>
          <option value="">{t('social.posts.none')}</option>
          {flatten(categories.data ?? []).map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
        </select>
      </label>
      <label className={label}>{t('social.posts.model')}
        <select className={input} value={model} onChange={(e) => setModel(e.target.value)}>
          <option value="">{t('social.posts.none')}</option>
          {(models.data ?? []).map((m) => <option key={m.id} value={m.id}>{`${m.brand} ${m.name}`}</option>)}
        </select>
      </label>
      <MultiPhoto auth={auth} purpose="post_photo" value={photos} onChange={setPhotos} max={4} label={t('social.posts.photos')} />
      <Problem error={publish.error} />
      {publish.isSuccess ? <Alert kind="success">{t('social.posts.published')}</Alert> : null}
      <Button type="submit" loading={publish.isPending} disabled={body.trim().length < 10}>{t('social.posts.publish')}</Button>
    </form>
  );
}

/** Who it would reach, and when, before anything is sent. Sending is a second, deliberate tap. */
function SendOffer({ businessId, postId, onDone }: { businessId: string; postId: string; onDone: () => void }) {
  const t = useTranslations() as unknown as T;
  const auth = useAuthManager();
  const [open, setOpen] = useState(false);
  const [key] = useState(() => crypto.randomUUID());
  const path = { business_id: businessId, post_id: postId };
  const preview = useQuery({
    queryKey: ['promotion', postId],
    enabled: open,
    queryFn: async () => unwrap(await auth.client.GET('/v1/businesses/{business_id}/posts/{post_id}/promotion', { params: { path } })),
  });
  const send = useMutation({
    mutationFn: async () => unwrap(await auth.client.POST('/v1/businesses/{business_id}/posts/{post_id}/promotion', { params: { path, header: { 'Idempotency-Key': key } } })),
    onSuccess: onDone,
  });
  if (!open) return <Button variant="secondary" onClick={() => setOpen(true)}>{t('social.posts.send')}</Button>;
  const p = preview.data;
  return (
    <div className="space-y-2 rounded-lg bg-gray-50 p-3 text-sm">
      <Problem error={preview.error ?? send.error} />
      {p ? (
        <>
          <p>{t(p.audience === 5 ? 'social.posts.reachFew' : 'social.posts.reach', { audience: p.audience, followers: p.followers })}</p>
          <p className="text-gray-600">{t('social.posts.hours')}</p>
          {p.blocker ? <Alert>{t(`social.posts.blocker.${p.blocker}`, { date: p.next_allowed_at ? day(p.next_allowed_at) : '' })}</Alert> : null}
          {p.can_send ? <Button loading={send.isPending} onClick={() => send.mutate()}>{t('social.posts.confirmSend')}</Button> : null}
        </>
      ) : <p role="status">…</p>}
      <Button variant="ghost" onClick={() => setOpen(false)}>{t('social.posts.cancel')}</Button>
    </div>
  );
}

function Row({ businessId, item, manage, onChange }: { businessId: string; item: ShopPost; manage: boolean; onChange: () => void }) {
  const t = useTranslations() as unknown as T;
  const auth = useAuthManager();
  const [sure, setSure] = useState(false);
  const remove = useMutation({
    mutationFn: async () => {
      const r = await auth.client.DELETE('/v1/businesses/{business_id}/posts/{post_id}', { params: { path: { business_id: businessId, post_id: item.post.id } } });
      if (!r.response.ok) unwrap(r);
    },
    onSuccess: onChange,
  });
  const sent = item.promotion;
  return (
    <li className="space-y-2 border-b border-gray-200 pb-4">
      <p className="text-sm text-gray-600">{t(`social.${item.post.kind}`)} · <time dateTime={item.post.published_at}>{day(item.post.published_at)}</time></p>
      <p className="whitespace-pre-wrap">{item.post.body}</p>
      <Photos photos={item.post.photos} />
      {item.status === 'hidden' ? <Alert kind="error">{t('social.posts.hidden', { reason: item.hidden_reason ?? '' })}</Alert> : null}
      {sent ? <p className="text-sm" role="status">{sent.queued || sent.skipped ? t('social.posts.sentCounts', { queued: sent.queued, skipped: sent.skipped }) : t('social.posts.sentFew')}</p> : null}
      <Problem error={remove.error} />
      {manage && !sent && item.post.kind === 'offer' && item.status === 'published' ? <SendOffer businessId={businessId} postId={item.post.id} onDone={onChange} /> : null}
      {manage ? (
        sure
          ? <Button variant="danger" loading={remove.isPending} onClick={() => remove.mutate()}>{t('social.posts.removeConfirm')}</Button>
          : <button type="button" className="min-h-12 text-sm text-danger underline" onClick={() => setSure(true)}>{t('social.posts.remove')}</button>
      ) : null}
    </li>
  );
}

export function ShopPosts({ businessId, manage }: { businessId: string; manage: boolean }) {
  const t = useTranslations() as unknown as T;
  const lang = useLocale();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const posts = useInfiniteQuery({
    queryKey: ['shop-posts', businessId, lang],
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) =>
      unwrap(await auth.client.GET('/v1/businesses/{business_id}/posts', {
        params: { path: { business_id: businessId }, query: { lang: lang as 'en', ...(pageParam ? { cursor: pageParam } : {}) } },
      })),
    getNextPageParam: (last) => last.next_cursor ?? null,
  });
  const refresh = () => void qc.invalidateQueries({ queryKey: ['shop-posts', businessId] });
  const first = posts.data?.pages[0];
  const items = posts.data?.pages.flatMap((p) => p.items) ?? [];
  return (
    <section className="space-y-4">
      <h2 className="text-xl font-bold">{t('social.posts.title')}</h2>
      {first ? <p className="text-sm text-gray-600">{t('social.followers', { count: first.followers })}</p> : null}
      <Problem error={posts.error} />
      {first && manage ? (first.can_post ? <Composer businessId={businessId} onDone={refresh} /> : <Alert>{t('social.posts.needVerified')}</Alert>) : null}
      {posts.isSuccess && items.length === 0 ? <p className="text-gray-600">{t('social.posts.empty')}</p> : null}
      <ul className="space-y-4">{items.map((i) => <Row key={i.post.id} businessId={businessId} item={i} manage={manage} onChange={refresh} />)}</ul>
      {posts.hasNextPage ? <Button variant="secondary" onClick={() => void posts.fetchNextPage()}>{t('social.loadMore')}</Button> : null}
    </section>
  );
}
