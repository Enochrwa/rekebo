import type { components } from '@rekebo/api-client';
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { ScrollView, Text, View } from 'react-native';
import { useAuthManager } from '@/auth/auth-provider';
import { newKey } from '@/features/quotes/model';
import { PhotoStrip, type Photo } from '@/features/shop/PhotoStrip';
import { call } from '@/lib/call';
import { useI18n } from '@/lib/i18n';
import { Banner, Button, Card, Chip, ErrorBanner, Heading, Loading, Muted, RetryBlock, TextField, useTheme } from '@/ui';
import { Photos, type Lang } from './FeedScreen';
import { TagPicker, type Tags } from './TagPicker';

type ShopPost = components['schemas']['ShopPostOut'];

function Composer({ businessId, onDone }: { businessId: string; onDone: () => void }) {
  const { t, locale } = useI18n();
  const auth = useAuthManager();
  const [kind, setKind] = useState<'update' | 'offer'>('update');
  const [body, setBody] = useState('');
  const [photos, setPhotos] = useState<Photo[]>([]);
  const [tags, setTags] = useState<Tags>({ categoryId: null, model: null });
  // One key per draft: a retry on a bad connection cannot publish it twice.
  const [key, setKey] = useState(() => newKey());
  const publish = useMutation({
    mutationFn: () =>
      call(auth.client.POST('/v1/businesses/{business_id}/posts', {
        params: { path: { business_id: businessId }, header: { 'Idempotency-Key': key }, query: { lang: locale as Lang } },
        body: { kind, body, lang: locale as Lang, category_id: tags.categoryId, device_model_id: tags.model?.id ?? null, photo_ids: photos.map((p) => p.id) },
      })),
    onSuccess: () => { setBody(''); setPhotos([]); setTags({ categoryId: null, model: null }); setKey(newKey()); onDone(); },
  });
  return (
    <View style={{ gap: 10 }}>
      <Heading>{t('social.posts.new')}</Heading>
      <View style={{ flexDirection: 'row', gap: 8 }}>
        {(['update', 'offer'] as const).map((k) => <Chip key={k} label={t(`social.${k}`)} selected={kind === k} onPress={() => setKind(k)} />)}
      </View>
      <TextField label={t('social.posts.body')} hint={t('social.posts.bodyHint')} multiline maxLength={800} value={body} onChangeText={(v) => { publish.reset(); setBody(v); }} testID="post-body" />
      <TagPicker value={tags} onChange={(v) => { publish.reset(); setTags(v); }} />
      <PhotoStrip photos={photos} onChange={setPhotos} purpose="post_photo" max={4} label={t('social.posts.photos')} />
      {publish.error ? <ErrorBanner error={publish.error} /> : null}
      {publish.isSuccess ? <Banner kind="success">{t('social.posts.published')}</Banner> : null}
      <Button title={t('social.posts.publish')} loading={publish.isPending} disabled={body.trim().length < 10} onPress={() => publish.mutate()} testID="post-publish" />
    </View>
  );
}

/** Shows who it would reach before anything is sent; sending is a second tap. */
function SendOffer({ businessId, postId, onDone }: { businessId: string; postId: string; onDone: () => void }) {
  const { t } = useI18n();
  const auth = useAuthManager();
  const [open, setOpen] = useState(false);
  const [key] = useState(() => newKey());
  const path = { business_id: businessId, post_id: postId };
  const preview = useQuery({
    queryKey: ['promotion', postId],
    enabled: open,
    queryFn: () => call(auth.client.GET('/v1/businesses/{business_id}/posts/{post_id}/promotion', { params: { path } })),
  });
  const send = useMutation({
    mutationFn: () => call(auth.client.POST('/v1/businesses/{business_id}/posts/{post_id}/promotion', { params: { path, header: { 'Idempotency-Key': key } } })),
    onSuccess: onDone,
  });
  if (!open) return <Button title={t('social.posts.send')} variant="secondary" onPress={() => setOpen(true)} testID={`send-${postId}`} />;
  const p = preview.data;
  return (
    <View style={{ gap: 8 }}>
      {preview.error || send.error ? <ErrorBanner error={preview.error ?? send.error} /> : null}
      {p ? <Muted>{t(p.audience === 5 ? 'social.posts.reachFew' : 'social.posts.reach', { audience: p.audience, followers: p.followers })}</Muted> : <Loading />}
      <Muted>{t('social.posts.hours')}</Muted>
      {p?.blocker ? <Banner>{t(`social.posts.blocker.${p.blocker}`, { date: p.next_allowed_at?.slice(0, 10) ?? '' })}</Banner> : null}
      {p?.can_send ? <Button title={t('social.posts.confirmSend')} loading={send.isPending} onPress={() => send.mutate()} testID={`confirm-send-${postId}`} /> : null}
      <Button title={t('social.posts.cancel')} variant="ghost" onPress={() => setOpen(false)} />
    </View>
  );
}

