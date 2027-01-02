import { Hills } from './hills';

/** A shop's logo, or its own horizon drawn from the slug when there is none. A real photo wins. */
export function ShopAvatar({ slug, src, size = 48 }: { slug: string; src?: string | null | undefined; size?: number }) {
  const style = { width: size, height: size };
  return src ? (
    <img src={src} width={size} height={size} alt="" loading="lazy" style={style} className="shrink-0 rounded-2xl border border-gray-200 bg-white object-cover" />
  ) : (
    <span style={style} className="shrink-0 overflow-hidden rounded-2xl">
      <Hills seed={slug} className="h-full" />
    </span>
  );
}
