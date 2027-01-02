'use client';

import { useTranslations } from 'next-intl';
import Link from 'next/link';
import type { ReactNode } from 'react';
import { money } from '@/features/quotes/lib';
import { pickVariant } from '@/lib/format';
import { day, type FeedItem, type Post, type T } from './api';

export function Photos({ photos }: { photos: Post['photos'] }) {
  return photos.length ? (
    <ul className="flex gap-2 overflow-x-auto">
      {photos.map((p) => (
        <li key={p.id} className="shrink-0">
          <img src={pickVariant(p.variants, ['w480'])?.url} alt="" loading="lazy" className="h-40 w-52 rounded-2xl bg-gray-100 object-cover" />
        </li>
      ))}
    </ul>
  ) : null;
}

/** One thing in the feed: a shop's post, or a used device it put up for sale. */
export function FeedCard({ item, children }: { item: FeedItem; children?: ReactNode }) {
  const t = useTranslations() as unknown as T;
  const post = item.post;
  const about = post?.model_name ?? post?.category_name;
  return (
    <article className="space-y-2 border-b border-gray-200 pb-4">
      <header className="flex items-baseline justify-between gap-2">
        <Link href={`/${item.shop.slug}`} prefetch={false} className="font-semibold text-teal-700 underline">{item.shop.name}</Link>
        <time dateTime={item.published_at} className="text-xs text-gray-600">{day(item.published_at)}</time>
      </header>
      <p className="text-sm text-gray-600">
        {t(post ? `social.${post.kind}` : 'social.listingLabel')}
        {about ? `, ${about}` : ''}
      </p>
      {post ? <p className="whitespace-pre-wrap" lang={post.lang}>{post.body}</p> : (
        <p>
          <Link href={`/marketplace/${item.id}`} className="underline">{item.title}</Link>
          {item.price ? ` ${money(item.price, item.currency ?? 'RWF')}` : ''}
        </p>
      )}
      <Photos photos={item.photos} />
      {children}
    </article>
  );
}