function Row({ businessId, item, manage, onChange }: { businessId: string; item: ShopPost; manage: boolean; onChange: () => void }) {
  const { t } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const [sure, setSure] = useState(false);
  const remove = useMutation({
    mutationFn: () => call<unknown>(auth.client.DELETE('/v1/businesses/{business_id}/posts/{post_id}', { params: { path: { business_id: businessId, post_id: item.post.id } } })),
    onSuccess: onChange,
  });
  const sent = item.promotion;
  return (
    <Card testID={`post-${item.post.id}`}>
      <Muted>{`${t(`social.${item.post.kind}`)} · ${item.post.published_at.slice(0, 10)}`}</Muted>
      <Text style={{ color: th.text }}>{item.post.body}</Text>
      <Photos photos={item.post.photos} />
      {item.status === 'hidden' ? <Banner kind="error">{t('social.posts.hidden', { reason: item.hidden_reason ?? '' })}</Banner> : null}
      {sent ? <Muted>{sent.queued || sent.skipped ? t('social.posts.sentCounts', { queued: sent.queued, skipped: sent.skipped }) : t('social.posts.sentFew')}</Muted> : null}
      {remove.error ? <ErrorBanner error={remove.error} /> : null}
      {manage && !sent && item.post.kind === 'offer' && item.status === 'published' ? <SendOffer businessId={businessId} postId={item.post.id} onDone={onChange} /> : null}
      {manage ? <Button title={t(sure ? 'social.posts.removeConfirm' : 'social.posts.remove')} variant={sure ? 'danger' : 'ghost'} onPress={() => (sure ? remove.mutate() : setSure(true))} testID={`remove-${item.post.id}`} /> : null}
    </Card>
  );
}

export function ShopPostsScreen({ businessId }: { businessId: string }) {
  const { t, locale } = useI18n();
  const th = useTheme();
  const auth = useAuthManager();
  const qc = useQueryClient();
  const shop = useQuery({ queryKey: ['biz', businessId], queryFn: () => call(auth.client.GET('/v1/businesses/{business_id}', { params: { path: { business_id: businessId } } })) });
  const manage = shop.data?.my_role === 'owner' || shop.data?.my_role === 'manager';
  const posts = useInfiniteQuery({
    queryKey: ['shop-posts', businessId, locale],
    initialPageParam: null as string | null,
    queryFn: ({ pageParam }) =>
      call(auth.client.GET('/v1/businesses/{business_id}/posts', {
        params: { path: { business_id: businessId }, query: { lang: locale as Lang, ...(pageParam ? { cursor: pageParam } : {}) } },
      })),
    getNextPageParam: (l) => l.next_cursor ?? null,
  });
  const refresh = () => void qc.invalidateQueries({ queryKey: ['shop-posts', businessId] });
  const first = posts.data?.pages[0];
  return (
    <ScrollView style={{ backgroundColor: th.surface }} contentContainerStyle={{ padding: 16, gap: 12, paddingBottom: 48 }} keyboardShouldPersistTaps="handled">
      {posts.isPending ? <Loading /> : null}
      {posts.isError ? <RetryBlock error={posts.error} onRetry={() => void posts.refetch()} /> : null}
      {first ? <Muted>{t('social.followers', { count: first.followers })}</Muted> : null}
      {first && manage ? (first.can_post ? <Composer businessId={businessId} onDone={refresh} /> : <Banner>{t('social.posts.needVerified')}</Banner>) : null}
      {first && first.items.length === 0 ? <Muted>{t('social.posts.empty')}</Muted> : null}
      {posts.data?.pages.flatMap((p) => p.items).map((i) => <Row key={i.post.id} businessId={businessId} item={i} manage={manage} onChange={refresh} />)}
      {posts.hasNextPage ? <Button variant="secondary" title={t('social.loadMore')} onPress={() => void posts.fetchNextPage()} /> : null}
    </ScrollView>
  );
}
