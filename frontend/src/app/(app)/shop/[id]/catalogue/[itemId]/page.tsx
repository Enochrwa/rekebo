'use client';

import { useParams } from 'next/navigation';
import { EditItem } from '@/features/catalogue/item-pages';

export default function EditItemPage() {
  const p = useParams<{ id: string; itemId: string }>();
  return <EditItem businessId={p?.id ?? ''} itemId={p?.itemId ?? ''} />;
}
